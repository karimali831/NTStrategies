# ATS-04B | Relative volatility and ES prior-close reclaims

15 December 2026 • Historical study • 13 expiries • No orders or changes to the baseline

**Decision — retain the original prior-close reclaim as a research benchmark.** None of the adaptive definitions passed the frozen screen. The primary rule filled gaps in activity but the incremental dates lost money. The historical sample is reused. Preserve unseen dates for confirmation.

## What changed

Of 765 reference-valid ATS-04A sessions, the first 20 supply warmup. All scores use the same remaining 745 sessions. This removes one profitable ES 12-23 first entry worth $2,132.50 from both fixed histories. The original 76-entry and 115-entry results stand. The comparison below starts with 75 and 114. The stricter run independently rebuilds its rolling history.

| First qualifying reclaim per day | Days | Expiries | Ahead after one hour | ES net | Open drawdown | New dates | Net on new dates |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fixed 50-point overnight and 35-point early premarket | 75 | 11 | 64.0% | $22,225 | $8,875 | — | — |
| Rank with relative premarket | 85 | 13 | 54.1% | $12,962.50 | $10,302.50 | 40 | −$7,700 |
| 1.5 times median | 49 | 13 | 57.1% | $9,055 | $8,412.50 | 13 | −$5,302.50 |
| 0.8 times ATR | 54 | 13 | 61.1% | $19,380 | $8,037.50 | 15 | −$3,487.50 |
| Rank with fixed premarket | 89 | 13 | 58.4% | $14,855 | $8,680 | 38 | −$4,065 |
| Fixed overnight with relative premarket | 68 | 11 | 63.2% | $22,860 | $6,220 | 0 | — |

Rank means the overnight range was at least as large as 14 of the previous 20 valid ranges. Relative premarket requires at least 70% of overnight width during the early window through 10:30 ET. The 7.5-point signal cap is unchanged. Each return is measured from the next minute open to the 60th minute close. Ahead is strictly positive before friction. All money figures are cumulative unless a year is specified. No stop is applied. Open drawdown uses conservative favourable-before-adverse minute ordering, $30 ES round-trip cost, and no resets or Relay intervention. Simulations continue through breaches. No new bracket tuning was done. MES is an ES-tape proxy at $25 per point and $20 round-trip for five, not observed micro fills.

## How the primary result changes

* The 45 shared dates earned $20,662.50 under Rank. Four of them changed entry minute, improving net by $4,450 in aggregate. The 30 discarded dates had contributed $6,012.50. The 40 new dates contributed −$7,700. The net change is −$9,262.50.
* New dates finished ahead 17/40 times against a 52.4% clock reference. Six of eight expiries with additions lost money on those additions. ES 03-24 gained $1,077.50 on seven new dates, but ES 06-24 lost $2,365 on eight. No new dates occurred in the four 2026 expiries. The stricter run's 41 added dates lost $11,717.50.
* Rank's overall advantage over its same-expiry, same-clock reference was +1.9 percentage points. The simultaneous 95% interval was −11.6 to +15.4. The new-date advantage was −9.9 points with interval −31.0 to +11.2. No adaptive comparison excluded zero. Intervals use 10,000 joint circular 20-day draws, recomputing controls with resampled signal weights. The premarket-only alternative added no dates because 70% of 50 or more is at least 35. Its incremental statistic is undefined. Nine of ten planned comparisons are estimable and enter the simultaneous calculation. Fixed is a reference only. Inference is conditional on this study, not all historical searches.
* Fixed earned $3,200 in 2024 and $11,127.50 in 2025. Rank earned −$617.50 and $7,817.50. Partial years are separate. Five MES on the primary Rank history earned $6,056.25 with $5,266.25 drawdown against $10,737.50 and $4,462.50 for Fixed.
* Allowing another entry at least 60 minutes later produced 114 Fixed trades on 75 days, $38,980 net and $6,585 open drawdown. Rank produced 133 trades on 85 days, $16,460 and $13,960 drawdown. The 39 later Fixed trades were ahead 27 times. They cluster on 32 days. FixedRepeat on five MES earned $18,920 with $3,327.50 drawdown. Even this benchmark missed the annual target in 2024.

## Read the charts

Open review.html locally. Start with Fixed first entries. Use the arrows to move, reveal the next hour, or compare with a rejected event. The background shading starts at the decision. Time labels are New York. The upper chart uses five-minute candles, with any unfinished candle built from minutes available by the display cutoff. The lower chart shows up to 60 regular minutes before the decision and, on reveal, 60 after. Entry is at the opening of the first shaded minute. The gold line is the prior close. Every change of event hides outcomes. Pool membership and pairing are retrospective and unsuitable as live predictors.

The review includes all 1,836 full-hour raw crossings across 373 dates. All 75 first Fixed cases had a control within 30 clock minutes in the same expiry, selected from dates with no Fixed signal. There were 67 unique control events on 55 dates. Reuse is intentional. Controls finished ahead in 40/75 comparisons versus 48/75 for Fixed. The comparison spans different range environments and is descriptive.

| Median before signal | Fixed ahead (48) | Fixed flat or down (27) | Later fixed ahead (27) | Later fixed flat or down (12) |
|---|---:|---:|---:|---:|
| Consecutive closes at or below PDC | 5.5 | 17 | 5 | 15 |
| Depth in points | 7.88 | 18.50 | 5.75 | 12.13 |
| Signal close above PDC | 1.25 | 1.25 | 1.25 | 1.25 |

Depth measures the distance to the lowest low in the current below-level sequence including the reclaim bar. Closes count only the preceding consecutive regular minutes. The clock starts at the regular open if there was no earlier RTH close above. This can truncate an overnight move. Grouping is by one-hour direction before costs. These are outcome-conditioned descriptions. No thresholds are validated.

* 20 Dec 2024 at 10:24 — after 53 closes at or below, price climbed 71 points over the following hour. A long wait alone does not rule out a strong move.
* 11 Mar 2025 at 09:44 — just two closes at or below, then a 16-point favourable excursion and a 52.5-point loss at the hour. A quick reclaim alone offers no protection.
* 21 May 2025 at 12:50 — 199 closes at or below, one point of upside and 88.25 points of adverse movement.
* 21 Nov 2025 at 11:10 — eight closes at or below, nine points of adverse movement and 81.25 points of upside at the hour.

A close below the level within five minutes occurred on 52% of eventual winners as well as 67% of other first entries. An immediate return below the level would have removed many winners. The next research question should test whether time and depth together add information beyond volatility and clock time. Use continuous measures and a predeclared comparison before considering exit changes. Do not introduce a cutoff at a sample median.

## Files and checks

* protocol.md freezes the comparisons. dates.csv holds history features. events.csv includes all raw full-hour cases, rule flags, pre-entry features and later labels. Minute is the decision minute after midnight. ReturnBelow is minutes to first later close strictly below the level, zero if none. TimeLow is signed. Tight and Wide columns are inherited ATS-03 labels, unused here.
* score.csv and strict.csv separate Total, Year and Expiry. Added and Lost are exclusive dates relative to Fixed. Shared uses adaptive timing. Repeat includes the first entry. Net includes costs, Stress uses $55 ES or $32.50 MES total, Without5 is blank for groups of five or fewer. DD is open-equity drawdown. Touch marks first $2,000 touch. Subgroup paths reset, totals are continuous.
* shared.csv accounts for timing differences. inference.csv and bootstrap.csv.gz use fractions. pairs.csv and structure.csv describe the chart comparisons. Back5 and Back60, excursions and forward price changes are outcomes. Never use them at signal time.
* Eight automated checks cover boundaries, historical inputs, frozen baseline, activity by expiry, clock comparisons, attribution, pairing and every depth, time and 60-minute return. A JavaScript harness exercised all six review groups, every matched pair, navigation and reveal. Four chart drawings were inspected via SVG. Full browser layout was not verified because the local Chromium executable was unavailable.

From the research branch use Python 3.11+, numpy and pandas with the two extracted input folders. The README, protocol and hashes are packaged separately from engine output.

```
python tools/ats04b.py ats01 ats04a ats04b
python tools/test_ats04b.py ats01 ats04a ats04b
```
