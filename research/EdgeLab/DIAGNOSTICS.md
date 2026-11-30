# EdgeLab v1 rejection and next research gate

The v1 development run on revision ba1df53 failed all six active ML policies; all breached the $2,000 trailing drawdown and all lost under stress. Ridge $60 was +$535 observed-only baseline shadow, -$1,227.50 stressed, $2,297.50 baseline DD, 78 trades. No candidate promoted. The four time/no-trade control configurations were flat. No MES rescue, no threshold tuning, no ES 09-25 confirmation.

Before adding another strategy model, measure whether scores actually rank and calibrate returns. Reproduce the same expanding folds and 96 fits, compare unconditional, time and training-only time/volatility tercile controls. Fixed score bands and ET research windows, paired same-time action comparisons, known-attempt and closed-only means, separately reported censor scenarios (-$400/-$800, NOT loss bounds), feature distribution drift. Equal-session paired mean is descriptive, not a confidence interval. Overlapping counterfactuals are not trades. No new policy search or selection. The report is a diagnostic on already inspected development folds, not independent evidence.

From root:
    python -m unittest discover -s research/EdgeLab/tests -v
    python .\research\EdgeLab\edge_diagnostics_v2.py --report "<outcome directory>\edgelab-outcomes.json" --v1-report "<discovery directory>\edgelab-discovery-16b17c7b6ce5.json" --output-dir "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\Discovery"

Send edgelab-edge-diagnostics-*.json. No exports, reingestion, or new packages. Subsequent decision: if no repeatable ranking advantage, change representation/action universe, not threshold; test market structure and volatility-scaled context within a fixed new budget. Reserve ES 09-25 and all later data. Final targets and no-live-deployment rule unchanged.
