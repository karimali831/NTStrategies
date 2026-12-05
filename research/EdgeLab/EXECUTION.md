# Execution reference milestone

The full discovery store audit on 2026-11-30 matched all eight files: 218,164,453 records; 715,564,175 volume; 510 session dates containing regular-hours prints; 298 zero-print ordinary minutes (maximum consecutive range two minutes); 13,027 calendar-review absent minutes; exactly two off-hours prints on 2025-08-24 at 12:37 and 12:43 ET in ES 09-25. Ordinary regular US cash-session hours 09:30–16:00 ET had no reported empty minutes outside calendar-review dates. This is an occupancy diagnostic, not proof of complete tick coverage. Raw files stay immutable.

Research quality policy (to implement before dataset-wide outcomes): ignore off-hours records; exclude calendar-review sessions initially using a predetermined date list rather than treating all missing minutes as verified closures; partition around observed absent-minute ranges and session/contract breaks. No feature, warmup or outcome crosses a flagged interval; label paths ending prematurely as censored, not zero profit. Do not use future missingness as a live trading signal or pretend one can flatten before an unforeseen gap. Report exclusion counts and sensitivity; a policy that only works after selective exclusions is not robust. Quote-derived features remain prohibited. Never modify original Parquet.

The execution reference supports one ES market entry at strictly later timestamp than the decision; stop/target market triggers and horizon exit; one tick adverse per side plus USD 5 commission by default (USD 30 flat-price round trip); two-tick stress (USD 55); full marked liquidation equity and terminal breach of uncapped USD 2,000 trailing floor. Target is not a resting limit fill. No queue, quote, network-latency, live orders or firm-specific payout semantics. Horizon is measured from decision. Each diagnostic uses a fresh ledger. Future portfolio implementation must ensure non-overlap and carry one account high-water mark across contracts and sessions. The reference is intentionally simple and will need optimized batch outcome generation and a separate execution parity check.

Run tests:
    python -m unittest discover -s research/EdgeLab/tests -v

Run fixed historical plumbing checks (not candidate performance):
    python .\research\EdgeLab\execution_probe.py --manifest "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\TickStore\ticks-f39764a3ba74\edgelab-ingestion.json" --audit "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\edgelab-store-audit.json" --output "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\edgelab-execution-probe.json"

Send only edgelab-execution-probe.json. No new exports. Discovery remains disabled until quality mask, outcome generation and validation protocol are implemented.
