# Phase 9 • London reversal pilot

Fixed before scoring. Restrict to common Phase 8 dates, complete windows, matching OHLCV. Fit ES 06-24 once, evaluate ES 06-25. ES 09-26 missing. The history was already inspected in Phase 8. No claim of untouched validation.

At 08:15 London fade the non-flat 15-minute move. Replicate Phase 8 costs, risk, entry and 60-minute bracket. Primary comparison is net per eligible session (zero on skips) of two fixed ridge regressions predicting net dollars, trading only when prediction is positive. Standardise using training means and population standard deviations. Penalty equals training count, intercept unpenalised. Baseline uses signed move, range, log volume, absolute last five-minute displacement divided by the 15-minute range and log final-five volume rate relative to first ten. Add log print rate ratio, log total prints, final five average print size, final five absolute displacement divided by within-minute path plus gaps between minutes (floor .25), and an indicator for high activity and stalled movement.

Direct mechanism check compares stalls (absolute last five-minute move at most one quarter of opening range) with and without rising print rate (last five minutes above first ten per minute). Show same tests for NY as a secondary control. No tuning or combining strategies. Report cost sensitivity with same decisions, removal of best net trade, time-only outcome on same entries, and paired 5-date circular block bootstrap of the incremental daily net (10,000 draws, seed 9). Intervals conditional on fitted model. One quarter cannot establish annual profitability.

Run python tools/es_london_phase9.py study archive.zip ES-tick-pilot.zip output using the Phase 8 study and original archive.

Post hoc check prompted by the pilot. Apply the identical price stall to every Phase 8 paired London date and apply the ES 06-24 baseline unchanged to all subsequent contracts. Show combined and per-contract and calendar-year outcomes. No feature or threshold changes.
