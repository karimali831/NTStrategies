# EdgeLab pilot · one NQ

Open the repository's **EdgeLab-NQ.cmd** and select **only the NQ CSV**. The first
line contains the symbol, expiry and declared source. Old EL1 ticks.csv files work
unchanged. The JSON is saved alongside the selected file. Requires Python 3.10+
with Tk for the picker. No backend, Relay connection, broker orders or AI model.
This is a single-day comparison benchmark. Do not use it for year-long playback.

## Capture a matching window

1. Compile the updated NinjexEdgeLabCapture.cs once in NinjaTrader. Set the
   platform time zone to Eastern Time. Use one NQ 5-minute Last chart with CME US
   Index Futures ETH, Tick Replay off, Playback101. No MNQ chart is required.
2. Choose one normal weekday with the matching NQ expiry. Pause at 09:28 ET.
   Confirm the source in the strategy before enabling it. Clear any previous selection.
   - For Market Replay, select **I selected Market Replay** only.
   - For Historical, select **Historical with provider-confirmed bid/ask stamps**
     only if actual bid/ask stamps on Last trades have been independently verified
     for that feed and period. Never infer this from nonempty bid/ask columns.
   - If unsure, leave both off. The report retains OHLC, trade count and volume
     diagnostics, suppresses directional estimates and exits with a blocked status.
3. Play through 11:32 ET without seeking, pause and disable the recorder. Only use
   finalized CSVs. New folders and filenames include the instrument, expiry and
   declared source under Documents/NinjaTrader 8/NinjexData/NinjexEdgeLabCapture.
   A closed count represents Last events across the capture, including the buffer.
   It is independent of the number of simulated trades.
4. Run EdgeLab-NQ.cmd. Inspect feeds, blocked and summary. A closed file alone
   cannot establish full coverage. Files must bracket 09:30–11:30 ET on one day.
   Invalid sequence, partial files or missing minutes fail. Invalid bid/ask prices,
   unverified source or gaps over 10 seconds block scoring. Keep data out of Git.

## Historical versus Market Replay

Use **EdgeLab-Compare.cmd**. Select the NQ Market Replay capture first and
the NQ Historical capture second. The date and expiry must match. Output goes
beside the first CSV. Compare OHLC and volume by minute, then mean spreads,
signed volume, signal sides, entry/exit differences and summary. Minute metrics
cover 120 buckets. Signal and fill comparisons cover 24 checkpoints. Matching
summaries alone do not establish matching ticks or genuine quotes. Inspect any
disagreement and repeat on several different sessions before scaling up.

Recorded Last prices and volumes support structure and volume studies. Historical
Playback can synthesize bid/ask prices for unstamped data. Even stamped ticks omit
the full quote sequence and depth. This pilot uses only Last events and their
inside price stamps. It does not capture depth, available liquidity or queue
position. See [NinjaTrader Playback](https://static.ninjatrader.com/support/helpGuides/nt8/playback.htm).

## Report conventions

* The untrained control takes the sign of NQ volume at ask minus volume at bid
  from one completed minute every five minutes starting at 09:31. Other prints
  are unclassified. Zero delta abstains. Each opportunity has a journal row.
* The simulated reference always uses one NQ at $5 per tick. The provisional
  entry crosses the spread with adverse slippage. The stop is one tick beyond
  the prior NQ minute's extreme and the target is twice the initial distance.
  These are comparison parameters, not recommendations.
* Fill at the first trade-stamped quote at or after the configured delay. Skip
  stale opportunities if price already hit either boundary or the entry is
  outside the bracket. Entry and 60-second checkpoints allow one second of
  quote delay. Missing checkpoints are retrospective quality exclusions.
  Stops allow gaps. Targets give no favourable gap credit. The first executable
  side touching a boundary or reaching the checkpoint determines the exit.
* Directional accuracy uses the midpoint change from entry to 60 seconds after
  the decision on closed samples. Ties count as misses. Win rate uses positive
  net after spread, slippage and fees. Exit value compares to a time-only exit.
  MFE/MAE measure executable-side excursions in ticks from simulated entry.
* Advisory only. A sample balance follows the one-NQ reference, with a floor
  trailing closed equity. The smaller of the cash cap and a fraction of remaining
  cushion sets the illustrative budget. The plan reports NQ, MNQ or skip using
  one-contract stop risk plus costs. It never resizes or suppresses the NQ
  benchmark. MNQ risk is an estimate from NQ levels. Neither the estimate nor
  the scenario balance represents an actual account. Relay owns contract choice
  and quantity. There is no routing, connection to Relay or account enforcement.
* Optional short execution check via the second CLI argument uses the same NQ
  levels and clock on one MNQ at $0.50 per tick. It has its own journal and
  summary under mnq_check. MES tracks a different index and is rejected.

## Commands

From the repository root, substitute the correct CSVs and unused output paths.
Defaults for fees are illustrative USD round trip, with slippage in ticks per side.

```powershell
py -3 tools/edgelab_nq.py NQ.csv --out result.json --balance 50000 --floor 48000 --cap 100 --fraction 0.05 --fee 5 --micro-fee 2 --slip 1 --delay-ms 2000
py -3 tools/edgelab_nq.py NQ.csv --compare NQHistorical.csv --out comparison.json
py -3 tools/edgelab_nq.py NQ.csv MNQ.csv --out micro-check.json
py -3 -m unittest discover -s tools -p "test_edgelab_nq.py"
```
