# ATS-03 | Direction, room and cost

15 December 2026 · ES · 18 September 2023 through 13 November 2026 · 766 sessions · 13 expiries

**Decision.** Stop the six primary hypotheses under the frozen screen. Keep position size and exit distance as separate settings for future research. Investigate the historical long signals independently before considering changes to the old portfolio. No deployment or new order code.

## Direction

Correct means the underlying moved strictly in the requested direction from next-minute open to horizon close, even if a bracket would have exited earlier. Percentages count flat observations as misses. Each rule can trigger once per date. Rows overlap across strategies. There are no independent portfolio totals.

| Rule | N | 15 min | 30 min | 60 min | 30 min clock reference | Simultaneous 95% interval for lift, percentage points |
|---|---:|---:|---:|---:|---:|---:|
| Drive | 765 | 48.4% | 49.5% | 50.3% | 49.7% | −5.0 to +4.8 |
| Fade | 654 | 49.8% | 48.3% | 48.0% | 49.3% | −6.1 to +4.2 |
| Coil | 634 | 47.2% | 50.8% | 50.8% | 49.6% | −3.6 to +6.0 |
| Inventory | 328 | 50.6% | 46.0% | 49.1% | 50.0% | −11.4 to +3.4 |
| Failure | 766 | 47.3% | 48.0% | 47.7% | 49.8% | −6.7 to +3.2 |
| Pullback | 73 | 49.3% | 50.7% | 52.1% | 49.3% | −16.9 to +19.7 |
| Asia High benchmark | 301 | 47.5% | 45.8% | 57.5% | — | descriptive |
| Overnight short benchmark | 92 | 52.2% | 45.7% | 48.9% | — | descriptive |

The reference takes the same side at the same clock on every eligible date of the expiry including the case itself. A circular block bootstrap resamples whole dates jointly, includes no-signal days, and recomputes expiry and clock references. Intervals use the 95th percentile of the maximum absolute centred deviation divided by each rule's bootstrap standard deviation. Seed 20261215. This covers this six-rule family only. Previously explored history and post-hoc comparisons remain exploratory. Pullback earned $397.50 on ES at 30 minutes and lost $5,490 without the best five. Its stricter calendar result was −$172.50. Every other primary 30-minute ES result was negative. No new rule was profitable with either matched-dollar bracket.

## Fixed dollar risk

One ES is $50 per point. Five MES are $25 per point total. Tight means 4 points of stop and 8 target. Wide means 8 and 16. ES Tight and MES5 Wide both risk $200 to seek $400 before costs, gaps and slippage. At assumed friction they normally lose $230 or $220 and win $370 or $380 respectively on a full bracket. A 60-minute time exit can produce smaller wins and losses. The net win rate includes these. Gross hit rates are identical for matching point distances because these are ES prices. The instrument comparison requires actual MES fills before implementation. No futures quotes or queue position were modelled.

| Rule | ES Tight net wins | MES5 Wide net wins | ES Tight net | MES5 Wide net | MES5 Wide open DD |
|---|---:|---:|---:|---:|---:|
| Drive | 253 | 279 | −$27,875 | −$18,837.50 | $20,078.75 |
| Fade | 209 | 238 | −$28,082.50 | −$18,292.50 | $18,635 |
| Coil | 201 | 237 | −$28,770 | −$16,348.75 | $17,527.50 |
| Inventory | 110 | 112 | −$10,552.50 | −$8,791.25 | $10,330 |
| Failure | 257 | 261 | −$24,192.50 | −$26,620 | $28,283.75 |
| Pullback | 26 | 30 | −$1,877.50 | −$447.50 | $3,021.25 |
| Asia High | 86 | 117 | −$19,755 | −$4,982.50 | $7,777.50 |
| Overnight short | 38 | 38 | $1,927.50 | $1,391.25 | $2,296.25 |

Asia High provides the strongest example. Of 210 ES stops, 95 were ahead at minute 60 ignoring exits. The wider MES bracket recovered 46 net winners but 148 stopped again. It also lost 15 previous net wins. It improved the win count in ten expiries and was profitable in five. On the same tight bracket, dropping to five MES produced only 85 net wins. The room was the main factor. The wide MES configuration grossed $1,037.50 before $6,020 of assumed costs. The free-running 60-minute MES proxy earned $16,461.25 with $7,481.25 open drawdown.

## Exploratory audit of original Overnight Edge executions

This follow-up was added after the primary analysis. Original export SHA256 6929113db54f8c367c116208e269fcafaed85dd8c96a3efb50e0349eb106de84. Treat entry timestamps as New York minute starts. Of 508 fills, 41 were outside the retained calendar or expiry and two prices were outside the corresponding minute. Of 465 aligned fills, 429 had an hour available. Recorded price to end of the 60th minute counting the entry minute is approximate. Ignoring actual exits, 234 were ahead, including 89/135 longs and 145/294 shorts. PDC-RECLAIM-L accounted for 78/118 correct longs in that model, PMH-CONT-L for 11/17. Repeated entries can share the same move.

Take only the first recorded entry per side per day before filtering. Wait until the following minute open and restart the 60-minute clock. This avoids any pre-fill range and omits dates without a full horizon. Longs were correct on 55/86 days against 53.1% at equivalent expiry and minute across the calendar. Shorts were correct on 91/184 against 46.8%. Both are post-hoc. The old strategy's filters, trades, exits and enabled models determine which observations exist. A missing trade supplies no evidence against that day's signal. The export cannot reconstruct every eligible entry.

| Delayed first long | Net wins | Net | Open DD | Net at stress | Net excluding top five |
|---|---:|---:|---:|---:|---:|
| 1 ES timed | 55 | $28,145 | $8,087.50 | $25,995 | $12,620 |
| 5 MES timed | 55 | $13,642.50 | $4,068.75 | $12,567.50 | $5,905 |
| 1 ES tight | 42 | $4,970 | $3,295 | $2,820 | $3,120 |
| 5 MES tight | 42 | $2,055 | $1,768.75 | $980 | $1,155 |
| 1 ES wide | 44 | $13,032.50 | $5,285 | $10,882.50 | $9,182.50 |
| 5 MES wide | 44 | $6,086.25 | $2,727.50 | $5,011.25 | $4,186.25 |

Ten ES stops became MES winners and eight winners were lost. The wider five-MES bracket earned $1,106.25 in 2024 and $1,335 in 2025. The two other years are partial. There were only ten delayed first longs in 2024, 42 in 2025 and none in ES 03-24. The timed ES totals conceal uneven activity and excessive risk. A useful next test is an independent reconstruction of every eligible prior-close reclaim without portfolio gates, followed by comparison with same-clock longs and charts of wins and losses. Freeze before scoring and reserve new dates for confirmation.

## Reproduction and files

Use Python 3.11+, numpy, pandas and timezone data. Run from the repository root. Supply the original merged trade export as an optional third argument to include replay and delayed diagnostics.

```
python tools/ats03.py ats01 ats03 MergedTrades_Historical_ResearchT2_Template_27_Sept_23_to_09_Dec_26.csv
python tools/test_ats03.py ats01 ats03
```

The engine verifies the ATS-01 manifest, reconstructs ATS-02 states and labels, and checks timed results. Seven tests cover causal windows, known pullback, ties, gaps, side symmetry, independent bracket and benchmark checks, and the clock reference. The optional export is not required for the six rules or benchmarks.

* primary.csv gives raw proportions, clock reference and intervals. direction.csv includes side, year, expiry and Review-excluded results. Timing horizons use points. Side 1 means long, −1 short. The risk table uses 60 minutes only.
* risk.csv includes both sizes at both widths and timed. Gross and EqualCost isolate the cost effect. Stress uses $55 and $32.50 total. BestNet flips ambiguous same-minute stop and target ordering only. DD is conservative minute-based open drawdown with favourable excursions capped below unfilled targets, not tick sequencing. ClosedDD uses completed trades. Touch is first $2,000 drawdown. Group paths reset for each subgroup. All rows run continuously through breaches. Without5 removes five best trades and is not informative for tiny subgroups.
* trades.csv provides signal times in ET minutes from midnight, price paths summarised in points, exit reasons, and flags. changes.csv compares ES Tight with MES5 Wide on identical entries. replay_alignment.csv and replay_direction.csv diagnose the original fills. delayed_ files repeat analysis with the first-signal restriction and one-minute delay. Do not combine these cohorts.
* Protocol and results are separate. No new model, account routing, protection, live orders or claims of independent validation.
