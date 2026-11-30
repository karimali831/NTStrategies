# V10 momentum attrition audit

V10 completed 2,411 detected reclaims; 5 confirmed, only 4 in reused test folds. Immediate at 250ms baseline/stress shadow -51,375/-90,875 USD, 1,580 closes. Momentum 4 losses, -457.50/-557.50; ML 8 trades, -40/-240. No candidate. Immediate gross price responses weak before costs. Do not tune or reverse these rules from inspected test results.

This audit reproduces only the first three training contracts, 824 reclaims and one confirmed event. Compare original confirmation index exactly; count velocity/efficiency availability and cancellation reasons, measure raw efficiency versus 250ms sampled price efficiency at the same maximum-velocity tick. No alternative policies, profit labels, model fitting or threshold search. Sampled path is a diagnostic representation of Last prices, not a bid/ask correction or proof of absorption. The prior v10 experiment did not require a substantial preceding directional impulse, a distinction from the proposed large reversal. Whether to investigate impulse/exhaustion transitions should depend on this diagnostic and the existing benchmark evidence. No reserve access.

Run tests then:
    python .\\research\\EdgeLab\\level_rejection_audit_v10.py --manifest "<ES manifest>" --audit "<ES audit>" --v10-report "<v10 report>" --output-dir "<Discovery>"
Send edgelab-level-rejection-audit-v10-*.json. No new packages or purchases.
