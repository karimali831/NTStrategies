# Level rejection intelligence

Explicit new research extension after v9 checkpoint, motivated by user-proposed tick-native rejection and velocity. Same ES data, no new independent evidence. Preserve ES 09-25 and later. One ES, primary USD 10k/year, secondary 5k/year, DD strictly below 2k. No NQ, new data or strategy deployment.

Causal levels: completed overnight and first 15-minute cash range, preceding 30 occupied one-minute bars. At 09:45–11:30 ET, cross from inside, sweep >=4 ticks and reclaim >=1 tick within 30 seconds, no more than 8 ticks inside. Level frozen during sweep. Shared stream, priority overnight then OR then rolling on simultaneous events, cooldown 126s and max eight events per session. Momentum policy waits <=5s for >=3 directional ticks/sec over trailing approx 3s and efficiency >=.65; cancel on rebreak or chase. Immediate policy never conditioned on future confirmation. Matched confirmed subset diagnostic only.

Fixed gross bracket 8/12 ticks, max 120 seconds from actual entry, adverse 1/2 ticks each side and USD 5 fee. Entry strictly after trigger + 0/250/1000ms, max 1s wait; 250ms primary. >5s unresolved gaps censored, observed early exits retained. Raw-entry bracket reference deliberately differs from v7 slipped-entry triggers. Markouts 1/3/5/10/30/60/120 seconds. Known no-entry zero, censored not fabricated. No claim of authentic liquidity or real quote execution.

Logistic model on immediate events predicts positive stressed net, not full reversal, with fixed 0.65 cutoff. Train earlier contracts only, require 100 known and 20 per class, compare Brier to training prior. Four reused expanding folds, no threshold tuning. Compare immediate, momentum, ML immediate, flat; latency sensitivities not separate candidates for selection. No promotion. Actual on-tick NinjaScript, confirmation-candle comparison, matched ordinary momentum controls and additional level types remain future work only if justified. Do not infer causal predictive advantage versus ordinary market entries from markouts alone.

Run regression tests then:
    python .\\research\\EdgeLab\\level_rejection_v10.py --manifest "<manifest>" --audit "<audit>" --output-dir "<Discovery>"
Send edgelab-level-rejection-v10-*.json. No extra packages.
