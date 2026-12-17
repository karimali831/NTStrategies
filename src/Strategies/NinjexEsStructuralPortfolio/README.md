# ES structural portfolio

**Start here for [Phase 6 long replay, the paired ES/MES settings and the 13-expiry run schedule](LONG-REPLAY.md).** Use NinjexMesStructuralPlayback on a second matching chart for variable-size MES longs and optional shorts. For ES-only comparison use the capture mode in that guide. The steps below describe the protected one-ES diagnostic.

Use `NinjexEsStructuralPortfolio` for the frozen 1.0.0 reference. It writes simulated trades and never sends orders. Use **NinjexEsStructuralPlayback** on any dated quarterly ES chart with **Playback101 only**. New instances follow the Playback dates by default. The order switch defaults to off.

**All Playback101 entries require an initial stop.** The one-ES diagnostic uses an 80-tick stop, skips wide-range signals and reserves $1,030 of session loss capacity per entry including $30 in modeled costs. The long trail locks two thirds of peak gain after a completed minute reaches +20 points. An initial stop blocks further longs for the session. The original uncapped long exists only in the order-free reference and offline comparison. See [risk settings and replay checks](LONG-REPLAY.md) for MES sizes and limitations.

## Prepare

1. Use the repository's existing NinjaScript directory link or install the six C# files in this directory together once. If using a link, move any duplicate manual copies of these classes outside NinjaTrader's Custom tree. Keep the repository copies. Do not install the tests under Custom.
2. Run the following from the repository root on Windows. These checks use synthetic data, .NET Framework and Python 3.10+ with the standard library.

```powershell
.\tests\es_structural\Check-3A.cmd
python -B -m unittest discover -s tools -p "test*structural_playback.py" -v
```

3. Compile in the NinjaScript Editor with F5. The Windows checks compile the adapter against test doubles. Only NinjaTrader can verify the actual platform APIs and fills. Fix errors before enabling it.

## Select the playback window

Leave Publish signals to MES off for the one-ES control. Use an unmerged ES contract with March, June, September or December expiry. The strategy reads the expiry from the chart. It checks the ES tick and point values, 5 Minute Last, On bar close, CME US Index Futures ETH and US Eastern platform time. Use a flat **Playback101** account with no working orders, Relay disconnected and no other strategy placing orders on that account. Leave Start behavior at Wait until flat.

1. Pull the update, disable the strategy and compile with F5. Reopen the strategy settings. The **Playback window** dropdown replaces the old Phase 3B checkbox. Check the dropdown when reusing a saved template.
2. Pick the contract and dates in Playback, rewind once and pause. Use the same [Playback data source](https://ninjatrader.com/support/helpGuides/nt8/playback.htm) as in the original test for comparisons. Historical chart preload supplies context only. Ensure the chart contains the prior US afternoon and complete overnight session.
3. Choose **PlaybackDates** for any period. This allows orders on eligible sessions while playback is running, including any extra warm-up days that you play through. The other choices filter signals to the dates below. They never switch the chart instrument. Select the listed contract to reproduce a benchmark.
4. Select **Enable Playback101 orders** and the separate **Enabled** checkbox. Check **New → NinjaScript Output** for the window, actual expiry, run directory and **Armed only on Playback101**. A shadow run writes logs without sending orders.
5. Continue without seeking, reloading or switching accounts. After 16:05 ET on the last test day, check that Playback101 is flat with no working orders. Disable the strategy **before copying the folder** so the final status is recorded. For another expiry, start a new instance on that chart.

| Playback window | Benchmark chart | Playback start at 00:00 ET | Scored sessions in 2025 | First reference signal |
|---|---|---|---|---|
| Phase3A | ES 06-25 | 31 March | 1–2 April | `20250401_1055` |
| Phase3B | ES 06-25 | 18 March | 19 March–11 April | `20250319_0935` |
| Phase3C | ES 03-25 | 27 February | 28 February–12 March | `20250228_1005` |

The keys and counts in the two preset tables belong to the original reference. Risk exclusions can change the first executed key and reduce the number of fills. For example, the 7 March prior-close signal at 10:17 ET remains blocked by the 09:50 Asia high reservation even if the earlier position closes early. In a protected preset, closed trades plus risk exclusions must reconcile to the original signal count.

**PlaybackDates** reports observed complete playback sessions and actual closed trades, including days with no signals. Historical preload stays in the reference CSVs but is excluded from this count. An interrupted session, a fault or an unmatched trade count requires review. Each preset checks its benchmark session and signal totals at shutdown. Those totals never drive entries.

## Find a run

Use the path printed at startup if your NinjaTrader user data location differs. Each enable creates a unique directory. Keep logs private and outside the repository.

| Run | Directory under NinjexData | CSVs |
|---|---|---|
| Order-free reference | `NinjexEsStructuralPortfolio\1.0.0\<chart-expiry>\<run>` | sessions, events, trades |
| Playback | `NinjexEsStructuralPlayback\<window>\<chart-expiry>\<run>` | sessions, events, trades, actions, orders, fills, native, plus rth for PlaybackDates |

For example, Phase3C on the March chart writes to `NinjexEsStructuralPlayback\3C\ES_03-25\<run>`. From the repository root in PowerShell, inspect the newest run across expiries. Add `--phase 3C` to inspect only the newest 3C run.

```powershell
$data = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'NinjaTrader 8\NinjexData'
$playback = Join-Path $data 'NinjexEsStructuralPlayback'
python -B .\tools\check_structural_playback.py $playback --inspect
```

## Compare executions

Use a separate order-free reference for the same chart expiry and dates. The original March–April ES 06-25 reference covers 3A and 3B. For 3C use ES 03-25. Replace the run names in this example. For an unrestricted run, use PlaybackDates in both places and the appropriate expiry in both paths.

```powershell
$reference = Join-Path $data 'NinjexEsStructuralPortfolio\1.0.0\ES_03-25\<reference-run>'
$run = Join-Path $playback '3C\ES_03-25\<playback-run>'
python -B .\tools\check_structural_playback.py $run --reference $reference --phase 3C
```

| Phase | Complete sessions | Signals accepted | Blocked overlaps | Original executions |
|---|---:|---:|---:|---:|
| 3A | 2 | 2 | 1 | 4 |
| 3B | 18 | 11 | 1 | 22 |
| 3C | 9 | 9 | 1 | 18 |

The checker separates stop instructions by signal, including both 11 April trades. It checks order states, timestamps and fill prices using a fixed $30 round-trip allowance. The original reference and protected orders have different exits by design. Review messages compare against the original v1 exits. Use the MES checker in the linked guide for paired runs. Keep runs with fill differences for review. Passing only verifies this simulation, with no assurance about live fills or drawdown compliance.
