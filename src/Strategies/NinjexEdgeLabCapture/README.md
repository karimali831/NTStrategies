# EdgeLab NQ opening-window pilot

Research only. This is a local recorder and a deliberately simple comparison for future models.
It never places orders, calls the broker for balances or sends data to the cloud. It runs
independently from the existing 5/15/60-minute AI Market Publisher. No backend, publisher
key, Order Flow+ indicator or previous ES/MES strategy is required.

## First run on Windows

1. Use the NTStrategies branch containing this folder. Rebuild the project as usual or
   copy only NinjexEdgeLabCapture.cs into the NinjaTrader 8 custom Strategies folder and
   compile once in the NinjaScript Editor. Avoid duplicate definitions.
2. Set NinjaTrader's platform time zone to Eastern Time. In Historical Data, get
   **Market Replay** for one recent normal weekday with matching NQ and MNQ expiries.
   Try 16 December 2026, NQ 03-27 and MNQ 03-27 if available. NQ alone supports a tape audit.
3. Connect Playback, choose **Market Replay**, pause at 09:28 ET. Open one 5-minute
   Last chart per contract, CME US Index Futures ETH. Disable Tick Replay. On each
   chart enable NinjexEdgeLabCapture on Playback101. Tick the confirmation only
   after checking Market Replay is selected. Historical Playback may synthesize quotes.
   The script checks account and time zone but cannot certify how the source was recorded.
4. Note the two paths printed in NinjaScript Output. Run straight through 11:32 ET
   without seeking. Pause and disable both instances before disconnecting. Each
   recorder prints its closed trade count and path. Do not rename partial files.
   Each run gets a fresh directory under Documents/NinjaTrader 8/NinjexData/NinjexEdgeLabCapture.
5. Double-click EdgeLab-NQ.cmd at the repo root with Python 3.10+ and Tk installed.
   Pick the **NQ** ticks.csv then the matching **MNQ** ticks.csv. Cancel the second
   picker for NQ alone. The report JSON is saved alongside the NQ capture.
   If Tk is unavailable, run the equivalent command from the repository root with
   your actual paths and an unused output filename.

```powershell
py -3 tools/edgelab_nq.py "C:\path\NQ\ticks.csv" "C:\path\MNQ\ticks.csv" --out "C:\path\report.json"
py -3 -m unittest discover -s tools -p "test_edgelab_nq.py"
```

Review the report before collecting additional days. Repeat at a different speed.
Compare feed counts, volumes, minute observations and the journal exactly. If they
differ, investigate data availability, event order and machine load before scaling.
The output uses market time even at accelerated speed. This does not test real
notification delivery or how fast a person can react.

## What the pilot measures

* EL1 stores each Last event and the accompanying inside bid and ask prices, volume,
  ET timestamp and sequence. It omits quote-only events and depth. Sequence checks
  detect broken files, not events missing upstream. Time must advance monotonically.
* Audit one day covering 09:30–11:30 ET with trades on both sides of the time window.
  Files with bad ordering, missing minutes or invalid trades fail. Unconfirmed source,
  mismatched day or expiry, gaps over ten seconds or any missing, locked or crossed
  quotes block scoring. The ten seconds is a diagnostic threshold for this opening
  window. An audit does not establish genuine bid/ask history or complete coverage.
* At-ask volume minus at-bid volume estimates net aggression. Inside-spread and
  outside-quote prints stay unclassified. Inspect this share before trusting flow.
  Passing the audit produces 120 NQ minute rows. Matching MNQ adds a test journal.
* The **untrained control** samples one completed minute every five minutes starting
  09:31. Positive delta tests long, negative short, zero abstains. No tuning or A+
  grade. Every decision is logged, including skips. It deliberately uses the same
  observation horizon for either direction. It is a measurement instrument only.
* A prospective stop sits one MNQ tick beyond the prior minute's extreme. The target
  spans twice the initial distance from the provisional execution price. Quantity
  uses the smaller of the cash cap and a fraction of the positive gap to a simulated
  floor. Insufficient risk allowance skips the trade. No resizing after the decision.
  The floor follows gains in closed equity and never falls. This single-window
  approximation omits unrealised trailing losses, payouts, daily rules and resets.
* Defaults are illustrative USD values. Override with --balance 50000 --floor 48000
  --cap 100 --fraction 0.05 --max-qty 3 --fee 2 --slip 1 --delay-ms 2000.
  Fee is round trip per MNQ, slippage is ticks per fill. Use actual fees when known.
  Re-run with different delays and costs in separate reports. No prop account compliance
  or guaranteed loss cap is implied.
* A simulated entry crosses the MNQ spread at the first trade-stamped quote at or after
  the delay, with adverse slippage. Expired levels or excess entry risk cancel it.
  Quotes more than one second late at entry or the 60-second checkpoint disqualify
  that sample. The checkpoint is measured from the decision. Time-based skip checks
  are data-quality exclusions, not live forecasts. Inspect skips before comparing runs.
* First executable-side quote at stop, target or checkpoint ends the trade. Stops
  allow gaps. Targets get no favourable gap credit. All exits include slippage.
  This ignores available size, queue position, intra-print updates and partial fills.
  Directional accuracy on closed samples uses the signed move in MNQ midpoint from
  entry to checkpoint (ties count as misses). Win rate uses positive net P&L.
  Exit value is net versus holding the same entry to the checkpoint. MFE/MAE are
  best/worst observed executable-side moves in ticks relative to simulated entry.
  Positive or negative numbers from one window are diagnostic only.

## Next acceptance test

Validate repeatability on the same two files and compare a second capture with
independent chart volume. Only then connect model decisions. Log feature cutoff,
model version, confidence, abstentions, entry, invalidation and reason before observing
the outcome. Evaluate chronologically against the control on identical opportunities.
Keep raw capture files private and out of Git.
