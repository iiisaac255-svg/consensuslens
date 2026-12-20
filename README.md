# ConsensusLens

**Subnet consensus forensics for Bittensor.** Point it at any netuid and get a
reproducible report on who actually decides consensus, whether independent
validator evaluation is even *observable* in public data, which validators are
stale-but-earning, and where miner rewards and Sybil-style clusters concentrate.

Built for the **2026 Bittensor Global Hackathon, Track 2 — Developer Tools &
Infrastructure**. Pure Python standard library: no dependencies, no API key, no
wallet, no TAO.

```bash
python3 -m consensuslens analyse 64 --html sn64.html --md sn64.md
python3 -m consensuslens scan --top 20 --md scan.md
python3 -m consensuslens analyse --snapshot examples/sn64-snapshot.json   # offline
python3 -m consensuslens diff before.json after.json
python3 -m unittest discover -s tests
```

Live data comes from the public [tao.com Data API](https://docs.tao.com/data/sdk/)
(no key required). Every live run can save its metagraph snapshot
(`--save-snapshot`), and every number in a report is a deterministic function of
that snapshot — block height included — so anyone can reproduce a report offline
and check our work.

## Why this exists

Bittensor's own docs describe the [weight-copying problem](https://guides.learnbittensor.org/learn/weight-copying-in-bittensor):
a validator can skip evaluating miners, submit the stake-weighted median of
everyone else's revealed weights, and earn *better* vtrust and dividends than the
honest validators it copied. Commit-reveal is the main defence. But subnet
owners, validators and delegators still have no simple tool that answers, for a
given subnet *right now*:

- How many validators actually decide consensus? (effective validators, Nakamoto coefficient)
- Can independent evaluation be distinguished from copying in public data, or has vtrust saturated into identical values across most of the stake?
- Which validators are earning dividends on stale weights?
- How concentrated are miner rewards, and are fleets of UIDs hiding behind one coldkey or one /24?

Explorers show raw metagraph rows. ConsensusLens turns them into evidence with
thresholds, severities and caveats.

## What we found on 2026-12-20

Scanning the 20 highest-emission subnets ([full table](examples/scan-top20-2026-12-20.md)):

- **15 of 20** have ≥84% of validator stake sharing bit-identical vtrust —
  independent evaluation is not distinguishable from copying in public data.
- **Most** have a Nakamoto coefficient of 1–2: one or two validators exceed
  half the stake weight (e.g. SN64 Chutes: 22 permit holders, 4.5 effective
  validators, top-5 = 95.4% of stake weight, at block 9,763,740 —
  [report](examples/sn64-report.md), [snapshot](examples/sn64-snapshot.json)).
- SN44 (Score) had **74% of validator stake stale** beyond 5 tempos; SN120
  (Affine) effectively a single, fully stale validator.
- Miner incentive Gini is ≥0.90 on most top subnets; on SN64 only 14 of 255
  incentive-eligible UIDs earn anything.

These are **signals with evidence, not verdicts**. Identical vtrust can also
arise from vtrust saturating near its cap or from very stable miner quality.
The point is that today nobody can tell the difference from public data — and
that observability gap is exactly what subnet owners need to close (commit-reveal,
weight-matrix monitoring over time, validator diversity) before delegators and
customers trust a subnet's commodity.

## Metrics

| Area | Metrics |
|---|---|
| Validator concentration | HHI, effective validators (1/HHI), Nakamoto coefficient (⅓ and ½), top-1/top-5 stake share, dividend concentration |
| Independence evidence | Largest identical-vtrust cluster (stake share), stake with vtrust ≥ 0.999 |
| Freshness | Stake share not updated within 1 / 5 tempos, earning-but-stale validators |
| Miner incentives | Gini (overall and among earners), earning UID share, top-1/5/10 share, immunity count, deregistration watchlist |
| Clusters | Miner coldkey clusters (≥3 UIDs), axon /24 clusters, validator coldkey clusters |
| Economics | Emissions per day and owner/miner/validator split, incentive burn |

The 0–100 health score is a published weighted sum of five sub-scores
(decentralisation 30%, validator independence evidence 25%, incentive spread
20%, freshness 15%, miner participation 10%). Every sub-score formula is in
[`consensuslens/metrics.py`](consensuslens/metrics.py) and
[`docs/methodology.md`](docs/methodology.md) — no black box. A subnet with fewer
than four vtrust-bearing validators cannot score as "independent" merely
because there is nobody to copy, and dead miner capacity is not double-counted.

## Outputs

- **Markdown** report for issues, governance posts and hackathon submissions
- **Self-contained HTML** report (no external assets) for sharing with delegators
- **JSON** report for CI gates and dashboards (`scan --json` ranks subnets worst-first)
- **Snapshot diff** to prove a fix worked: re-run after enabling commit-reveal
  or onboarding validators and diff the two snapshots

## Roadmap

1. Weight-matrix ingestion (direct subtensor RPC) for lagged-copy detection:
   does validator A's row at tempo *t* match the consensus at *t−1*?
2. Time-series mode: scheduled snapshots, alerting on Nakamoto drops and
   staleness spikes (webhook / Telegram).
3. Commit-reveal and hyperparameter audit per subnet.
4. Hosted public dashboard ranking all subnets, refreshed per epoch.

## Disclosure

Built during the hackathon window (started 2026-12-20). No pre-existing
codebase. Data source is a public API; ConsensusLens is read-only and never
touches wallets or keys.

## Licence

MIT — see [LICENSE](LICENSE).
