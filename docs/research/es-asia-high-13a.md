# NinjexEsAsiaHigh 1.0.0 • Phase 13A

A read-only NinjaTrader 8 strategy. No account orders, ATM, copier, or native execution reports. Both modes produce hypothetical observations. No stops or targets. This is an instrument for checking the frozen research rule in es-asia-high-v1.md. Do not use it as a funded strategy.

## Install and check

Use the research/es-asia-high-13a branch in the existing NTStrategies checkout with the Strategies directory linked into NinjaTrader. Alternatively copy only the two C# files in src/Strategies/NinjexEsAsiaHigh into a new NinjexEsAsiaHigh directory below bin/Custom/Strategies. Use one installation only. Never copy tests into NinjaTrader. Compile in the NinjaScript Editor.

Use a specific ES expiry, 5 Minute Last, CME US Index Futures ETH, platform timezone Eastern, On bar close. Use unmerged original contract prices. The strategy adds a one-minute series. No tick replay required. Use a simulation account for the platform check. Load the prior evening and data through at least 16:01 ET. If the source has no tick after the final bar it may remain unclosed. Use historical/replay ranges covering the desired dates. Inspect the NinjaScript Output window for the run directory.

Research mode is the default. Enable **Include virtual simulation** to add a separate simulation.csv. Illustrative virtual fills buy one tick above the entry minute open and sell one tick below the following open after the 60th minute, with $5 total fees. Entry and exit times refer to the opens, known to this logger when the corresponding minute closes. The simulation does not use Sim101 orders. If the next open is unavailable the simulation is skipped and flagged. No slippage is double-counted. The reference always uses raw prices and $30 total costs. The Trades tab will remain empty.

With **Show chart markers** enabled, blue dashes show the fixed high, orange dots the probe, green arrows the entry and red arrows the exit. The entry arrow uses the end stamp of the five-minute candle containing the fill. For a 09:35 entry this is 09:40. Refer to the logs for exact effective times.

## Short platform test

Load ES 06-25 from the prior evening through 16:01 ET on 19 March 2025. This date deliberately tests the US/UK daylight saving mismatch. The high freezes at 04:00 ET at 5689.50. The US open is 5687.75. The 09:35 signal closes below the high. Buy reference at 5685.75, exit at 10:35 for 5706.00, gross $1,012.50 and net $982.50. MFE $1,400, MAE $500, within-trade drawdown $662.50. On 7 April the high freezes at 03:00 ET. That 10:00 trade earned $5,120 while drawing down $14,962.50 intratrade.

## Output and reconciliation

Under the NinjaTrader user data folder look for NinjexData/NinjexEsAsiaHigh/1.0.0/ES_06-25 and the timestamped run. Data is chronological through historical and realtime callbacks. Each new instance has an independent directory and equity history. Restarting mid-session needs the full prior history. Never combine overlapping runs.

- sessions.csv finalises at 16:00 ET. The engine requires continuous 5m bars from the prior 18:05 ET through London open and 1m bars afterwards. Invalid sessions are excluded from run totals. Partial starts or stops, holidays, duplicates and missing bars can produce invalid sessions. This check is stricter than relying on the printed signal. Intraday entries, chart drawings, simulations and paths remain provisional until Status is Trade.
- events.csv lists the frozen level, probe, entry, exit and issues. Minute fields use minutes since Eastern midnight.
- path.csv contains 60 one-minute rows per complete trade, open P&L at close, cumulative MFE and positive MAE and conservative drawdown in USD. Both extremes in a minute are treated as favourable first. Low in sessions.csv is signed.
- simulation.csv is optional. Check sessions.csv first. For an exit at 16:00 the virtual next open needs the bar ending 16:01.
- RunNet and RunDD are local to each run. For the full baseline, combine by the exact 765 eligible trading dates, not every day available on the chart. The reference's additional archive checks cannot be inferred from live prices.

With pandas installed, use the extracted reference directory containing calendar.csv and baseline_v1.csv. From the repo run:

```powershell
python tools/es_asia_reconcile.py C:\ES13A "C:\path\to\sessions.csv" --contract "ES 06-25" --start 2025-03-19 --end 2025-03-19
```

Use your own run path. The script writes differences.csv and returns nonzero on any difference. Extra dates outside the common calendar are labelled separately. Both start and end are inclusive. For multi-run validation give non-overlapping sessions.csv files as additional positional arguments. No automatic changes are made to the source logs.

## Portable replay

Using Phase 12 inputs, a C# compiler and Mono, reproduce in a scratch output folder from the repository root. Set the archive path to the pinned original bars ZIP.

```sh
python tools/es_asia_fixture.py study "$archive" reference/calendar.csv stream.csv
mcs -out:replay.exe src/Strategies/NinjexEsAsiaHigh/AsiaHighEngine.cs tests/es_asia_high/Replay.cs
mono replay.exe stream.csv > sessions.csv
python tools/es_asia_reconcile.py reference sessions.csv
```

The harness runs the actual engine without the NinjaTrader host. The comparison covers dates, status, Asia and opening levels, direction context, effective times, fills, gross, net, path extrema, drawdown and exit reason. The frozen baseline is untouched. Native compilation, actual platform feed and rendering still require a NinjaTrader installation.
