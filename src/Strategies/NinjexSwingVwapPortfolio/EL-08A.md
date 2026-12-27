# EdgeLab EL-08A.2 · Swing VWAP V6 account setup

This build supports simulated orders only. The order router accepts Playback101 and Sim101. PropPreflight is a read-only check of the selected account when the strategy starts. A successful check does not grant permission to trade.

## Install and verify

1. Disable the old strategy instance, confirm that positions and orders are clear, and back up the old file outside the NinjaScript source tree. Replace the existing NinjexSwingVwapPortfolio.cs. Install only one copy. Compile in NinjaTrader 8.
2. Set the platform to Eastern time. Use the matching MNQ expiry, 5-minute Last bars, CME US Index Futures ETH, On bar close, WaitUntilFlat, strategy order quantity, StopCancelClose and Exit on session close disabled. Each strategy loads the matching NQ expiry. Both series must be available. The unsuffixed strategy uses 03-27.
3. Select the routing account in NinjaTrader's native Account field. Select an execution mode under EdgeLab deployment. Old templates default to ObserveOnly if the mode is absent. Check both order permissions every time you load a template.
4. Enable before 07:00 ET on a full session. Check NinjaScript Output for the selected profile, phase, permission result and log path. See [EL-08C.6](EL-08C.md) for short gaps, verified restarts and incomplete playback. Strict named playback requires both series every minute. Monitor simulated positions through the 16:00 ET exit and confirm the account is flat. Exclude shortened sessions.
5. Use an isolated simulator with no downstream copier. A simulator must never be a source of orders for real accounts during this test.

| Execution mode | Native Account field | Permissions and expected result |
| --- | --- | --- |
| ObserveOnly (default) | Use a simulator | Both off. Logs candidate previews without orders, fills or simulated position tracking. |
| Playback101 | Playback101 with Playback connected | Only Allow Playback101 orders on. Select V6Research and Evaluation for the historical baseline. |
| Sim101 | Sim101 with a connected feed and Playback disconnected | Only Allow Sim101 orders on. Select a LucidFlex profile and phase. Check for simulated order acknowledgements. |
| PropPreflight | The specific account being checked | Both off. Choose a LucidFlex profile and enter the exact account name in Expected account. Checks account match, connection, platform settings and primary MNQ exposure at startup. Never submits, cancels or flattens. |

A mismatch at startup leaves the instance in observation mode. Correct the settings while disabled, then restart. A changed route, account object, connection name, profile or phase blocks subsequent entries. See [the native connection settings](EL-08C.md#connection-settings-and-historical-gaps). A halt requires inspection of the simulator's positions and orders. A disconnected strategy cannot guarantee an exit.

## Virtual account profiles

All profiles use the same V6 Control signals, 10-second delay and original brackets. Evaluation starts with 2 MNQ, uses 1 below $1,000 of remaining room and can return to 2 at $1,000. Funded uses 1 MNQ. The virtual floor trails the best closing balance by $2,000 and stops at $100 above starting equity.

- V6Research keeps the original continuous sizing experiment. It has no daily limit or added stop-budget filter.
- LucidFlex50KDaily1200 checks both the virtual drawdown floor and the $1,200 daily loss limit. The daily budget uses this strategy's session P&L. An open mark at the limit requests a simulator shutdown. A closed loss at the limit parks further entries that session.
- LucidFlex50KNoDailyLimit keeps the drawdown check and omits the daily budget.

Both LucidFlex profiles skip an entry if its estimated stop cost reaches either applicable limit. Cost per MNQ uses the stop distance plus two adverse ticks at $0.50 per tick, plus $2 round trip. No bracket is tightened. These checks cannot cap losses through gaps, delayed quotes, rejected orders or slippage. They can change later trade availability, so compare each profile independently in Playback.

By default the LucidFlex evaluation stops taking entries after a qualifying close of at least $3,000 with the best day at most 40% of net. Funded is a separate manual phase. There is no automatic promotion or payout processing. Independent Playback101 runs start fresh on restart. Named annual studies reload the last complete virtual close under their selected data policy. EL-08C.5 restores Sim101 risk within the day and across verified flat closes. The Sim101 budget uses the isolated strategy history and Last marks. The strategy cannot determine actual account room or firm eligibility.

## Annual paired historical playback

For **one unattended Playback101 run**, choose [NinjexSwingVwapPortfolioAnnual](EL-08C.md#automatic-annual-playback) on MNQ 03-26. The same file retains the five original single-pair strategies for manual segments and existing templates. The table shows which pair is used in either workflow. The unsuffixed strategy remains the current single-pair strategy. No recompile is needed between rows.

| Strategy | MNQ primary and NQ secondary | First and last full session ET | Sessions |
| --- | --- | --- | ---: |
| NinjexSwingVwapPortfolio0326 | 03-26 | 2025-12-31 – 2026-03-13 | 50 |
| NinjexSwingVwapPortfolio0626 | 06-26 | 2026-03-16 – 2026-06-12 | 63 |
| NinjexSwingVwapPortfolio0926 | 09-26 | 2026-06-15 – 2026-09-11 | 62 |
| NinjexSwingVwapPortfolio1226 | 12-26 | 2026-09-14 – 2026-12-11 | 63 |
| NinjexSwingVwapPortfolio | 03-27 | 2026-12-14 – 2026-12-23 | 5 reference + 3 forward |

**First paired session** sets the start of a named study. Use the same selection and ID through all five contracts.

- **Dec31_2025** is the default when MNQ data begins at 18:00 ET on 30 December. Start playback before 07:00 ET on 31 December. The reference has no trades that day. Verify the flat checkpoint and the next date of 2 January. The first reference signal is an H short at 10:10 ET on 2 January, with the entry due ten seconds later.
- **Jan02_2026** starts with the first expected trade day if the 31 December feeds are incomplete. Start before 07:00 ET. This omits one additional reference date.
- **Dec30_2025** retains the original EL-08A.1 schedule and checkpoint format for studies with full data that day.

The default calendar uses 243 matched reference dates through 18 December and three additional weekdays, 21–23 December, for forward checks when complete. The reference date list excludes weekends and ten unmatched dates. It does not prove that both feeds contain complete ticks. The historical strategy variants can submit only to Playback101.

### Manual single-pair playback

1. Load Historical tick data for both contracts, including warm-up bars. Select Historical on the Playback connection. Pause before 07:00 Eastern on the first date, for example 06:45. Check each series has data through the close and just after 16:00. Tick data with real bid and ask stamps is preferred.
2. Select the row's MNQ chart and strategy. Use Playback101 for both mode and account. Allow Playback101 orders only. Set LucidFlex50KDaily1200, Evaluation, Continue after qualification on and Annual replay ID to a new value such as MNQYear01. Keep the same ID, profile and first paired session throughout. IDs use 1–32 letters, digits, underscores or hyphens. Keep Expected account blank.
3. In NinjaScript Output verify the next expected date and the simulated order message. Check the first day before accelerating. Look for Candidate, Intent, actual Fill rows, protective stop and target acknowledgement, Checkpoint and Close. Review Skip reasons. A day can legitimately have no trades. An observed qualification is recorded once. Sizing continues under evaluation rules, with both risk checks still active.
4. At each segment end, wait for the next-contract message and confirm flat. Save the Trades grid and the original V6E2 CSV before resetting playback. Disable the strategy. Change to the next pair and repeat. The native account history and the strategy's virtual balance are separate.
5. In EdgeLab, select the consecutive V6E2 logs together in NinjaTrader comparison. Use the Trades grid with its corresponding single log for a separate fill cross-check. Keep forward dates distinct. Expect differences when the virtual risk check skips an entry or MNQ and NQ quotes diverge.

### Recovery and independent tests

Named studies keep one immutable checkpoint per flat complete close in NinjexData/EdgeLab/V6E/Annual/run-ID beneath the NinjaTrader user directory. Keep runs on the same installation. Restart before 07:00 on the next required day. Successful restore carries net, best close, best day and qualification. It never restores an open position, orders or an interrupted intraday session. Inspect the simulator, ensure it is flat and preserve the interrupted CSV separately. Repair missing data before retrying. Investigate missing coverage, a wrong contract, conflicting ID, invalid state or profile mismatch. Opting into a short-gap study changes the data-quality label as described in EL-08C. Never splice a partial run into a completed series. Use a fresh ID to repeat the study from scratch.

Leave Annual replay ID blank for a standalone contract test with fresh virtual equity. Continue after qualification is available only on Playback101 with a LucidFlex evaluation. Leave it off for the usual stop-at-qualification behaviour. Neither setting enables prop orders.

## Validation

From the repository root run `pwsh -NoProfile -File tests/SwingVwap/Test-Playback.ps1`. The harness compiles C# against test doubles and runs no broker connection. It covers the default mode, mismatches, simulated account permissions, account replacement, working orders, virtual risk boundaries, sizing, clock handling, protective orders and timed exits.

For native verification compare the original Playback101 research run with the same dates under each account profile. Check the V6E2 CSV in NinjexData/EdgeLab/V6E under NinjaTrader user data. Keep the filename for EdgeLab comparison. The first row contains the mode and virtual profile, Preview is observation only, Skip gives the reason, and Intent precedes an order attempt. Inspect differences before relying on a comparison.

Before any prop order routing, implement persistent account-level reconciliation, restart and disconnection recovery, protective order verification, and supervised live-feed simulation. Verify the current account agreement and written automation permissions separately.
