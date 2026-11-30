# Final bounded development family

V6: 244,842 minute observations; 72 rules, 36 gross-positive paired directional variants, none positive after baseline or stressed cost even on known outcomes. Best per observed entry gross USD 27.76 (long after low trailing 60m trend, 120m horizon; 846 observed), below USD 30 baseline. All rules exceed 2% censor allowance. No selection or confirmation. Do not tune its thresholds.

V7 is the last new family under the registry budget. Test fixed session-clock opportunities, one attempt per session per rule: London 08:05 local (DST-aware), New York 09:35 and 13:00 ET. Always long/short controls, follow/fade preceding 60m direction. Same causal 61 occupied-minute context for controls; zero trend conditional abstains. Two fixed 2:1 nominal target/stop pairs 16/32/60min, 24/48/120min. 24 rules. No extra parameter search. Correct conservative premature boundary censoring in isolated new kernel: exits before a later unknown gap are observable; open paths crossing a missing interval remain censored. Keep v1-v6 unchanged. Market fills remain Last-based and adverse costs; no verified quotes. Account screen uses prior path excursions, not exact breach liquidation. Training on first three contracts only; select at most one, only if all risk/sample criteria pass. Conditional must beat both fixed-direction matched clock controls. Frozen confirmation on four already inspected development contracts, reporting controls without alternative selection. No reserve or later data. No annual claim.

Run tests, then:
    python .\\research\\EdgeLab\\session_discovery_v7.py --manifest "<manifest>" --audit "<audit>" --v6-report "<v6>" --output-dir "<Discovery>"

Send edgelab-session-v7-*.json. No new dependencies, exports or replay. Review results against explicit checkpoint: no further searches on this dataset without a materially new source of evidence; no live deployment based on development results. 
