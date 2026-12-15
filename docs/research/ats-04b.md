# ATS-04B | Overnight volatility and reclaim structure

15 December 2026. Frozen before scoring. Existing history already explored. No live changes.

Question — Can a relative range admit more distinct ES trading days, particularly in quiet expiries, with a credible advantage over buying unconditionally? Compare on common dates only. Keep ATS-04A end stamps, PDC, 09:35–15:00 ET crossings, maximum 7.5 point signal range, first eligible per day, long at next minute open. No portfolio gates. Time exit at minute 60, one ES and $30 round-trip, stress $55. Secondary five MES on ES tape ($20, stress $32.50). No threshold optimisation, stop changes or ML.

Use prior 20 valid ATS-04A sessions only. Carry point ranges across rolls but never price levels. ATR20 here is the simple average of RTH true ranges relative to each day's own prior reference. Overnight rank is fraction of 20 preceding widths less than or equal to today's. Ignore first 20 valid sessions in all comparisons. Rebuild windows for the stricter calendar.

* Fixed uses original ON >=50, PM >=35 through 10:30.
* Rank (primary) requires rank >=70%, chosen to approximate the historical share of wide sessions. Through 10:30 require PM/ON >=0.70, preserving the ratio of the old cutoffs.
* Median requires ON >=1.5 times trailing median. ATR requires ON >=0.8 times ATR20. Both use the same early ratio.
* RankFixedPM isolates changing overnight width only. ShareOnly isolates replacing the early PM rule only, keeping ON >=50.

First entries are primary. Compare each adaptive variant and the incremental days it admits that Fixed never trades, controlling jointly for ten comparisons. Report 95% simultaneous max standardised absolute deviation intervals for accuracy lift against a same-clock, same-expiry unconditional long, using 10,000 joint circular 20-session block replicates, seed 20261215. Recompute clock benchmarks in each draw. Report if a cohort lacks support. Report days lost, shared dates and changes in entry time separately.

Require more distinct days, activity in all 13 expiries, positive adjusted lower bounds for the rule and incremental dates, positive after-cost incremental net and positive strategy net in both full years and without top five trades to advance. Separately assess $10k per complete year, ~$2k continuous open drawdown and trade concentration. Report secondary repeat entries at least 60 minutes apart. No combining studies.

Visual review includes all eligible or rejected raw crosses with an hour available. Separate preceding range, overnight direction and efficiency, distance below PDC, time below, candle strength, first return below PDC after entry, excursions and repeat attempts. Pair fixed first entries with rejected dates of same expiry nearest in clock time within 30 minutes, then nearest relative overnight width, then earlier date. No outcome matching. Compare large adverse paths and wins descriptively only. Any pattern found after scoring needs new testing.
