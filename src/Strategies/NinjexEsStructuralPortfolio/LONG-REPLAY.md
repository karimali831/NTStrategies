# Protected ES and MES playback

Use a single order-free ES capture per expiry for the long study. The offline review prices both protected MES profiles and the original Phase 5 control from the same ES minutes. A short paired ES/MES test checks how the simulated orders actually behave in NinjaTrader. Leave automatic rollover off. Keep each dated contract separate.

## Risk rules

Every Playback101 entry configures a managed stop before submission. NinjaTrader submits the stop on the entry execution. See [SetStopLoss](https://ninjatrader.com/support/helpGuides/nt8/setstoploss.htm). Check the initial stop and its fill quantity in orders.csv. The adapters monitor acknowledgements on incoming playback events. A missing or incorrect stop after two seconds of playback time invalidates the run and requests strategy shutdown. Rejections use StopCancelClose. Reconcile the log and confirm flat before continuing after any fault.

| MES setting | Regular long | Reduced long | Short | Planned session loss budget | Maximum initial long risk |
|---|---:|---:|---:|---:|---:|
| Default · Protected1 | 7 | 2 | 4 | $1,400 | $1,148 |
| Smaller sizes · ProtectedSmall1 | 3 | 1 | 2 | $600 | $492 |

- All MES longs start 128 ticks (32 points) below the entry fill. Each micro reserves $164 including $4 for the round trip. Shorts keep their 48-tick stop and 72-tick target, with $64 of planned risk per micro.
- Measure high minus low over the first five completed ES minutes from 09:30 ET and over the latest five completed minutes ending at the signal. Size down if the opening range is at least 20 points or the latest range is at least 15. The opening trigger lasts all session.
- For longs, divide the session budget plus realized strategy net since the open by $164 and round down. Use the lesser of that quantity and the range-based size. A short loss counts against the next long. Skip if no micro fits. The first initial long stop ends entries for that session. No entry releases the original one-hour reservation early.
- This budget resets by session and ignores other strategies, withdrawals and account high-water marks. Stop orders can fill through their price. Losses can exceed these estimates. The controls do not enforce an account drawdown limit.

## Long study with ES data only

One pass per ES expiry produces both model portfolios. Start with ES 12-26. Use Historical playback for historical ticks, a flat Playback101 account, and disconnect Relay. Compile the current strategies using F5 after updating master.

1. Rewind to **14 September 2026 at 00:00 Eastern** and pause. Set the end to **13 November 2026**. Use ES 12-26, **5 Minute Last**, **On bar close**, **CME US Index Futures ETH**, Eastern platform time and unmerged contracts. Load prior history when available.
2. Select **NinjexEsStructuralPlayback** and **PlaybackDates**. Set **Match Phase 5 dates** on for the study schedule below. Leave **Publish signals to MES** and **Enable Playback101 orders** both **off**. Enable the strategy itself. No MES chart or order is required.
3. Look for **Capturing ES for protected and Phase 5 comparison**, then the first completed session on 15 September. The 14th supplies the previous close. Pause after **16:05 Eastern** on the last date, disable the strategy while connected and confirm **Captured**. Retain the entire run folder including actions.csv and rth.csv. If the run is incomplete, correct coverage before using it.
4. Verify with the ES review command below using **--full**. Check for 41 sessions, 19 core trades and 23 combined. Then repeat once per remaining expiry using the schedule. Use separate runs with **Match Phase 5 dates** off for new data.

For the separate one-ES execution diagnostic, leave publishing off and enable ES orders. It skips wide ranges, requires $1,030 of room including the $30 allowance and starts with a 20-point stop. It uses the same trail and initial-stop lock as MES. Its native.csv and the order-free v1 reference trades.csv are separate from the modeled MES results. The Phase 3 presets check original signals including risk exclusions.

## Trading Analytics in Ninjex

The original ES replay viewer and contract overrides reproduce the older model. Use the Python commands below for the new sizing and exits. A quantity override cannot reproduce a strategy that changes trade timing or skips trades.

In **Trading Analytics → Open ES replay**, select the completed rth.csv. Use **Add ES files** for other dated contracts. Keep each run folder intact for the log checker. The browser checks complete minutes and date overlaps. Only the offline review with **--full** checks finalization and missing study days. The browser works locally and clears these files on close or refresh. No new NinjaTrader executions appear in the broker trade export.

- For an immediate reference, open ES-Structural-Phase-5-Trades.csv by itself. This file only has accepted trades on trading days. Close it before opening the new recordings.
- **MES · 7 long / 4 short** at **$4 per micro round trip** is the study setting. The full comparison shows the core and expanded portfolios together before filters. For the detailed summary and plan, use Longs alone for the core and both switches for the expansion. Keep the trade cap at maximum and use the full time and date range.
- The original ES sample reconstructed at MES size gives 384 core trades, $46,429.25 net and $4,387.25 open drawdown. The expansion gives 518 trades, $54,545.25 net and $4,477.75 open drawdown. The $250 day count is a diagnostic. Eligibility also depends on the chosen plan.
- On ordinary saved ES or MES imports use **Contracts** for fixed 1–10 MES or the split option. That simply reprices the original trades. It cannot add new setups or change an exit. Imported fees are replaced once. For merged partials, scaled excursions only approximate the position path.
- Extra cost options charge one adverse tick in total or one on each side. The tick value is $1.25 per micro. Accepted trades and the original loss lock stay fixed. A real fill change can also change later decisions. The [CME comparison](https://www.cmegroup.com/markets/equities/sp-500-and-nasdaq-100-futures.html) lists the contract multipliers.

## Short execution check with ES 12-26 and MES 12-26

Start with the **stop check** on 16 November 2026 at 00:00 ET through 20 November after 16:05 ET. Leave **Match Phase 5 dates off**. Check the first long at 09:58 ET on 17 November. The default ES model predicts seven MES that day and two on each of the next three dates. Verify the 128-tick stop, quantity and no further longs after a stop that day. Leave **--full** off for short tests. A replay of a known difficult window tests implementation only.

For the **bracket and trail check**, use 16 October 2026 at 00:00 ET through 28 October after 16:05 ET with **Match Phase 5 dates on**. Look for four longs, two shorts and the first fill on 19 October at 11:30 ET. The 16th can be included as a no-trade day if its history is complete.

Run the expanded portfolio first with **Smaller sizes** off. A separate native core-only control requires another pass with **Include MES shorts** off. The same order-free ES capture supports all offline comparisons without another playback.

1. With the old strategies disabled, update the master checkout and compile in the NinjaScript Editor with **F5**. Use the existing strategy directory link. All six C# files in this directory belong together. Remove any duplicate manual copies from the NinjaScript compilation tree. Keep the test harness outside that tree.
2. Use a flat **Playback101** account, no pending orders, Relay disconnected and no other order-generating scripts. The new strategy only sends simulated orders when explicitly armed on Playback101. Confirm the protected build before resuming. MES output should say **Mandatory 32-point long stop**.
3. Confirm tick coverage on **both** dated instruments. In the [Playback control](https://ninjatrader.com/support/helpGuides/nt8/playback.htm), use **Historical** for historical tick files, as in the previous runs. Use **Market Replay** only for actual replay recordings on both instruments. Keep the source fixed across comparisons. Log which source you used. Historical playback may simulate the bid and ask when quotes are absent.
4. Set the short window above, or use the full contract schedule for an extended paired check. Rewind once and pause before enabling. Put both charts in the same NinjaTrader process. Use **5 Minute Last**, **On bar close**, **CME US Index Futures ETH**, Eastern platform time, unmerged individual contracts and **Wait until flat**. Give both charts a few days of preloaded history if available. Do not enable Tick Replay as a substitute for Playback.
5. Enable the ES strategy first and wait for **Publishing ES 12-26 to MES 12-26**. Then enable the MES strategy and confirm **Paired ES 12-26 -> MES 12-26** in NinjaScript Output. The strategy's main Enabled checkbox must be on for each chart. The ES order switch stays off.
6. Start at moderate speed. Verify the first MES execution. Continue at a higher speed if the two charts stay synchronized. For the October window, look for shorts on 27 and 28 October. For the full expiry, look for the first long on 16 September at 09:35 ET and first short on 29 September at 09:35 ET. A faster replay can expose stale messages. A rejected setup, missing feed or stale handoff is a failed validation. Keep the logs and restart both charts at a slower speed after correcting the cause.
7. Pause after **16:05 ET** on the last day. Confirm flat, no working orders and the session recorded. **Disable MES first, then ES**, while still connected. Expect **Finished** on MES and **Published** on ES. Copy both run folders before disconnecting. Avoid dragging the slider, reloading a chart or switching a template mid-run.

| Setting | ES chart | MES chart |
|---|---|---|
| Strategy | NinjexEsStructuralPlayback | NinjexMesStructuralPlayback |
| Playback window | PlaybackDates | Follows paired ES |
| Match Phase 5 dates | Off for November stress, on for the study | Follows paired ES |
| Publish signals to MES (no ES orders) | On | — |
| Enable Playback101 orders | **Off** | **On** |
| Include MES shorts | — | On for expanded, off for baseline |
| Smaller sizes | — | Off for default, on for 3/1/2 |

The original Phase 5 December sample contains **41 complete sessions, 19 longs and 4 shorts**. These are reconciliation targets, never order instructions. The 14th supplies the close for the 15th. The sample also omits 12 October and 5–6 November. The final eligible day has no expected trade. Let the last session finish even if the last entry occurs sooner.

## What changed on the first day

PlaybackDates excludes sessions with a missing previous US close, incomplete overnight context or a late start. It prints the date and reason, records a Skipped action and keeps receiving bars to warm up the next session. It never fabricates a prior close. The order-free v1 reference may show a signal on an excluded date. Only eligible realtime playback sessions count here. A repeated live minute, duplicate queued signal, gap during an active session or execution fault still invalidates the run. Skipping a required study day is recorded as incomplete.

**Match Phase 5 dates** selects the original sample of complete sessions, with data gaps and off-sample dates removed. This retrospective filter is only for matching the study. Turn it off for any other quarterly contract or fresh dates. With it off, loaded warm-up dates that already have sufficient history can trade. Start playback on the first intended day with the previous US afternoon and full overnight session already loaded to avoid including an extra day. Check for early closes and partial data separately.

## Run schedule

The trade counts below are the original unprotected benchmarks. Risk controls may reduce the number of accepted trades. The date coverage stays the same.

For paired tests use the same expiry on both charts. Start at 00:00 ET on the warm-up date, pause after 16:05 ET on the last date. Select Match Phase 5 dates. Confirm the previous session on the same instrument is available even before rollover. For June 2026's transition to September, the prior reference on 19 June ends at 13:00 ET in the study.

| Expiry | Warm-up | First scored | Last scored | Days | Old ES | Core | Shorts | Expanded |
|---|---|---|---|---:|---:|---:|---:|---:|
| 12-23 | 2023-09-15 | 2023-09-18 | 2023-12-08 | 58 | 24 | 24 | 16 | 40 |
| 03-24 | 2023-12-11 | 2023-12-12 | 2024-03-08 | 58 | 22 | 22 | 11 | 33 |
| 06-24 | 2024-03-11 | 2024-03-12 | 2024-06-14 | 67 | 28 | 28 | 14 | 42 |
| 09-24 | 2024-06-17 | 2024-06-18 | 2024-09-13 | 59 | 24 | 24 | 17 | 41 |
| 12-24 | 2024-09-16 | 2024-09-17 | 2024-12-13 | 61 | 21 | 21 | 18 | 39 |
| 03-25 | 2024-12-13 | 2024-12-16 | 2025-03-14 | 59 | 37 | 36 | 6 | 42 |
| 06-25 | 2025-03-17 | 2025-03-18 | 2025-06-13 | 62 | 48 | 48 | 4 | 52 |
| 09-25 | 2025-06-16 | 2025-06-17 | 2025-09-12 | 59 | 26 | 26 | 10 | 36 |
| 12-25 | 2025-09-15 | 2025-09-16 | 2025-12-12 | 62 | 40 | 40 | 12 | 52 |
| 03-26 | 2025-12-15 | 2025-12-16 | 2026-03-13 | 58 | 39 | 36 | 6 | 42 |
| 06-26 | 2026-03-13 | 2026-03-16 | 2026-06-12 | 60 | 32 | 32 | 7 | 39 |
| 09-26 | 2026-06-19 | 2026-06-22 | 2026-09-11 | 57 | 28 | 28 | 9 | 37 |
| 12-26 | 2026-09-14 | 2026-09-15 | 2026-11-13 | 41 | 19 | 19 | 4 | 23 |
| **Total** | | | | **761** | **388** | **384** | **134** | **518** |

After 12-26, prioritise 06-25 for the 13 May–2 June decline, 12-24 for the weakest expiry, then the rest. Inspect the four short-to-long handoffs on 11 June 2025, 23 June 2025, 4 March 2026 and **14 July 2026**. The July date corrects the previously listed 22 June date. Keep any post-sample dates after 13 November 2026 in a separate run.

## Check the exports

Each enable creates a new folder. Use the full run path printed in NinjaScript Output or pass NinjexData to select the latest run of that type. Keep the original names and relative paths of both folders. The MES actions file contains the matching ES run ID.

- ES writes to `NinjexEsStructuralPlayback\PlaybackDates\ES_12-26\<run>`. The new rth.csv records 390 closing minutes per complete session, including the ES setup at its signal close. ES orders and fills must be empty in publisher mode.
- MES writes to `NinjexMesStructuralPlayback\Expanded\MES_12-26\<run>` or the Baseline branch. Keep actions, orders, fills, native and sessions CSVs. The native ledger uses actual Playback101 executions and a separate modeled fee of $4 per micro round trip. Avoid double-counting NinjaTrader commissions.
- A Finished status covers the sessions observed, including no-trade days. Use **--full** for a whole-expiry comparison. An interrupted run, missing session, incomplete MES minute count, unmatched order, incorrect volume or changed signal requires review.

From the repository root in PowerShell, use Python 3.10+ with the standard library.

```powershell
$data = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'NinjaTrader 8\NinjexData'
python -B .\tools\check_mes_structural_playback.py $data --inspect
```

After disabling the strategy or pair, run the command for that test. Each command selects the latest run for its instrument. Replace $data with the exact run directory to check an older run.

```powershell
# Full expiry, ES only. These commands also accept earlier ES captures with rth.csv.
python -B .\tools\review_structural_playback.py $data --full --protected
python -B .\tools\review_structural_playback.py $data --full --small
python -B .\tools\review_structural_playback.py $data --full --phase5

# Short paired test, optional new detail CSV in the current directory
python -B .\tools\check_mes_structural_playback.py $data --comparison .\MES-October-check.csv
```

For an unrestricted run, omit **--full**. The ES checker defaults to the recorded version. Use **--protected** or **--small** to reprice older ES captures. Use **--phase5** only for offline comparison. For example, run the following with the exact run directory in $run.

```powershell
python -B .\tools\review_structural_playback.py $run --protected --out .\protected.csv
```

A run ending in Incomplete with explicit Partial markers may be examined with **--research-partials** only when every signal has its entire potential holding window and the minutes are contiguous. The result remains exploratory. Never combine this option with **--full**. Missing data, incomplete windows and run faults require review.

The pair checker reads the ES publisher identified by the MES log. With rth.csv present it also compares the same dates, expiry and mode at $4 per micro. It matches by ES signal time, setup and size. The denominator includes all accepted trades on either side. Both entry and exit averages must each be within one tick. Price differences in the CSV are MES minus ES in ticks. Positive drawdown differences indicate more risk on MES. Check exit changes, changed winners, days crossing $250 and the sum of absolute net differences for offsetting errors. A PASS confirms log integrity only. Six trades cannot establish a long-run match rate.

The comparison file must have a new name. Omit **--comparison** for console output only. For a full paired test, use the following command.

```powershell
python -B .\tools\check_mes_structural_playback.py $data --full
```

For a moved MES run, supply its exact folder and **--es** followed by the matching ES folder. For legacy pairs only, optionally supply **--ledger** followed by the Phase 5 Trades CSV path to compare accepted setup keys and total net. The ES review supports **--out** and a fresh output CSV path. These are offline tools. Neither strategy reads the ledger. Compare the same dates and expiry before interpreting any fill differences. A one-tick price change can still change a stop, exit time or daily lock.

## Entry and exit details

- Signals use completed ES bars. The high runs from 18:00 ET to 08:00 London local time. The overnight range runs through 09:30 ET. The original one-hour long reservations remain in force even after early exits.
- MES longs use the first eligible MES Last after the signal. The 60-minute deadline is measured from the ES signal. A completed MES minute with at least 20 points of favourable excursion raises the protective stop to two thirds of peak gain, rounded down to the tick. No pre-fill high is credited. If the proposed stop is already through the bid, the strategy requests a market exit.
- One optional MES short can enter before the first core signal when New York opens above the Asia high. AH_F requires the first decisive five-minute retest through noon to close below that high. OFF_F requires overnight width below 50 points and the 09:45 close above the 09:30 open. The managed stop and target are 48 and 72 ticks. Time out after 55 minutes. A long signal takes priority. Request a short exit and wait for confirmed flat and cleared orders before submitting the long. Never combine the two sizes.
- Chart threads exchange timestamped signals in memory inside one NinjaTrader process. The consumer only operates on MES Last events at or after the ES signal. If the MES side falls a minute behind, signals expire. A source or consumer that disconnects needs a new pair. No signal cache is replayed after a restart.
- Open drawdown uses MES Last marks and net executions within that run. Each run starts at zero. Do not add contract drawdowns together. For the complete portfolio, reconstruct peaks and declines in time order across all run folders. Neither this measure nor Playback101 models a prop firm's withdrawals, live queue priority or network latency.
