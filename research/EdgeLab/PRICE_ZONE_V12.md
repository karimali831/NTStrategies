# V12: causal prior reactions and volume-at-price

User-approved, bounded mechanism diagnostic following negative v11. First three training contracts only, preserve ES 09-25 and later. One-second as-of Last observations; keep original v11 impulse/transition magnitude rules, but pause decisions during >2s inactivity rather than terminate; >60s stale is a conservative unknown-data cutoff, not proof of missing trades. Fresh endpoints, path uses unchanged observed Last during pauses. Entry 250ms delay, <=1s wait, exit <=5s wait. Unknown outcomes explicit. This changes observation and markout conventions, not an isolated comparison against v11.

Freeze 120 completed minutes before 15m incoming impulse. Prior pivot reactions must have two earlier and three subsequent completed bars, >=8 ticks close departure, separated by >=5m for counting. Direction-specific zone within +/-4 ticks of observed extreme, available only at transition. Volume rank uses total reported volume across nine ticks, relative to all price centers in prior traded range, including empty price bins. POC descriptive. Not authentic bid/ask or depth. Missing context and outside-range are separate.

Two predeclared comparisons, no combined gate: repeated reaction (>=2) vs zero; high local volume rank >=.8 vs low <=.2. Match within same contract/direction/90m bucket; initial impulse and threshold ratios <=1.5, latency difference <=120s, greedy chronological nearest with no reuse, no outcome information. Primary 300s gross and net markout; 60/600s secondary only. Paired known outcomes, count censored, report by contract. Neither matched association nor gross response proves edge. No ML, trading policy, threshold search, stop/target or account DD. No promotion from training. If sample sparse or no consistent cost-covering response, stop rather than optimize. 

Run from repo root:
    python -m unittest discover -s research/EdgeLab/tests -v
    python .\\research\\EdgeLab\\price_zone_v12.py --manifest "<manifest>" --audit "<audit>" --output-dir "<Discovery>"
Upload edgelab-price-zone-v12-*.json. No new data or packages.
