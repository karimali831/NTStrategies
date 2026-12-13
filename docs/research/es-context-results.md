# ES context trials · decision 01

**Reject both portfolios.** Neither should advance to tick replay or Relay simulation. Original 5m context and 1m execution bars from 18 Sep 2023 to 13 Nov 2026. These are hypothetical fills. See [frozen protocol](es-context-trials.md).

## Main comparison

| One ES, 5 pt stop / 10 pt target | Direct | Confirmed |
|---|---:|---:|
| Entries | 1,586 | 837 |
| Gross | −$2,875 | $7,637.50 |
| At $30 round trip | −$50,455 | −$17,472.50 |
| Continuous open-equity DD at $30 | $55,062.50 | $20,700 |
| At $55 round trip | −$90,105 | −$38,397.50 |
| 2024 net | −$20,167.50 | −$2,532.50 |
| 2025 net | −$15,487.50 | $2,145 |
| Best rolling 12 complete months net | −$7,667.50 | $4,390 |
| Months without entries, excluding partial endpoints | 0 | 0 |

The confirmed rules generated 19.66–24.33 entries per 20 eligible days across 13 contracts. That meets the frequency objective. At $9.12 gross per trade, the simulated advantage before costs was too small. Even with zero fees and zero additional slippage, the confirmed policy earned $5,537.50 in 2024 and $9,975 in 2025, and continuous drawdown was $13,575. It first touched the $2,000 limit under the $30 model on 16 October 2023. Later trades describe the strategy after a hypothetical breach.

ES 09-26 lost $11,840 after costs. Removing that entire contract leaves −$5,632.50 and $10,885 drawdown. ES 06-24, 06-25 and 09-26 matched separate exports for all 189 eligible days (73,710 RTH minutes). This is an internal repeatability check. Both exports could share underlying market-data errors.

No ambiguous exit minutes were recorded for the main confirmed portfolio. Even optimistic sequencing for the direct portfolio lost $47,175. The neighbouring 4/8 and 6/12 confirmed portfolios each lost more than $21,000. London confirmation only fired nine times. Its relative improvement mostly reflects avoiding trades. Treat the five paired intervals as exploratory because weeks need not be independent. The models have different participation and therefore different exposure.

## Range forecasting

The quarterly expanding test covered 453 sessions. Mean absolute error in ES points for the 09:30–11:30 range follows.

| Test dates | Median first 2h | Recent RTH | Add Asia | Add London too |
|---|---:|---:|---:|---:|
| 2025 | 17.85 | 17.76 | 16.65 | 14.76 |
| 2026 through Nov 13 | 15.54 | 15.45 | 15.44 | 15.26 |
| Pooled | 16.77 | 16.68 | 16.09 | 14.99 |

The improvement over recent RTH alone shrank from about 3.00 points in 2025 to 0.19 in 2026. Do not use this forecast to decide direction or to increase exposure. Full-day completeness is a retrospective eligibility filter. Future data was excluded from fitted coefficients and entry decisions, but the availability sample omits disrupted and short sessions.

## Reproduce

Requires Python 3.10+, NumPy and tzdata on Windows. Extract ES-Session-Data.zip. Provide the original mixed-run archive whose SHA-256 is pinned in study/manifest.json. From repository root, with file paths set in the shell, run:

```powershell
python -m pip install numpy matplotlib tzdata
python -m unittest discover -s tools -p "test_es_*.py"
python tools/es_context_trials.py study $archive results
python tools/es_context_checks.py study $archive results $run0624 $run0625 $run0926
```

Use an empty new results path. Omit the three trailing paths to skip the optional rerun comparison. The original run IDs and source hashes are in the dated dataset. The original three comparison ZIPs are ES_06-24_20261205T101836521Z_32e1ef48.zip, ES_06-25_20261206T221329799Z_f0c4a914.zip and ES_09-26_20261209T163317702Z_11b45602.zip.

- trials.csv covers 37 rows including controls. The adjacent brackets test sensitivity. periods.csv and contracts.csv reset drawdown by group. rolling.csv omits incomplete endpoint months. The 2023 and 2026 calendar periods are partial.
- signals.csv covers every day, family and variant including abstentions. executions.csv contains separate simulations. Never sum across trials. Start and End are minutes from 09:30 ET (entry bar start and exit bar end). Price excursions are in dollars. WithinDD allows the highest plausible price before the low within a minute. For shorts, signs reverse. Stops at adverse opening gaps use the open, target gaps fill at target. An exact target touch without penetration can contribute to the equity peak. Fees apply at exit. Daily win/loss caps use gross direction. Confirmations expire at 12:30. A rejected first trigger never becomes a later attempt.
- equity.csv tracks the two primary portfolios. costs.csv separates fee scenarios. influence.csv removes one contract at a time for diagnosis. reruns.csv compares OHLCV to later archived runs. paired.csv contains 20,000 paired bootstrap resamples of whole weeks, including weeks with no trades by a given family. forecasts.csv and forecast_mae.csv contain chronological predictions and errors.

## Next research decision

Retire these entry and exit combinations. Test whether an observable structural invalidation and a realistic nearby opposing level leave enough room for a trade before evaluating the entry trigger. Use a fixed risk ceiling and chronological comparison with a time-matched control. Measure favourable versus adverse first passage and occupancy at conservative costs, preserving excluded days and contract rates. Freeze that test separately. Only use new tick data to resolve candidates that survive the minute screen. No funded deployment is indicated.
