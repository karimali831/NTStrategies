# EdgeLab Strategy Monitor proposal

For review after EL-08C.5. The current strategy has no API dependency.

## Workspace

Keep Research as the existing workspace. Add a Strategy Monitor tab with Replay and Live feed views and a run selector. Keep a small running-status link in Research. Retain completed runs for review. Label the data feed and order destination separately so a live feed on Sim101 is always visibly simulated. Mark AccountMonitor as read-only.

| View | Information |
| --- | --- |
| Status | Strategy, build, run, feed, account, mode, contract pair, last update, connection health, data gaps, eligibility and specific block reason |
| Account | Account name or alias, daily and cumulative realised P&L, unrealised P&L, drawdown, floor, remaining room, daily budget, locks and sizing ceiling. Label provider values and modelled values separately. Show unknown when a value is unavailable. |
| Decisions | Timestamp, NQ context, entry model, direction, requested and permitted MNQ quantity, stop and target, accepted or skipped reason. Show an exchange or simulator order rejection separately from a strategy skip. |
| Positions | Side, quantity, average fill, mark and age, open P&L, stop and target coverage, pending changes and time exit status |
| Outcomes | Link the candidate to order acknowledgements, entry and exit fills, exit reason, costs, net result, remaining room and reconciliation. Keep partial fills and rejected orders visible. |

## Proposed API boundary

- Explicit opt-in per instance, off by default. The strategy publishes events and periodic snapshots to an authenticated Ninjex API. The dashboard subscribes through the backend. No dashboard commands, strategy polling or order permissions.
- Use a bounded background queue and batch sends. A slow dashboard, timeout or unavailable API must never delay signal processing, order submission, exits or recovery writes. Preserve the local log. Show sequence gaps and refresh from a snapshot after reconnect.
- Scope credentials and reads by owner. Use stable run and event IDs, sequence numbers, account aliases and separate event and receipt timestamps. Keep replay time independent of the heartbeat. Deduplicate retries and mark stale runs explicitly. Silence cannot establish flatness.
- Validate with a recorded replay, a simulated disconnect, an API outage during an exit, duplicate delivery and a restarted simulator with a daily lock. Compare the dashboard against the local log and NT executions before relying on it.
