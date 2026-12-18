# EdgeLab 2.0 — intermarket pilot

Checkpoint: v7 no selected candidate; 24 rules, one stress-positive shadow rule (09:35 ET unconditional short, 24/48 ticks, 120 min; +7527.50 baseline, +3027.50 stress, baseline DD 4117.50, stress DD 5580), failed account constraint. No further single-market tuning on reused development periods.

New information: NQ as predictor only, ES as sole execution instrument. Primary >= USD 10k net per complete year, secondary >= USD 5k, one ES, trailing DD strictly below USD 2k. Preserve reserve ES 09-25 and subsequent validation. No new strategy selected. No paid data until acquisition justified.

Pilot May 20–24 2024 trade dates (2024-05-19 22:00 UTC to 2024-05-24 21:00 UTC exclusive). NQ 06-24 native NinjaTrader Minute Last text export, UTC end-of-bar; select dates May 19–25 inclusive in export dialog, save separately from tick exports. Verify Do not merge both globally and for NQ, do not import or mutate ES. If unavailable, obtain cost quote for NQM4 GLBX.MDP3 ohlcv-1m, no automatic purchase; direct Databento start-labeled bars will require a separate adapter, do not pass CSV directly. Native NQ filename alone does not certify provenance.

Audit hashes existing ES store, reconstructs ES minutes using half-open tick intervals, validates NQ format/prices/ordering, aligns only identical UTC end labels, reports ordinary session and cash coverage, missing bars, contemporaneous correlation. No interpolation, no lag search, no future return labels, no ML. Confirm sample bars against native chart/provider and record provenance before expansion. Expected 6900 ordinary and 1950 cash minute ends across five sessions; actual coverage unknown. Later use fixed matched ES-only versus ES+NQ experiments with identical opportunities, costs, risk, chronology, and availability timing; do not treat a correlation as a tradeable signal. Real-time arrival latency must be addressed before execution research.

Run from repository root:
    python -m unittest discover -s research/EdgeLab/tests -v
    python .\\research\\EdgeLab\\intermarket_pilot.py --manifest "<ES ingestion manifest>" --audit "<ES audit>" --nq-minute "<NQ Minute Last export>" --output "<new pilot report path>"

Send edgelab-intermarket-pilot.json. Original inputs untouched; output must not exist. No dependencies beyond existing discovery environment. 
