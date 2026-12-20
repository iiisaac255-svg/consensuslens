# Methodology

## Data

One snapshot per subnet: metagraph (every UID: role, validator permit, stake
weight, vtrust, incentive, dividends, blocks since last weight update, coldkey,
axon, immunity, registration block), subnet summary (tempo, validation stake)
and emissions split, read from the public tao.com Data API at a stated block
height. Snapshots are plain JSON; reports are deterministic functions of them.

Dual-role neurons (validator permit *and* incentive) count as incentive
earners; the owner UID is excluded from the incentive population because its
share is structural. Validators with vtrust = 0 are inactive permit holders and
are excluded from identical-vtrust clusters.

## Metric definitions

- **HHI / effective validators** — sum of squared stake-weight shares; its
  reciprocal is the number of equal-sized validators with the same
  concentration.
- **Nakamoto coefficient** — smallest number of largest validators whose stake
  share strictly exceeds ⅓ (resp. ½).
- **Identical-vtrust cluster** — validators grouped by vtrust rounded to 6
  decimal places; the largest group's stake share. Saturation near the vtrust
  cap, stable miner quality, and stake-weighted-median copying can all produce
  this pattern, so it is reported as an *observability* signal: at high values,
  public data cannot distinguish independent evaluation from copying.
- **Stale stake share** — stake weight of validators whose last weight update
  is older than 1 (resp. 5) tempos, or never. Activity cutoffs in the protocol
  mask very stale validators out of consensus; the 5-tempo line is an early
  warning well before that.
- **Gini** — standard Gini over incentive, reported overall (dead UIDs count,
  because occupied-but-earning-nothing slots are a real cost) and among earners
  only. The health score uses the earners-only figure and scores dead capacity
  separately under participation, to avoid double-counting.
- **Clusters** — miner UIDs sharing a coldkey (≥3) or an axon IPv4 /24 (≥3),
  weighted by incentive share; validator UIDs sharing a coldkey (≥2), weighted
  by stake. A fleet operator is legitimate; the flag exists because many
  incentive designs assume independent miners.
- **Deregistration watchlist** — non-immune, zero-incentive miner UIDs, oldest
  registration first. A watchlist, not a prediction: pruning also depends on
  emission and immunity dynamics.

## Health score

Weighted sum, weights published in the report itself:

| Sub-score | Weight | Formula |
|---|---|---|
| Decentralisation | 30% | min(1, √(effective_validators / 16)) |
| Validator independence evidence | 25% | 1 − largest identical-vtrust stake share; capped at 0.2 when fewer than 4 validators bear vtrust |
| Incentive spread | 20% | 1 − Gini among earners; 0.2 when fewer than 3 earners |
| Validator freshness | 15% | 1 − stale stake share (5 tempos) |
| Miner participation | 10% | 1 − zero-incentive share of incentive-eligible UIDs |

Grades: A ≥ 80, B ≥ 65, C ≥ 50, D ≥ 35, F below. The score is a triage tool
for owners and delegators, not a ranking of subnet quality or token value: a
young subnet with one honest validator will score poorly on decentralisation
while doing nothing wrong, and the report says so through its flags.

## Limitations (honest list)

1. **No weight matrix yet.** Lagged-copy detection needs per-validator weight
   rows over time from subtensor RPC; that is roadmap item 1. Today's cloning
   signal is saturation-based and explicitly caveated.
2. **Single-block snapshots** can catch a subnet mid-epoch; `diff` and repeated
   scans mitigate this, and every report carries its block height.
3. **Third-party API dependency.** The client is isolated in `client.py`;
   a direct RPC backend can replace it without touching metrics or reports.
4. Thresholds (84% saturation, Gini 0.90, 5 tempos) are starting points chosen
   to be conservative; they are constants in one place and open to debate.
5. **Subnet design context matters.** Winner-take-all incentive designs,
   committee mechanisms and deterministic evaluation (e.g. price oracles,
   where honest validators scoring identical miner outputs naturally converge)
   can legitimately produce high Gini or identical vtrust. Flags are prompts
   to check the design, not findings of misconduct.
6. **Quantisation.** On-chain vtrust is u16-quantised (steps of 1/65535), so
   values near the cap collide exactly — e.g. 0.999985 ≈ 65534/65535. The
   identical-cluster metric groups at 6 decimal places, matching API
   precision; saturation at the quantisation ceiling is precisely why the
   metric is framed as an observability limit rather than a copying detector.
7. **Tempo phase.** A snapshot is one block; validators set weights on their
   own schedules within a tempo. That is why staleness is flagged at 5 tempos,
   not 1: no honest scheduling offset explains five missed epochs.
