# ATS-04A | What survived the PDC reconstruction?

15 December 2026 · ES · 18 September 2023 through 13 November 2026 · Research only

**Decision** — Preserve the prior-close reclaim as a historical lead. It failed the frozen participation requirement. Neither the income nor the drawdown target was met consistently. No strategy or Relay setting changed. The timing evidence warrants studying the paths, especially why repeat opportunities occur. The same history led us to this question, so the interval below cannot establish forward performance.

## Reproduction quality

The independent price calculation uses the source run's last completed RTH minute strictly before 16:00, including pre-roll warmup where available. Of 766 sessions, 742 reference 15:59, 23 reference 13:00 or 13:15 and one references 09:30 (10 January 2025 using 9 January). These are the actual reference times in the strategy. NormalPrior isolates 15:59. All prior levels and overnight and premarket widths agree with the logged references. All 766 dates had populated five-minute context at 09:35. The ATS-01 calendar excludes four large price discrepancies. For scoring also exclude 8 April 2026 because its reference was from quarantine. It had no raw crosses. Strict also removes dates with either side in Review.

All 2,179 raw crosses matched candidate telemetry on contract, date and minute. Every qualification status agreed. Of 135 original PDC trades in the separate execution export, 12 were outside the retained calendar or expiry. All 123 remaining timestamps matched qualifying, portfolio-eligible signals, including one fill outside its indicated minute's range on 7 May 2025. That price was never used. Every simulation enters at the next minute's open. Reproducing log decisions is a software check, not an independent sample.

## Which gates matter?

| Stage | Events | Dates where applicable |
|---|---:|---:|
| Raw close back above PDC | 2,179 | 407 |
| Signal bar at most 7.5 points | 1,969 | |
| Also overnight range at least 50 points | 330 | |
| Also early premarket width rule | 316 | 84 |
| Qualifying with full forward hour | 266 | 76 |
| Accepted by portfolio with full hour | 119 | 72 |

The table applies filters sequentially. Marginal counts depend on their order. At all times the portfolio blocked 75 on maximum losses, 59 on trade count, 46 on open orders or positions and 13 on winner count. Only five of the 76 first qualifying signals were blocked. One of those dates had a later eligible reclaim. The five together lost $1,412.50 on the fixed one-hour ES exit. Removing every portfolio restriction cannot solve the low number of distinct days.

The overnight width requirement makes activity sensitive to volatility. In 2024 only 32 of 246 sessions reached 50 points, compared with 92 of 242 in 2025. ES 03-24 had 164 crossings over 28 days. None qualified. Only four sessions in that expiry had the required overnight width. All expiry counts appear in funnel.csv.

## Direction and controls

| Cohort | Cases | Ahead 15 min | Ahead 30 min | Ahead 60 min |
|---|---:|---:|---:|---:|
| First raw crossing each day | 385 | 54.5% | 51.2% | 53.0% |
| First qualified each day | 76 | 59.2% | 64.5% | 64.5% |
| First recorded PDC, simulated at bar open | 72 | 56.9% | 65.3% | 66.7% |
| One additional minute delay | 76 | 61.8% | 64.5% | 63.2% |
| Stricter calendar | 71 | 57.7% | 64.8% | 64.8% |
| All qualified, including overlap | 266 | 56.0% | 65.4% | 62.4% |

The original ATS-03 delayed result pooled two long models. This study isolates PDC. A directional hit is a strictly positive price change. At 60 minutes, 49 of 76 first qualified cases were ahead, 46 after $30 ES friction. Of the 45 four-point stops, 26 were above entry by the hour mark. The 76 cases averaged +7.01 points before costs.

The frozen same-expiry, same-clock long reference was 52.72% and +0.65 points. Accuracy lift was +11.76 percentage points with 95% block percentile interval +2.23 to +20.97. Excess return was +6.36 points with interval +0.48 to +12.23. 10,000 joint resamples include no-signal sessions and recompute the reference at each sampled signal. The interval is conditional on this historically selected hypothesis. It does not adjust for the earlier search. The post-hoc leave-one-out reference was 52.51%, or 53.13% restricting controls to other 50-point overnight ranges. Some cases have only one alternative wide day. No adjustment for all other market conditions was attempted.

## Risk and repeat attempts

| First qualified per day | Net | Open DD | Without best five | Stress net |
|---|---:|---:|---:|---:|
| ES 1 timed | $24,357.50 | $8,875 | $8,295 | $22,457.50 |
| MES 5 timed | $11,798.75 | $4,462.50 | $3,792.50 | $10,848.75 |
| ES 1 tight | $845 | $2,895 | −$1,005 | −$1,055 |
| MES 5 tight | $42.50 | $1,593.75 | −$857.50 | −$907.50 |
| ES 1 wide | $8,982.50 | $4,222.50 | $5,132.50 | $7,082.50 |
| MES 5 wide | $4,111.25 | $2,196.25 | $2,211.25 | $3,161.25 |

Tight uses 4/8 points and Wide 8/16, with a 60-minute ceiling. Time uses no stop. One ES assumes $30 per round trip, stressed at $55. Five MES assume $20 total, stressed at $32.50. MES uses ES prices with a $25 aggregate point value. All paths use one-minute extremes, adverse stop gaps at open, limit on touch, stop first on ties and conservative peak before trough for drawdown. They continue through $2,000 breaches. The first ES timed breach was 7 August 2024. Actual fills and account protections could differ.

Allow the next eligible crossing at least 60 minutes after the previous entry, even if a bracket closed earlier. This added 39 trades across 32 existing days, of which 27 ended higher. Additional timed ES net was $16,755. No new trading dates. This diagnostic was specified in advance but was not the primary test.

| Year | First N | First ES timed | Repeat-inclusive N | Repeat-inclusive ES timed | Repeat-inclusive 5 MES timed |
|---|---:|---:|---:|---:|---:|
| 2023 partial | 1 | $2,132.50 | 1 | $2,132.50 | $1,061.25 |
| 2024 | 10 | $3,200 | 15 | $5,325 | $2,587.50 |
| 2025 | 37 | $11,127.50 | 54 | $19,767.50 | $9,613.75 |
| 2026 partial | 28 | $7,897.50 | 45 | $13,887.50 | $6,718.75 |
| Entire sample | 76 | $24,357.50 | 115 | $41,112.50 | $19,981.25 |

Repeat-inclusive ES open drawdown was $6,585 and MES $3,327.50. ES net without five best trades was $25,050. These trades cluster on the same dates, so 115 is not the number of independent days. Yearly and expiry breakdowns reset within each subgroup. Continuous risk is reported on Total rows.

## Files and reproducibility

Run from the research branch with Python 3.11+, numpy and pandas. Use extracted ATS-01 data, the original mixed bars archive and the extracted ATS-03 alignment file. Source hashes are pinned in the scripts. The README, protocol and checksums are supplied separately from generated CSV outputs.

```
python tools/ats04a.py ats01 overnight_edge_bars_ES_03-25_20261114T234707598Z_5378a02a.zip ats03/replay_alignment.csv ats04a
python tools/test_ats04a.py ats01 ats04a
```

* calendar, audit, fills and funnel cover dates, logged events, original trade alignment and filters. Minute is ET minutes from midnight. PriorEnd uses the same units.
* crosses includes late events with blank outcomes where unavailable. direction compares cohorts on a common full-hour horizon. The FirstEligible and FirstBlocked rows partition FirstQualified. FirstRecorded uses the earliest qualifying signal associated with a recorded fill, which can be later.
* reference, replicates and controls cover primary inference and supplemental leave-one-out checks. Percentages are stored as fractions.
* paths and risk contain overlapping alternative studies. Never add them. P15, P30 and P60 are underlying changes in points. Wins is the count of profitable trades after costs under the selected exit. DD includes unrealised equity. Without5 is blank for five or fewer trades.
* Seven tests check rule boundaries, timing, cooldown, chronological drawdown, source reconstruction, forward prices and clock controls. No deployment. Preserve the original engine unchanged.
