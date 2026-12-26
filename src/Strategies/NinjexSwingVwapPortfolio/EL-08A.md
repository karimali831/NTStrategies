# EdgeLab EL-08A · Swing VWAP V6 account setup

This build supports simulated orders only. The order router accepts Playback101 and Sim101. PropPreflight is a read-only check of the selected account when the strategy starts. A successful check does not grant permission to trade.

## Install and verify

1. Disable the old strategy instance, confirm that positions and orders are clear, and back up the old file outside the NinjaScript source tree. Replace the existing NinjexSwingVwapPortfolio.cs. Install only one copy. Compile in NinjaTrader 8.
2. Set the platform to Eastern time. Use MNQ 03-27, 5-minute Last bars, CME US Index Futures ETH, On bar close, WaitUntilFlat, strategy order quantity, StopCancelClose and Exit on session close disabled. The script adds NQ 03-27. Both series must be available. Update both expiry references together before rollover.
3. Select the routing account in NinjaTrader's native Account field. Select an execution mode under EdgeLab deployment. Old templates default to ObserveOnly if the mode is absent. Check both order permissions every time you load a template.
4. Enable before 07:00 ET on a full session. Check NinjaScript Output for the selected profile, phase, permission result and log path. Missing NQ minutes and partial starts disable further entries for the day. Monitor simulated positions through the 16:00 ET exit and confirm the account is flat. Exclude shortened sessions.
5. Use an isolated simulator with no downstream copier. A simulator must never be a source of orders for real accounts during this test.

| Execution mode | Native Account field | Permissions and expected result |
| --- | --- | --- |
| ObserveOnly (default) | Use a simulator | Both off. Logs candidate previews without orders, fills or simulated position tracking. |
| Playback101 | Playback101 with Playback connected | Only Allow Playback101 orders on. Select V6Research and Evaluation for the historical baseline. |
| Sim101 | Sim101 with a connected feed and Playback disconnected | Only Allow Sim101 orders on. Select a LucidFlex profile and phase. Check for simulated order acknowledgements. |
| PropPreflight | The specific account being checked | Both off. Choose a LucidFlex profile and enter the exact account name in Expected account. Checks account match, connection, platform settings and primary MNQ exposure at startup. Never submits, cancels or flattens. |

A mismatch at startup leaves the instance in observation mode. Correct the settings while disabled, then restart. A changed route, account object, connection, profile or phase blocks subsequent entries. A halt requires inspection of the simulator's positions and orders. A disconnected strategy cannot guarantee an exit.

## Virtual account profiles

All profiles use the same V6 Control signals, 10-second delay and original brackets. Evaluation starts with 2 MNQ, uses 1 below $1,000 of remaining room and can return to 2 at $1,000. Funded uses 1 MNQ. The virtual floor trails the best closing balance by $2,000 and stops at $100 above starting equity.

- V6Research keeps the original continuous sizing experiment. It has no daily limit or added stop-budget filter.
- LucidFlex50KDaily1200 checks both the virtual drawdown floor and the $1,200 daily loss limit. The daily budget uses this strategy's session P&L. An open mark at the limit requests a simulator shutdown. A closed loss at the limit parks further entries that session.
- LucidFlex50KNoDailyLimit keeps the drawdown check and omits the daily budget.

Both LucidFlex profiles skip an entry if its estimated stop cost reaches either applicable limit. Cost per MNQ uses the stop distance plus two adverse ticks at $0.50 per tick, plus $2 round trip. No bracket is tightened. These checks cannot cap losses through gaps, delayed quotes, rejected orders or slippage. They can change later trade availability, so compare each profile independently in Playback.

The LucidFlex evaluation stops taking entries after a qualifying close of at least $3,000 with the best day at most 40% of net. Funded is a separate manual phase. There is no automatic promotion or payout processing. All equity, best close and daily state start fresh on restart. Only this instance's simulated fills and Last marks count. The strategy cannot determine actual account room or firm eligibility.

## Validation

From the repository root run `pwsh -NoProfile -File tests/SwingVwap/Test-Playback.ps1`. The harness compiles C# against test doubles and runs no broker connection. It covers the default mode, mismatches, simulated account permissions, account replacement, working orders, virtual risk boundaries, sizing, clock handling, protective orders and timed exits.

For native verification compare the original Playback101 research run with the same dates under each account profile. Check the V6E2 CSV in NinjexData/EdgeLab/V6 under NinjaTrader user data. Keep the filename for EdgeLab comparison. The first row contains the mode and virtual profile, Preview is observation only, Skip gives the reason, and Intent precedes an order attempt. Inspect differences before relying on a comparison.

Before any prop order routing, implement persistent account-level reconciliation, restart and disconnection recovery, protective order verification, and supervised live-feed simulation. Verify the current account agreement and written automation permissions separately.
