# ATS-04C.1 | Relaxed frequency and reclaim quality

15 December 2026. ES historical research only. No platform or strategy changes.

**Decision — stop relaxing the PDC filter on this sample.** The larger candidate pool produced trades in every contract, but neither predeclared quality selector recovered the original expectancy walk-forward. Preserve the original fixed PDC reclaim and its non-overlapping re-entry benchmark. Choose a prop account after the final strategy and sizing path are established.

## The account objective

The $18,920 five-MES result quoted from ATS-04B covered the historical sample, not one year. It is inadequate as the economic case for a 150k account. The working target is now $15,000–$20,000 net in each complete year, no more than $5,000 continuous open-equity drawdown and useful activity across expiries. Payout eligibility still depends on the chosen firm's current rules. This study evaluates strategy economics rather than firm eligibility.

## What was relaxed

Take the first raw one-minute close back above the previous-day close from 09:35 through 15:00 ET with a complete 60-minute path. Remove the fixed 50-point overnight requirement, early 35-point premarket requirement and 7.5-point signal-bar cap. The candidate enters long at the next minute open and exits at the 60th minute close. This creates 373 candidate days across all 13 expiries after the ATS-04B rolling-history warmup, compared with 75 Fixed days on the same full sample.

Two selectors were frozen before scoring. Quality was an equal-weight rank of eight intuitive reclaim measurements. Ridge was regularised logistic regression on 18 pre-entry measurements. Both selected approximately the top 40% of training observations. Walk-forward began after 120 candidate dates, refit every 20 candidate dates and used only earlier candidates. The scored period ran from 30 September 2024 through 12 November 2026 and contained nine expiries. The first four expiries supplied warmup and therefore cannot count toward causal activity. A separate leave-one-expiry-out diagnostic scored all 13 but includes future regimes.

## Walk-forward results

One ES is $50 per point with $30 assumed round trip. Five MES use the ES path at $25 per point and $20 total cost. Open drawdown includes unrealised price movement with favourable-before-adverse minute ordering and continues through breaches. No Relay protection or reset is applied.

| First event per day | Trades | Direction correct | ES net | ES open DD | ES without best five | 5 MES net | 5 MES DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Relaxed | 253 | 56.9% | $17,760 | $16,852.50 | $4,172.50 | $7,615 | $8,878.75 |
| Original Fixed | 70 | 67.1% | $24,337.50 | $8,875 | $8,287.50 | $11,818.75 | $4,462.50 |
| Quality | 107 | 57.0% | $2,065 | $15,300 | −$8,447.50 | $497.50 | $7,900 |
| Ridge | 101 | 55.4% | −$6,455 | $14,962.50 | −$14,692.50 | −$3,732.50 | $7,505 |

Quality exceeded the relaxed directional rate by 0.09 percentage points. Its simultaneous 95% interval was −8.28 to +8.47 points. Against same-expiry, same-clock longs it was +3.96 points with interval −6.20 to +14.11. Ridge was worse. All intervals include zero. Ten thousand circular 20-session resamples preserved no-signal dates and the fixed walk-forward decisions. They do not retrain the model in each draw and cannot account for the earlier research history.

Allowing another selected raw reclaim at least 60 minutes later increased quantity without solving quality.

| Repeat-inclusive cohort | Trades | Days | ES net | ES open DD | ES without best five |
|---|---:|---:|---:|---:|---:|
| Relaxed | 443 | 253 | $35,710 | $17,505 | $19,010 |
| Original Fixed | 105 | 70 | $39,625 | $6,585 | $23,575 |
| Quality | 303 | 203 | $8,797.50 | $15,472.50 | −$6,602.50 |
| Ridge | 288 | 178 | $6,235 | $18,702.50 | −$6,277.50 |

## Annual target and the 150k account

The scored 2024 period is partial. 2025 is the only complete scored year. 2026 is partial.

| Fixed re-entry | 2024 partial | 2025 full | 2026 partial |
|---|---:|---:|---:|
| Trades | 6 | 54 | 45 |
| One ES net | $5,970 | $19,767.50 | $13,887.50 |
| One ES open DD | $2,162.50 | $6,585 | $5,582.50 |
| Five MES net | $2,955 | $9,613.75 | $6,718.75 |
| Five MES open DD | $1,081.25 | $3,327.50 | $2,811.25 |

This confirms the present gap. One ES approached the annual income target but breached the proposed $5,000 allowance. Five MES fit inside $5,000 historically but missed the $15,000–$20,000 income target. It is premature to select the prop firm. Risk engineering must operate on this preserved Fixed benchmark and cannot rely on the relaxed entries.

Fixed re-entry net was positive in all nine scored expiries. ES 12-25 contributed 30.7% of total net, below the frozen 35% concentration cap. Activity remained only two to 23 trades per expiry and the warmup prevents a causal claim about the first four contracts.

## Why intuitive reclaim quality failed

The earlier short-and-shallow observation was conditional on the original high-volatility setup. It did not generalise to the relaxed universe.

| Walk-forward relaxed pool median | Eventual winner | Other outcome |
|---|---:|---:|
| Consecutive minutes at or below PDC | 11 | 8 |
| Sequence depth divided by ATR20 | 0.184 | 0.143 |
| Five-minute return divided by ATR20 | 0.060 | 0.053 |
| 60-minute adverse excursion | 4.75 pts | 18.50 pts |

In the original Fixed subset, eventual winners still had shorter and shallower sequences than other outcomes. The relationship changes with volatility regime. A universal score rewarding short and shallow reclaims selected strong-looking candles but did not isolate profitable relaxed trades. Examples already visible in the ATS-04B viewer include 25 February 2025 at 09:40, which scored highly and lost 54.75 points, and 17 February 2026 at 09:38, which scored highly and lost 63.75 points.

The leave-one-expiry-out diagnostic selected trades in every contract, with five to 17 Quality and five to 15 Ridge trades per expiry. Quality earned $2,867.50 on 149 trades and lost $8,845 without its five best. Ridge earned $1,990 on 147 and lost $10,722.50 without five. This uses future regimes and is descriptive. It gives no reason to override the walk-forward rejection.

## Descriptive range bands

These bands were inspected after scoring and are not new rules. They use the first raw crossing per day over the full 373-day pool.

| Overnight width | Days | Contracts | Direction correct | ES net |
|---|---:|---:|---:|---:|
| Below 20 points | 51 | 10 | 37.3% | −$4,780 |
| 20–30 | 97 | 13 | 49.5% | −$2,997.50 |
| 30–40 | 94 | 13 | 59.6% | $3,180 |
| 40–50 | 44 | 13 | 54.5% | $7,480 |
| 50–60 | 30 | 9 | 60.0% | $1,787.50 |
| 60–80 | 31 | 10 | 58.1% | −$792.50 |
| 80 or more | 26 | 9 | 73.1% | $8,220 |

The pattern is not monotonic. The apparent 40–50 point opportunity is a post-result observation and must remain a shadow question for new data. It cannot be used to revise the threshold on this history.

## Files and limitations

* events.csv.gz contains every raw event, pre-entry features, frozen selector scores and forward labels. Block is blank during warmup. Quality and Ridge are walk-forward decisions. Review identifies false positives, false negatives and model disagreement after outcomes are known.
* performance.csv includes Total, Year and Expiry rows with zeros. Total paths are continuous. Subgroups reset. Repeat cohorts include the first entry. They overlap alternative cohorts and must never be added.
* inference.csv and bootstrap.csv.gz contain fractions. cross_expiry.csv is future-contaminated diagnostic output. walk_forward.json contains training cutoffs, thresholds, standardisation and coefficients for every block.
* descriptive.csv is post-hoc. structure.csv conditions on outcomes and is unsuitable for entry decisions. cohorts.csv records exact coverage.
* The study has ten tests for causal feature construction, training isolation, chronological blocks, one primary candidate, baseline reproduction, expiry accounting, cross-expiry coverage, inference arithmetic and forbidden predictors.
* All observations come from historical trade prints aggregated to minutes. MES uses ES paths. There are no bid/ask spreads, queue positions or observed MES fills. The full history has been repeatedly explored.

Run with Python 3.11+, numpy, pandas, scikit-learn and the extracted ATS-01 and ATS-04B folders.

```
python tools/ats04c1.py ats01 ats04b ats04c1
python tools/test_ats04c1.py ats01 ats04b ats04c1
```

Register ATS-04C1-01 as rejected for deployment. Preserve the original Fixed PDC and Fixed re-entry benchmarks. The next risk study should compare fixed MES quantities and predeclared drawdown-based downsizing on the Fixed re-entry path, with the new $15,000–$20,000 annual and $5,000 drawdown objectives. Do not optimise the relaxed candidates further on this sample.
