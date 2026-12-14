# Phase 10 | London exit study

Plan recorded before new scoring. Entries from Phase 9 extended_entries.csv at 08:15 London local time. Primary stall cohort, all drives as Phase 8 control, prior price-volume model positive after training as secondary. Never pool overlapping cohorts. Historical exploration only. Reproduce prior bracket and hour outcomes before interpreting alternatives.

Compare original 4 point stop and 8 point target, same bracket with entry stop after +4 points, same bracket trailing 4 points after +4, same bracket exiting on minute 16 open if first 15 minutes never gain 2 points. Move stops only for subsequent minutes. Also compare stop alone, target alone, time-only 30 and 60 minutes, volatility stop at half the initial 15 minute range rounded up to a tick (minimum one tick), and structure stop one tick outside the adverse opening extreme (minimum one tick). Last two have no target. All expire at 60 minutes unless specified. Stop first in ties, gap stop at open, one tick penetration required for target. Intraminute high-water drawdown uses favourable extreme before adverse where order unknown. Costs at exit. Compare missed recoveries with avoided losses. Report pre-stop profit thresholds excluding stop minute, and 60-minute unprotected paths separately.

Test one ES at $30 and $55 assumed round trip, one and five MES at $4 per micro using ES prices scaled linearly. Illustrative protection moves from one ES to one MES at next entry when prior drawdown is at least USD 1,000, reverting below it. No FX, prop rule caps or actual Relay execution simulated. Track first $2,000 touch and hypothetical continued results. Review loss runs and 2,000 random trade permutations for one ES, seed 10. Look for at least $10,000 in each full year with drawdown near $2,000 and consistent volume by expiry. 2024 incomplete for trained model. No annualising partial years.

## Reproduction

Run from NTStrategies using the extracted session study, pinned original minute bars archive, and Phase 9 data. Substitute the archive path for $archive.

```powershell
python tools/es_london_phase10.py study $archive phase9/extended_entries.csv phase10
python -m unittest discover -s tools -p "test_es_*.py"
```

Each London trade fades the opening direction. Stall selects final five minute displacement no more than a quarter of the initial range. Model requires positive Phase 9 baseline prediction after 14 June 2024. All includes every nonflat drive. Structure uses the prior high for shorts or low for longs. A break-even stop is at entry before costs. Gross, Peak, Low (signed), WithinDD, MFE, MAE and thresholds are one ES dollars before costs. FirstNetMinute is the first minute reaching gross above $30. AdverseBeforeNet excludes the crossing minute and covers the full hour for non-crossings. LaterNetTouch uses strictly later minutes than the bracket exit. Time exits use final minute close. Minute counts start at 1. Stop gaps use the open. Changes to protective stops are effective from the next minute open.

Summary Improved, Harmed, Gains and Losses compare net trade outcomes with Bracket. ClosedDD uses only settled trades. ShuffleTouch is the fraction of permutations touching $2,000. These disrupt clustering and are sensitivity checks only. Year columns retain the ongoing account state. Contracts reset separately. Actual slippage, queue positions, tick sequencing, MES basis and account-specific liquidation are unknown.
