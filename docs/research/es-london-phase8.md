# Phase 8 · Matched ES opening study

Design recorded before calculating Phase 8 returns. All dates have been used for earlier research. These are exploratory comparisons. No tuning or holdout claim.

Use the Phase 7 validated minute tape on dates with both sessions accepted. Compare 08:00 London local and 09:30 New York local, first two hours each. Report range and volume. Test four standalone policies, one ES, one opportunity each. Follow or fade the first 15 minutes (close versus open, skip flat), or follow or fade the first subsequent 5-minute close strictly beyond that initial high or low through minute 60 inclusive. Enter at next minute open. No overlapping policies combined.

Reuse Phase 5 race and metrics. Four-point stop, eight-point target with one tick penetration, gap stop at open, time out after 60 minutes. Stop first for ambiguous minutes with target-first sensitivity. Continuous intraday equity including adverse open swings and conservative within-minute ordering, costs at exit. Charge $30 round trip ($5 assumed fees and two ticks total), stress $17.50 and $55. No copier adjustments. Check $10k in each full calendar year, $2k drawdown across the sample and trade rates per contract. Show partial years separately.

Compare dollars per matched date including zeroes. Use 10,000 paired circular moving block resamples of 20 trading dates, seed 8, percentile 95% intervals for each session and London less NY. Descriptive only, no multiple testing adjustment.

Audit available Last prints separately for quote provenance, activity, size, movement and agreement with minute data. Tick pilot only establishes feasibility. Avoid inferring aggressor from unverified quotes.

## Running the portable pilot

Save tools/es_london_ticks.py on its own in C:\DatabentoTest. Use the existing conversion environment in PowerShell.

```powershell
cd C:\DatabentoTest
.\.venv\Scripts\python.exe -m pip install numpy pandas tzdata
.\.venv\Scripts\python.exe .\es_london_ticks.py .\output_all
```

Default input is one UTC text file per contract named ES 06-24.Last.txt, ES 06-25.Last.txt and ES 09-26.Last.txt, with timestamp, Last, optional bid and ask, then quantity separated by semicolons. Use seven fractional digits, as in the existing converter. The script filters to roll windows and creates ES-tick-pilot.zip without overwriting it. Check tick_audit.csv for missing contracts. A missing calendar day is detectable only by reconciliation against coverage.csv. Do not combine overlapping exports. Use --samples only for a separate folder of small samples. The script has no trading or network functions. The older AI Market v11 parser reads field three as volume, so avoid it on these five-column exports.

## Reproduce the comparison

Install the dependencies in the session discovery workflow. Use Phase 4 session data as study, and the original bars ZIP pinned by its manifest. Optionally extract pilot CSVs into phase8 before running.

```powershell
python -m unittest discover -s tools -p "test_es_*.py"
python tools/es_london.py study $archive phase8
```

MinuteET, Start and End are minute offsets from midnight in New York. Start is inclusive and End exclusive. Side +1 means long. In trades.csv the FixedHour fields and diagnostics.csv and hour_segments.csv describe an exploratory post hoc control that removes both barriers and holds for 60 minutes. Net and the unprefixed trade path columns refer to the primary rule. All risk and returns in USD. Segment drawdowns reset per row, summary drawdown runs continuously. Tick minute path sums absolute consecutive price changes inside each minute only. UniqueTimes counts distinct timestamps, which can include multiple prints per timestamp. No inference about order identity or aggressor.
