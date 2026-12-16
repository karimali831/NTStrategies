# ES Structural Portfolio · Phase 5 expansion research

This offline comparison never connects to NinjaTrader or submits orders. It leaves the original NinjaScript and its playback adapter unchanged. Keep the source bars, positions and results outside the repository.

## Run

Use Python 3.10 or later with NumPy and the existing Phase 4 module in the same tools folder. From the repository root, replace the example input folders with the locations of the original v1 reference and ATS-01 archives. Supply a fresh destination.

```powershell
python -B -m unittest discover -s tools -p "test_structural_phase*.py" -v
python .\tools\structural_phase5.py C:\Research\structural_v1 C:\Research\ats01 C:\Research\phase5
```

The first directory supplies bars.csv.gz, calendar.csv and expected.csv. The second supplies calendar.csv and es_1m_rth.csv.gz. The utility verifies the v1 ledger, the seven-micro results and every NY OHLC bar against the volume file. The study calendar contains 761 complete sessions. The 10 review dates are excluded separately for sensitivity.

## Entry priority

The reference is Phase 4 M7-L2-D1400. All original reservations remain intact, including skips after a realized daily loss. No additional entry can begin once the day's first baseline signal arrives. If it arrives during an additional trade, that position exits at the next one-minute open. Both fills are charged separately. Actual order transitions have not been tested. No strategy can use the retrospective Idle flag to decide when to trade.

One-minute data begins after 08:00 Europe/London. Earlier overnight bars are five-minute. Times in the outputs use minutes from midnight in New York, with end-stamped bars. A signal at 585 is known at 09:45 ET. Entry is at the following bar open. The Asian high is frozen from the 18:00 ET start to 08:00 London local, with the cutoff stored in the v1 data. Overnight width uses the full session up to 09:30 ET.

## Comparison structure

The first comparison pairs 22 initial setups with five plans and includes four multi-entry controls. Each individual rule uses its first eligible signal. The repeat controls can take three trades at most before the first core signal, wait five minutes after each exit and stop after two losses or $250 net. The Sessions controls use London rejection, NY VWAP pullback and final-hour direction. No signal combination adds concurrent exposure.

| Key | MES | Stop in points | Target in points | Maximum minutes |
|---|---:|---:|---:|---:|
| S4 | 7 | 3 | 4 | 10 |
| S6 | 10 | 4 | 6.5 | 15 |
| S9 | 7 | 5 | 9 | 20 |
| B18 | 4 | 12 | 18 | 55 |
| T55 | 4 | 12 | None | 55 |
| B3 | 3 | 12 | 18 | 55 |
| T3 | 3 | 12 | None | 55 |

The last two plans appear only in the exploratory comparison. End premarket positions by 09:25 ET and afternoon positions by 15:55 ET. Limit fills require one tick through the target. A stop gap uses the worse open. A stop takes precedence on ambiguous minutes, with an alternate target-first run. Gross equity marks include intratrade declines. For a stop, allow a move up to a target touch before the adverse excursion. For an unambiguous target, allow the adverse extreme before the fill. Time exits use the final close.

The add-on uses ES prices at the MES multiplier and deducts $4 per micro. Stress charges $6.50 per micro and leaves the extra bracket prices fixed. The core uses the Phase 4 stressed path, which also recalculates the trail. Delayed moves only the extra entry by one minute, including the resulting shift in its time horizon. Neither scenario reconstructs actual MES fills.

## Exploratory shorts

The follow-up adds 40 cases after examining the initial comparison. Each takes only the earliest eligible short. Combined keys identify which conditions are permitted.

- S uses a higher NY open than the Asia high, overnight width below 50 points and a 09:45 close above the 09:30 open.
- A starts with that same higher open, with no overnight width filter. Check five-minute bars ending 09:35 through noon. Use the first bar touching or piercing the Asia high with a close unequal to that level. A close below triggers the short. A close above ends this test for the day. A close exactly at the level leaves it pending.
- W requires the 10:00 close below regular-session VWAP, itself below the 09:30 open. VWAP uses minute typical price times volume. N adds an overnight width under 50 to W. X further requires an open above the Asia high.
- For example, ShortSA.B18 uses the first of S and A, then four micros with a 12-point stop and 18-point target. The earliest eligible S or A consumes the single daily opportunity. An earlier baseline always has priority.

## Outputs

- comparison.csv contains each independent combined strategy. Added is incremental net, Net is total net, Lift is the change in days earning at least $250, and PaceEach counts starts with $1,000 trader cash in each of three 30-day periods after day 60. The capitalized Pace prefix here denotes the withdrawal schedule. Annual denotes annualized trading P&L.
- development.csv selects from initial cases on dates before 2025. Require 30 newly active dates, positive stress contribution, positive 2024 contribution, positive incremental P&L in most development expiries and more qualifying dates. Rank by qualifying-day gain, then stress contribution. The data was previously used in research. Nominated marks that historical choice only.
- Advance is an exploratory screen. Require positive stressed contribution, positive normal contribution in 2024, 2025 and partial 2026, eight positive incremental expiries, positive net after removing five best extras, more qualifying days, an improved paced monthly count with no increase in paced breaches, and both combined drawdowns within $5,000. It conveys no trade authorization.
- contracts.csv, periods.csv and extras.csv document the expiry, time and execution results. funded.csv and histories.csv compare the $150k funded scenario using the [Phase 4 assumptions](structural_phase4.md). No evaluation or live transition is modeled. The 26 overlapping starts are dependent. A fifth request ends the simulation.
- The diagnostics include five cases. Combined and daily tables provide equity inputs. Rolling and resample tables test sequence sensitivity. Calendar requests compare $1,112 in each fixed 30-day bin from day 61, even on complete dates without trades. The optional $2,000 reserve leaves that amount above the locked floor. It is a separate policy from the Phase 4 pacing rule.
- BlockLow and BlockHigh use 5,000 circular draws of consecutive 20-session blocks of additional P&L. Family bounds use the 95th percentile of the maximum absolute standardized deviation across tested alternatives. They do not account for earlier research or undo selection bias. The context table randomly samples 09:45 shorts on higher-open dates by expiry to compare with ShortSA.B18. Different entry times and historical selection limit that comparison.
