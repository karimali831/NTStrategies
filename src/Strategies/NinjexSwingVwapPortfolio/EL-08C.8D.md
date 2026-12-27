# EL-08C.8D · Playback parity and recovery

This stage adds tests and comparison tooling. Keep the existing EL-08C.8C strategy installed. No NinjaScript recompilation is required for this stage.

## Native Playback101 check

1. Follow the [single-instance annual setup](EL-08C.8C.md). Keep copying disabled. Start flat with no working orders, the same complete MNQ and NQ tick data, the same warm-up, dates, speed, account profile, phase and gap settings. Start before 07:00 ET. Use a new annual ID for every configuration.
2. Run **Built-in V6 Control**, then an **exported Control** with all five models enabled and a 10-second delay. Use BP-0001 from the [fixtures](../../../tests/SwingVwap/Blueprints) or an equivalent saved Control. Save and reload its template, then verify the pin and delay in Output. Keep the V6E2 and ELBP1 CSVs and native Trades exports separately.
3. Compare one corresponding segment at a time. Choose a common completed session with at least one execution in the sample. The script ignores only the replay ID, the exported identity and the order of the five model names. It checks the remaining settings, opening balances, event sequence, timestamps, details and equity values. Investigate any discrepancy before using a longer unattended run.

```powershell
pwsh -File tests/SwingVwap/Compare-Playback.ps1 -BlueprintControl -BuiltInLog 'V6E2-03-26-example.csv' -BlueprintLog 'ELBP1-03-26-example.csv' -Through 2026-01-05
```

4. Run **Custom 200** (BP-0002) under a third ID. Compare it to its own EdgeLab study using the matching .elblueprint alongside the ELBP1 logs. The stop minimum, targets and subsequent trade availability can differ from Control. A swing stop can exceed 200 ticks.
5. After a losing close with a flat checkpoint, disable and re-enable under the same ID and pin. Verify the next session, net and remaining room. Check a rollover, active expiry, stop and target orders, and account quantity. A different pin under the same replay ID must block arming. If recovery is uncertain, keep the instance disabled and preserve the state files and logs.

## Automated checks

From NTStrategies run `pwsh -NoProfile -File tests/SwingVwap/Test-Playback.ps1`. Add `-ParityOutput C:\Temp\EdgeLabParity` to save just the synthetic CSV groups to a new directory for the NinjexWeb comparison test. Each run covers 247 synthetic sessions, all five setups, four rolls and a restart after session 100. Negative tests change delay, plan, replay ID, bracket ticks and gap status. The existing Sim101 restart checks still run separately. No live orders or market connections are involved.
