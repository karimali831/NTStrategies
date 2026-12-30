# EdgeLab Strategy Monitor

The existing V6E2, ELBP1 and Monitor CSV files work without replacing an active strategy. EdgeLab can review a saved file, or follow the V6E folder in a supported desktop browser on the same machine. An old log cannot prove current connection health.

## Forward signal history

EL-08C.8G records the latest Sim101 NQ context separately from execution status. A new Session resets the display. A saved snapshot describes the last recorded event only.

| Event | Interpretation |
| --- | --- |
| SignalLive | Normal live capture or a short restart with saved context. Check the reported gap count. |
| Warmup | Entry ideas have been cleared. The strategy is collecting live ticks and verifying an earlier NQ interval. |
| WarmupReady | The rebuilt minutes and buffered live prints are in the model. Only later confirmations may produce new entries. |
| WarmupBlocked | Read the reason and the accompanying Gap. Check provider history, connection and the simulator before retrying. |

The optional heartbeat reports WaitingForNQ or Warming with a zero size ceiling. Daily locks and safety states take precedence. Verify the heartbeat is current and independently check the account, bid/ask and protective orders in NinjaTrader.

## Annual replay entry diagnostics

EL-08C.8F writes the primary expiry in the startup detail. A primary readiness halt happens before the entry marker is created. For a restart, use the [annual contract table](EL-08C.md#choose-the-primary-when-enabling-an-instance). Annual instances enable native order tracing in NinjaScript Output. Read the first warning for the matching entry tag.

A ten-second market-time timeout reports the confirmed fill quantity. The strategy reports an ignored order only when it sees a matching native trace. Otherwise distinguish missing acknowledgement, an order update without execution and a partial fill. Trace wording can vary. Check the platform log for the reason. A timeout retains the interlock, even if the simulator was subsequently reset. The monitor never clears it or resubmits an order.

## Optional status for future instances

With the instance stopped, compile the strategy and turn on **Write Strategy Monitor status** under EdgeLab deployment. It defaults off. Select the normal execution route independently. The strategy never connects to the dashboard or receives commands. A three-second timer coalesces snapshots. A single background writer replaces the matching `.csv.pulse` file in the V6E folder. The pulse has no provider account number, credential, chart path or execution authority. A slow or unavailable writer can leave stale data. It never replaces an event log, safety marker or checkpoint.

Open EdgeLab → Strategy Monitor on that computer. Grant read access only to the V6E directory. Choose the relevant CSV. Keep the dashboard tab open to follow changes. Saving or syncing to your signed-in account is a separate choice. The browser sends bounded batches to the authenticated monitor endpoint. Nothing in NinjaTrader depends on a network request. Disconnecting the dashboard has no effect on orders.

The original filename identifies the segment. Sequence is the one-based CSV event ordinal. A pulse is usable only when its row count matches the complete log prefix and its UTC time is fresh. Replay timestamps remain Eastern market time. Each rollover or restart gets its own log. A stale status cannot establish a flat position. The ceiling is a model upper bound before signal, quote, projected stop and account checks. The simulated open estimate includes the strategy cost allowance.

Run `pwsh -NoProfile -File tests/SwingVwap/Test-Playback.ps1` to check synthetic parity. Verify on an isolated Playback101 instance before relying on observed status. Compare entry, protection, exit and reconciliation against the CSV. Close the dashboard during an exit, reopen it and check continuity. Monitor mode is read-only.

## Design context



Keep Research as the existing workspace. Add a Strategy Monitor tab with Replay and Live feed views and a run selector. Keep a small running-status link in Research. Retain completed runs for review. Label the data feed and order destination separately so a live feed on Sim101 is always visibly simulated. Mark AccountMonitor as read-only.

| View | Information |
| --- | --- |
| Status | Strategy, build, run, feed, account, mode, contract pair, last update, connection health, data gaps, eligibility and specific block reason |
| Account | Account name or alias, daily and cumulative realised P&L, unrealised P&L, drawdown, floor, remaining room, daily budget, locks and sizing ceiling. Label provider values and modelled values separately. Show unknown when a value is unavailable. |
| Decisions | Timestamp, NQ context, entry model, direction, requested and permitted MNQ quantity, stop and target, accepted or skipped reason. Show an exchange or simulator order rejection separately from a strategy skip. |
| Positions | Side, quantity, average fill, mark and age, open P&L, stop and target coverage, pending changes and time exit status |
| Outcomes | Link the candidate to order acknowledgements, entry and exit fills, exit reason, costs, net result, remaining room and reconciliation. Keep partial fills and rejected orders visible. |

## Original API design considerations

- Explicit opt-in per instance, off by default. The strategy publishes events and periodic snapshots to an authenticated Ninjex API. The dashboard subscribes through the backend. No dashboard commands, strategy polling or order permissions.
- Use a bounded background queue and batch sends. A slow dashboard, timeout or unavailable API must never delay signal processing, order submission, exits or recovery writes. Preserve the local log. Show sequence gaps and refresh from a snapshot after reconnect.
- Scope credentials and reads by owner. Use stable run and event IDs, sequence numbers, account aliases and separate event and receipt timestamps. Keep replay time independent of the heartbeat. Deduplicate retries and mark stale runs explicitly. Silence cannot establish flatness.
- Validate with a recorded replay, a simulated disconnect, an API outage during an exit, duplicate delivery and a restarted simulator with a daily lock. Compare the dashboard against the local log and NT executions before relying on it.
