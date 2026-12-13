# ES session discovery — Phase 1 implemented prototype

**Research only. No trading or order routing.** This is the first executable milestone of [`es-session-edge-discovery-v1.md`](es-session-edge-discovery-v1.md). It audits existing Overnight Edge research archives, freezes three chronological session checkpoints and produces offline diagnostic charts. It **does not search for strategies yet**.

## Requirements

- Python **3.10+** (3.12 recommended)
- `python -m pip install matplotlib tzdata` (`tzdata` is important on Windows when system IANA zones are absent)
- One **complete trade-review ZIP per contract/RunId**, generated after stopping NinjaTrader and flushing its research writers. The ZIP must include `raw/overnight_edge_bars_*.csv`, `raw/overnight_edge_context_*.csv` and `raw/overnight_edge_sessions_*.csv`.
- The actual inputs are immutable. Research events, shadows and executed trade index are **not** needed to draw session charts.

## Windows usage

Run this from your `NTStrategies` repository checkout after pulling `master`:

```powershell
python -m pip install matplotlib tzdata
python -m unittest discover -s tools -p test_es_session_discovery.py -v

python .\tools\es_session_discovery.py `
  --archive "$env:USERPROFILE\Downloads\Ninjex\TradeReview_ES_06-24_Compare\ES_06-24_20261205T101836521Z_32e1ef48.zip" `
  --archive "$env:USERPROFILE\Downloads\Ninjex\OvernightTradeReviewSmoke\ES_06-25_20261206T221329799Z_f0c4a914.zip" `
  --archive "$env:USERPROFILE\Downloads\Ninjex\TradeReview_ES_09-26_Compare\ES_09-26_20261209T163317702Z_11b45602.zip" `
  --output "$env:USERPROFILE\Downloads\Ninjex\EsSessionDiscoverySample" `
  --date 2024-03-15 `
  --date 2024-05-27 `
  --date 2025-03-21 `
  --date 2025-05-29 `
  --date 2026-08-31 `
  --date 2026-09-02
```

**Replace the `--archive` paths with the exact locations of your ZIPs.** The paths above are examples based on previously discussed output folder names, not a claim they exist. Every output directory must be new or empty; the tool will not overwrite old results. Use `--limit-days 6` as a different smoke option. Omit `--date` / `--limit-days` to render **every available date**, but do not do so until the input coverage and rollover calendar are checked.

## Outputs

- `dataset_manifest.json`: immutable input-source SHA-256 hashes, exact RunId/contract, file bar counts, range of session dates, internal OHLC/volume bar reconciliation and explicit limitations.
- `coverage.csv`: expected normal ETH/RTH bars, missing 5m/1m, first gap and the **non-definitive** status `COMPLETE`, `INITIAL_WARMUP_TRUNCATED`, `SHORT_SESSION_VERIFY_CALENDAR`, or `INCOMPLETE_INVESTIGATE`.
- `integrity_report.html`: human-readable audit by contract and incomplete date.
- `snapshot_features.csv`: chronological market state known **as of** each checkpoint—EMA(9/21), ATR(14), session-anchored VWAP, overnight/London H/L, five-minute volume, timestamp, completeness, and `FutureRowsUsed=0`.
- `charts/*.png`: exactly **three images per chosen trading date**, with 60m, 15m and 5m panels derived from completed 5m context. 5m detail shows EMA9/21 and Globex-anchored VWAP.

## Chronological checkpoints (DST-safe)

- **Asia**: 08:00 **Europe/London**. Source data up to this moment only (typically **03:00 ET**, **04:00 ET** in the short US/UK DST divergence weeks).
- **London**: 09:30 **America/New_York**. Only bars completed by the New York RTH open.
- **New York**: 16:00 **America/New_York**. End-of-session descriptive snapshot; **never** treated as an input for a same-day RTH decision.

Time handling uses `zoneinfo` and converts the anchors to ET for the NinjaTrader end-stamped ET bars. All aggregates require **complete** contiguous 5m groups. Session levels, indicators, volume and images are computed only from bars with timestamps at or before the relevant anchor.

## Initial six-day real-data audit (13 December 2026)

Used *provided, archived* ES 06-24, ES 06-25 and ES 09-26 research ZIPs: **198 session days**, **18 images** over the requested six dates. Report: 189 complete sessions, 3 first-archive warmup gaps, 5 shortened sessions requiring exchange calendar confirmation, and **one unexpected intraday gap on 25 June 2026**, with 20 missing 1m RTH bars. All 30,896 complete five-minute OHLC blocks compared to 1m data without an OHLC mismatch (per-archive results in the manifest).

This is an **internal** consistency audit; the imported raw market tape is not independently verified, and charts cannot prove profit. Holiday classification remains tentative until the exchange calendar is checked; a short session is *not automatically* an import fault.

## Important limitations and next milestones

1. The 1m historical export starts at approximately 03:00 ET. **Asia precision is therefore five-minute**, not one-minute, and the indicators are 5m OHLCV derived. Do not infer intraminute event order or true tick fills.
2. This stage does **not** contain a complete approved 13-contract rollover selection calendar. It **fails closed** if two supplied contract archives have the same session date. The next phase must add an explicit front-month roll calendar before whole-history stitching. Do not guess or silently resolve overlaps.
3. Futures holidays and unscheduled market halts require a checked CME session calendar; generic clock-based completeness flags are warnings, not proof of corruption.
4. Standard `EMA/ATR` here are research-only, independently calculated from completed context bars; do not assume parity with NinjaTrader indicators until explicit side-by-side verification.
5. Next: ingest the remaining contract research archives, approve roll dates, reconcile prior-day levels, add a checked exchange calendar and then build candidate-generation families (NY opening continuation, London sweep/failure, compression expansion, second entry pullbacks, no trade). Validate with pessimistic minute screening and later actual ordered Last ticks, including fees and stitched drawdown.

The profitability objective is not achieved or even tested by this prototype. If no robust out-of-sample strategy survives, report that explicitly.