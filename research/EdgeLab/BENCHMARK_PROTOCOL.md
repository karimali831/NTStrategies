# EdgeLab benchmark-first checkpoint (2026-11-30)

V9 failed both economic and risk screens. Repeatedly inspected development history is not independent evidence. Do not open reserved ES 09-25 or later in EdgeLab merely to rescue failed discovery. Existing ES tick store, all original outputs, and code retained. NQ pilot remains parked; no purchases. Objective remains one ES, >= USD 10k net per complete year (secondary >= USD 5k), intraday trailing drawdown strictly below USD 2k. MES sizing, if later researched, needs separate execution/cost/risk simulation.

## Frozen NinjaTrader benchmark

Do not change the running Overnight Edge strategy, parameters, data, or risk controls mid-replay. Record exact source revision/version, template, enabled models, position sizing, trading hours, time zone, data and merge settings, playback windows, warm-up, account resets, commissions and any interruptions. Preserve the original outputs, separately by instrument and RunId. Include zero-trade contracts and failed/partial runs; do not select only favorable runs. Mark any different settings as a separate experiment.

Requested evidence for each finished contract:
- NinjaTrader trade export including entry/exit timestamp, direction, quantity, instrument, prices, gross/net/commission fields where available.
- Exact template and replay date coverage; strategy diagnostics/logs, including overnight coverage warnings and connection/restart events.
- If already enabled, existing `EnableResearchTelemetry` outputs from NinjaTrader user data directory `NinjexResearch/OvernightEdgePortfolio`: `overnight_edge_research_*.csv`, `overnight_edge_portfolio_drawdown_*.csv`, `overnight_edge_shadow_*.csv` if produced. Do not interrupt or rerun existing sessions solely to enable telemetry; note missing files. Preserve session export/perturbation files if already produced.
- Retain original NT trade exports even if telemetry is available.

## Existing code findings

`tools/analyze_overnight_edge_baseline.py` already summarizes PmhRegimeBaseline TradeExit gross PnL and model/contract performance; it rejects ambiguous RunIds per instrument. It is not a net funded-account simulator. Its selected-runs maximum intratrade DD is the maximum of run-level gross drawdowns, not necessarily continuous shared-account DD.

`Research/ResearchPortfolioDrawdown.cs` logs gross realized + Last-marked unrealized equity at entry, exit, new run peak or new maximum drawdown. This is sparse telemetry, not a complete tick equity path; it resets per run. Do not subtract commission retrospectively from max DD or stitch run-level maxima as if they were a continuous account. For exact research proxy, reconstruct complete observed trade paths from audited ticks and actual fills/quantities/timestamps where supported, apply consistent fees/mark convention, and carry account high-water across contract boundaries. If evidence insufficient, label intraday risk unverified. Full 3-year tick store for later contracts has not yet been independently ingested in EdgeLab.

`Research/ResearchTelemetry.cs` emits Candidate snapshots and actual trade lifecycle records, with model/signal/qualification/priority/eligibility and time fields. `Research/ResearchShadow.cs` can emit hypothetical candidate entry/exit/Gross/MFE/MAE outcomes. These are not necessarily all possible candidate decisions or actual independent executions. Audit opportunity coverage, IDs, timestamps, definitions, blocked/selected events and lifecycle links before use. Gross shadow outcome fields are not net outcomes and do not establish account DD. Do not use post-signal fields, actual fills, exit outcomes, later eligibility, or future market context as prediction inputs.

## Next gates

1. Reconcile benchmark exports against telemetry and audited ES data where available. Report per model and contract, closed and marked risk separately, actual settings and missing evidence. Preserve both winning and losing models.
2. Establish candidate signal timestamps, causally available features, and independently observable outcomes, including eligible opportunities not taken due to portfolio state where possible. Do not treat blocked candidates as zero-profit trades or use only executed trades as if filtering had no effect on future eligibility.
3. If any underlying model has defensible net expectancy, freeze a limited experiment comparing original rules, a simple statistical gate, and ML filtering on the same eligible opportunities. Use chronological train/validation, costs and exact portfolio state (including different subsequent opportunities caused by filtering). Include no-trade control. Reject weak or censored paths; do not manufacture edge through sizing.
4. Any performance conclusions after reading the new replay, including periods outside existing EdgeLab training, are benchmark/development evidence if used to design AI. Preserve later dates unopened where possible; any indirectly inspected period is not pristine holdout. Require future forward evidence before deployment.

No new strategy implementation, replay changes, data imports, AI training, or parameter search performed in this checkpoint. Await the first completed contract exports to verify schemas and build the intake/analysis against actual records. No need to wait for the entire replay to begin schema verification; avoid interpreting partial coverage as full-year performance.
