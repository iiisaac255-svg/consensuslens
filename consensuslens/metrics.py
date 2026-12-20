"""Consensus forensics metrics for a Bittensor subnet metagraph snapshot.

Pure standard library. Every metric is a deterministic function of the
snapshot so a report can be reproduced byte-for-byte from the saved JSON.
"""
from __future__ import annotations

import ipaddress
import math
from collections import Counter, defaultdict


def _f(value, default=0.0):
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def shares(values):
    total = sum(values)
    if total <= 0:
        return [0.0 for _ in values]
    return [v / total for v in values]


def hhi(values):
    """Herfindahl-Hirschman Index of a distribution, in [0, 1]."""
    return sum(s * s for s in shares(values))


def effective_n(values):
    """Effective number of equal-sized participants: 1 / HHI."""
    h = hhi(values)
    return (1.0 / h) if h > 0 else 0.0


def nakamoto(values, threshold=0.5):
    """Smallest number of largest holders whose share exceeds `threshold`."""
    ordered = sorted(shares(values), reverse=True)
    acc = 0.0
    for i, s in enumerate(ordered, 1):
        acc += s
        if acc > threshold:
            return i
    return len(ordered)


def gini(values):
    """Gini coefficient in [0, 1]. Zero-valued entries are kept: a subnet
    where most miners earn nothing *should* score as unequal."""
    xs = sorted(max(0.0, v) for v in values)
    n = len(xs)
    total = sum(xs)
    if n == 0 or total <= 0:
        return 0.0
    weighted = sum((i + 1) * x for i, x in enumerate(xs))
    return (2.0 * weighted) / (n * total) - (n + 1.0) / n


def top_share(values, k):
    return sum(sorted(shares(values), reverse=True)[:k])


def _cluster_report(neurons, key_fn, weight_fn, min_size=2):
    groups = defaultdict(list)
    for n in neurons:
        key = key_fn(n)
        if key:
            groups[key].append(n)
    total_weight = sum(weight_fn(n) for n in neurons)
    out = []
    for key, members in groups.items():
        if len(members) < min_size:
            continue
        w = sum(weight_fn(m) for m in members)
        out.append({
            "key": key,
            "uids": sorted(m.get("uid") for m in members),
            "size": len(members),
            "weight": w,
            "weight_share": (w / total_weight) if total_weight > 0 else 0.0,
        })
    out.sort(key=lambda c: (-c["weight_share"], -c["size"]))
    return out


def _axon_subnet24(axon):
    if not axon or ":" not in str(axon):
        return None
    host = str(axon).rsplit(":", 1)[0].strip("[]")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    if ip.version != 4:
        return None
    return str(ipaddress.ip_network(f"{host}/24", strict=False))


def analyse_snapshot(snapshot):
    """snapshot: dict with netuid, name, as_of_block, summary, neurons,
    and optionally emissions. Returns the full forensic report dict."""
    neurons = snapshot.get("neurons") or []
    summary = snapshot.get("summary") or {}
    tempo = int(summary.get("tempo_blocks") or 360) or 360

    validators = [n for n in neurons if n.get("validator_permit")]
    miners = [n for n in neurons
              if (n.get("role") == "miner" if n.get("role")
                  else not n.get("validator_permit"))]
    # Dual-role neurons (validator permit + incentive) are real earners;
    # excluding them would distort the incentive distribution. The subnet
    # owner UID is excluded: its share is structural, not competitive.
    incentive_population = [n for n in neurons if n.get("role") != "owner"]

    stake = [_f(n.get("stake_weight")) for n in validators]
    stake_shares = shares(stake)
    dividends = [_f(n.get("dividends")) for n in validators]

    # --- vtrust cloning signal -------------------------------------------
    # Honest independent evaluation produces *similar* vtrust, not identical
    # vtrust to 6+ decimal places across most of the stake. A large identical
    # cluster is consistent with stake-weighted-median weight copying (the
    # attack documented by Bittensor), though it is not proof on its own:
    # commit-reveal subnets and very stable miner quality can also compress
    # vtrust. We report it as a signal with its evidence, never a verdict.
    vtrust_groups = defaultdict(list)
    for n, s in zip(validators, stake_shares):
        vt = n.get("vtrust")
        if vt is None or _f(vt) <= 0:
            continue  # vtrust 0 = inactive permit holder, not a cloning signal
        vtrust_groups[round(_f(vt), 6)].append((n, s))
    identical_clusters = []
    for vt, members in vtrust_groups.items():
        if len(members) >= 2:
            identical_clusters.append({
                "vtrust": vt,
                "uids": sorted(m[0].get("uid") for m in members),
                "size": len(members),
                "stake_share": sum(m[1] for m in members),
            })
    identical_clusters.sort(key=lambda c: -c["stake_share"])
    cloning_stake_share = identical_clusters[0]["stake_share"] if identical_clusters else 0.0
    high_vtrust_stake_share = sum(
        s for n, s in zip(validators, stake_shares) if _f(n.get("vtrust")) >= 0.999
    )

    # --- validator freshness ---------------------------------------------
    def stale_share(multiple):
        limit = tempo * multiple
        return sum(
            s for n, s in zip(validators, stake_shares)
            if n.get("updated_blocks_ago") is None or _f(n.get("updated_blocks_ago")) > limit
        )

    stale_1_tempo = stale_share(1)
    stale_5_tempo = stale_share(5)
    never_updated = [n.get("uid") for n in validators if n.get("updated_blocks_ago") is None]
    earning_but_stale = [
        {"uid": n.get("uid"), "name": n.get("name"),
         "dividends": _f(n.get("dividends")),
         "updated_blocks_ago": n.get("updated_blocks_ago"),
         "stake_share": s}
        for n, s in zip(validators, stake_shares)
        if _f(n.get("dividends")) > 0
        and (n.get("updated_blocks_ago") is None or _f(n.get("updated_blocks_ago")) > 5 * tempo)
    ]

    # --- miner incentive distribution ------------------------------------
    incentive = [_f(n.get("incentive")) for n in incentive_population]
    earning_values = [v for v in incentive if v > 0]
    earning_miners = len(earning_values)
    zero_incentive_share = (
        (len(incentive_population) - earning_miners)
        / len(incentive_population)) if incentive_population else 0.0
    immune = [n for n in miners if n.get("is_immunity_period")]
    dereg_watchlist = sorted(
        (n for n in miners
         if not n.get("is_immunity_period") and _f(n.get("incentive")) <= 0),
        key=lambda n: (n.get("registered_at_block") or 0),
    )[:15]

    # --- Sybil-style clusters --------------------------------------------
    coldkey_clusters = _cluster_report(
        miners, lambda n: n.get("coldkey"), lambda n: _f(n.get("incentive")), min_size=3)
    axon_clusters = _cluster_report(
        miners, lambda n: _axon_subnet24(n.get("axon")),
        lambda n: _f(n.get("incentive")), min_size=3)
    validator_coldkey_clusters = _cluster_report(
        validators, lambda n: n.get("coldkey"),
        lambda n: _f(n.get("stake_weight")), min_size=2)

    active_validators = [n for n in validators if n.get("active")]
    report = {
        "netuid": snapshot.get("netuid"),
        "name": snapshot.get("name"),
        "as_of_block": snapshot.get("as_of_block"),
        "as_of_time": snapshot.get("as_of_time"),
        "tempo_blocks": tempo,
        "neurons": len(neurons),
        "validators": len(validators),
        "miners": len(miners),
        "active_validators": len(active_validators),
        "vtrust_validators": sum(1 for n in validators
                                 if _f(n.get("vtrust")) > 0),
        "incentive_population": len(incentive_population),
        "emissions": snapshot.get("emissions"),
        "validator_concentration": {
            "hhi": hhi(stake),
            "effective_validators": effective_n(stake),
            "nakamoto_50": nakamoto(stake, 0.5),
            "nakamoto_33": nakamoto(stake, 1.0 / 3.0),
            "top1_stake_share": top_share(stake, 1),
            "top5_stake_share": top_share(stake, 5),
            "dividend_hhi": hhi(dividends),
            "effective_dividend_earners": effective_n(dividends),
        },
        "cloning_signal": {
            "identical_vtrust_clusters": identical_clusters[:5],
            "largest_identical_cluster_stake_share": cloning_stake_share,
            "high_vtrust_stake_share": high_vtrust_stake_share,
        },
        "validator_freshness": {
            "stale_stake_share_1_tempo": stale_1_tempo,
            "stale_stake_share_5_tempo": stale_5_tempo,
            "never_updated_uids": never_updated,
            "earning_but_stale": earning_but_stale,
        },
        "miner_incentive": {
            "gini": gini(incentive),
            "gini_among_earners": gini(earning_values),
            "earning_miners": earning_miners,
            "zero_incentive_share": zero_incentive_share,
            "top1_share": top_share(incentive, 1),
            "top5_share": top_share(incentive, 5),
            "top10_share": top_share(incentive, 10),
            "immune_miners": len(immune),
            "deregistration_watchlist_uids": [n.get("uid") for n in dereg_watchlist],
        },
        "clusters": {
            "miner_coldkey": coldkey_clusters[:10],
            "miner_axon_slash24": axon_clusters[:10],
            "validator_coldkey": validator_coldkey_clusters[:10],
        },
        "top_validators": [
            {"uid": n.get("uid"), "name": n.get("name"),
             "stake_share": s, "vtrust": n.get("vtrust"),
             "dividends": _f(n.get("dividends")),
             "updated_blocks_ago": n.get("updated_blocks_ago")}
            for n, s in sorted(zip(validators, stake_shares),
                               key=lambda p: -p[1])[:10]
        ],
    }
    report["health"] = health_score(report)
    report["flags"] = flags(report)
    return report


def health_score(report):
    """Transparent 0-100 score. Each sub-score is a simple, published
    function of one metric so owners can see exactly what to fix."""
    vc = report["validator_concentration"]
    cs = report["cloning_signal"]
    vf = report["validator_freshness"]
    mi = report["miner_incentive"]

    # 16 effective validators = full marks, square-root scale: going
    # 1->4 matters far more than 12->16.
    eff = vc["effective_validators"]
    decentralisation = min(1.0, math.sqrt(eff / 16.0)) if eff > 0 else 0.0
    # With fewer than 4 vtrust-bearing validators independence cannot be
    # demonstrated at all; a lone validator must not score as "independent"
    # merely because there is nobody to copy.
    if report.get("vtrust_validators", 0) < 4:
        independence = 0.2
    else:
        independence = 1.0 - cs["largest_identical_cluster_stake_share"]
    freshness = 1.0 - vf["stale_stake_share_5_tempo"]
    # Spread among earners; dead capacity is scored separately under
    # participation so zero-incentive UIDs are not double-counted.
    incentive_spread = (1.0 - mi["gini_among_earners"]
                        if mi["earning_miners"] >= 3 else 0.2)
    participation = 1.0 - mi["zero_incentive_share"]

    parts = {
        "decentralisation": (decentralisation, 0.30),
        "validator_independence": (independence, 0.25),
        "validator_freshness": (freshness, 0.15),
        "incentive_spread": (incentive_spread, 0.20),
        "miner_participation": (participation, 0.10),
    }
    score = 100.0 * sum(v * w for v, w in parts.values())
    return {
        "score": round(score, 1),
        "grade": ("A" if score >= 80 else "B" if score >= 65 else
                  "C" if score >= 50 else "D" if score >= 35 else "F"),
        "subscores": {k: round(100 * v, 1) for k, (v, _w) in parts.items()},
        "weights": {k: w for k, (_v, w) in parts.items()},
    }


def flags(report):
    out = []
    vc = report["validator_concentration"]
    cs = report["cloning_signal"]
    vf = report["validator_freshness"]
    mi = report["miner_incentive"]

    def add(severity, code, message, evidence):
        out.append({"severity": severity, "code": code,
                    "message": message, "evidence": evidence})

    if vc["nakamoto_50"] <= 2 and report["validators"] >= 2:
        add("high", "validator_oligarchy",
            f"Only {vc['nakamoto_50']} validator(s) control over half the "
            "stake weight; consensus is effectively decided by them.",
            {"nakamoto_50": vc["nakamoto_50"],
             "top1_stake_share": vc["top1_stake_share"]})
    if cs["largest_identical_cluster_stake_share"] >= 0.5:
        add("high", "vtrust_saturation",
            "Over half the validator stake shares bit-identical vtrust. "
            "That can arise from vtrust saturating near its cap, from very "
            "stable miner quality, or from stake-weighted-median weight "
            "copying; public metagraph data alone cannot distinguish them, "
            "which is itself an observability gap (deterministic subnets, "
            "where honest validators score identical outputs, converge "
            "naturally). Check commit-reveal "
            "status and the weight matrix over time before acting.",
            {"stake_share": cs["largest_identical_cluster_stake_share"],
             "clusters": cs["identical_vtrust_clusters"][:2]})
    elif cs["largest_identical_cluster_stake_share"] >= 0.25:
        add("medium", "vtrust_saturation",
            "A quarter or more of validator stake shares identical vtrust; "
            "independent evaluation cannot be distinguished from copying "
            "in public data at this saturation level.",
            {"stake_share": cs["largest_identical_cluster_stake_share"]})
    if vf["stale_stake_share_5_tempo"] >= 0.1:
        add("medium", "stale_validators",
            "At least 10% of validator stake has not updated weights in "
            "5 tempos; stale rows still shape consensus and earn dividends.",
            {"stale_stake_share_5_tempo": vf["stale_stake_share_5_tempo"],
             "earning_but_stale": vf["earning_but_stale"][:5]})
    if mi["gini"] >= 0.9 and report["miners"] >= 20:
        add("medium", "incentive_concentration",
            "Miner incentive Gini is at least 0.90: rewards are captured by "
            "a tiny slice of miners, which weakens the incentive to join.",
            {"gini": mi["gini"], "top5_share": mi["top5_share"]})
    big_coldkey = [c for c in report["clusters"]["miner_coldkey"]
                   if c["size"] >= 5 or c["weight_share"] >= 0.2]
    if big_coldkey:
        add("medium", "coldkey_cluster",
            "One coldkey operates many miner UIDs (or captures a large "
            "incentive share). Legitimate for a fleet operator, a Sybil "
            "risk if the subnet assumes independent miners.",
            {"clusters": big_coldkey[:3]})
    if mi["zero_incentive_share"] >= 0.8 and report["miners"] >= 20:
        add("low", "dead_capacity",
            "At least 80% of miner UIDs earn zero incentive; slots are "
            "occupied by dead or uncompetitive miners.",
            {"zero_incentive_share": mi["zero_incentive_share"]})
    if not out:
        add("info", "no_major_flags",
            "No major concentration, cloning, staleness or Sybil flags at "
            "current thresholds.", {})
    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    out.sort(key=lambda f: order.get(f["severity"], 9))
    return out


def diff_reports(before, after):
    """Headline metric deltas between two reports of (usually) one subnet."""
    def pick(r, *path):
        cur = r
        for p in path:
            if not isinstance(cur, dict):
                return None
            cur = cur.get(p)
        return cur

    keys = [
        ("health.score", ("health", "score")),
        ("effective_validators", ("validator_concentration", "effective_validators")),
        ("nakamoto_50", ("validator_concentration", "nakamoto_50")),
        ("cloning_stake_share", ("cloning_signal", "largest_identical_cluster_stake_share")),
        ("stale_stake_share_5_tempo", ("validator_freshness", "stale_stake_share_5_tempo")),
        ("miner_incentive_gini", ("miner_incentive", "gini")),
        ("zero_incentive_share", ("miner_incentive", "zero_incentive_share")),
    ]
    out = {}
    for label, path in keys:
        a, b = pick(before, *path), pick(after, *path)
        out[label] = {"before": a, "after": b,
                      "delta": (b - a) if isinstance(a, (int, float))
                      and isinstance(b, (int, float)) else None}
    return out
