# Ninjex EdgeLab — foundation (research only)

Goal: discover an ES policy or portfolio with positive, robust, after-cost out-of-sample expectancy, targeting at least USD 10,000 per complete year and USD 30,000 over three complete years, with maximum intraday trailing drawdown strictly below USD 2,000. No promise that the data contains such an edge. One ES contract total across all simultaneous positions is the fixed baseline; no MES rescue in baseline results.

## First gate: real native tick source
Reuse the existing v11 read-only parser, do not rewrite proven infrastructure or upload large data to chat. From repository root in Windows PowerShell:

    python .\research\EdgeLab\pilot.py --input "C:\PATH\ES 06-24.Last.txt" --contract "ES 06-24" --output-dir "$env:USERPROFILE\Documents\Ninjex\EdgeLab\Pilot" --limit-rows 200000

Export a representative week of ES 06-24 Last ticks (Interval Tick, Price type Last) in NinjaTrader Historical Data if not already exported. Run on existing native text if available; .ncd binary is unsupported. Use a training-period contract only. If Windows lacks the IANA timezone database, install tzdata in the Python environment (python -m pip install tzdata).

The runner creates a unique run directory, reuses the v11 pilot to build 2,000-record bars and produces edgelab-pilot.json with runtime, throughput, source record statistics and explicit limitations. Send only that JSON first. If the limited pilot passes, rerun without --limit-rows to cover the complete sample. Do not export the remaining quarters until parser format and throughput are established. Do not rerun multi-year Market Replay. Compare same-source bars to NinjaTrader and audit actual session coverage before promotion. No automatic repairs.

NinjaTrader five-field exports use timestamp;last;bid;ask;volume. The pilot flags fallback-shaped quotes (bid=last, ask=last+one tick). The uploaded May 20–24 2024 sample matched this shape on every record. Quote-derived features remain disabled; native Last alone cannot certify executable bid/ask fills, exchange aggressor direction or queue position. 2,000 is a diagnostic bar size, not a strategy setting. A successful pilot is not a completed tick dataset.

## Research protocol
- Preserve original chronological boundaries: discovery before 2025-09-01 ET; previously inspected validation through 2026-06-14; reserved AI holdout from 2026-06-15. Earlier strategy experiments may have indirectly exposed all historical periods. Require genuinely new forward data.
- Do not use validation or holdout to select features, actions, hyperparameters or revise the search. Purge overlapping labels; chronological nested selection; log every attempt, seed, data hash, code revision and selection rationale. Bound search budget before first discovery run.
- Build causal features on completed observations, label tick-sequential long/short/flat actions with predeclared costs and horizon. No hindsight oracle can become an entry rule. Baseline simple regression and tree learners against no-trade and unconditional/session controls. Compare candidate policy net returns, not merely prediction accuracy.
- Initial baseline cost assumption from previous research: USD 5 round trip and one adverse ES tick per side, USD 30 total; verify actual commissions, spread and fills and stress costs. Do not claim Last-only fills are quotes.
- Baseline: uncapped intraday open-equity trailing floor, failure at or below floor, one ES total, no pyramiding. Preliminary engineering targets: <= USD 1,500 historical open-equity drawdown, >= USD 10,000 per complete year, positive stressed expectancy. Thresholds are goals, not evidence of future safety. Do not treat annualized partial-period PnL as an achieved annual target.
- Relay is a separate deployment scenario: provisional USD 1,000 remaining cushion threshold, exact currency/tiers/mapping/entry timing and recovery behavior unverified. No automatic conversion of open ES positions assumed. Separate MES quotes/fills/costs and firm-specific rules required. No live orders, copier configuration or deployment in this milestone.
- Stop research if predefined search budget is exhausted without credible evidence. Do not relax criteria to obtain a pass. Independently simulate evaluations, payouts, withdrawals and account resets before paid deployment.

## Scope of this commit
Pilot runner + research configuration + a reference uncapped trailing-equity ledger and tests. Ledger is not an order/fill simulator, firm-specific rule implementation or live risk control. Use integer USD cents. Run tests from repository root:

    python -m unittest discover -s research/EdgeLab/tests -v

Next gate: verify local native tick sample and chart parity; then implement chunked storage and execution parity. Discovery remains blocked until those gates pass.

## Tick storage milestone
See [INGESTION.md](INGESTION.md) for the verified sample parity and new bounded Parquet ingestion command. Use that command next rather than repeating the pilot.
