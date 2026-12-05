# Visual research gallery

Read-only visual diagnostics from the audited ES tick store. Up to 12 PNGs: one deterministic hash-selected complete session, one strong preceding 15-minute impulse followed by reversal, one followed by continuation, and one hash-selected v10 rebreak per first three training contracts. ES 09-25 and later untouched. Reversal/continuation categories explicitly use future 10-minute price change for illustrative selection; no evidence of signal frequency, accuracy or profitability. Missing categories omitted. Anchor is a diagnostic time, not a trade signal. No new trading search or model fitting.

Full session charts include five-minute candles and volume. Event charts include full session, one-minute context (30m before/20m after approximate anchor), one-second Last closes (60s before/120s after), ET time axes, anchor and shaded hindsight region; v10 charts also mark frozen reference level. Missing bars are not invented.

From repo root install optional chart dependency:
    python -m pip install -r research/EdgeLab/requirements-charts.txt
    python -m unittest discover -s research/EdgeLab/tests -v
    python .\\research\\EdgeLab\\chart_gallery.py --manifest "<ES manifest>" --audit "<ES audit>" --output-dir "<Charts>"

Upload the printed edgelab-chart-gallery.zip (PNG files and chart-gallery.json). Unique output directory per run; do not overwrite inputs. No extra history or NinjaTrader exports needed. If the chat cannot open ZIP files, upload PNGs and JSON separately. All outputs are descriptive only. 
