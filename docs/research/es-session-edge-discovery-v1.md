# RFC — ES Session Edge Discovery (Research V1)

**Date:** 2026-12-10  
**Status:** Research design, not an implemented strategy or a profitability claim.  
**Repository:** \`karimali831/NTStrategies\`.  
**Owner objective:** Discover a reproducible, profitable ES trading approach across the available 2023–2026 history; aim for at least **$10,000 net per full year** and **no more than $2,000 stitched intratrade drawdown** on one ES contract, subject to genuine execution costs and market-data limitations. If evidence cannot meet that bar, report **no viable strategy** rather than fitting the historical sample.

## Decision

**Do not build an automated NT chart screenshot tool as the primary research engine.** We already own historical completed 1m/5m bars, session levels, event research, trade telemetry, some tick paths and an offline Matplotlib chart renderer (\`research/overnight-edge-trade-review\`, draft PR #76). Reuse those inputs and render three consistent, timestamp-frozen session snapshots **offline**, then build a causal **session features + market behaviour candidate + tick-execution validation** pipeline.

This avoids another 13-contract high-speed Playback just for images; it avoids a NinjaTrader UI/rendering dependency and retains reproducible machine-readable truth. The standalone exporter will be added **only** for identified input gaps (for example full Asia-session 1m or candidate-event tick windows).

Do not change \`NinjexOvernightEdgePortfolio\`, \`NinjexOvernightStructurePortfolio\`, live templates, fills, or order safety while discovering new hypotheses. No strategy submits broker orders in Phase 1–4.

## Why a different approach

The previous Overnight Edge merged 508-trade replay produced approximately +$21,437.50 gross through 9 Dec 2026, but 2024 was -$3,500 and 2025 +$1,012.50, with closed-trade peak-to-trough loss -$8,775. 2026 produced almost all the gain. The short Research 1.0.3 Overnight Structure rollout demonstrated correct plumbing, not long-horizon profitability.

A concrete failed-generalisation test from actual chart-review ZIPs:

| ES contract | RTH short with rising 5m EMA(9) slope | Second+ RTH short that day |
|---|---:|---:|
| ES 06-24 | 8 trades, -$1,975 | 5 trades, -$1,312.50 |
| ES 06-25 | 5 trades, -$562.50 | 5 trades, -$550 |
| ES 09-26 | 8 trades, +$1,750 | 7 trades, +$1,762.50 |

Those two obvious-looking loss filters would discard genuine winning opportunities in 2026. The next system must estimate market **state** from information known *before* orders, test **multiple competing families**, and choose **no trade** when confidence is insufficient. It must not assume a chart screenshot contains an edge.

## Inputs, provenance and contract stitching

- Existing \`NinjexResearch/OvernightEdgePortfolio\` per-contract research, sessions, bars, context, candidate/shadow and trade data; use exact \`(RunId, Instrument)\` identity. Do not mix research reruns or duplicate dates.
- 13 ES contract windows spanning roughly Sep 2023–Dec 2026: explicit, checked-in roll calendar with **one chosen front-month instrument per ET trading date**. No backadjustment or synthetic continuous price for order/fill computation.
- Historical Last ticks imported into NT/Databento, **where available**; a one-minute OHLC record is not a tick path. Run one-minute opportunity screening first and demand accurate tick sequence for finalists, especially simultaneous stop and target touches.
- Produce an input audit for missing 1m/5m intervals, broken overnight sessions, timestamp alignment, duplicates, mismatched volumes, daylight-saving changes, truncated final rows, inconsistent RTH close and high-impact shortened sessions.
- Use explicit market session clocks in **America/New_York** and **Europe/London**, converted via UTC with \`zoneinfo\`; never hard-code a permanent "London = 03:00 ET" because UK/US DST transitions differ.
- Preserve the originals as immutable input; save a \`manifest.json\` recording filenames, hashes, parsing schema, roll schedule and the current Git commit.

**Pass gate:** date/contract coverage and missing-data report published; 1m to 5m OHLC cross-check on overlapping complete periods; incomplete sessions flagged and excluded from setup trials requiring that session, never silently filled.

## Exactly three frozen session charts per ES trading day

Use completed information only. Three PNG images, plus an **identical time-stamped structured feature row** per daily checkpoint.

| Snapshot | Anchor instant | Scope | Permitted information |
|---|---|---|---|
| **Asia** | **08:00 Europe/London** | Globex overnight into London open | Overnight/Asia activity only, earlier RTH levels and historical indicators |
| **London** | **09:30 America/New_York** | London session completed, as New York RTH opens | Asia + London ranges, premarket VWAP/volume, overnight breakout/reversal state |
| **New York** | **16:00 America/New_York** | RTH post-session audit | Full RTH move and any later confirmed labels/outcomes; **never a feature for a same-day RTH trade** |

Session boundary definitions must be versioned: for a given ET trading day, preceding Globex open at 18:00 ET through Asia anchor; London anchor to NY RTH open; then NY 09:30–16:00 ET. Session boundaries on Sundays, holidays, shortened futures days and daylight-saving crossover weeks must use trading-calendar-aware event ordering; record exceptions.

Each image: consistent 60m / 15m / 5m panels (optional 1m for target setup zoom), candlesticks and volume; EMA(9), EMA(21), session/anchored VWAP when reliable intraday volume is present; prior RTH H/L/C, Asia H/L, London H/L, premarket H/L, NY opening-range H/L *only after that range has closed*; ATR(14), prior-20-day percentile for range/volatility, relative volume by time-of-day when the historical baseline is available. Include all source timestamps and a **visible AS-OF timestamp**. Never draw a future day's completed range in a previous snapshot.

Target about 750–800 trading days × 3 = ~2,250–2,400 images. Full coverage is generated automatically, not manually curated winners/losers. Charts are diagnostic evidence; feature tables drive systematic tests.

## Machine-readable causal features

Rows keyed by \`TradingDate, Contract, Snapshot, AsOfUTC, DataQuality\`.

**Session structure:** Asia range ticks, London range ticks, range/ATR ratio, overnight opening gap, premarket percentile vs trailing 20 **previous** sessions, Europe direction/drift and net reversal, Asia range break/reclaim, distance of US open to prior RTH H/L/C and session H/L (ATR-normalised).

**State/trend:** completed-bar 5m/15m/60m EMA slopes and alignment, directional efficiency ratio, trend persistence, true-range percentile and regime-change distance; premarket anchored VWAP distance; volume participation and time-of-day-adjusted relative volume where data supports it.

**NY intraday:** completed opening 5/15/30m range, RTH trend/pullback quality, failed range breaks, retests and second entries. Their features become available **only after the relevant RTH event**. Separate feature tables for decision time: 09:30, 09:45, 10:00, and each completed event.

**Outcome labels** (can use later prices, never stored in as-of features): opening drive/trend/range/reversal, first approach to session extremes, event MFE/MAE path, outcome after event to fixed horizons and to planned stop/target. Distinguish labels from forward-looking features in schema and tests.

No deep image classifier as the first model: ~2,250 daily images are small, correlated and leak same-day future movement too easily. Images can assist blinded manual/AI inspection of **preselected examples**, not create an un-auditable training set.

## Candidate generation — diverse, explicit families

Do not modify the existing Edge/Structure trades or treat their executed orders as the candidate universe. Create **all first valid causal opportunities** from completed 1m/5m bars and state:

1. **NY opening drive continuation / pullback:** opening 15m acceptance beyond Asia or London range; first qualified pullback with VWAP/21EMA alignment and measurable stop. The trend-following candidate competes with a reversal setup rather than forcing RTH-open shorts.
2. **London-range sweep and failed break after NY open:** a completed false break of London/Asia H/L, return inside within a bounded interval, then distinct confirmation, structural invalidation and defined target. Measure both continuation and fade outcomes.
3. **Compression → expansion / acceptance:** overnight/Asia/London ranges at low *trailing* volatility percentiles; NY break, acceptance outside the range and first retest. Contrast with failed-breakout outcomes.
4. **Second-entry trend pullback:** confirmed 15m/60m directional regime, two independent tests of 21EMA or anchored VWAP, separate bullish/bearish entry confirmation, no hindsight pivot labels.
5. **No-trade baseline and abstention classifier:** compare the value of not trading during ambiguous, low-participation, poor-data and high-cost conditions.

Each template must define its exact causal timestamp, first-trigger semantics, mutually exclusive conditions, model-specific stop/target or dynamic stop limit, expiry, maximum trade attempts and daily occupancy. Generate candidate opportunities on **all** days, including zero-trade days; never select only candidates associated with previously successful trades.

No family is assumed profitable. In particular, do not transplant old ONL/PDC/RTH rules as a presumed edge; they serve as controls or mechanistic hypotheses.

## Two-stage backtest / selection protocol

### Stage A — broad, cheap discovery from completed minute bars
- Fixed modest family universe and parameter budget registered before scanning. Simple interpretable policies or shallow regularised gradient boosting after enough event samples. Record **all trials**, including failures.
- Simulate bracket races pessimistically when 1m stop and target both occur; never infer intraminute order from OHLC.
- Track candidate count, win/loss expectancy, distribution of adverse paths, opportunity occupancy, no-trade fraction, contract/year/regime and stress outcomes.
- Reduce hypotheses based on multiple independent windows, not on the single 2026 winner curve. Report uncertainty and parameter-neighbourhood stability.

### Stage B — high-fidelity shortlisted replay
- On-demand Last-tick paths for **every shortlisted trade candidate**, not just original ATS executions, to determine ordered stop/target touches and intratrade account equity. Where bid/ask quotes are absent, do not claim quote-accurate fills.
- One ES first; skip any structure requiring risk beyond the chosen per-trade cap rather than silently resize. Maintain portfolio scheduler, priority, no overlap, 3/2/2 daily caps and explicit $2k trailing DD monitoring.
- Assume trading costs: configurable commission, **at least 1 ES tick adverse entry and 1 tick adverse exit** for the standard stress case, plus a harsher 2 ticks each way. One ES tick is $12.50; two ticks round-trip total cost $25 before commissions. Calibrate the actual commissions from NT execution statements.
- Include out-of-sample gross and **cost-adjusted net P&L**, stitched tick-observed peak-to-trough equity drawdown, contracts traded, misses/ambiguous bars, cost sensitivity, weekend/holiday exceptions.
- Record historical execution limitations: Last tick is not a bid/ask fill guarantee. NT Tick Replay is not itself an execution fill model.

### Stage C — explicit chronological validation
- 2023–24 initial discovery and 2025–26 later chronological scoring, plus rolling walk-forward folds with purge/embargo between adjacent events and sessions. Report results *for every fold* and year, rather than showing only pooled gains.
- **All historical years are already seen by the researchers.** Therefore 2026 must not be advertised as a genuinely blind holdout. Use predeclared rules, full search logs and conservative statistical corrections, followed by genuinely forward paper trading after the model is frozen.
- Compare with buy/no-trade controls and original Overnight Edge/Structure baselines on identical valid periods.
- Stress rollover transitions, missing days, DST changes, 2024–25 losses, 2026 reversed signals, and candidate/replay consistency.

## Promotion thresholds (portfolio objective)

This is a demanding objective, not a promise that some strategy will meet it.

- The target remains **>= $10,000 after fees/slippage per full calendar year** and **<= $2,000 maximum stitched intratrade drawdown** for the one-ES account-level portfolio.
- No losing full calendar year in historical scoring; no fold collapse hidden by a strong 2026. Positive expectancy after stress costs, with sufficient independent opportunities to estimate uncertainty (otherwise **inconclusive**, not profitable).
- The actual stitched drawdown and trailing-drawdown account simulation must stay within limits **after fees**. An exact $2,000 peak-to-trough historical observation does not leave a buffer for execution errors; seek headroom.
- Final candidate requires a pre-registered model freeze, ~60 trading sessions or longer of forward simulation and an independent execution audit before consideration for funded/live deployment. Any stage failure => not approved.
- If nothing passes: publish \`NO ROBUST EDGE FOUND\`; do not invent a winner via parameter search. Avoid assuming manual trading will solve selection bias either.

## Proposed repo structure (additive, offline)

\`\`\`text
docs/research/es-session-edge-discovery-v1.md   <- this RFC
tools/es_session_discovery/
  __init__.py
  config.yaml                  # sessions, candidate families, risk, data gates
  ingest.py                    # immutable run/contract-aware inputs
  integrity.py                 # historical-data quality audit
  sessions.py                  # exchange calendar, London & New York DST
  features.py                  # frozen as-of features + future-only labels
  render_snapshots.py          # three deterministic charts per trading date
  candidates.py                # competing causal setup families
  minute_screen.py             # pessimistic OHLC screening
  tick_simulator.py            # ordered Last-tick replay & fee/slippage
  walk_forward.py              # date-safe fit/select/evaluate
  portfolio.py                 # risk caps, occupancy, stitched DD
  report.py                    # annual/model/regime/fold plus trials ledger
tests/es_session_discovery/
  test_sessions_dst.py
  test_causality.py
  test_rollover.py
  test_ohlc_ambiguity.py
  test_portfolio_risk.py
  test_walkforward_leakage.py
\`\`\`

Only if the existing historical research files are insufficient:

\`\`\`text
src/Strategies/NinjexEsSessionResearchExporter/
  Core.cs                      # read-only, no Enter/Exit calls
  Parameters.cs
  Export.cs                    # completed bars and optional tick windows
\`\`\`

Never add a screenshot callback inside the original live strategy. Chart generation and research screening run **offline** on Windows or any compatible Python environment. A later live strategy would be a **new** separately reviewed implementation, not the research exporter.

## Execution sequence / concrete deliverables

1. **Data inventory and contract audit**: enumerate actual source file coverage per run and contract; decide whether existing files suffice for Asia and London. Deliver \`dataset_manifest.json\`, \`coverage.csv\`, \`integrity_report.html\` and exact roll calendar. Stop if data is materially incomplete.
2. **Sessions + 3 snapshot generator**: implement DST-correct Asia/London/NY frozen times and causal overlays, generate a six-day sample (normal, DST crossover, holiday, trend, range, known bad session), run visual and timestamp tests. Then produce all ~2,250 images and \`session_features.parquet\`.
3. **Trade candidate discovery**: generate all causal candidates from all days for the five fixed families, including rejected and no-trade cases. Produce \`opportunities.parquet\`, \`candidate_audit.csv\` and a **complete trial ledger**.
4. **Pessimistic minute and tick validation**: shortlist without 2026-only optimisation, replay tick paths, compare simulated execution to known actual NT trades where matching opportunities exist; produce \`fill_audit.csv\`, \`stitched_equity.csv\`, \`stress_costs.csv\`.
5. **Decision report**: all historical folds and full years, model/family, per-contract stability, gross/net/DD distributions and failure cases; outcome \`PROMISING, NEEDS FORWARD VALIDATION\` or \`NO ROBUST EDGE FOUND\`.
6. **Only if qualifying**: freeze strategy settings and independently reproduce on NT8 Playback, then forward simulate. No new live account automation until that evidence exists.

**Initial next implementation task:** step 1 + a minimal step-2 renderer using existing 5m overnight and 1m 03:00–16:05 ET exports. Report honestly whether Asia precision is 5m, not 1m; do not request or purchase replacement data. After a reproducible six-day render, scale programmatically rather than starting manual image review.

## Existing tooling to reuse

- Draft PR #76, \`research/overnight-edge-trade-review\`: \`tools/render_overnight_edge_trades.py\`, prior chart rendering, source checksums, verified \`(RunId, Instrument)\` grouping and read-only chart reconstruction. **Do not merge draft trade-review PR or change live strategy as a hidden dependency**; extract safe, reusable Python routines for the new offline package.
- Existing Overnight Edge research-session exports for 1m/5m bars, levels and candidate telemetry.
- Earlier Overnight Structure analysis utility can inform stitched-equity checks, but must not be treated as proof of executable fills.

## Required engineering tests before declaring results

- No future bar, full-day label, completed NY chart or post-entry data can appear at an Asia/NY-open candidate decision timestamp.
- Same sample and repo hash => identical feature table, 3 images/day, candidate rows and reports.
- Correct 13-contract roll calendar; no duplicate overlapping day/trade and no time-zone ambiguity during DST divergence weeks.
- Session missing-data and holiday handling deliberately fail closed.
- Zero-profit/no-trade days remain included in the population; no cherry-picked winning screenshots.
- Confirm staged executions against actual NinjaTrader known-trade fill records, but do not force simulated results to match by special overrides.
- Worst-case risk includes open/unrealised equity and all transaction costs; separate per-contract DD is not a valid stitched account DD.
