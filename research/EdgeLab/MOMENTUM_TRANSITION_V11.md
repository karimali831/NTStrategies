# Momentum transition visual-research follow-up

The gallery generated 12 images across 192 initial training sessions. Six large impulse examples all occur after the previous v10 morning window; reversal anchors do not mark actual turning points. Selected future price responses are not independent samples or prospective signals. The three rebreak examples show mixed later behavior; a rebreak within five seconds does not prove subsequent directional failure.

V11 tests a new descriptive representation, not a trading strategy: one-second causal Last sampling with a 2s freshness bound, 15m impulse relative to four preceding 15m displacements, fixed 10m watch and 15m cooldown, opposing retracement/velocity/efficiency confirmation. Broader cash session; freeze overnight, opening range and pre-impulse 60m price extremes when known. Record proximity at impulse and observed extreme. No arbitrary retrospective levels, no true aggressor data. Compare direction-follow/fade at impulse and both directions at transition using 250ms delayed, 10–600s markouts. Baseline/stress 30/55 USD per observed response. Unknown paths counted separately. No portfolio, no ML, no threshold optimization, no reserve access. All parameters chosen for mechanism diagnosis, not proven optimal. No actual NinjaScript yet.

Run from repo root:
    python -m unittest discover -s research/EdgeLab/tests -v
    python .\\research\\EdgeLab\\momentum_transition_v11.py --manifest "<manifest>" --audit "<audit>" --gallery "<chart-gallery.json>" --output-dir "<Discovery>"

Send edgelab-momentum-transition-v11-*.json. No new exports or dependencies. Treat initial three contracts as development, not independent confirmation.
