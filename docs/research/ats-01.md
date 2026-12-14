# Ninjex ATS-01 | Evidence register and data contract

14 December 2026. Offline research. No orders. Keep prior baselines frozen. No strategy has qualified. The target remains $10,000 net in each full calendar year, roughly $2,000 maximum trailing open-equity drawdown and regular participation across expiries. Report a touch at $2,000 explicitly even if modelling a different tolerance. Never reset equity at a roll. Report closed and open drawdown separately. Evaluate any Relay sizing policy on its own resulting path.

## Start here

Use calendar.csv with TradingDate in es_5m.csv.gz and es_1m_rth.csv.gz joined to Date and Contract. Both files retain the original observations. Exclude Quarantine rows before constructing features, labels or rolling windows. Also require London=True for the paired London study. Repeat with Review rows excluded. Never bridge missing dates for prior-session features. Do not use audit flags as live inputs. Validate the source at ingestion before any live use.

| Gate | NY sessions | Paired London and NY |
|---|---:|---:|
| Complete grids | 770 | 765 |
| Exclude large conflicts | 766 | 761 |
| Stricter sensitivity | 756 | 751 |

ES spans 18 September 2023 through 13 November 2026. There are 13 pinned expiries. Of 815 candidate dates, 26 carry short-session flags awaiting calendar verification, 10 lack warmup and 9 are incomplete. The retained grids have 203,280 five-minute and 300,300 regular one-minute bars. EndET is the New York end time, EndUTC is explicit UTC. The previous evening belongs to the following trading date. Five-minute bars end from 18:05 through 16:00, regular minutes from 09:31 through 16:00. The London check uses 08:00 Europe/London and accounts for different daylight saving dates. Do not fill holes or treat the previous evening as a separate observation.

## Integrity findings

* 192,678 matches at identical expiry and UTC end time against the 215,665-row prior feature set span 769 dates. Of 1,699 close disagreements, 1,024 are one tick. The previous holdout alone overlaps 101 dates. Treat the entire core as explored, including the remaining date. Calendar gaps with no prior matches offer no independent validation. Blank MaxAbsCloseDiff means no recorded difference or no overlap. Check OldBarsMatched.
* Quarantine means an absolute close disagreement or within-session adjacent-bar opening gap over 20 points. Review uses over 5 points and includes Quarantine. These retrospective diagnostic thresholds were selected after inspecting price differences. The 7 April 2026 discrepancy and 16–18 June 2026 discrepancies are unresolved. The 18 June bar ending 00:05 ET opens 69.75 points above the preceding close. The next largest absolute gap is 3.75. A contract splice is plausible. Neither feed is proven correct. Reconcile unmerged expiry data before reinstating. Do not shift prices by hand.
* Secondary ES collectors agree on all 185,570 overlapping row comparisons including repeated exports. The two-expiry tick pilot agrees on 30,960 selected London and NY opening minutes. Neither verifies the entire history. Trade prints alone do not establish executable spreads. Prior trade exports are outcomes, never extra market observations. Retain off-calendar snippets separately.
* Eight NQ archives contain 500 final run records. 297 carry a complete flag, 249 also pass date, expiry and range checks, 224 unique date-expiry levels remain. The 03:00–09:30 ET range differs from the full overnight range. There are 1,349 matched regular-session breakout minutes on 217 dates before ES quarantine. The NQ clock is assumed ET pending verification. No conflicting eligible duplicate levels or events were found. A missing event cannot be interpreted as NQ failing to confirm ES. Final-session quality flags are retrospective. No continuous joint tape is established. Do not train, backtest or estimate divergence frequencies from the selected pairs.
* inputs.json records archived inputs including auxiliary files. The SHA256 manifest identifies package contents. The older inventory reporting over 100% coverage is excluded from the gates.

## Experiment register

Historical simulations can continue beyond a breach. Net and drawdown below are sample dollars, with $30 per round trip where shown by the original study. These samples overlap. Do not add them.

| Study | Evidence and decision |
|---|---|
| Legacy overnight portfolio | 508 exported trades, $6,197.50 after assumed $30 cost. Retire existing rules. |
| NY context and structure 05–06 | Structure A lost $42,545 and B lost $5,315. Retire. |
| Directional 07 | London lost $7,197.50 with $10,735 drawdown. Retire. |
| Opening fade 08 | London lost $16,262.50 over 750 entries. Retire. |
| Tick pilot 09 | Activity filter earned $430 on 19 versus $1,070 on 36. Insufficient improvement. |
| London stall 10 | Unprotected 397 trades earned $9,665 with $9,275 drawdown. Removing best five turned net negative. Archive. |
| Asia High 11–12 | Frozen one-hour benchmark. 302 trades, $34,540, $14,962.50 open drawdown. 11 of 13 profitable expiries. Simultaneous interval across 48 comparisons included zero. No deployment. |
| Asia High 13A | Offline signal parity is an engineering check. Native playback remains unverified. |
| Overnight levels 01 | High-first opposite break shorts earned $15,847.50 on 93 entries with $7,535 drawdown. Only $272.50 net without five best trades. Keep as a control. |
| AI and EdgeLab | Reused history. Archived v11 and v12 training diagnostics provide no independent performance evidence. |
| ATS-01 | Data audit only. Use sensitivity.csv for unchanged signal lists with affected dates removed. No price repair or re-optimisation. |

The four-date exclusion leaves Asia High at $35,932.50 with $14,962.50 drawdown. The short earns $15,665 with $7,717.50 drawdown. Both first breach dates are unchanged. The Asia High drawdown occurred on 7 April 2025, a different year from the April discrepancy.

## ATS-02 | Next question fixed before new scoring

Does the path to a downside break add information beyond ordinary downside momentum? Use the first completed five-minute close strictly below the full overnight low from 09:35 to 15:00 ET. Freeze overnight levels at 09:30. Compare prior high-zone first approaches (within 5% of overnight width using the original minute ordering, excluding simultaneous first visits) against low-first breaks of the same overnight boundary. Exclude opens outside the range. Never require future confirmation.

For each high-first case select the nearest low-first date in the same expiry within 30 clock minutes, with replacement. Minimise absolute time difference divided by 30 plus absolute log ratio of trailing 30-minute ranges plus absolute difference in trailing 30-minute signed returns normalised by own range. Skip zero ranges. Break ties by earlier date. Record unmatched dates, reuse and covariate differences. Use information available at the signal. This retrospective comparison cannot place a trade using future matched dates.

Primary outcome is the difference in short returns from next minute open to the end of minute 60. Show both legs after $30 and $55 costs, excursion distributions, all expiry counts including zeros, full years, worst open drawdown, removal of the largest five and a 20-session block bootstrap rematching within replicates. Stop if direction reverses in either complete year or after removal of the five strongest paired differences, or if uncertainty includes zero. If overlap is inadequate label inconclusive. Do not tune stops, filters or a model to rescue it. Passing earns a frozen forward simulation only. Reserve genuinely unseen incoming sessions for that test. Log all changes as new IDs with frozen rules, data hashes, test count, results and decision.

## Reproduction

Run Python 3.11+ with numpy, pandas and tzdata from the repository. Run python tools/test_ats01.py for focused checks. Run python tools/ats01.py study archive.zip ats_sources output with the pinned study coverage and five-minute files, mixed ES bars archive and the named sources from inputs.json. baseline_v1.csv is Phase 12, trades.csv is Overnight Levels 01, reconciliation.csv is Phase 9 and tick_audit.csv is the tick pilot. The audit exports data tables. Documentation and package checksums are added separately.

Optional NQ pilot only if data already exists locally. Export unmerged NinjaTrader UTC minute Last bars for NQ 06-26 covering 16 March through 12 June 2026 including the preceding evening. Use a separate folder containing NQ 06-26.Last.txt. Run python tools/ats_nq_minutes.py FOLDER. The packer expects end stamps, preserves incomplete days, refuses overwrites and reports minute counts. Inspect session boundaries and compare with archived events before any cross-market inference. ATS-02 can proceed on ES alone.
