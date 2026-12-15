# Ninjex ATS-02 | Does visiting the high first improve a short below the overnight low?

15 December 2026 · ES · Historical research only · Decision recorded against ATS-01

**Stop this setup.** The high-first advantage is inconclusive after matching. The 95% interval includes zero. The standalone short misses the annual profit and drawdown objectives. No forward promotion, retuning or live orders. Preserve the state engine and keep these dates marked as explored.

## One fixed comparison

From 18 September 2023 to 13 November 2026, 766 sessions pass the primary ATS-01 gate. Freeze the 18:00–09:30 New York range. Ignore opens outside it. At the first five-minute close strictly below its low from 09:35 through 15:00, classify which outer 5% zone was visited first using completed regular minutes. Exclude same-minute ties and zero trailing ranges. Enter short at the next minute open and exit at the end of minute 60. There is no stop. All 364 qualifying first closes passed the remaining gates.

| All signals | Count | Net at $30 | Open DD | Closed DD | Net at $55 | Open DD at $55 |
|---|---:|---:|---:|---:|---:|---:|
| High first | 92 | $15,665 | $7,717.50 | $5,595 | $13,365 | $7,992.50 |
| Low first | 272 | −$25,422.50 | $33,040 | $31,692.50 | −$32,222.50 | $39,490 |

One ES, $50 per point, assumed round-trip friction charged at exit. Mark open equity at the favourable then adverse extreme of each minute, a conservative ordering given unknown intraminute paths. The continuous high-first path first touches $2,000 drawdown on 17 May 2024 at $30 costs. Totals continue hypothetically after breaches. No Relay or account reset. High-first appears 2–11 times per expiry, profitable in 8 of 13. Removing the best five individual trades leaves $90 at $30 costs and −$2,085 at $55. This concentration check does not establish that large winners will disappear.

| Year | All high-first signals | Net at $30 | Matched pairs by high-first year | Mean paired difference |
|---|---:|---:|---:|---:|
| 2023 partial | 13 | $1,047.50 | 9 | $173.61 |
| 2024 | 33 | $9,372.50 | 28 | $381.25 |
| 2025 | 29 | $5,367.50 | 20 | $787.50 |
| 2026 partial | 17 | −$122.50 | 11 | −$705.68 |

## Why the apparent advantage fails

Same expiry and at most 30 minutes apart on the clock. Rank by absolute clock difference divided by 30, plus absolute log ratio of 30-minute ranges and absolute difference in normalised changes. Use six completed five-minute bars including the signal, change from first open to last close divided by range. Earlier date wins ties. Match with replacement. No outcomes enter selection.

68 matches, 24 unmatched cases, 42 distinct low-first controls, maximum reuse five. In 27 pairs the control comes later. Median absolute differences are 10 minutes, 7.75 points of trailing range and 0.141 normalised change. Overnight widths averaged 34.79 versus 45.65 points. Material residual differences limit interpretation. Matched-set membership depends on the full sample and cannot be used to select trades in real time.

| Matched totals | Net at $30 | Net at $55 |
|---|---:|---:|
| High first | $18,972.50 | $17,272.50 |
| Low first with repeats | −$1,252.50 | −$2,952.50 |

Mean high minus low is $297.43 per pair, median $31.25, with 34 of 68 strictly positive. Equal costs cancel in the difference. Removing the five largest positive paired differences leaves $7.74 per pair. Four pairs using 17 November 2025 as control contribute $15,025 of the $20,225 aggregate difference. These diagnostics overlap. The control is counted repeatedly and these sums are descriptive.

10,000 circular moving-block replicates of 20 consecutive eligible sessions, seed 20261215. Sample starts uniformly, concatenate and truncate to the original session count, retaining no-signal days. For every resampled case pick the closest available resampled control anew. The 95% percentile interval for mean difference is −$112.73 to +$904.69. This is a sensitivity estimate for dependent historical observations and matching with limited overlap. It cannot correct for previous exploration. The stricter 756-day sample gives 67 pairs, +$325.37 with interval −$85.73 to +$923.48. Excluding visits to both zones within the same five-minute bar yields identical primary results. The two full-year signs and top-five check stay positive but the uncertainty gate fails.

## Engine and data dictionary

* states.csv.gz contains 50,556 observations. Date is the ES trading date. Minute is completed-bar end in minutes after New York midnight, 575–900 inclusive. ONH, ONL, Width and OpenRTH identify the range and regular open. Inside refers to that open. HighVisit and LowVisit are first zone minute ends known so far, −1 when unseen. SameBar means both first visits fell in one five-minute bar. Location is close minus ONL divided by Width. FirstDown and FirstUp mark first closes beyond either edge. Volume30 and Range30 use the trailing six bars.
* outcomes.csv.gz joins by Date and Minute. Entry is next minute open. Short, MFE and MAE are point returns and positive excursion magnitudes at 15, 30 and 60 minutes. Gross and WithinDD are dollars at 60 minutes. These labels overlap heavily. Never use them as predictors or count the rows as independent trials.
* breaks.csv combines first downside closes with labels for audit. The pairs and unmatched tables preserve individual decisions. results.csv gives mean paired dollars and robustness checks. bootstrap.csv.gz stores the primary replicates. balance.csv and reuse.csv diagnose match quality.
* expiry.csv and year.csv group matched dollars by case date. risk.csv and expiry_risk.csv use each leg's own dates and reset within standalone groups. Total rows use continuous history. MatchedLow repeats dates sequentially for diagnostic purposes only. UniqueLow counts each selected control once. Use AllHigh and AllLow for unconditional signal paths. distributions.csv is in points.
* Verified all 298,740 regular minutes against five-minute aggregates and checked every first downside event against an independent minute loop. All 92 high-first signal times and gross outcomes agree with Overnight Levels 01 on retained dates. Six tests pass. No NQ input, additional data purchase or replay required.

## Reproduce

Use the extracted Ninjex-ATS-01.zip and the research/ninjex-ats-02 branch with Python 3.11+, pandas and numpy. From repository root run the following commands. The report and checksums are packaged separately.

```
python tools/ats02.py ats01 ats02
python tools/test_ats02.py ats01 ats02
```

Register entry ATS-02-01 · one primary hypothesis, two diagnostic reruns · ATS-01 manifest ca9bd04a9f32de82f04fbd6901ff41b582ea69340c9ddb61912e03672076f4fa · closed as inconclusive and unsuitable for deployment. Preserve ATS-01 and the original strategy unchanged.
