# EdgeLab EL-08C · Simulator acceptance checklist

This build only places simulated orders on Playback101 or Sim101. The monitor and prop preflight remain read-only. A historical replay cannot verify provider balances, connection recovery or real fill quality.

## Preserve the current run

- [ ] Leave the installed build unchanged through the original annual study. At each contract boundary wait for a flat checkpoint, then export the Trades grid and copy the original V6E2 CSV before resetting playback. Preserve the study folder separately.
- [ ] For the December 31 start, expect 50 complete 03-26 sessions ending March 13, then the March 16 checkpoint for 06-26. Use the [paired expiry schedule](EL-08A.md) for the four remaining segments. Record any Halt, Skip, missing day, late counts or unverified close. Review unexpected differences before deployment.
- [ ] Keep the existing checkpoint history intact. Use a fresh annual ID for each new replay. No downstream copier, live orders or shared manual trading during any simulator test.

## Install and compare

1. With instances disabled and the simulator flat, back up the old file outside the source tree. Replace the single strategy file and compile in NinjaTrader 8. Check Output for EL-08C. Select Eastern time, matching MNQ and NQ expiries, MNQ five-minute Last, CME US Index Futures ETH, On bar close, Wait until flat, strategy quantity, Per entry execution brackets, StopCancelClose and StopStrategy for connection loss. Disable exit on session close.
2. Use Playback101 with only its own permission enabled. Use the 50K daily-limit profile, Evaluation, Continue after qualification and the original first paired session. Start before 07:00 ET. First compare a short slower run through the January 5 close with a Max run on the **same EL-08C build**. Follow [the comparison procedure](EL-08B.md). Use different IDs, identical dates, warm-up and data. The comparator intentionally rejects mixed builds.
3. For cross-version review use EdgeLab comparison and the original Trades exports. Check signals, stop/target distances, fill quantities, prices, execution times, fees, end-of-day balances and discrepancies. Keep reference and forward results separate.

## Record a pass, failure or untested result for every row

| Test | Expected evidence |
| --- | --- |
| Observation and wrong account | No Intent or orders. Check the reason in Output. An existing position or working order anywhere on the simulator, a second writer, an old unresolved entry or a stop flag must block arming. |
| January 2 H short | First reference intent near 10:10:10 ET. Inspect the native Orders and Executions grids. When split, each partial fill needs its own matching stop and target, correct side and prices, with a distinct OCO group per pair. Check Protected, both exits, sibling cancellations, Reconciled and flat. |
| January 5 and later losing trades | Review both D shorts and the E long against reference. Verify a stop cancels the paired target. Check partial exits leave coverage for the remaining quantity. Investigate every extra or missing signal. |
| Timed exit and rollover | Check the 16:00 ET exit, no remaining position or working orders, one checkpoint and Close per eligible date, 540 minutes without gaps. Check balances and evaluation state across all five expiry pairs. |
| Budget limits | Check projected cost skips, sizing below and at $1,000 room, daily parking, floor protection, qualification and continuation. Check a separate funded simulation uses one MNQ. Mark unobserved scenarios untested. |
| Restart and duplicate protection | In a separate disposable simulation verify a duplicate chart cannot arm. Restart a named study from its last complete flat close. Unexpected open positions or orders must prevent adoption. A pending marker must block restart until reviewed. |
| Missing protection, changed quantity, rejection and duplicate callbacks | Run the automated harness below. Verify a single halt and no second entry. Confirm native behavior separately if encountered in simulation. Never deliberately remove protection from a real position. |
| Stop and disconnect | Use disposable simulator runs. Try the stop file while flat and during a simulated trade. Check the stop request, actual cancellation and position status separately. Test a connection interruption while flat, then under supervised simulated exposure. Confirm no automatic re-entry on reconnect. |
| Account monitor | Disconnect Playback and follow [EL-08B](EL-08B.md). Compare cash, net liquidation, daily room, lowest value, verified floor and flat restart with the account. Check the monitor never routes orders. |
| Sim101 live feed | With Playback disconnected, confirm Sim101 only and no copier. Verify the connection, actual bracket acknowledgements, fills, time exit, unexpected position changes and watchdog under supervision. Recheck the account after every fault. |

## Emergency stop and restart

The local helper writes a file. It cannot close an account by itself. Use the following from the repository root in PowerShell. Replace Playback101 with Sim101 when testing that simulator. For a custom NinjaTrader user directory pass `-UserDataDir` and check the resulting path against Output.

```powershell
$helper = './tests/SwingVwap/Set-SimulatorStop.ps1'
& $helper -Account Playback101 -Action Stop
& $helper -Account Playback101 -Action Status
```

Alternatively create the exact empty file printed in Output, usually `NinjexData/EdgeLab/V6E/Safety/Playback101.stop` under NinjaTrader user data. Ensure Windows did not append .txt. Check NinjaTrader immediately. If a disconnect, paused engine or platform error prevents shutdown, intervene in the simulator directly. A Halt or stop flag does not prove that positions or orders are clear.

The strategy requests a shutdown for its own simulated exposure when the route is valid and positions agree. Native order errors use NinjaTrader StopCancelClose. On loss of the order connection or disagreement it blocks entries and requires reconciliation. It cannot submit an exit through a disconnected route. It never takes over an existing position.

After a halt, disable all instances. Verify the account, instrument, order history, positions, working orders, fills and last completed checkpoint. Resolve any outstanding exposure manually. Only once flat with no working orders and a reviewed history, archive the failure markers.

```powershell
& $helper -Account Playback101 -Action Reset -VerifiedFlatNoWorkingOrders
```

Reset is an operator acknowledgement. It cannot inspect NinjaTrader. It takes the exclusive simulator lock and archives the .pending and .stop files. It does not start a strategy or edit annual checkpoints. Preserve interrupted logs separately. Replay an incomplete day from before 07:00 ET using the last confirmed annual checkpoint. Standalone simulator runs still start with fresh virtual risk. AccountMonitor maintains a separate read-only risk history.

## Timing and test boundaries

Playback uses the paired instrument clocks for execution deadlines. Sim101 adds a wall-clock watchdog. The stop-file check runs through a NinjaScript custom event roughly every 250 ms when the platform is responsive, and before each entry. The initial bracket grace is three seconds, then one second after a coverage change to accommodate order and execution callback sequencing. Entry and time-exit timeouts are ten seconds. A two-second position discrepancy, three-second unsettled exit or fifteen-second Sim101 MNQ feed outage during exposure triggers a halt. These are detection thresholds, never guarantees of an exit or maximum loss.

Run `pwsh -NoProfile -File tests/SwingVwap/Test-Playback.ps1` from the repository root. This uses test doubles. Preserve the native logs and order grids for validation. A correct synthetic run cannot establish that the provider exposes the necessary order identities, OCO values, price events or account fields.

[NinjaTrader order states and identity](https://docs.ninjatrader.com/ninjascript/order) · [Execution callbacks](https://static.ninjatrader.com/support/helpGuides/nt8/onexecutionupdate.htm) · [CloseStrategy](https://docs.ninjatrader.com/ninjascript/closestrategy) · [Connection loss handling](https://docs.ninjatrader.com/ninjascript/connectionlosshandling)
