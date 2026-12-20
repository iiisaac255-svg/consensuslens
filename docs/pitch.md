# ConsensusLens — pitch (Track 2: Developer Tools & Infrastructure)

## Problem

Every Bittensor subnet sells a commodity whose quality is whatever its
validators say it is. If two validators decide consensus, if nobody can tell
independent evaluation from weight copying, or if dividends flow to stale
validators, the commodity — and every delegator's stake behind it — rests on
trust the network was designed to remove. Explorers expose raw metagraph rows;
nobody turns them into an answer.

## Product

ConsensusLens is a zero-dependency CLI that audits any subnet in seconds from
public data (no key, no wallet): effective validators and Nakamoto coefficient,
vtrust-saturation evidence, stale-but-earning validators, miner reward
concentration, coldkey and axon clusters, and a transparent 0–100 health score
whose every formula is published. It emits Markdown, self-contained HTML and
JSON, saves reproducible block-stamped snapshots, diffs snapshots to prove a
fix worked, and scans the highest-emission subnets worst-first.

First scan (2026-12-20, top 20 subnets by emissions): 15 of 20 have ≥84% of
validator stake at bit-identical vtrust; most have a Nakamoto coefficient of
1–2; one top subnet had 74% of validator stake stale beyond 5 tempos. We
report these as evidence with caveats, not accusations — the observability gap
itself is the finding.

## Customers and go-to-market

1. **Subnet owners** (primary): pre-mainnet and per-epoch self-audit, evidence
   for Bitstarter/incubator and delegator conversations, CI gate on Nakamoto
   and staleness regressions. Free CLI; paid hosted alerts and historical
   weight-matrix forensics.
2. **Validators and delegators**: due diligence before staking; public ranking
   page as the top of funnel.
3. **Ecosystem teams** (Federation, explorers, wallets): embeddable JSON/API
   health signals.

Distribution starts where the pain is public: publish the top-20 scan, offer
free audits to subnet teams in Discord/X, ship the hosted dashboard, then sell
alerting + lagged-copy detection (weight rows over time via subtensor RPC) to
owners who need to prove independence to delegators.

## Roadmap

- Hackathon: CLI, live scan, reproducible snapshots, HTML/Markdown/JSON, tests.
- +30 days: subtensor RPC weight-matrix ingestion, lagged-copy detector,
  scheduled snapshots with webhook alerts.
- +90 days: hosted all-subnet dashboard, commit-reveal/hyperparameter audit,
  paid tier for owners (alerts, history, API).

## Why us / why now

dTAO made subnet quality a market: alpha price follows emissions, emissions
follow validator judgement. The tooling to audit that judgement has not kept
up. ConsensusLens is small, honest about its limits, and already producing
findings subnet teams can act on.
