# First bounded autonomous discovery run

Input batch report verified: 126,638 observations, 3,039,312 action outcomes, 490 included sessions, 216,562,724 underlying ticks; 101,601 censored outcomes. Source report is not a profitable strategy. Initial discovery representation remains five-minute, 15 features, fixed 12 directional/exit actions evaluated under two execution-cost assumptions.

Predeclared expanding development folds: fit on ES 12-23 through ES 06-24, test ES 09-24; expand one contract at a time, testing ES 12-24, ES 03-25, ES 06-25. Reserve ES 09-25 for separate confirmation (no row decoding into models here). September 2025 onward stays excluded. All historic periods may have been indirectly exposed by earlier research. No independent annual or live claims.

Two ML models (ridge, fixed shallow histogram gradient boosting), time-of-day-only shrinkage control, no-trade control. Fit stressed net cents per action, including zero for known no-entry, fixed -400 USD surrogate for censored outcomes in training only. Choose highest predicted action above predeclared thresholds USD 20, 40, 60. 96 model fits, 10 policies including controls. Fixed seed and four numerical threads. No hyperparameter search, no retrospective session filter. Known session close cutoff 35 minutes before close. Purging at contract boundaries is enforced; no overlapping train/test outcome horizons. Observations within training are dependent; no claim of independent samples.

Apply same decision policy separately at baseline and stress; enforce one pending/open ES trade. Shared uncapped account high-water mark across folds. For known complete trade paths, global maximum drawdown reconciles prior peak against trade minimum and within-trade maximum drawdown. First breach or censor terminates certifiable prefix; observed-only shadow metrics after that point are diagnostic and cannot be used as actual surviving account PnL. Censored selected paths are not treated as zero for certification, and occupy a fixed horizon+60s in shadow; actual exits and failed-account liquidation are not reconstructed. The initial gate rejects any such path, requires positive net in all four development folds at both costs, 100 completed trades under each cost, baseline DD <= USD 1,500, stress DD < USD 2,000, and ML must beat any passing time-only control on stressed net. These are screening criteria, not the annual target or verified payouts. If no pass, report none; never use reserve to tune. Later confirmation requires an explicit frozen policy, exact tick portfolio replay and additional independent data. No strategy promotion from this report.

From repo root:
    python -m pip install -r .\research\EdgeLab\requirements-discovery.txt
    python -m unittest discover -s research/EdgeLab/tests -v
    python .\research\EdgeLab\discovery_v1.py --report "<actual outcomes directory>\edgelab-outcomes.json" --output-dir "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\Discovery"

Send the generated edgelab-discovery-*.json only. Keep the Parquet data locally. No data exports, no NinjaTrader, no API key, no live execution.
