# ATS-04C.1 | Reclaim quality in the relaxed candidate pool

15 December 2026. Protocol frozen before scoring. Historical research only. No orders or baseline changes.

## Objective

Test whether information known at the prior-close reclaim can select useful trades from a much larger candidate pool. The project target for a future 150k account is $15,000–$20,000 net in each complete year, no more than $5,000 continuous open-equity drawdown and useful participation in every expiry. Prop-firm selection follows the measured strategy profile.

Use the first raw reclaim from 09:35 through 15:00 ET with a complete 60-minute path, including signal bars wider than 7.5 points. This relaxes the overnight, premarket and signal-range filters. One candidate per day. A secondary cohort permits another raw reclaim at least 60 minutes later. Enter at the next minute open and hold for 60 minutes. One ES assumes $30 round trip and stress $55. Five MES use the ES path at $25 per point with $20 total cost and stress $32.50. Report continuous open drawdown without resets or cessation at breach.

## Pre-entry information

Use clock minute; signal range; body divided by range; close position in the signal range; close distance above PDC divided by signal range; consecutive minutes at or below PDC; depth of that sequence divided by ATR20; total RTH depth divided by ATR20; five- and fifteen-minute signed returns divided by ATR20; reclaim-path efficiency; overnight range divided by ATR20; overnight percentile; premarket share; overnight direction and efficiency; opening distance from PDC divided by ATR20; and number of earlier raw reclaim attempts. Clip ratios to the training 1st and 99th percentiles. All rolling inputs use prior sessions. Forward labels, excursions, ReturnBelow, MAE and MFE are forbidden predictors.

## Two predeclared selectors

1. Quality is an equal-weight score. Reward shorter and shallower below-level sequences, positive five- and fifteen-minute returns, efficient recovery, strong signal body and close, and a larger close above PDC. Convert each feature to a percentile using the training sample. Select the top 40% of training scores.
2. Ridge is logistic regression with standardisation, L2 penalty, C=0.1, no class weighting and seed 20261215. Select predicted probability at or above the 60th percentile of in-sample training predictions. This is a compact directional model, not an optimiser of dollars.

Primary evaluation is expanding walk-forward. Begin after 120 chronological candidate dates, refit every 20 candidate dates using all earlier candidates, and hold the threshold fixed until the next refit. Never score a date with a model trained on that date or later. The warmup is reported separately and excluded from performance.

Cross-expiry evaluation is diagnostic. Leave one expiry out, train and set the threshold on the other twelve, then score the held-out expiry. This includes future regimes and cannot simulate deployment. It exists to diagnose whether activity can span every contract.

## Gates and reporting

Compare relaxed, original Fixed, Quality and Ridge on the same scored dates. Compare selected trades with rejected candidates and the same-side, same-clock expiry reference. Use 10,000 circular 20-session bootstrap draws, seed 20261215. Compute the two-selector simultaneous 95% max-standardised interval for accuracy lift over the relaxed pool and clock reference. Report annual and expiry counts including zeros, accuracy at 15/30/60 minutes, net, stress, open and closed drawdown, first $5,000 touch, results without five best trades and concentration by date.

Advance a selector only if it has at least three trades in every scored expiry, a positive simultaneous lower bound against the relaxed pool, positive after-cost net in 2024 and 2025 where those years are fully scored, positive net after removing five best trades, total open drawdown no greater than $5,000 and no dependence on a single expiry for more than 35% of net. The $15,000 annual target remains a deployment requirement. Failure to meet it does not justify changing thresholds on this sample.

Use charts to inspect the largest model disagreements, false positives, false negatives and contradictions to time/depth observations. Any new pattern becomes a later frozen test. Preserve ATS-04A and ATS-04B unchanged.
