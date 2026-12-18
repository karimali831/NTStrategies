# ES-only volume-clock experiment v9

V8 rejected: 35,488 observations; 20,160 walk-forward decisions. Both models failed risk. Structural baseline/stress shadow -3657.50/-6007.50 USD, tick model -3155/-4067.50; 89 vs 71 trades. Matched greedy stressed delta -2.94 USD; prediction MAE worse in every fold. No evidence of reliable incremental value.

V9 explicitly extends exhausted research budget for one materially different question: when to observe markets, not more features or thresholds. One scheduled 30-minute slot at a time 09:30–15:00 ET. Fixed time control at +15m; volume control first reaching volume threshold before +25m, otherwise no decision. Thresholds by slot are median first-15-minute volume on ES 12-23 only, frozen; that contract excluded from ML fitting. Same causal features, both long/short, fixed 16/32 ticks, 30min horizon, 1/2 adverse ticks plus 5 USD fee, 40 USD stressed prediction threshold. No new grid search, 16 fits, two policies, four reused development folds, no reserve. Slot opportunities need not coincide in time or coverage; diagnostic comparisons not pure feature ablation. Account-path failure remains disqualifying. No statistical significance or promotion. If neither policy shows useful signal, stop further tuning on reused data and use independent evidence or benchmark strategy analysis to justify a new family.

Run from repo root:
    python -m unittest discover -s research/EdgeLab/tests -v
    python .\\research\\EdgeLab\\volume_clock_v9.py --manifest "<ES manifest>" --audit "<ES audit>" --v8-report "<v8 report>" --output-dir "<Discovery folder>"

No new purchases, exports or dependencies. Send edgelab-volume-clock-v9-*.json.
