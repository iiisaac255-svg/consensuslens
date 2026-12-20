"""ConsensusLens CLI.

  python -m consensuslens analyse 64 --html report.html --md report.md
  python -m consensuslens analyse --snapshot examples/sn64-snapshot.json
  python -m consensuslens scan --top 20 --md scan.md
  python -m consensuslens diff before.json after.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import client
from .metrics import analyse_snapshot, diff_reports
from .report import to_html, to_markdown


def _write(path, text):
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"wrote {path}", file=sys.stderr)


def cmd_analyse(args):
    if args.snapshot:
        snapshot = client.load_snapshot(args.snapshot)
    else:
        snapshot = client.fetch_snapshot(args.netuid)
        if args.save_snapshot:
            client.save_snapshot(snapshot, args.save_snapshot)
            print(f"wrote {args.save_snapshot}", file=sys.stderr)
    report = analyse_snapshot(snapshot)
    if args.json:
        _write(args.json, json.dumps(report, indent=1) + "\n")
    if args.html:
        _write(args.html, to_html(report))
    md = to_markdown(report)
    if args.md:
        _write(args.md, md)
    else:
        print(md)
    return 0


def cmd_scan(args):
    netuids = client.fetch_top_netuids(args.top)
    rows, reports = [], []
    for netuid in netuids:
        try:
            snapshot = client.fetch_snapshot(netuid)
        except client.ApiError as exc:
            print(f"SN{netuid}: {exc}", file=sys.stderr)
            continue
        if args.save_snapshots:
            import os
            os.makedirs(args.save_snapshots, exist_ok=True)
            client.save_snapshot(
                snapshot, f"{args.save_snapshots}/sn{netuid}-snapshot.json")
        report = analyse_snapshot(snapshot)
        reports.append(report)
        rows.append(report)
        print(f"SN{netuid} {report.get('name') or ''}: "
              f"health {report['health']['score']} ({report['health']['grade']}), "
              f"effective validators "
              f"{report['validator_concentration']['effective_validators']:.1f}, "
              f"cloning stake "
              f"{report['cloning_signal']['largest_identical_cluster_stake_share']:.0%}",
              file=sys.stderr)
        time.sleep(args.delay)
    rows.sort(key=lambda r: r["health"]["score"])
    lines = [f"# ConsensusLens scan — top {len(rows)} subnets by emissions",
             "", "| SN | Name | Health | Grade | Eff. validators | Nakamoto | "
             "Identical-vtrust stake | Stale stake | Miner Gini | Flags |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        vc, cs, vf, mi = (r["validator_concentration"], r["cloning_signal"],
                          r["validator_freshness"], r["miner_incentive"])
        flag_codes = ", ".join(f["code"] for f in r["flags"]
                               if f["severity"] in ("high", "medium")) or "—"
        lines.append(
            f"| {r['netuid']} | {r.get('name') or ''} | {r['health']['score']} "
            f"| {r['health']['grade']} | {vc['effective_validators']:.1f} "
            f"| {vc['nakamoto_50']} "
            f"| {cs['largest_identical_cluster_stake_share']:.0%} "
            f"| {vf['stale_stake_share_5_tempo']:.0%} | {mi['gini']:.2f} "
            f"| {flag_codes} |")
    lines += ["", "Sorted worst-first. Signals are evidence for investigation, "
              "not verdicts; see the per-subnet report for detail.", ""]
    text = "\n".join(lines)
    if args.json:
        _write(args.json, json.dumps(reports, indent=1) + "\n")
    if args.md:
        _write(args.md, text)
    else:
        print(text)
    return 0


def cmd_diff(args):
    before = analyse_snapshot(client.load_snapshot(args.before))
    after = analyse_snapshot(client.load_snapshot(args.after))
    print(json.dumps(diff_reports(before, after), indent=1))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="consensuslens",
                                     description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("analyse", help="forensic report for one subnet")
    p.add_argument("netuid", nargs="?", type=int, help="subnet netuid, e.g. 64")
    p.add_argument("--snapshot", help="analyse a saved snapshot JSON (offline)")
    p.add_argument("--save-snapshot", help="save the live snapshot to this path")
    p.add_argument("--md"), p.add_argument("--html"), p.add_argument("--json")
    p.set_defaults(fn=cmd_analyse)

    p = sub.add_parser("scan", help="rank the highest-emission subnets")
    p.add_argument("--top", type=int, default=20)
    p.add_argument("--delay", type=float, default=0.4,
                   help="seconds between subnet fetches (be polite)")
    p.add_argument("--md"), p.add_argument("--json")
    p.add_argument("--save-snapshots", help="directory for per-subnet snapshots")
    p.set_defaults(fn=cmd_scan)

    p = sub.add_parser("diff", help="compare two saved snapshots")
    p.add_argument("before"), p.add_argument("after")
    p.set_defaults(fn=cmd_diff)

    args = parser.parse_args(argv)
    if getattr(args, "command", None) == "analyse" \
            and args.netuid is None and not args.snapshot:
        parser.error("analyse needs a netuid or --snapshot")
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
