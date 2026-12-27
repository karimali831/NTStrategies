# EdgeLab EL-08C.2 · Simulator acceptance checklist

This build only places simulated orders on Playback101 or Sim101. The monitor and prop preflight remain read-only. A historical replay cannot verify provider balances, connection recovery or real fill quality.

## Preserve the current run

- [ ] Keep strict results separate. If continuing an existing ID under a different build, archive its folder first and record the version boundary. At each contract boundary wait for a flat checkpoint, then export the Trades grid and copy the original V6E2 CSV before resetting playback. Preserve the study folder separately.
- [ ] For the December 31 start, expect 50 complete 03-26 sessions ending March 13, then the March 16 checkpoint for 06-26. Use the [paired expiry schedule](EL-08A.md) for the four remaining segments. Record any Halt, Skip, missing day, late counts or unverified close. Review unexpected differences before deployment.
- [ ] Keep existing checkpoints intact. A replay from scratch needs a fresh ID. No downstream copier, live orders or shared manual trading during any simulator test.

## Install and compare

1. With instances disabled and the simulator flat, back up the old file outside the source tree. Replace the single strategy file and compile in NinjaTrader 8. Check Output for EL-08C.2. Select Eastern time, matching MNQ and NQ expiries, MNQ five-minute Last, CME US Index Futures ETH, On bar close, Wait until flat, strategy quantity, Per entry execution brackets and StopCancelClose for order errors. Record the native connection-loss setting. Disable exit on session close.
2. Use Playback101 with only its own permission enabled. Use the 50K daily-limit profile, Evaluation, Continue after qualification and the original first paired session. Start before 07:00 ET. First compare a short slower run through the January 5 close with a Max run on the **same EL-08C.2 build**. Follow [the comparison procedure](EL-08B.md). Use different IDs, identical dates, warm-up and data. The comparator intentionally rejects mixed builds.
3. For cross-version review use EdgeLab comparison and the original Trades exports. Check signals, stop/target distances, fill quantities, prices, execution times, fees, end-of-day balances and discrepancies. Keep reference and forward results separate.

## Record a pass, failure or untested result for every row

| Test | Expected evidence |
| --- | --- |
| Observation and wrong account | No Intent or orders. Check the reason in Output. An existing position or working order anywhere on the simulator, a second writer, an old unresolved entry or a stop flag must block arming. |
| January 2 H short | First reference intent near 10:10:10 ET. Inspect the native Orders and Executions grids. When split, each partial fill needs its own matching stop and target, correct side and prices, with a distinct OCO group per pair. Check Protected, both exits, sibling cancellations, Reconciled and flat. |
| January 5 and later losing trades | Review both D shorts and the E long against reference. Verify a stop cancels the paired target. Check partial exits leave coverage for the remaining quantity. Investigate every extra or missing signal. |
| Timed exit and rollover | Check the 16:00 ET exit, no remaining position or working orders, one checkpoint and Close per eligible date, 540 minutes without gaps on a clean run. Review every incomplete day separately. Check balances and evaluation state across all five expiry pairs. |
| Budget limits | Check projected cost skips, sizing below and at $1,000 room, daily parking, floor protection, qualification and continuation. Check a separate funded simulation uses one MNQ. Mark unobserved scenarios untested. |
| Restart and duplicate protection | In a separate disposable simulation verify a duplicate chart cannot arm. Restart a named study from its last complete flat close. Unexpected open positions or orders must prevent adoption. A pending marker must block restart until reviewed. |
| Missing protection, changed quantity, rejection and duplicate callbacks | Run the automated harness below. Verify a single halt and no second entry. Confirm native behavior separately if encountered in simulation. Never deliberately remove protection from a real position. |
| Stop and disconnect | Use disposable simulator runs. Try the stop file while flat and during a simulated trade. Check the stop request, actual cancellation and position status separately. Test a connection interruption while flat, then under supervised simulated exposure. Confirm no automatic re-entry on reconnect. |
| Account monitor | Disconnect Playback and follow [EL-08B](EL-08B.md). Compare cash, net liquidation, daily room, lowest value, verified floor and flat restart with the account. Check the monitor never routes orders. |
| Sim101 live feed | With Playback disconnected, confirm Sim101 only and no copier. Verify the connection, actual bracket acknowledgements, fills, time exit, unexpected position changes and watchdog under supervision. Recheck the account after every fault. |

## Connection settings and historical gaps

NinjaTrader controls the strategy lifecycle on connection loss. EL-08C.2 leaves the selected policy intact, including Keep running. It does not override Relay or reconnect adapters. Test with a separate simulator and no copier.

1. Start connected. In Keep running mode interrupt the feed while flat, with a pending entry and during a protected simulated position in separate trials. A status event alone should produce no Halt, CloseStrategy request or duplicate order. Check actual positions, working stops, targets and OCO groups after reconnect. Fills may have occurred while offline.
2. Confirm that an unavailable order route skips an entry due then. No missed entry is queued. For a pending submission the existing marker stays in place. The next online checks allow a fresh timeout window for callbacks. A time exit requires an available route and a subsequent MNQ tick. Inspect exposure immediately if offline near the close.
3. A reconnect can replace the connection object for the same selected account and named route. A different account or route, a rejected order, missing protection, unresolved position mismatch, risk limit or explicit emergency stop remains an independent failure. A native stop or restart still requires checking the account and outstanding markers. Never assume automatic adoption of orders.
4. The minute check measures data coverage independently of connection status. Compare the first missing minute, count and surrounding timestamps with the Last export for that instrument.

## Short gaps

The strategy cannot detect every missing tick. A jump over a full minute cancels any pending signal. No synthetic bars or catch-up orders are created. New submissions still require a valid MNQ quote, timely MNQ trigger, recent NQ tick and normal account and risk checks.

- NQ drives signals. Up to five missing minutes in total per session can be tolerated. The engine keeps the observed cumulative VWAP, resets its swing comparisons and waits for new complete five-minute windows and model lookbacks. A COpen comparison needs 61 minutes of history. Above the budget new signals stay off until the next session. Risk checks and exits continue.
- MNQ provides execution prices. Outside named playback a gap invalidates the outstanding signal. A fresh setup can trade after fresh prices return. An open position still needs active supervision. A stopped feed can prevent a timely exit.
- Strict named Playback101 remains the default. It rejects any missing minute. To continue a named study for research, check **Continue through short gaps (incomplete results)** under Playback101 study. Leave it selected in later segments. The allowance is five missing minutes per feed per day, including the endpoints of each missing interval. Missing session boundaries, skipped days, a larger gap or missing MNQ minutes during pending orders or exposure still prevent advancement. Avoid treating mixed-build results as a validation of one release.
- When an affected day closes flat, the log records Gap=True and the saved checkpoint has an Incomplete label. Strict loading refuses this history. The strict playback comparison utility intentionally rejects these logs. Count affected sessions separately and keep the CSV with the checkpoint. The option does not recover unobserved VWAP volume, trades or price paths.

## Sim101 restart recovery

Recovery is always enabled for the Sim101 order route. This is a local, same-day simulator safeguard. The simulated ledger uses this strategy's fills and modelled costs. AccountMonitor has a separate read-only balance history. There is no prop order route.

1. Start a fresh isolated simulator with no other trading activity before 07:00 Eastern. The first eligible tick opens or verifies the daily session. A fresh baseline at or after 09:30 is rejected. An incomplete morning can still leave too little NQ history to trade. Do not set an annual ID for Sim101.
2. Set **Max losing trades per day (Sim101, 0 = unlimited)** before the first run. The default preserves the original portfolio. Set 1 to park after one net losing round trip. The daily dollar budget applies independently when enabled. Changing the count limit, profile, phase, expiry or named route cannot reset the same-day session.
3. Wait for Reconciled and confirm no working orders or exposure before a planned restart. On the first eligible tick after re-enable, check Recovered, trades, wins, losses, daily net, parked and fills. No position is adopted. A partial minute is discarded and missed signals are never resubmitted.
4. Sim101.session under NinjexData/EdgeLab/V6E/Safety holds the modelled position budget, daily totals and locks, submitted signal keys, execution fingerprints and completed NQ minutes. Writes use a temporary file and atomic replacement under the simulator lease. Before trading, the strategy compares current-session account executions by ID, instrument, side, quantity and price. Missing or extra fills, corrupt or interrupted history, or an unsettled trade block entries. Missing account data after a platform restart may require manual reconciliation.
5. Check a losing stop followed by a flat restart under both a one-loss cap and the normal dollar limit. Verify a later eligible trade is permitted only when limits allow. Test stale and extra account executions on a disposable simulator. Never delete or reset recovery files to unlock a same-day trade. The stop helper cannot clear a loss lock or reconcile a damaged session.
6. This does not establish broker-level recovery. For any future funded route require independent account history, balances, open orders and risk-floor reconciliation. Keep live orders disabled until tested in NinjaTrader.


## Emergency stop and restart

The local helper writes a file. It cannot close an account by itself. Use the following from the repository root in PowerShell. Replace Playback101 with Sim101 when testing that simulator. For a custom NinjaTrader user directory pass `-UserDataDir` and check the resulting path against Output.

```powershell
$helper = './tests/SwingVwap/Set-SimulatorStop.ps1'
& $helper -Account Playback101 -Action Stop
& $helper -Account Playback101 -Action Status
```

Alternatively create the exact empty file printed in Output, usually `NinjexData/EdgeLab/V6E/Safety/Playback101.stop` under NinjaTrader user data. Ensure Windows did not append .txt. Check NinjaTrader immediately. If a disconnect, paused engine or platform error prevents shutdown, intervene in the simulator directly. A Halt or stop flag does not prove that positions or orders are clear.

The strategy requests a shutdown for its own simulated exposure when the route is valid and positions agree. Native order errors use NinjaTrader StopCancelClose. A position disagreement requires reconciliation. It cannot submit an exit through a disconnected route. It never takes over an existing position.

After a halt, disable all instances. Verify the account, instrument, order history, positions, working orders, fills and last completed checkpoint. Resolve any outstanding exposure manually. Only once flat with no working orders and a reviewed history, archive the failure markers.

```powershell
& $helper -Account Playback101 -Action Reset -VerifiedFlatNoWorkingOrders
```

Reset is an operator acknowledgement. It cannot inspect NinjaTrader. It takes the exclusive simulator lock and archives the .pending and .stop files. It does not start a strategy or edit annual checkpoints. Preserve interrupted logs separately. Replay an incomplete day from before 07:00 ET using the last confirmed annual checkpoint. Independent Playback101 runs still start with fresh virtual risk. Sim101 always applies the recovery checks above. AccountMonitor maintains a separate read-only risk history.

## Timing and test boundaries

Playback uses the paired instrument clocks for execution deadlines. Sim101 adds a wall-clock watchdog. The stop-file check runs through a NinjaScript custom event roughly every 250 ms when the platform is responsive, and before each entry. The initial bracket grace is three seconds, then one second after a coverage change to accommodate order and execution callback sequencing. Entry and time-exit timeouts are ten seconds. A two-second position discrepancy or three-second unsettled exit can trigger a halt. During Sim101 exposure, fifteen seconds without MNQ Last data produces a warning only. These are detection thresholds, never guarantees of an exit or maximum loss.

Run `pwsh -NoProfile -File tests/SwingVwap/Test-Playback.ps1` from the repository root. This uses test doubles. Preserve the native logs and order grids for validation. A correct synthetic run cannot establish that the provider exposes the necessary order identities, OCO values, price events or account fields.

[NinjaTrader order states and identity](https://docs.ninjatrader.com/ninjascript/order) · [Execution callbacks](https://static.ninjatrader.com/support/helpGuides/nt8/onexecutionupdate.htm) · [CloseStrategy](https://docs.ninjatrader.com/ninjascript/closestrategy) · [Connection loss handling](https://docs.ninjatrader.com/ninjascript/connectionlosshandling)
