# EdgeLab EL-03.1 · Session study v2

Open **EdgeLab-Study.html** from the repository root in a current desktop browser.
The two included exercises are synthetic. The study runs locally, with no
network calls or orders. Keep private captures, archives and journals outside Git.

## First comparison

1. Use **Load NQ / ES** to open a finished NinjexEdgeLabCapture NQ EL1 CSV
   (ET) from Market Replay. The viewer cannot read NinjaTrader's replay database.
2. For the same expiry and day, [export NinjaTrader historical data](https://static.ninjatrader.com/support/helpGuides/nt8/exporting.htm).
   Choose the unmerged contract, Tick and Last. Keep the original filename such
   as NQ 03-27.Last.txt or ES 06-24.Last.txt. Extract zipped exports first.
   Native three- or five-field tick rows use UTC and convert to Eastern time.
   Minute exports, other instruments and arbitrary CSV layouts are unsupported.
3. Load the export, then click **End**. Source check compares the selected day
   against the first matching opposite source on shared minutes through the
   cursor. Inspect the first differing close, OHLC, volume, counts and gaps.
   Review coverage too. Matching bars alone cannot establish tick ordering,
   reliable quotes or identical warm-up. Use matching trading hours in NT.
4. Start with one session. Import one week at a time after checking a busy
   and quiet day. The 1 MiB streaming reader keeps minute summaries in memory.
   Sessions are separate per file, day, contract and source. Split at day
   boundaries. Incomplete files for the same date are never stitched together.
5. **Save sessions** writes the full loaded contract and source to a local
   .elbars archive, including minutes beyond the cursor. Load that file for
   faster repeat studies. Exact duplicate sessions are skipped. The archive
   preserves the minute fields needed by this version. Keep the original ticks.
   Reloading the page discards unsaved imports. A 252-day synthetic archive
   exercises capacity only. Full-year real Market Replay remains untested.

## Reading the chart

- Scope is 07:00–16:00 ET. Start well before the period under study.
  Labels use [scheduled close](https://static.ninjatrader.com/support/helpGuides/nt8/how_bars_are_built.htm).
  60m intervals align to the hour. Hover for the observed time span and OHLCV.
  D means developing and T truncated. At gaps, candle construction, swing
  history and momentum restart. VWAP and volume peak use all retained prints
  since the start of the date. File-edge trimming is a heuristic. Missing
  events within a minute cannot be ruled out.
- The last completed clock candle drives each card. Its body relative to
  range gives direction at 40% or more. Rolling momentum uses the same
  measure on the trailing minutes. Candle direction differs from swing bias.
  A 5m pivot needs one complete neighbour on each side. Confirmation time is
  reported separately from the original turning point. No future pivots are
  drawn when rewinding. Current volume peak is drawn across the visible chart.
- The narrative separates structural breaks, swings, rolling momentum, volume
  context, quality and the entry study. These are descriptive heuristics.
  The last five 1m candles and the latest closed 5m candle have distinct wick
  measures. See the methods panel for thresholds. Native Last enables price
  and volume only. Classified delta requires declared EL1 quote provenance.
- Click a journal time to rewind. Save journal writes through the cursor only.
  The optional NQ simulation is separate from the narrative. ES is study only.
  There is no live publisher, Relay connection or trained model in this file.

## Future Ninjex transport proposal

Keep tick capture and price-level aggregation local. The existing observe-only
publisher uses up to three 100-bar frames per 5m snapshot. Avoid resending
that history each minute. Send one completed minute per instrument, with
OHLCV, trade count, price × volume sum, classified delta or null, running
volume peak and peak volume. Include contract, close UTC, source and version.
Build higher frames and rolling statistics on the server. Keep raw prints on
disk for reproducibility. A volume peak alone cannot rebuild a full profile.

One compact uncompressed JSON example measured about 205 bytes per minute.
At that size the nine-hour window implies about 111 kB of payload per contract
before HTTP overhead, retries or separate alerts. For minute freshness, send
540 messages over a persistent connection or 540 single-minute requests.
For delayed reporting, five-minute batches mean 108 requests with up to four
minutes of additional latency. Use bounded batches for reconnects. SignalR
can push updates to active dashboards. Avoid per-tick requests and polling.

Authenticate the producer, isolate replay from live, and deduplicate on owner,
stream, source, contract, close UTC and schema version. Use a bounded disk
queue, persist acknowledgements, retry with backoff, surface gaps and stale
state, and backfill by cursor before resuming. Measure wire bytes, queue size,
round-trip latency and duplicate rates before enabling live distribution.
This is a design proposal only. No API or publisher was changed.

## Validation

Run `node tools/edgelab/test.js` with Node 20+. Tests exercise the inline
engine and UI callbacks with a DOM stub. For the optional round trip, pass a
private HTML copy with the December NQ sample first in its embedded data,
then the matching original EL1 CSV. That fixture converts December ET to UTC
and tests decoding the same events. It cannot validate an independent feed.
Check native file dialogs, downloads, resizing and pointer behaviour in the
target desktop browser.
