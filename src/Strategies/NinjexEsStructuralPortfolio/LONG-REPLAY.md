# Phase 6 · Long ES and MES playback

The goal is to measure execution and coverage before changing any entry, size or exit. Use one pair of dated contracts at a time. Leave automatic rollover off during a run. A new pair gets fresh logs.

## Start with ES 12-26 and MES 12-26

Run the expanded portfolio first. It already contains the seven-MES core. For a separate execution control, rerun the identical dates with **Include four MES shorts** off. The two variants must run separately.

1. With the old strategies disabled, update the master checkout and compile in the NinjaScript Editor with **F5**. Use the existing strategy directory link. All six C# files in this directory belong together. Remove any duplicate manual copies from the NinjaScript compilation tree. Keep the test harness outside that tree.
2. Use a flat **Playback101** account, no pending orders, Relay disconnected and no other order-generating scripts. The new strategy only sends simulated orders when explicitly armed on Playback101. The long position has **no initial stop**. There is no funded-account drawdown protection in this experiment.
3. Confirm tick coverage on **both** dated instruments. In the [Playback control](https://ninjatrader.com/support/helpGuides/nt8/playback.htm), use **Historical** for historical tick files, as in the previous runs. Use **Market Replay** only for actual replay recordings on both instruments. Keep the source fixed across comparisons. Log which source you used. Historical playback may simulate the bid and ask when quotes are absent.
4. Set the start to **14 September 2026 at 00:00 ET** and end to **13 November 2026**. Rewind once and pause before enabling. Put both charts in the same NinjaTrader process. Use **5 Minute Last**, **On bar close**, **CME US Index Futures ETH**, Eastern platform time, unmerged individual contracts and **Wait until flat**. Give both charts a few days of preloaded history if available. Do not enable Tick Replay as a substitute for Playback.
5. Enable the ES strategy first and wait for **Publishing ES 12-26 to MES 12-26**. Then enable the MES strategy and confirm **Paired ES 12-26 -> MES 12-26** in NinjaScript Output. The strategy's main Enabled checkbox must be on for each chart. The ES order switch stays off.
6. Play through 16 September at moderate speed. Look for the first completed day on the 15th, then the first long signal at **09:35 ET on the 16th**. Verify an MES execution. Continue the same run at a higher speed if the two charts stay synchronized. First expected short is **29 September at 09:35 ET**. A faster replay can expose stale messages. A rejected setup, missing feed or stale handoff is a failed validation. Keep the logs and restart both charts at a slower speed after correcting the cause.
7. Pause after **16:05 ET** on the last day. Confirm flat, no working orders and the session recorded. **Disable MES first, then ES**, while still connected. Expect **Finished** on MES and **Published** on ES. Copy both run folders before disconnecting. Avoid dragging the slider, reloading a chart or switching a template mid-run.

| Setting | ES chart | MES chart |
|---|---|---|
| Strategy | NinjexEsStructuralPlayback | NinjexMesStructuralPlayback |
| Playback window | PlaybackDates | Follows paired ES |
| Match Phase 5 dates | On | Follows paired ES |
| Publish signals to MES (no ES orders) | On | — |
| Enable Playback101 orders | **Off** | **On** |
| Include four MES shorts | — | On for expanded, off for baseline |

The December sample contains **41 complete sessions, 19 longs and 4 shorts**. These are reconciliation targets, never order instructions. The 14th supplies the close for the 15th. The sample also omits 12 October and 5–6 November. The final eligible day has no expected trade. Let the last session finish even if the last entry occurs sooner.

## If only ES ticks are available

Use just the ES chart with PlaybackDates and Match Phase 5 dates checked. Leave **both** Publish signals to MES and Enable Playback101 orders **off**. Use Playback101 and enable the strategy. Check for **Capturing ES for Phase 5 comparison** and, at shutdown, **Captured**. The review tool below calculates both portfolios from the recorded ES bars. This is a price proxy with modeled costs. It cannot validate MES fills.

For the old one-contract ES execution control, leave publishing off and enable ES orders. The old ES position still uses a one-half trail and its original $30 round-trip allowance. Its native.csv and the v1 reference trades are separate from Phase 5. A PlaybackDates run also supplies the ES comparison minutes. The Phase 3 presets retain their own strict coverage requirements.

## What changed on the first day

PlaybackDates excludes sessions with a missing previous US close, incomplete overnight context or a late start. It prints the date and reason, records a Skipped action and keeps receiving bars to warm up the next session. It never fabricates a prior close. The order-free v1 reference may show a signal on an excluded date. Only eligible realtime playback sessions count here. A repeated live minute, duplicate queued signal, gap during an active session or execution fault still invalidates the run. Skipping a required study day is recorded as incomplete.

**Match Phase 5 dates** selects the original sample of complete sessions, with data gaps and off-sample dates removed. This retrospective filter is only for matching the study. Turn it off for any other quarterly contract or fresh dates. With it off, loaded warm-up dates that already have sufficient history can trade. Start playback on the first intended day with the previous US afternoon and full overnight session already loaded to avoid including an extra day. Check for early closes and partial data separately.

## Run schedule

Use the same expiry on both charts. Start at 00:00 ET on the warm-up date, pause after 16:05 ET on the last date. Select Match Phase 5 dates. Confirm the previous session on the same instrument is available even before rollover. For June 2026's transition to September, the prior reference on 19 June ends at 13:00 ET in the study.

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

After disabling both strategies, check the pair, then compare ES prices at the same sizes. For an ES-only capture run just the second command. Omit --full for a short test or non-study run.

```powershell
python -B .\tools\check_mes_structural_playback.py $data --full
python -B .\tools\review_structural_playback.py $data --full
```

For a moved MES run, supply its exact folder and **--es** followed by the matching ES folder. Optionally supply **--ledger** followed by the Phase 5 Trades CSV path to compare accepted setup keys and total net. The ES review supports **--out** and a fresh output CSV path. These are offline tools. Neither strategy reads the ledger. Compare the same dates and expiry before interpreting any fill differences. A one-tick price change can still change a stop, exit time or daily lock.

## Frozen execution rules

- Signals use completed ES bars. The high runs from 18:00 ET to 08:00 London local time. The overnight range runs through 09:30 ET. The original one-hour long reservations remain in force even after early exits.
- Seven MES longs use the first eligible MES Last after the signal. The 60-minute deadline is measured from the ES signal. A completed MES minute with at least 20 points of favourable excursion activates a stop at two thirds of peak gain, rounded down to the tick. No pre-fill high is credited. If the proposed stop is already through the bid, the strategy requests a market exit. A cumulative realized core loss of at least $1,400 after fees blocks later core trades that day. It does not cap the loss on an open position.
- One optional four-MES short can enter before the first core signal when New York opens above the Asia high. AH_F requires the first decisive five-minute retest through noon to close below that high. OFF_F requires overnight width below 50 points and the 09:45 close above the 09:30 open. The managed stop and target are 48 and 72 ticks. Time out after 55 minutes. A long signal takes priority. Request a short exit and wait for confirmed flat and cleared orders before submitting the long. Never combine the two sizes.
- Chart threads exchange timestamped signals in memory inside one NinjaTrader process. The consumer only operates on MES Last events at or after the ES signal. If the MES side falls a minute behind, signals expire. A source or consumer that disconnects needs a new pair. No signal cache is replayed after a restart.
- Open drawdown uses MES Last marks and net executions within that run. Each run starts at zero. Do not add contract drawdowns together. For the complete portfolio, reconstruct peaks and declines in time order across all run folders. Neither this measure nor Playback101 models a prop firm's withdrawals, live queue priority or network latency.
