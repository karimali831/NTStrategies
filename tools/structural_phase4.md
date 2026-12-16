# ES Structural Portfolio · Phase 4 offline research

This is a Python comparison of risk and payout rules. It never sends orders, changes the NinjaScript adapter or needs a platform connection. Keep the source bars and detailed results outside the repository.

## Running the comparison

Use Python 3.10 or later with the standard library. The first argument is the folder containing the original v1 `bars.csv.gz`, `calendar.csv` and `expected.csv` files. The second is a new output directory. The utility verifies the frozen trades before writing results. The example uses local paths which you can change.

```powershell
python -B -m unittest discover -s tools -p "test_structural_phase4.py" -v
python .\tools\structural_phase4.py C:\Research\structural_v1 C:\Research\phase4 --detail ES M5
```

The optional `--detail` accepts space-separated keys from the strategy menu. Leaving it out skips per-position data, request histories and resampling. Run with a fresh destination when changing the selection.

## How to read a rule

A key joins the size, optional stop, alternative exit and daily rule with hyphens. For example, `M5-P15-B40-A750` models five micros, a 15-point initial stop, a move to entry after 40 favourable ticks and a $750 daily loss limit.

| Field | Meaning |
| --- | --- |
| ES, Mq | One ES or q MES. All paths use ES prices. Round-trip allowance is $30 per ES or $4 per micro at exit. |
| Vq, Oq | Scale q by 3 divided by the 30-minute mean of one-minute true range, or 40 divided by overnight range. Both ranges use points and end by signal time. Round to nearest micro and clamp to 1–10. |
| Rn | Divide n dollars by one micro's initial stop risk plus costs, round down and clamp to 1–10. A single micro can exceed the intended budget. |
| Pn, Tn | Stop n points below entry or n times that mean true range, rounded up to whole ticks of distance. An omitted stop leaves the entry initially unprotected. |
| Bn, Cn | After n favourable ticks, raise the stop to entry or add enough whole ticks to cover the cost allowance. The normal trail can supersede it. |
| Fn, Sn | Exit next minute at the open if the close at minute n is at or below entry, or if price has failed to reach +5 points by then, respectively. |
| L2, L3 | From a completed minute reaching +20 points, lock two-thirds or three-quarters of the highest gain, rounded down in ticks. The default is one-half. |
| An | Use realized session P&L and a cost reserve to stop at the remaining daily budget. Block further entries after a daily stop. Gaps and execution costs can overrun the limit. |
| Dn, Loss | Skip later entries if booked daily P&L reaches −n dollars, or skip after any losing trade. Neither rule caps a position already open. |

All 388 original one-hour slots remain reserved even after early exits. An updated stop works from the next minute. Crossed stops use the worse opening print. The original 60-minute time exit uses the last close. Open drawdown includes the decline from unrealized highs, within-trade moves and the net close. Headline marks use high before low. The reverse ordering check omits highs after a stop. Fill stress moves entry one tick higher and exit one tick lower and recalculates stops.

## Outputs and scope

- `rules.csv` contains continuous P&L, open and closed drawdown, trade counts, calendar results, stress tests and the original nine-slot drawdown interval. Pace is the net amount divided by inclusive elapsed days in years of 365.25 days. Coverage is the smallest retained share for any expiry.
- `expiry.csv` and `rolling.csv` reset equity for each expiry and each 365-day monthly start. PeakID and TroughID are one-based slot numbers local to each slice. Zero represents starting equity.
- `chronological.csv` selects by highest past net under the indicated open drawdown limit with at least 95% coverage per expiry. It uses the original comparison set only, with a minimum-drawdown fallback. Later combinations of trailing stops and realized loss blocks are explicitly exploratory. All data has been studied before.
- `funded.csv` summarises 26 overlapping one-year starts and 33 starts with 150 days. Each counts at least $1,000 of trader cash in every 30-day period from day 61 to 150. ThreeK counts $3,000 combined. Ceiling counts starts with enough suitably spaced qualifying days if all balance, split and breach constraints are ignored.
- Optional `positions.csv` contains ET minutes since midnight, one row per reserved slot and stress setting. End is a bar boundary. A skip has zero quantity. Optional `requests.csv` includes relative cash after the split and whole-dollar gross requests by date. FirstLag is elapsed calendar days. Paid60 covers days 1–60. Paid90, Paid120 and Paid150 cover the following three separate periods.
- Optional `resamples.csv` recombines consecutive 20-session blocks with replacement to make 5,000 hypothetical 252-session histories, including days without entries. Over2 and Over5 count declines above $2,000 or $5,000. Both2 and Both5 count $10,000 or $15,000 net with the corresponding drawdown limit. These describe sensitivity to historical sequencing.

The funded example models [LucidFlex withdrawals](https://support.lucidtrading.com/en/articles/12945796-lucidflex-payouts) and the [end-of-day floor](https://support.lucidtrading.com/en/articles/12945815-lucidflex-drawdown) as reviewed on 16 December 2026. No optional firm daily limit, evaluation or restart is applied. A touch of the existing floor fails the account, including intraday. After a request the floor locks $100 above starting capital. Requests are assumed approved at the traded day's close. The full amount leaves the account and 90% reaches the trader. Stop on the fifth request, a breach, inactivity or the horizon. Live transitions, funding fees and processing delays are outside this comparison.

Max requests the largest amount available. Reserve retains $2,000 above the locked floor. Pace waits at least 60 days and requests $1,112 no more often than every 30 days. Hold never withdraws. These are historical scenarios. Actual rules, fill quality and approvals may differ.
