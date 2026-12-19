# EdgeLab EL-03 · NQ session study

Open **EdgeLab-Study.html** from the repository root in a current desktop browser.
It works offline. No server, orders, account API, AI service, npm or installation.
The two included exercises are synthetic and clearly labelled. Private captures
and generated journals belong outside Git.

## Study a session

1. Select **Load NQ ticks**. Choose one or more finalized NinjexEdgeLabCapture
   EL1 CSVs or [NinjaTrader historical exports](https://static.ninjatrader.com/support/helpGuides/nt8/exporting.htm).
   For exports, use the unmerged quarterly NQ contract, Tick, Last. Preserve a
   name like NQ 03-27.Last.txt. Semicolon records with three or five fields are
   supported, with optional fractional seconds. Native tick times are UTC.
   EL1 captures must use ET. No need to download Market Replay for the basic study.
2. Load 07:00–16:00 ET for context when available. Process a week at a time.
   The browser streams the file in 1 MiB chunks and retains minute summaries,
   with one selectable session per date and contract. This is a research viewer,
   not a validated year-long walk-forward backtester.
3. Select a day and use the time slider. Chart intervals group one-minute bars
   by clock boundaries. Bias cards describe the trailing 5, 15, 30 and 60
   completed minutes, independently of the displayed interval. The interface
   uses the 10:30 ET snapshot when covered. Rewind before reviewing new data.
   Check both sample days, then compare against actual busy and quiet days.
4. Play, jump to changes, inspect the trade tab or click a journal time to rewind.
   Save journal exports JSON only through the selected close. Identical endpoints
   with different warm-up histories can have different context and decisions.
5. To compare sources, load a declared Market Replay EL1 CSV and a native NQ
   export with the same date and expiry. Compare shared minutes at End. Inspect
   disparities in volume, OHLC and counts before scaling up. Matching summaries
   do not prove event sequencing, fill quality or authentic bid/ask stamps.

## Limits and controls

See the methods panel for the exact heuristics and assumptions. The causal
engine is deterministic, with generated text based on measured facts. The
profile uses the most traded price since capture start. Visit counts are
retrospective at the current level, using at most 90 observed minutes. They
are not independent touches or proof of support. Price and volume inform
the report. Price alone drives the starter entry and exit benchmark.

Native historical files never enable bid/ask analytics. EL1 classified delta
is contextual only for source declarations with valid quotes. No order-book
claims. Gap detection identifies missing minutes, not missing ticks. Sessions
with interruptions require review. Clock-boundary windows reset at gaps.

One NQ, one position at a time. Last-price execution proxy with adverse
slippage and costs. No portfolio protection, Relay routing, live feed or
prop firm simulation. Do not compare returns directly with the earlier
EL1 quote-based control. All decisions are provisional research examples.

## Validation

Run `node tools/edgelab/test.js` (Node 20+). This exercises the actual inline
engine and UI callbacks against a DOM stub using generated files. For the
optional round-trip check use a private copy with the December sample and
its original EL1 CSV as arguments. The optional UTC conversion fixture
assumes December in New York. No market data is embedded in the repository.
Manually verify the file picker, multi-session switch, chart, time controls
and JSON download on the target browser.
