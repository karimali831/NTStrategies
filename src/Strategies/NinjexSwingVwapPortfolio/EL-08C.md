# EdgeLab EL-08C.8G · Simulator acceptance checklist

For a dashboard export, follow the [blueprint instructions](EL-08C.8C.md). The V6E2 comparison instructions below apply to **Built-in V6 Control**.

This build only places simulated orders on Playback101 or Sim101. The monitor and prop preflight remain read-only. A historical replay cannot verify provider balances, connection recovery or real fill quality.

## Automatic annual playback

Use one annual strategy instance on Playback101. Pick the primary contract for the next uncompleted session. This is the 2025–26 paired study. The [five contract windows](EL-08A.md#annual-paired-historical-playback) run from 03-26 through 03-27. For shorter runs the original single-pair templates remain available.

1. Pause Playback. Save any existing reports and back up the annual study folder before changing builds. Confirm Playback101 is flat with no working orders, turn off downstream copying, disable the previous strategies and compile the replacement file once. Leave all other Playback101 order strategies disabled.
2. Load Historical ticks for **both MNQ and NQ** for all required expiries, with warm-up and a print at or after 16:00 ET on each included day. Select a Playback range covering the study through 23 December 2026. Pause before 07:00 ET on the first requested date, for example 06:45. For a replay from scratch with the default start, include 30 December 2025 for warm-up and begin before 07:00 ET on 31 December.
3. Pick the matching annual strategy and **5-minute Last** primary from the table below. Leave the primary unchanged during continuous playback. Each strategy includes the later pairs and rolls automatically. The single-contract strategies without Annual in the name have different behaviour.
4. Set account and execution mode to **Playback101**, allow Playback101 orders only, select **LucidFlex50KDaily1200**, **Evaluation** and **Continue after qualification**. Leave Expected account blank. Save one template. A blank annual replay ID is rejected.
5. For a fresh full run select **Dec31_2025** and a unique ID. The annual defaults select Playback101, LucidFlex50KDaily1200, Evaluation, Continue after qualification, built-in Control and both recovery options. Order permissions start off and the annual ID starts blank. Check saved templates for older settings.
6. To resume, keep the original ID, first paired session, blueprint and profile. The saved dates must form a continuous chain. An existing short gap requires the short-gap option. A parked or skipped session requires both switches. Start before 07:00 ET on the next required date. Replaying earlier ticks under that ID ignores completed dates.
7. Check Output for **EL-08C.8F**, **Selected**, the expected next date and **Playback101 simulated orders**. An enabled strategy showing **Observe only** cannot submit. Verify the first expected signal, quantity, native orders and protective brackets before accelerating.

### Choose the primary when enabling an instance

| Next session in the saved schedule | Annual strategy | Primary | Series |
|---|---|---|---|
| 30 Dec 2025 to 13 Mar 2026 | NinjexSwingVwapPortfolioAnnual | MNQ 03-26 | 10 |
| 16 Mar to 12 Jun 2026 | NinjexSwingVwapPortfolioAnnual0626 | MNQ 06-26 | 8 |
| 15 Jun to 11 Sep 2026 | NinjexSwingVwapPortfolioAnnual0926 | MNQ 09-26 | 6 |
| 14 Sep to 11 Dec 2026 | NinjexSwingVwapPortfolioAnnual1226 | MNQ 12-26 | 4 |
| 14 to 23 Dec 2026 | NinjexSwingVwapPortfolioAnnual0327 | MNQ 03-27 | 2 |

The chart must match the strategy name. Use CME US Index Futures ETH, On bar close and Bars required to trade 1. The checkpoint controls the next eligible pair. Starting on a later contract cannot skip missing checkpoints. A previously loaded earlier primary can continue across rolls if it has sufficient history. An expired primary without bars can cause NinjaTrader to ignore managed orders. The annual guard halts before recording an intent or marking the session complete when this happens. Load warm-up bars on the correct primary and replay the uncompleted date. Never lower the threshold to bypass this check.

### July restart example

With a Dec31_2025 study closed through Thursday 16 July 2026, retain the original folder under `Documents/NinjaTrader 8/NinjexData/EdgeLab/V6E/Annual/run-<ID>` and keep a backup outside the run directory. Use the original ID without the `run-` prefix. Leave a pre-blueprint study on **Built-in V6 Control**. Never delete a checkpoint or create a pin to enable a restart.

Check **Last ticks** for both September contracts, especially 10:59 through 12:05 ET on 17 July. The Minute list alone cannot verify tick coverage. Use **NinjexSwingVwapPortfolioAnnual0926** on **MNQ 09-26**. It includes the December and March pairs. Pause Historical Playback at 06:45 ET on 17 July. Enable the annual instance and verify **Selected MNQ / NQ 09-26**, **next 2026-07-17**, the previous net, remaining room and quality totals before pressing Play. If these differ, stop and check the folder and settings. The first new checkpoint should be `20260717.state`, followed by **Next 2026-07-20 MNQ 09-26**. Keep a record of the build change and the prior partial CSV. Never count two attempts at the same date.

One account lock and one study lock stay held throughout. After each flat Close the strategy checks the next date, announces **Rolled to** on a contract change and opens a separate V6E2 CSV when that pair starts. The first trading dates for the handoffs are 16 March, 15 June, 14 September and 14 December 2026. Keep Playback running across those boundaries. There is no template change or intermediate export. If the run stops, inspect the log, account and saved checkpoints before restarting. Never remove a lock to force another writer.

At **Complete**, confirm flat and save the Playback101 Trades export before resetting Playback. Keep every original contract CSV. A full uninterrupted run produces five. Submit consecutive logs together to EdgeLab. For a grid cross-check use the same strategy and dates as the selected logs and an importer that recognises the Annual strategy. Short-gap sessions remain incomplete. A restarted segment has a new CSV.

### Native checks for the first annual run

- Verify all series in the selected row load and the active pair has fresh quotes and bars. Verify that the orders, protection and timed exit use the selected MNQ expiry after rollover. Check the first rollover in NinjaTrader before relying on unattended operation. The synthetic harness checks routing but cannot prove native data subscription, fill or performance behaviour.
- NinjaTrader recommends [fixed series declarations during Configure](https://static.ninjatrader.com/support/helpGuides/nt8/adddataseries.htm). Each annual type fixes its subscriptions at compile time. Quotes, positions and orders use the selected series index. Only the recorded expiry pairs and dates are supported. Extending the study requires reviewing the fixed subscriptions and calendar.

## Preserve a manual run

- [ ] Keep strict results separate. If continuing an existing ID under a different build, archive its folder first and record the version boundary. At each contract boundary wait for a flat checkpoint, then export the Trades grid and copy the original V6E2 CSV before resetting playback. Preserve the study folder separately.
- [ ] For the December 31 start, expect 50 complete 03-26 sessions ending March 13, then the March 16 checkpoint for 06-26. Use the [paired expiry schedule](EL-08A.md) for the four remaining segments. Record any Halt, Skip, missing day, late counts or unverified close. Review unexpected differences before deployment.
- [ ] Keep existing checkpoints intact. A replay from scratch needs a fresh ID. No downstream copier, live orders or shared manual trading during any simulator test.

## Install and compare

1. With instances disabled and the simulator flat, back up the old file outside the source tree. Replace the single strategy file and compile in NinjaTrader 8. Check Output for EL-08C.8F on Annual and EL-08C.8C on single pairs. Select Eastern time, matching MNQ and NQ expiries, MNQ five-minute Last, CME US Index Futures ETH, On bar close, Wait until flat, strategy quantity, Per entry execution brackets and StopCancelClose for order errors. Record the native connection-loss setting. Disable exit on session close.
2. Use Playback101 with only its own permission enabled. Use the 50K daily-limit profile, Evaluation, Continue after qualification and the original first paired session. Start before 07:00 ET. First compare a short slower run through the January 5 close with a Max run on the **same build**. Follow [the comparison procedure](EL-08B.md). Use different IDs, identical dates, warm-up and data. The comparator intentionally rejects mixed builds.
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

NinjaTrader controls the strategy lifecycle on connection loss. EL-08C.5 leaves the selected policy intact, including Keep running. It does not override Relay or reconnect adapters. Test with a separate simulator and no copier.

1. Start connected. In Keep running mode interrupt the feed while flat, with a pending entry and during a protected simulated position in separate trials. A status event alone should produce no Halt, CloseStrategy request or duplicate order. Check actual positions, working stops, targets and OCO groups after reconnect. Fills may have occurred while offline.
2. Confirm that an unavailable order route skips an entry due then. No missed entry is queued. For a pending submission the existing marker stays in place. The next online checks allow a fresh timeout window for callbacks. A time exit requires an available route. Playback101 also needs a subsequent MNQ tick. Sim101 has an independent timer. Inspect exposure immediately if offline near the close.
3. A reconnect can replace the connection object for the same selected account and named route. A different account or route, a rejected order, missing protection, unresolved position mismatch, risk limit or explicit emergency stop remains an independent failure. A native stop or restart still requires checking the account and outstanding markers. Never assume automatic adoption of orders.
4. The minute check measures data coverage independently of connection status. Compare the first missing minute, count and surrounding timestamps with the Last export for that instrument.

## Short gaps

The strategy cannot detect every missing tick. A jump over a full minute cancels any pending signal. No synthetic bars or catch-up orders are created. New submissions still require a valid MNQ quote, timely MNQ trigger, recent NQ tick and normal account and risk checks.

- NQ drives signals. Up to five missing minutes in total per session can be tolerated. The engine keeps the observed cumulative VWAP, resets its swing comparisons and waits for new complete five-minute windows and model lookbacks. A COpen comparison needs 61 minutes of history. Above the budget new signals stay off until the next session. Risk checks and exits continue.
- MNQ provides execution prices. Outside named playback a gap invalidates the outstanding signal. A fresh setup can trade after fresh prices return. An open position still needs active supervision. A stopped feed can prevent a timely exit.
### Annual historical research policies

| Continue through short gaps | Resume after incomplete days | Effect |
| --- | --- | --- |
| Off | Ignored | Strict. Stop on the first missing minute. |
| On | Off | Allow up to five interior missing minutes per feed per day. Halt on missing boundaries, absent days or larger gaps. |
| On | On | Annual default. Keep the short-gap rule. On a larger gap or partial session, cancel pending ideas and block entries for the rest of that day. |

Single-pair strategies retain their original strict default and short-gap option. These policies do not relax the Sim101 route, account checks or loss limits.

- **Incomplete** records short gaps. **Parked** retains observed fills and stops further entries for that day. A healthy MNQ feed can still manage a protected position through an NQ signal gap. A missing execution minute while exposed or awaiting settlement stops the study.
- **Skipped** records an entirely absent eligible day with no change to the ledger. Detect it only from the immediately following session after an observed flat close in the same run. A missing close on a partially observed day also requires verified flat settlement. Session timestamps used to record absent boundaries are accounting markers. No prices or fills are invented.
- A cold start after the opening minute without pre-open data, a start beyond the checkpoint date, a multi-session jump, a missing final close without later evidence, an unresolved order or a failed safety check cannot silently advance the ledger. Disable and reconcile before resuming. A final day without a close remains uncommitted.
- All affected days have `Gap=True`, a Quality event and a tagged checkpoint. Counts persist across restarts. Treat the study as provisional. Use a separate clean ID for strict comparisons. The parity utility rejects affected logs and mixed builds.
- To test in an isolated PowerShell 7 process run `pwsh -NoProfile -File tests/SwingVwap/Test-Playback.ps1` from the repository root. Synthetic callbacks verify accounting and routing. Verify actual historical tick coverage and execution separately in NinjaTrader.

## EL-08C.8G · Forward session warm-up

Use a separate forward installation. Leave annual Playback101 on its current build. Warm-up runs automatically only on the armed Sim101 route. It uses the connected NinjaTrader history service or cache. It does not read Databento archives or place historical orders.

### First supervised session

1. Compile the portfolio on the forward VPS. Disconnect Playback, disable copying and verify Sim101 has no exposure or working orders. Check the clock, Eastern time zone and both live feeds. Use the ordinary **NinjexSwingVwapPortfolio** on **MNQ 03-27**, five-minute Last, CME US Index Futures ETH. The fixed secondary instrument is NQ 03-27. Confirm access to NQ Last tick history for a possible recovery.
2. Aim for 06:45 ET. Use Built-in V6 Control, Sim101 account and execution mode, LucidFlex50KDaily1200, Evaluation. Enable only Allow Sim101 orders. Keep the annual ID empty and Continue after qualification off. Zero losing trades limit means the count cap is disabled. Use Write monitor status for the heartbeat. Verify Output says EL-08C.8G and Sim101 simulated orders.
3. Confirm Baseline or Carry on the first eligible tick, plus SignalLive from 07:00 ET or Warmup followed by WarmupReady. Confirm recent NQ and MNQ ticks in the monitor. A history event alone cannot verify quotes, working orders or protection. Record a quiet day even if no setup qualifies.
4. If there is an entry, reconcile the intent, order acknowledgement, actual fill, protective orders, exit and Reconciled event. Keep the strategy connected through 16:00 ET and verify one flat Close. Save the original CSV and the corresponding NinjaTrader Log and Executions. Keep the Safety directory intact.

### Recovery acceptance

- A first baseline still needs an eligible print before 09:30 ET. Only a verified same-day restart can resume later. Recovered means the local ledger and executions matched. It does not establish NQ coverage.
- A late first NQ print after the opening minute, enabling partway through 07:00 or exceeding the five-minute signal gap budget starts recovery while flat. A brief verified restart keeps the existing saved-minute and short-gap logic. An exposure or unsettled entry prevents a rebuild. Existing exit supervision remains active.
- The strategy drops the joining minute from the live path. For a 09:10 start the cut is 09:11 ET. From that boundary it buffers live NQ Last prints. After three seconds it requests a same-day [NinjaTrader BarsRequest](https://ninjatrader.com/support/helpguides/nt8/barsrequest.htm) for one-tick Last bars. The historical path uses only 07:00 through 09:10 inclusive, plus a timestamp at or beyond 09:11 to verify the end. Every minute must contain data. Saved completed minutes must match high, low, last, volume and price-volume exactly. This verifies minute coverage and cannot prove that every individual tick was delivered.
- Live prints received during the request advance signal context only. Only subsequent confirmations can start orders. The history check never reconstructs MNQ quotes, trades, balances or risk. A late start can still produce a Gap or incomplete Close for missing MNQ coverage.
- The buffer is limited to 200,000 prints and two minutes after the cut. A gap, conflict, timeout or disconnect during warm-up blocks entries for the session on this instance. Check the first diagnostic, the provider and both instruments. Preserve the ledger and reconcile before any restart. If coverage is uncertain, skip the session.
- On a separate supervised simulator, compare a late start with uninterrupted capture for the same morning. Verify no backdated Candidate, Intent or Fill, compare the first eligible future signal and confirm a same-day restart preserves losses and daily locks. The repository harness exercises synthetic callbacks. Native provider timing and fill behaviour require this platform check.

## Sim101 restart recovery

Recovery is always enabled for the Sim101 order route. This safeguard uses local state across sessions on the same machine. The simulated ledger uses this strategy's fills and modelled costs. AccountMonitor has a separate read-only balance history. There is no prop order route.

1. Start a fresh isolated simulator with no other trading activity before 07:00 Eastern. The first eligible tick opens or verifies the daily session. A fresh baseline at or after 09:30 is rejected. An incomplete morning can still leave too little NQ history to trade. Do not set an annual ID for Sim101.
2. Set **Max losing trades per day (Sim101, 0 = unlimited)** before the first run. The default preserves the original portfolio. Set 1 to park after one net losing round trip. The daily dollar budget applies independently when enabled. Changing the count limit, profile, phase, expiry or named route cannot reset the same-day session.
3. Wait for Reconciled and confirm no working orders or exposure before a planned restart. On the first eligible tick after re-enable, check Recovered, trades, wins, losses, daily net, parked and fills. No position is adopted. A partial minute is discarded and missed signals are never resubmitted.
4. Sim101.session under NinjexData/EdgeLab/V6E/Safety holds the modelled position budget, daily totals and locks, submitted signal keys, execution fingerprints and completed NQ minutes. Writes use a temporary file and atomic replacement under the simulator lease. Before trading, the strategy compares current-session account executions by ID, instrument, side, quantity and price. Missing or extra fills, corrupt or interrupted history, or an unsettled trade block entries. Missing account data after a platform restart may require manual reconciliation.
5. Check a losing stop followed by a flat restart under both a one-loss cap and the normal dollar limit. Verify a later eligible trade is permitted only when limits allow. Test stale and extra account executions on a disposable simulator. Never delete or reset recovery files to unlock a same-day trade. The stop helper cannot clear a loss lock or reconcile a damaged session.
6. This does not establish broker-level recovery. For any future funded route require independent account history, balances, open orders and risk-floor reconciliation. Keep live orders disabled until tested in NinjaTrader.


### EL-08C.3 · Carrying risk overnight

The first eligible print records Baseline on a fresh installation, Recovered on a same-day restart or Carry after a verified earlier close. A new day resets daily counts, losses, submitted signals, execution fingerprints and signal history. Net, best close, best day, qualification and the derived trailing floor carry forward. Check Output for today's sizing ceiling before projected stop checks. For example, a $1,124 loss from the initial virtual balance leaves $876 of room. The next eligible evaluation trade is capped at one MNQ even after restarting the VPS.

- Keep the same isolated account, named connection, plan, phase and count limit. A same-day contract change is blocked. A future pair must have an explicitly reviewed forward roll, a matching saved binding and a verified close. The current order class uses 03-27 only.
- Keep the instance running through the flat Close. A previous date without a verified close blocks rollover even when the simulator appears flat. Confirm executions, working orders, net, high close, best day and qualification against the archived CSV and simulator history. Preserve the Safety folder including the lock. Moving the strategy to a different user folder without the ledger can look like a fresh install.
- **Upgrade from C.2** can use a matching settled same-day snapshot. An older snapshot lacks proof of a completed close and blocks a new day. There is no automatic conversion of an unverified prior day. Keep the files for reconciliation. The first new-day baseline must precede 09:30 ET on both the event and platform clocks.

### EL-08C.4 · Quote checks

Sim101 requires NQ Last, the triggering MNQ Last and both MNQ bid and ask events within five seconds of the Eastern wall clock, allowing at most one second ahead. Keep the VPS clock synchronised. The original ten-second wait and two-second execution window still apply. The strategy rechecks the window just before sending. A logged Intent can therefore be followed by Skip without an order. Check Order and Fill for the actual outcome.

An observed offline route clears the waiting signal and cached quote times. Fresh independent setups can trade again after the normal checks. Stale quotes block new entries only. Confirm the provider supplies timestamps and both quote events in EL-08D. Playback remains on recorded time.

### EL-08C.5 · Session and expiry checks

Sim101 checks both NinjaTrader ETH calendars once per Eastern date. Each must cover 07:00 through 16:05 ET, including a five-minute margin after the exit. A short, late-opening or unverified session blocks entries for the day. Calendar blocks are logged separately from a halt. Check the installed templates and any exceptional notices before each run.

The 03-27 window is 14 December 2026 through 14 March 2027. Skip weekends and, as a conservative strategy choice, 24, 25 and 31 December 2026, 1 and 18 January and 15 February 2027. These exclusions include precautionary dates. On 15 March 2027 the expected pair changes to 06-27. Review the new fixed series and holiday dates before enabling a replacement. This build never switches contracts automatically.

At 16:00 ET the Sim101 watchdog can request one time exit without another tick. It runs through NinjaScript, requires the strategy and platform to be responsive and needs an available route and matching exposure. If offline, check the simulator immediately. On reconnection the timer checks again. Verify TimeExit, the actual fill, sibling cancellations, Reconciled and one Close. An in-flight order, a platform failure or a stopped strategy can still require manual intervention. No close is guaranteed.

References include [CME equity roll dates](https://www.cmegroup.com/trading/equity-index/rolldates.html), [CME holiday hours](https://www.cmegroup.com/trading-hours), [NinjaTrader session lookup](https://ninjatrader.com/support/helpGuides/nt8/getnextsession.htm) and [timer callbacks](https://ninjatrader.com/support/helpGuides/nt8/triggercustomevent.htm).

The [Strategy Monitor proposal](Strategy-Monitor.md) is for later review. This build sends no dashboard data.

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

For a **single reviewed Playback101 entry** use the following from the updated repository root. Copy the exact first token from the pending file after matching it to the reviewed signal. The helper takes the exclusive simulator lock, checks the tag, and renames just that file with a timestamp and a .reviewed suffix. Disconnecting Playback or recompiling leaves the marker in place. The helper cannot inspect NinjaTrader.

```powershell
$helper = './tests/SwingVwap/Set-SimulatorStop.ps1'
& $helper -Account Playback101 -Action Status
& $helper -Account Playback101 -Action ArchiveEntry -ExpectedEntry '<reviewed signal tag>' -VerifiedFlatNoWorkingOrders
```

Stop if either status flag remains true. An emergency stop needs separate review. Only use the following broader reset if you also intend to release the emergency stop after review.

```powershell
& $helper -Account Playback101 -Action Reset -VerifiedFlatNoWorkingOrders
```

Reset is an operator acknowledgement. It cannot inspect NinjaTrader. It takes the exclusive simulator lock and archives the .pending and .stop files. It does not start a strategy or edit annual checkpoints. Preserve interrupted logs separately. Replay an incomplete day from before 07:00 ET using the last confirmed annual checkpoint. Independent Playback101 runs still start with fresh virtual risk. Sim101 always applies the recovery checks above. AccountMonitor maintains a separate read-only risk history.

## Timing and test boundaries

Playback uses the paired instrument clocks for execution deadlines. Sim101 adds a wall-clock watchdog. The stop-file check runs through a NinjaScript custom event roughly every 250 ms when the platform is responsive, and before each entry. The initial bracket grace is three seconds, then one second after a coverage change to accommodate order and execution callback sequencing. Entry and time-exit timeouts are ten seconds. A two-second position discrepancy or three-second unsettled exit can trigger a halt. During Sim101 exposure, fifteen seconds without MNQ Last data produces a warning only. These are detection thresholds, never guarantees of an exit or maximum loss.

Run `pwsh -NoProfile -File tests/SwingVwap/Test-Playback.ps1` from the repository root. This uses test doubles. Preserve the native logs and order grids for validation. A correct synthetic run cannot establish that the provider exposes the necessary order identities, OCO values, price events or account fields.

[NinjaTrader order states and identity](https://docs.ninjatrader.com/ninjascript/order) · [Execution callbacks](https://static.ninjatrader.com/support/helpGuides/nt8/onexecutionupdate.htm) · [CloseStrategy](https://docs.ninjatrader.com/ninjascript/closestrategy) · [Connection loss handling](https://docs.ninjatrader.com/ninjascript/connectionlosshandling)
