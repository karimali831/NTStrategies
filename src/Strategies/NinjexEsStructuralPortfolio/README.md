# ES structural portfolio

Use `NinjexEsStructuralPortfolio` for the frozen 1.0.0 reference. It writes simulated trades and never sends orders. The separate `NinjexEsStructuralPlayback` strategy is a two-session NinjaTrader 8 execution test for **Playback101 only**. Its order switch defaults to off.

**There is no initial stop.** A completed minute must establish at least 20 ES points of favourable movement from the fill before the first protective order can be requested. The stop locks in half the peak gain, rounded down to a whole tick. Before activation a long can remain unprotected until the one-hour deadline. The test does not enforce an account drawdown limit.

## Prepare

1. Use the repository's existing NinjaScript directory link or install the four C# files in this directory together once. If using a link, move any duplicate manual copies of these classes outside NinjaTrader's Custom tree. Keep the repository copies. Do not install the tests under Custom.
2. Run the following from the repository root on Windows. These checks use synthetic data, .NET Framework and Python 3.10+ with the standard library.

```powershell
.\tests\es_structural\Check-3A.cmd
python -B -m unittest discover -s tools -p "test_structural_playback.py" -v
```

3. Compile in the NinjaScript Editor with F5. The portable checks do not compile the NinjaTrader adapter. Fix errors before enabling it.

## Run the two-session pilot

- Use a separate Playback connection with a flat Playback101 account, no working orders, no copier and no other strategy touching that account. Use unmerged ES 06-25 Market Replay data. Set platform time to US Eastern, chart to 5 Minute Last, trading hours to CME US Index Futures ETH, calculation to On bar close and start behaviour to Wait until flat. The strategy adds its own 1-minute series.
- Start at 00:00 ET on 31 March 2025 for warm-up. Select **NinjexEsStructuralPlayback**. To test simulated orders, check **Enable Playback101 orders**, enable the strategy and confirm the Output message says it is armed. An unarmed run only writes the reference. Do not weaken the account or instrument checks to force activation.
- Run continuously through 16:05 ET on 2 April 2025. Avoid seeking, reloading or switching accounts. Only 1 and 2 April are eligible for entries. Each accepted signal requests one simulated ES at the next eligible Last update. A stop cancellation must be confirmed before a timed market exit. The original hour stays reserved even if the trade exits early.
- Confirm flat with no working orders, then disable the strategy to finalise the log. A fault, interrupted run, or missing minute invalidates the test. Stop playback and check the simulated account before starting again.

## Compare executions

The Output window prints the run directory below the NinjaTrader user data folder. Keep all private data outside the repository.

| Run | Directory under NinjexData | Files |
| --- | --- | --- |
| Reference | `NinjexEsStructuralPortfolio\1.0.0\ES_06-25\<run>` | sessions, events and trades CSVs |
| Playback | `NinjexEsStructuralPlayback\3A\ES_06-25\<run>` | The same three CSVs plus actions, orders, fills and native |

Use a previously verified order-free run covering both sessions as the reference. The two folders must be distinct. Replace each placeholder with its own run directory name.

```powershell
$data = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'NinjaTrader 8\NinjexData'
$reference = Join-Path $data 'NinjexEsStructuralPortfolio\1.0.0\ES_06-25\<reference-run>'
$run = Join-Path $data 'NinjexEsStructuralPlayback\3A\ES_06-25\<playback-run>'
python .\tools\check_structural_playback.py $run --reference $reference
```

Expect two accepted signals, one blocked overlap and four one-contract executions. The checker compares order states, timestamps and fill prices, with a fixed $30 round-trip allowance on each trade. It flags missing evidence and reports differences for review. A match checks this pilot only. It gives no assurance about live fills or the rest of the historical sample.
