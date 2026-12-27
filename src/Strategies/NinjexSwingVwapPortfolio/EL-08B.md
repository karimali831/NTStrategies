# EdgeLab EL-08B · Read-only account monitoring

Keep an active annual test on its installed build through all segments. Never recompile or change a running instance to install this version. The [EL-08A procedure](EL-08A.md) still applies to simulated orders and historical playback. The V6 signal engine and the annual study format are unchanged.

## What this checks

AccountMonitor reads USD cash and net liquidation from the native account in NinjaTrader. It calculates room above the confirmed maximum loss limit (MLL), change since the confirmed session opening balance, the lowest observed net liquidation, and remaining daily room when enabled. V6 candidates preview quantity and projected stop cost against those values. The monitor will never submit, cancel, flatten or restore orders. It cannot enforce a broker limit. The separate Sim101 and Playback101 order routes still use their virtual ledgers.

The 50K profile uses a $2,000 end-of-day trail, capped at $50,100. The monitor requires the **actual current MLL from the provider** and rejects a lower floor than the stored floor or the minimum implied by the confirmed opening balance. A payout can raise the floor. The strategy's 16:00 ET exit cannot establish the firm's closing balance. The daily profile uses a $1,200 threshold. Verify the actual plan, phase, limits, current eligibility and any payout restrictions independently. No automatic phase changes, payouts or qualification decisions are inferred.

## Native acceptance check

1. After playback, preserve each original CSV and Trades export. Disconnect Playback. Install one copy of the updated strategy and compile in NinjaTrader 8. Use the current MNQ 03-27 and NQ 03-27 pair and [platform settings](EL-08A.md).
2. Start on an isolated, flat USD Sim101 configured to match the 50K plan, with no copier or working orders. Use the unsuffixed strategy. Set **Execution mode** to **AccountMonitor**, both permissions off, **Continue after qualification** off and the annual ID blank. Set **Expected account** exactly to the native account name. Use the actual LucidFlex profile and phase.
3. Confirm the trading date in YYYYMMDD format, the session opening balance and the MLL. For an untouched $50,000 test account these are $50,000 and $48,000. Enable **Initialize new account history** for first use only, before activity. Use the next trading date from 18:00 ET, Sunday through Thursday. Verify holidays with the provider. Start before 07:00 ET for full signal coverage.
4. Check NinjaScript Output and the separate Monitor CSV in NinjexData/EdgeLab/V6E. Compare cash, net liquidation, room and daily change against the account. A fresh test should show $2,000 of room and $1,200 of daily room on the daily profile. A provider with missing, zero or inconsistent flat balances fails the check. A connected feed alone cannot prove that provider values are fresh.
5. In the isolated simulator, compare the monitor with the Accounts tab during a supervised position and after closing it. A position or pending order on any instrument blocks previews. Confirm zero strategy submissions. While flat, disable, turn off initialization and re-enable with the same confirmed inputs. Verify the same equity, low and limits. Test a disconnect while flat. On EL-08C.1 with Keep running selected, verify that unavailable account data produces no previews and that sampling resumes on the same account and named connection. Reconcile balances manually after any interruption. A different account or connection name still blocks monitoring. Check the log for AccountPreview, AccountSkip or MonitorBlocked. Never use this monitor as an emergency exit.
6. For every new trading date, confirm that day's opening cash and floor before activity and restart flat. Date changes block the old session. A new confirmed day can release a daily lock. A sampled MLL touch stays blocked. Keep the account ID, connection name, profile and phase fixed. Run one monitor per account on one installation. Treat any prop account test as read-only and check the provider's current agreement first.

## Recovery boundaries

AccountRisk under the V6E folder holds an exclusive local lock and a checksummed state file keyed by account. Keep these files private. Only one chart can write a given account history. Initialization never overwrites existing history. Every new low and settled cash change is committed via a temporary file and atomic replacement. Missing, damaged, mismatched or interrupted state blocks monitoring. Keep the files for investigation. Avoid deleting or editing them to clear a lock.

Same-day recovery requires flat balances equal to the saved balances and unchanged confirmed inputs. Reconcile unexplained differences against the provider. After offline activity do not assume that intervening losses were observed. The monitor cannot reconstruct events missed while disconnected, detect every stale quote, reconcile open exposure or take over protective orders. Those require further native testing and order safeguards before any real routing.

## Checking playback speed on the installed build

After exporting a complete segment, keep the same version, contracts, data, time zone, warm-up, starting date, profile and continue setting. Use a fresh annual ID for the slower control. With Dec31_2025 selected, run from before 07:00 ET on 31 December through the 5 January 2026 flat close. Do not seek during playback. A 10x run is a practical first comparison. Use 1x around disputed fills if needed. Keep the original ID for subsequent annual segments.

Run this command from the repository root, substituting the two actual log paths.

```powershell
pwsh -NoProfile -File tests/SwingVwap/Compare-Playback.ps1 -MaxLog $maxCsv -ControlLog $slowCsv -Through 2026-01-05
```

The script compares exact events, timestamps, orders, fills, late counts and checkpoints through the chosen date. The logs do not encode speed. Record it separately. Inspect the first difference on each flagged day. Check whether it affects the signal, quantity, protection, exit or net. Identical logs only establish repeatability for those sessions. Historical ticks, simulated quotes and immediate Playback101 fills do not establish live execution quality.

## References

- [NinjaTrader Playback](https://static.ninjatrader.com/support/helpGuides/nt8/playback.htm)
- [NinjaTrader account values](https://static.ninjatrader.com/support/helpGuides/nt8/get.htm) and [account updates](https://static.ninjatrader.com/support/helpGuides/nt8/onaccountitemupdate.htm)
- [LucidFlex drawdown](https://support.lucidtrading.com/en/articles/12945815-lucidflex-drawdown), [customization](https://support.lucidtrading.com/en/articles/16226050-lucidflex-customization) and [trading hours](https://support.lucidtrading.com/en/articles/11404729-allowed-trading-times)
