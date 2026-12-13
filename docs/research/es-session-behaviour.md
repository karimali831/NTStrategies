# ES session research · structure and participation

Research only. No platform connection or order submission. This extends [the original audit](es-session-discovery-prototype.md) to a single mixed-run archive. The old portfolio's executions, P&L, entries and outcomes are never used.

## Open the results

Extract the chart ZIP before opening index.html in a browser. The viewer reads local PNGs beside it in views/. Choose a date and start with Asia. Reveal London next and record a hypothesis before looking at New York. The New York panel includes the entire RTH session and post-session event names. A date change returns to Asia. Use the separate compressed CSV package for analysis. Five-minute data is gzip compressed and streams directly through pandas.read_csv.

## Reproduce from the repository root

Use Python 3.10+ with tzdata on Windows and Pillow 10+ for the chart pack. Use a fresh output folder. The roll file selects specific runs from overnight_edge_bars_ES_03-25_20261114T234707598Z_5378a02a.zip. That mixed archive contains 13 contracts despite its filename. Do not substitute another run without changing the run IDs and rechecking the clocks, schema and price scale.

```powershell
python -m pip install tzdata pillow matplotlib
python -m unittest discover -s tools -p "test_es_*.py" -v
$archive = "$HOME\Downloads\overnight_edge_bars_ES_03-25_20261114T234707598Z_5378a02a.zip"
python tools/es_behaviour.py $archive study
python tools/es_baseline.py study
python tools/es_build_views.py $archive review/views
python tools/es_review.py study review
Start-Process review/index.html
```

Skip the last three commands for numeric research. To generate only a few charts use repeated --date YYYY-MM-DD options with es_build_views.py and open those PNGs directly. The viewer requires the full set.

## Design and limits

- tools/es_rolls_v1.csv is a research convention using the Monday of quarterly expiry week, effective from the prior evening. See [CME roll guidance](https://www.cmegroup.com/trading/equity-index/rolldates.html). No back adjustment, volume selection or filling from another contract. Coverage starts 18 September 2023 and ends 13 November 2026. March, June, September and December expiry codes refer to delivery months. December 2026 is partial. Start dates are inclusive, next start exclusive.
- The archive and selected raw sources are identified in manifest.json. Coverage checks require 264 five-minute candles from 18:00 to 16:00 ET and 390 one-minute RTH candles. Complete groups with all five minutes are reconciled for OHLCV. Data with discrepancies, missing RTH minutes, shortened days or incomplete five-minute context is quarantined. Absent weekdays are listed separately. Verify the exchange calendar before treating these as import errors. This sample conditions on full-day availability and may underrepresent disrupted or high-volatility days. It cannot certify real-time coverage or executable fills.
- Chart checkpoints are London 08:00 local (Asia proxy), 09:30 ET (London proxy), and 16:00 ET (NY). These are research windows. The London proxy ends at NY open, before London cash close. Each PNG includes full context through that time and a session detail panel. The lower pane covers the full NY session on the last image. Dashed levels outside its scale are listed but off-screen. The 5m EMA9/21, ATR14 and volume-weighted typical price reset at Globex open. VWAP is an approximation. Asia is 5m only. 15m EMA21 updates at completed quarter hours. No raw tick order is available.
- five_minute.csv.gz has completed ET and UTC timestamps. Time-of-day relative volume divides by the previous 20 accepted sessions' median at the same bar slot. Range30 and Efficiency30 use six bars. Efficiency is absolute net change divided by the sum of absolute close changes starting at the first open. PDH, PDL and PDC require the immediately preceding weekday's complete same-contract RTH. They stay blank after a gap or roll. PMH/PML here cover 18:00–09:30, which can differ from legacy premarket definitions. OR levels unlock only after 5, 15 or 30 RTH minutes.
- at_ny_open.csv is frozen at 09:30 ET. Session moves are close minus open. Rank20 is the fraction of the preceding 20 accepted values less than or equal to the current value. Baselines carry across rolls using ranges and volume, never old contract prices. Asia duration changes during UK/US DST mismatch weeks. Test this and volume changes at rollover as confounders.
- events.csv joins to features using Contract, Date and AsOfET. A drive has a 15m body of at least 60% of its high-low range. OR15Break follows the first subsequent five-minute close outside the opening range. Failed levels require a bar opening inside or on the level, a first excursion of at least a tick and a close at least a tick back inside within three bars including that bar. Events expire at 12:30 ET and may overlap. There is no independent entry for each coincident label. Frequency.csv is an opportunity audit only.
- outcomes.csv and day_labels.csv contain future information. Never feed them into a decision. Signed points, favourable and adverse excursions use the following bar open and the next 15/30/60 minutes. Day labels include first two hours, opposite London/RTH moves, drive failure (RTH closes across the open) and continuation (further net movement beyond 09:45). Low efficiency means at most 0.10, without implying unprofitability. Other patterns remain hypotheses.
- development_sessions.csv compares first two-hour NY and London ranges for Asia ranks at most 0.25, at least 0.75, and middle. development_events.csv uses pre-2026 observations and the 30m horizon. MeanAfter30USD assumes $50 per point less $30 total per trade ($5 fees and one added tick on each side). MeanExLargest removes the single largest absolute move as an influence check. The screen excludes stops, execution effects, signal conflicts, order limits and drawdown. It cannot establish portfolio profitability. 2026 is excluded from these two development summaries but appears in the raw outputs and prior research. Reserve fresh unseen data for final confirmation.
- Results for this input include 815 recorded, 770 accepted, 2,310 images, 203,280 completed 5m rows and 2,501 observations. One 7 April 2025 drive returned −303.75 signed points at 30 minutes. Investigate sensitivity to this session before attributing any edge to reversal.

## Next evaluation

Test whether opening displacement relative to expected volatility and a separately confirmed pullback or failed retest add predictive information beyond the unconditional event. Compare with an unfiltered control and a no-trade baseline. Use prior data for thresholds and check whether Asia adds value beyond trailing RTH volatility. Record all variants. Compare actual filled trades per 20 eligible sessions, inactive months, median holding time and longest dry spell on each contract. A provisional consistency check flags any contract below half the median normalised rate. Avoid forcing trades to meet a quota.

Assess net profit in every full year and rolling 12-month window against $10,000. Use one continuous equity curve across rolls. Report native and Relay-adjusted paths separately with fees, slippage and running open-equity drawdown. Require ordered tick validation on all shortlisted entries, including losses and ambiguous touches. A risk overlay must be simulated with actual follower sizing and execution before giving it credit against the $2,000 limit.
