# Batch causal outcome generation v1

Fixed initial action grid: long/short, 12/18, 16/24, 24/36 tick stop/target, 10/30-minute horizon, 1/2 adverse ticks per side; 24 actions per eligible 5-minute observation. Full USD 5 round-trip fee. Target market trigger, not a guaranteed limit fill. The numerical kernel mirrors the reference fresh-account execution and is regression-tested against it; no portfolio statistics from overlapping labels.

Feature table is separate from outcome table. Uses 13 completed contiguous 5m bars (65-minute warmup), no tick at or after decision, no cross-session context, no synthetic quotes. Missing minutes invalidate corresponding bars and reset warmup; future missingness only censors labels, never enters features. Excludes calendar-review sessions and partial cutoff session, not entire quarters. This is a conservative first representation, not a complete market calendar or a claim of perfect data. Report all censoring before model selection. No profitability conclusions from the action grid without walk-forward policy and shared-account replay. Do not treat censored paths as zero or discard them silently.

Run from repo root:
    python -m pip install -r .\research\EdgeLab\requirements-research.txt
    python -m unittest discover -s research/EdgeLab/tests -v
    python .\research\EdgeLab\outcome_batch.py --manifest "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\TickStore\ticks-f39764a3ba74\edgelab-ingestion.json" --audit "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\edgelab-store-audit.json" --output-dir "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\Outcomes"

Send only edgelab-outcomes.json. Keep features.parquet and outcomes.parquet locally. No exports or reingestion. Unique output directory; failed staging removed; no resume yet. ML and portfolio replay remain unimplemented. Before fitting: freeze nested chronological splits, action selection budget, censoring sensitivity and controls; reserve validation and holdout.
