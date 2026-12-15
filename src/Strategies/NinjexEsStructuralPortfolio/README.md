# ES structural portfolio

Use `NinjexEsStructuralPortfolio` for the frozen 1.0.0 reference. It writes simulated trades and never sends orders. The separate `NinjexEsStructuralPlayback` strategy runs one of two fixed NinjaTrader 8 execution tests for **Playback101 only**. Its order switch defaults to off.

**There is no initial stop.** A completed minute must establish at least 20 ES points of favourable movement from the fill before the first protective order can be requested. The stop locks in half the peak gain, rounded down to a whole tick. Before activation a long can remain unprotected until the one-hour deadline. The test does not enforce an account drawdown limit.

## Prepare

1. Use the repository's existing NinjaScript directory link or install the four C# files in this directory together once. If using a link, move any duplicate manual copies of these classes outside NinjaTrader's Custom tree. Keep the repository copies. Do not install the tests under Custom.
2. Run the following from the repository root on Windows. These checks use synthetic data, .NET Framework and Python 3.10+ with the standard library.

```powershell
.\tests\es_structural\Check-3A.cmd
python -B -m unittest discover -s tools -p "test_structural_playback.py" -v
```

3. Compile in the NinjaScript Editor with F5. The Windows checks compile the adapter against test doubles. Only NinjaTrader can verify the actual platform APIs and fills. Fix errors before enabling it.

## Select the playback window

Use a separate Playback connection with a flat **Playback101** account, no working orders, Relay disconnected and no other strategy on that account. Use **ES 06-25** unmerged, 5 Minute Last, US Eastern platform time, CME US Index Futures ETH, On bar close and Wait until flat. Use the same Playback data source as your original pilot. Historical tick data works with the [Playback connection](https://ninjatrader.com/support/helpGuides/nt8/playback.htm). Historical chart processing alone produces no native fills. Bid/ask prices can be simulated in Historical mode.

| Phase | Phase 3B checkbox | Start Playback at 00:00 ET for warm-up | Scored US sessions | Stop after |
|---|---|---|---|---|
| 3A pilot | Off (default) | 31 March 2025 | 1–2 April | 2 April at 16:05 ET |
| 3B extended | On | 18 March 2025 | 19 March–11 April | 11 April at 16:05 ET |

1. Pull the updated repository and compile with F5 while strategies are disabled. Set the Playback dates and rewind once, then pause. Use the ES 06-25 chart only. Disable the ES 12-26 instance. A current build shows **Phase 3B (19 Mar - 11 Apr 2025)** under **Playback test**.
2. Choose **NinjexEsStructuralPlayback**. For 3B tick **Phase 3B (19 Mar - 11 Apr 2025)** and **Enable Playback101 orders**, then tick the separate **Enabled** checkbox. The Playback date controls alone cannot change the strategy window. Both strategy options default to off.
3. Open **New → NinjaScript Output**. Before a long run, look for the selected phase and new folder path, then **3B | Armed only on Playback101**. All seven CSV headers should exist now. If these are missing, or the message says **Shadow only** or **NOT STARTED**, pause and check Output and the Control Center Log. The 18 March afternoon and overnight session must load for the first signal.
4. Start Playback. The first 3B reference signal is **19 March at 09:35 ET**. Look for **First Playback101 fill | 20250319_0935** and a Buy in fills.csv. The first reference exit is at 10:35 ET. Stop and check the logs if the first entry is missing. The reference is a diagnostic, never a source of orders.
5. Continue without seeking, reloading or switching accounts. When past the final 16:05 ET checkpoint, verify flat with no working orders and disable the strategy to close the files. A successful 3B run ends with **Finished | 18/18 complete sessions | 11/11 simulated trades**. A fault, interruption, partial session or missing fill invalidates the comparison. Keep the entire run.

## Find a run

Use the path printed at startup if your NinjaTrader user data location differs. Each enable creates a unique directory. Keep logs private and outside the repository.

| Run | Directory under NinjexData | CSVs |
|---|---|---|
| Order-free reference | `NinjexEsStructuralPortfolio\1.0.0\ES_06-25\<run>` | sessions, events, trades |
| Playback | `NinjexEsStructuralPlayback\3A\ES_06-25\<run>` or `NinjexEsStructuralPlayback\3B\ES_06-25\<run>` | sessions, events, trades, actions, orders, fills, native |

From the repository root in PowerShell, inspect the latest run across both phases without modifying it. Check that the printed run timestamp is new. Older versions always wrote to 3A, even if the Playback dates were wider. Their virtual trade log can span the longer period, but simulated executions outside the two pilot dates cannot be recovered from it.

```powershell
$data = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'NinjaTrader 8\NinjexData'
$playback = Join-Path $data 'NinjexEsStructuralPlayback'
python -B .\tools\check_structural_playback.py $playback --inspect
```

## Compare executions

Use the separate order-free reference covering the same dates. The original verified 19 March–11 April reference works for both windows. Replace each placeholder with its own directory name. For the pilot use 3A in both places.

```powershell
$reference = Join-Path $data 'NinjexEsStructuralPortfolio\1.0.0\ES_06-25\<reference-run>'
$run = Join-Path $playback '3B\ES_06-25\<playback-run>'
python -B .\tools\check_structural_playback.py $run --reference $reference --phase 3B
```

| Phase | Complete sessions | Signals accepted | Blocked overlaps | One-contract executions |
|---|---:|---:|---:|---:|
| 3A | 2 | 2 | 1 | 4 |
| 3B | 18 | 11 | 1 | 22 |

The checker separates stop instructions by signal, including both 11 April trades. It checks order states, timestamps and fill prices using a fixed $30 round-trip allowance. Keep runs with fill differences for review. Passing only verifies this simulation, with no assurance about live fills or drawdown compliance.
