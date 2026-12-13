# ES context trials · batch 01

Frozen before the new minute simulations. The archive has already been explored. This is retrospective discrimination, with no genuinely blind period. Do not tune this batch after seeing its outcome.

## Question

Does a specific observable confirmation improve on acting immediately? Can any simple version earn $10,000 in each complete calendar year, keep continuous open-equity drawdown under $2,000 and maintain activity across contracts? A marginal drawdown miss can remain exploratory but requires an explicit protection simulation. No assumption of follower protection. No live deployment.

## Fixed hypotheses

Use only the 770 eligible sessions in the v1 dataset and completed NY five-minute closes through 12:30 ET. Search once per family per day. Compare the first trigger with its stricter version on the same days (zero return when absent) and report per-trade results separately. Conditions must be known by the signal close. No parameter optimisation.

1. Drive. First 15m body covers at least 60% of its range. Follow its direction. Confirmation requires a retracement into the 25–60% band of the initial body by wick, followed by a directional close through the previous candle extreme by 10:45. Cancel on deeper pullback. No same-bar confirmation.
2. Failed premarket extreme. First v1 failed PMH or PML (18:00–09:30 ET). Fade. Strict variant requires close beyond the rejection candle's opposite extreme within three more bars without a new extreme through its wick. Skip two-sided ties.
3. Opening range. Follow the first close beyond OR15. Strict variant requires premarket range rank at most 0.25 over prior 20 accepted sessions and two consecutive closes beyond the same level.
4. London failure. First v1 failed London high/low. Fade. Strict variant requires the corresponding failed Asia sweep by London and a NY close on the fade side of Globex VWAP.
5. Trend. First EMA21 touch and directional close back on trend side with EMA9/21 alignment and aligned completed 15m EMA21 slope. Strict variant requires a second such touch in the same direction separated by at least one full bar entirely clear of EMA21 on the trend side. Reset on loss of alignment.

Include an unconditional 09:45 long control and cash. Simulate both the baseline and confirmed pools. Prioritise the numbered order on ties. Skip conflicting positions, allow at most three trades, stop after two winners or two losers per day. One ES. No reliance on legacy trades.

## Measurement

Next minute open, stop 5 points and target 10, maximum hold 60 minutes, time exit at final bar close. Check neighbouring 4/8 and 6/12 brackets for sensitivity only. Sell stops fill at the worse of open and stop, buy stops symmetrically. Target needs one tick penetration. Stop first on ambiguous minutes. Report alternative target-first result for same-minute ambiguity. Charge $30 per trade ($5 plus one tick each way) and stress at $55. Measure conservative continuous peak-to-trough drawdown from zero using minute extremes constrained by exits, including favourable moves before adverse moves, with full cost charged at exit. Minute bars cannot determine fill order, spread or the exact high-water mark. Keep time-ordered trades after a breach for diagnosis only.

Report 2023–24, 2025 and 2026 separately. Evaluate calendar years, rolling 12-month windows, all 13 contract rates per 20 accepted sessions and inactive months. Flag any contract below half the median rate. Report individual strategy results for diagnosis. Only the two pooled policies at 5/10 are primary portfolio tests. Require positive stress expectancy and positive later splits. Use simultaneous paired whole-week bootstrap intervals across five confirmation comparisons. Investigate only stable, adequately sampled results before tick validation.

## Separate range forecast

Does Asia add predictive information about the first two NY hours beyond recent volatility? Predict range in points from rolling prior 20-day median RTH range, then add current Asia range, then London range. Compare with a plain trailing 20-day median first-two-hour forecast. Fit linear regression on expanding prior history, leave one session out before each test period, refit quarterly through 2025–26. Report mean absolute error for every quarter and pooled. This is a volatility test only.
