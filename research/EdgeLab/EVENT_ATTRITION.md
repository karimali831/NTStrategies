# Event v4 rejection attribution

V4 returned flat in all four test folds: 27,303 unique event decisions, 320,164 action labels, 10,065 censored, 54.746 seconds, no qualifying training rules. Not a losing test and not proof every event is unprofitable.

V5 is an audit, not a new discovery family. Reproduce the original event/label counts for the six training contracts only, then tabulate all 192 existing rules' sample counts, observed-only shadow net, censors, account path validity and cumulative drawdown. Marginal and sequential eligibility funnel for each earlier-only training fold; reconcile exact v4 pass counts. No new selection, no test performance ranking, no ES 06-25 or ES 09-25 row evaluation. All known shadow figures include post-failure paths and cannot justify deployment. Identify rules blocked solely by censor among signal gates versus insufficient sample or negative per-contract returns. Do not relax gates based on the report. The original label kernel pre-censors horizons spanning a gap, even when an earlier exit might be observable. This is a conservative limitation, not proof of lost profit; retain for exact reproduction and evaluate a path-aware kernel separately with regression tests if warranted.

Next decision: if sample/censor bottlenecks dominate, improve observation/outcome quality without changing risk; if negative expectancy dominates, use one genuinely different event-conditioned or longer-horizon family within the remaining research budget. Preserve reserve.

Run from root:
    python -m unittest discover -s research/EdgeLab/tests -v
    python .\research\EdgeLab\event_attrition_v5.py --report "<outcome report>" --manifest "<ingestion manifest>" --audit "<audit report>" --v3-report "<v3 report>" --v4-report "<v4 report>" --output-dir "<Discovery folder>"

Send edgelab-event-attrition-v5-*.json. No new dependencies or exports.
