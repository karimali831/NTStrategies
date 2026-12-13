# Phase 6 · ES structural risk · batch 02

Frozen specification before scoring. All history has been explored. No test is blind. Inputs are the 770 accepted days and matching raw one-minute exports of batch 01. No trades or outcomes from the previous strategy are required.

## Opportunity set

Use every 5m close from 09:45 through 14:55 ET. Freeze features at the close. One ES, next minute open. At most one opportunity per timestamp in the following priority. Record conflicts. Both long and short rules are symmetric.

1. Rejection. Sweep PMH/PML, London or prior RTH high/low, or the latest confirmed RTH swing, by at least one tick from inside and close back inside by at least a tick. Ignore two-sided sweeps. Anchor the stop one tick beyond the wick. For quality require a directional body, close in the outer quarter in the fade direction and relative volume at least one.
2. Pullback. Three-bar impulse followed by 1–3 intervening bars and a directional close beyond the last bar's extreme. Impulse displacement at least one pre-impulse ATR. Retrace 20–80% of displacement without exceeding impulse extreme before confirmation. Use the shortest qualifying pullback. Stop one tick beyond pullback including confirmation. Quality requires impulse path efficiency at least 0.65, relative impulse volume at least one, lower mean pullback volume than impulse, retracement at most 60%, aligned 5m EMA9/21 and completed 15m EMA21 slope.
3. Break. First close crossing the latest confirmed swing by at least a tick. Risk to the far side of the two most recent bars including the break plus a tick. Quality requires aligned trend as above, relative volume at least one and body at least half the bar's range with direction aligned.

A swing exceeds its two neighbours on both sides, available two closes later. Use current RTH only for swing detection. For direction, distance, range efficiency and volume, use only completed bars. Track higher/lower pivots and structure. Trend regime requires signed 30m close displacement aligned with both averages and 30m efficiency >=0.45. Otherwise classify prior 30m range <=3 ATR as compression, >=6 ATR as expansion, remaining as balance. Descriptive only.

## Risk and reward

Freeze risk distance from signal close. Re-anchor that distance to the actual fill for bracket simulation. Report displacement and room violations at fill without discarding them. Risk eligible from 2 to 5 ES points inclusive. Nearest strictly forward reference is any prior high/low/close, Asia/London/PM extreme, OR15, pre-signal RTH extreme, latest confirmed swing. Require a tick of clearance beyond 2R. Missing overhead level means no known obstruction. Also require 2R no greater than the median next-hour high-low range at this clock over the previous 20 eligible dates. This is a volatility budget, not a directional forecast. Exclude first 20 dates from budget-qualified entries. Keep them in frequency denominators.

Compare fixed 5/10 on all opportunities, fixed 5/10 and structural 2R on the risk-eligible subset, then structural with clearance, clearance plus budget (primary A), and those plus quality (primary B). Keep neighbouring tests diagnostic only. Separately rescore batch 01 confirmed triggers using two-bar invalidation and the same room and budget checks to isolate the change on legacy signals.

## Controls and scoring

Measure signed first passage on every observation using 2/4, 3/6, 4/8, 5/10, 6/12 point brackets. Also measure structural pairs on eligible observations. Controls use the same direction, clock and distances on each of the previous five eligible days within the same contract. Compare to their mean. Restrict matched estimates to complete five-control sets. Reuse of control sessions and concurrent observations prevents treating these as independent trades. Report paired differences with 10,000 four-week block resamples by signal week and 97.5% marginal intervals for the two primary comparisons. No causal claim.

Use batch 01 execution, scheduling and risk conventions. Target requires one tick beyond, adverse gap stops at open, stop first on ambiguous minutes, 60-minute time exit, continuous conservative open equity, costs $30 and $55. Also report cost-free, $17.50 and target-first sensitivity. Portfolio allows no overlap, at most three trades per session, halt after two gross winners or two gross losers. Keep all days, including no entries. Report annual periods, rolling complete 12-month windows, per-contract rate per 20 days, idle months and dry spells. Record sensitivity to removing each contract. Historical P&L continues for diagnosis after a breach.

The objective is $10k net in each full year and rolling 12 months with continuous DD under $2k. Flag contract rate below half the median. Require positive stressed returns and demonstrated repeatability before tick review. A marginal miss on DD alone warrants a separate Relay study. No automatic credit for protection. No live orders.
