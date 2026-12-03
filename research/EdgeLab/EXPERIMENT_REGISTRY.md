# EdgeLab research register

Primary: one ES, >= USD 10k net per complete year and intraday trailing DD strictly below USD 2k. Secondary: >= USD 5k under the same constraint. Relay/MES allocation must be evaluated separately with actual MES costs, execution and account state. Never promote a failed ES baseline using hypothetical resizing.

Development folds ES 09-24, 12-24, 03-25, 06-25 have now been repeatedly inspected. ES 09-25 remains reserved and September 2025 onward excluded; earlier separate projects may have indirectly exposed these periods. Genuine future evidence is required.

| Round | Research budget | Result |
|---|---|---|
| v1 | 96 ML fits, 10 configurations including controls | All six active policies breached and lost under stress; no candidate |
| v2 | 96 repeated fits, zero new policy searches | Calibration/ranking diagnostic; positive-score bins negative stressed expectancy |
| v3 | 64 ML fits, 12 configurations plus flat | All six active policies breached and lost under stress; best baseline shadow -8145 USD, stressed -11470 USD; controls flat |
| v4 | 192 rules per training fold, two outer selectors plus flat | No qualifying training rule in any fold; both flat |
| v5 attrition audit | Same 192 rules, zero new policy searches | 156 active rules; zero stress-positive; diagnostic only, no new family |

| v6 | 72 response rules, at most one frozen candidate | 0 baseline or stress-positive known outcomes; no selection |
| v7 | 24 clock-anchored rules, at most one frozen candidate | No selected rule; 1 stress-positive shadow rule failed risk; checkpoint reached |

V4 changes the question from generic five-minute return prediction to event-triggered rule mining. Eight event types, follow/fade, four ET windows, three stop/target/horizon combinations. Candidate count 192, not 192 independent hypotheses. Crossing requires two consecutive valid decisions and finite known levels. Same five-minute decision grid and warmup retained, no tick-instant entries. Stop/target horizons 16/24/30min, 24/36/60min, 24/48/90min; actual costs and overshoot can exceed nominal risk. Generate new tick outcomes only on event decisions, no new export. Fixed training-only selection; one rule or flat per fold. Signal selector tests worst-contract stressed expectancy with minimum sample and no selected censors. Risk selector adds shared-account constraints. No test-set ranking of the 192 individual rules, no ML fits in this round. Report both policies, never promote on development data alone.

Budget decision: v4 plus at most two further materially distinct development families (e.g., event-conditioned ML or regime portfolio; choose based on diagnostic evidence), then review whether there is credible signal before further reuse. This is a research checkpoint, not a guarantee of success or a commitment to exhaust arbitrary parameter combinations. Do not spend untouched data to rescue failures.

Run from root:
    python -m unittest discover -s research/EdgeLab/tests -v
    python .\research\EdgeLab\event_discovery_v4.py --report "<outcomes report>" --manifest "<ingestion manifest>" --audit "<audit report>" --v3-report "<v3 report>" --output-dir "<Discovery folder>"

Send edgelab-event-v4-*.json. No new dependencies. No NinjaTrader or live orders.

EdgeLab 2.0: no further single-market tuning under this budget. New NQ information pilot only; no new policy search. See INTERMARKET_2.md.

NQ unavailable; intermarket pilot parked. Authorize one ES-only tick-path information ablation (v8, 16 fits, two fixed policies) as an explicit extension of the checkpoint. Same historical source, new representation, not independent evidence. See TICK_INTELLIGENCE_V8.md. No new parameter mining or reserve evaluation.

V8 rejected: both policies breached, paired stressed greedy mean delta -2.94 USD and worse MAE in all four folds. V9 is one explicit additional extension, fixed-volume observation clock versus time-clock control; 16 fits, two policies, no grid search, no reserve. See VOLUME_CLOCK_V9.md. Keep Overnight Edge replay separate as a benchmark; later data used by other research may not be pristine holdout.

V9 completed and rejected (report edgelab-volume-clock-v9-6ab23e8baf46.json, revision 85832cc). Clock/volume baseline shadow -4987.50/-8762.50 USD, stressed -8337.50/-13862.50, baseline DD 6092.50/10522.50; both 190 trades, no selected censor, both failed. Paired stressed greedy mean volume-minus-clock -1.31394 USD across 2131 slots; volume MAE worse every fold. No candidate promotion. Stop generic discovery tuning on repeatedly inspected data; retain all artifacts. Proceed with benchmark-first research using frozen Overnight Edge replay and causal opportunity-level data if suitable. No new policy searches authorized by this checkpoint. See BENCHMARK_PROTOCOL.md.

V10: user-directed tick-native level rejection and momentum research extension. Three causal reference families, fixed bracket, two timing policies and one fixed logistic gate, latency sensitivity only. Previously inspected development history; no reserve or promotion. See LEVEL_REJECTION_V10.md.

V10 rejected: 2,411 reclaims, five confirmed; immediate 250ms -51,375/-90,875 USD shadow, confirmed four losses, ML eight trades -40/-240. Momentum audit only, initial training contracts, zero new policy searches. See LEVEL_REJECTION_AUDIT.md.

Chart gallery reviewed: 12 images, 192 initial sessions, six large impulse examples outside v10 morning window. V11 momentum-transition diagnostic only on first three contracts, fixed descriptive rules, no new policy search or promotion. See MOMENTUM_TRANSITION_V11.md.

V11 report (9383c42e5726): 192 initial training sessions, 2533 impulses, 1471 confirmed, 1052 missing-sample terminations, 10 timeout; all 24 aggregate decision/horizon mean net marks negative at baseline (best -25.36 USD/known attempt, follow impulse 300s). No promotion. Median impulse 20 ticks, confirmed transition latency 53s. Near-level at extreme subset is available only at transition, not impulse; earlier fade marks on that subset are retrospective. Causal proximity at impulse (1246 near, 1287 not near) did not establish net edge. Chart anchors cross-check: two of three selected reversals have same-original-direction impulse starts within 10m after anchor and subsequent confirmed transition, third none. Five-day May 20–24 2024 ES 06-24 raw sample: 6604 adjacent cash-session print intervals >2s, 381 >5s, zero >60s; no proof of lost data, freshness and data integrity distinct. V11 is not executable strategy or independent validation. Do not promote or tune from these results. Before further search, separate sparse trading from unavailable data, review level representation (causal repeated reactions/volume-at-price), and require a pre-specified matched control; retain reserve and no additional purchases. No new trading code in this checkpoint.

V12: explicit user-approved causal price-zone diagnostic, first three training contracts only. Improved sparse observation semantics; repeated historical reactions and volume-at-price tested separately with fixed matched controls, 300s primary horizon. Zero policy searches, no promotion. See PRICE_ZONE_V12.md.

V12 checkpoint (report f6b7dd82aca8): 192 training sessions, 2770 impulses, 2636 transitions, 134 timeouts, zero hard-stale terminations; 1109 episodes paused. 968 transitions outside prior traded range. Five-minute outcomes 2586 observed, 48 no-entry, 2 unknown. Aggregate gross -1.99 USD/known attempt, baseline -31.44, stress -55.99. Repeated reactions 394 matched pairs, 392 known at primary 300s: gross zone/control -13.93/-9.60, stressed -67.53/-63.76, delta -3.78. Volume 232 matched pairs, 231 known at 300s: gross -8.55/-14.94, stressed -62.36/-68.27, delta +5.91, mixed contract signs. Secondary 60s volume gross +7.17/-9.11, stressed -46.65/-62.45, delta +15.80 (positive relative differences all three contracts, negative absolute zone returns in each). All tested matched arms negative baseline/stress at all horizons. No promotion, no post-hoc inversion or threshold search. Observation and markout conventions changed versus v11, not controlled performance improvement. Park this particular reversal/zone research branch per V12 stop rule; preserve useful feature and chart infrastructure, reserved data untouched. Return to benchmark-first comparison of existing Overnight Edge replay/model exports before further strategy search. No new trading code.

Opportunity Atlas v1: user-approved new discovery architecture after v12, preserve all negative results. Seven reused development contracts; fixed 60s grid, multi-resolution price sequences, four actions, bounded sequence CNN/ridge/clustering/symbolic tree/evolutionary search and controls. No reserve, automatic promotion or live deployment. See OPPORTUNITY_ATLAS.md.

Atlas v1 rejected after completed run and direct NPZ review; no qualifying model, sequence direction/similarity diagnostics near chance/negative after costs. V2 user-approved response-first diagnostic: 5m grid, 1–60m markouts, causal session and volume context, fixed 15m target and matched local/context model ablation. Seven reused development contracts, 16 fits, no reserve, no policy promotion. See OPPORTUNITY_ATLAS_V2.md.

Atlas v2 report at 95bd735: 12,012/28,908 observations retained, all excluded via missing_context. Zero predictor best pooled scaled MAE; only context boost slightly baseline-positive ($2.34/selected mark) and stress-negative (-$22.66). No promotion. V2.1 coverage correction only, preserve v2, unchanged response labels/models/threshold, mask unavailable overnight/cash context. See OPPORTUNITY_ATLAS_V21.md.
