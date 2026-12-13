# Phase 7 decision · ES directional behaviour

**Reject the directional portfolios.** No tick replay or Relay testing is warranted. The target is at least $10,000 after costs in each full year and rolling year, approximately $2,000 maximum continuous open-equity drawdown and consistent activity. This study evaluates a fixed model family on previously explored history. It does not establish that ES cannot be traded profitably.

## Market data and evaluation

The selected 13 contracts cover 18 Sep 2023 through 13 Nov 2026. Of 770 previously accepted days, 765 passed London minute QA and all 770 passed NY. Six absent or invalid minutes across 26–27 Dec 2023, 11 Jul and 24 Oct 2024, and 25 Aug 2025 excluded those five London sessions only. The 594,930 minutes in accepted regional blocks reconciled in complete groups to 5m OHLCV. This is an internal consistency check. The sample excludes disrupted and shortened sessions.

35,320 timestamps at 15-minute spacing yielded 176,600 overlapping boundary races. At 8 points, 10,942 reached the upper boundary first, 11,433 the lower first, 38 touched both in an unresolved minute and 12,907 reached neither before expiry. Every forecast is based on a completed bar. London observations use Asia levels, NY observations use premarket levels. A London open timestamp is 08:00 UK, including DST divergence. Position is zero within the reference range, positive above and negative below. Missing 20-slot ranks are excluded from fitting.

Training starts in 2023. The first five contracts supply training history only. Scoring spans 453 eligible dates in eight contracts from January 2025 to 13 November 2026, including a partial first scored contract. Eight expanding quarterly fits per width exclude the last eligible date before the quarter. This provides only one complete calendar year for forecast evaluation. The thresholds are planning assumptions for 250 trades/year and binary fills. Actual trading includes time exits.

## Forecasts

| Points each side | Resolved decisions | Logistic accuracy | Brier loss | Confidence cutoff | Portfolio entries | Net USD | DD USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2 | 19,517 | 50.63% | 0.25071 | 85.00% | 0 | 0 | 0 |
| 4 | 19,734 | 50.43% | 0.25068 | 67.50% | 0 | 0 | 0 |
| 6 | 17,504 | 49.66% | 0.25110 | 61.67% | 27 | 1,215 | 1,225 |
| 8 | 14,852 | 50.55% | 0.25130 | 58.75% | 540 | −17,825 | 21,612.50 |
| 10 | 12,479 | 51.04% | 0.25175 | 57.00% | 954 | −29,545 | 33,667.50 |

All five logistic Brier losses were worse than a 50% prediction (0.25, smaller is better). Among 20,818 eight-point decisions, 1,400 cleared the threshold. Just 759 of these resolved unambiguously. Mean confidence on those 759 was 60.73%, with 53.10% accuracy. Observations overlap. They are not the executed subset. The simpler window-and-direction frequency rule never cleared 58.75%.

The pooled eight-point simulation had 143 targets, 143 stops and 254 time exits. The time exits lost $1,625 gross, the bracket outcomes cancelled, and costs were $16,200. The first simulated drawdown breach was 15 Jan 2025. Later results are diagnostic. Net was −$14,777.50 for 2025 and −$3,047.50 for partial 2026. Even its best rolling 12 complete months lost $4,572.50. The four-week block interval for total net was approximately −$32,575 to −$3,722. This historical resampling leaves model fits fixed and does not project live risk.

Activity ranged from 5.37 to 38.06 entries per 20 eligible sessions. The six-point diagnostic earned $1,215 across 27 trades in 20 active days, with eight idle full months. ES 06-25 supplied $1,072.50. Removing it leaves $142.50. Its best rolling year earned $915. Do not promote a low-sample sensitivity result.

## Timing and post hoc diagnostics

The upper-first fraction on resolved eight-point races was 49.63% at London open, 47.09% in later London, 50.40% at NY open, 48.99% in later NY, 48.19% at midday and 49.73% in the afternoon. None of the 60 unconditional combinations of window, width and direction had positive net per opportunity at $30. First touches differ from fills because targets require one tick of penetration.

| Region traded independently | Logistic entries | Net USD | DD USD | Direct dollar model entries | Net USD | DD USD |
|---|---:|---:|---:|---:|---:|---:|
| London | 452 | −7,197.50 | 10,735 | 11 | 445 | 985 |
| NY | 166 | −17,392.50 | 19,272.50 | 9 | −670 | 1,257.50 |
| Pooled | 540 | −17,825 | 21,612.50 | 20 | −225 | 1,660 |

Regional schedules have independent caps and cannot be added together. London logistic gross was $6,362.50, or $14.08 per trade. The direct dollar model learned from all training outcomes including time exits. Its low activity rules it out.

An additional exploratory screen examined eight-point trades by one state variable at a time. Of 240 direction/window/state combinations, 230 had at least 100 observations in each of 2024, 2025 and partial 2026. None was net positive in all three periods. Only one had a positive pooled average over the entire archive. Shorting below the premarket low from 10:30 to noon ET averaged $3.87 per opportunity, including −$29.74 in 2026. The screen is descriptive, includes overlapping entries and was not a preselected trading rule.

## Decision and next research question

Stop tuning these five-minute directional rules. Before collecting more data, check whether any physically achievable cost budget survives a predeclared event study on a genuinely different data source. With current results, neither a full replay nor a new funded strategy is justified. A future pilot could examine trade intensity and bid/ask imbalance around first level interactions using existing timestamped trades and quotes if available. Require credible execution costs and a locked forward sample before expansion. No claim of order flow can be made from OHLCV or Last prices alone.

## Reproduce

Use the extracted ES-Session-Data.zip study directory and original mixed-run archive with the checksum recorded in study/manifest.json. Python 3.10+ and timezone data are required.

```powershell
python -m pip install numpy pandas scikit-learn threadpoolctl matplotlib tzdata
python -m unittest discover -s tools -p "test_es_*.py"
$archive = "$HOME\Downloads\overnight_edge_bars_ES_03-25_20261114T234707598Z_5378a02a.zip"
python tools/es_directional_run.py study $archive phase7
python tools/es_directional_check.py study $archive phase7
python tools/es_directional_states.py study $archive phase7
```

Use a fresh output path. audit.csv covers both regions. features.csv.gz has only as-of inputs. ID joins to outcomes.csv.gz and predictions.csv.gz. Minute, Start and End are minutes after midnight ET. Delay is in minutes. UpRate and accuracy condition on unambiguous races. State tables are marginal. controls.csv evaluates overlapping unconditional entries. folds.csv lists chronological cutoffs. scores.csv has overall, quarter and window rows. calibration.csv groups predicted confidence. portfolios.csv includes stress ($55), light ($17.50), primary ($30), continuous DD, rolling and target-first sensitivities. trades.csv contains independent policies. Do not sum them. contracts.csv, years.csv and rolling.csv reset drawdown per subset. followup.csv, followup_trades.csv and dollar_predictions.csv.gz cover the extra diagnostic. state_economics.csv includes the later marginal screen. Source hashes for the main run are in sha256.json.
