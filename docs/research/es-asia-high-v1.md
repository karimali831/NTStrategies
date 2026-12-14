# ES Asia High v1.0.0 | Official historical research baseline

Status frozen, research only. No order submission. Branch research/es-asia-high-v1. Parent Phase 11 commit 2863bcbe485c3b368247db6bc4b745376e619525. Never overwrite v1 after a test. Version any new rules separately.

## Definition

Use Phase 11 paired coverage. Construct Asia from 18:00 New York time on the prior evening until 08:00 Europe/London (03:00 or 04:00 New York time, using the actual date). Include the bar ending at that cutoff. The high is fixed thereafter. London may exceed it. At 09:30 ET skip opens strictly above the high. Starting at 09:30 scan consecutive five-minute bars for the first high at least one tick above it. No close confirmation. Last eligible bar ends 15:00 ET inclusive. Long one ES at the next minute open, exit at the close of the 60th minute. At most one entry per eligible day. No stop, target, sizing overlay or calendar filter. $50 per point, $30 assumed cost at exit. Conservative favourable then adverse intraminute order. Continue hypothetically after breaches.

## Historical fingerprint

18 Sep 2023 through 13 Nov 2026. 765 eligible dates, 302 trades, 11 of 13 profitable expiries. Net $34,540. Closed drawdown $6,535. Open-equity drawdown $14,962.50 on 7 Apr 2025. First $2,000 touch 20 Oct 2023. Annual net $1,655 / $4,820 / $17,350 / $10,715, with first and last years partial. $55 cost net $26,990. Without top five $18,702.50. Four-point stop lost $18,160. The simultaneous interval across 48 original comparisons included zero. Selected retrospectively, no untouched validation.

## Phase 12 comparisons fixed before scoring

All research uses the same dates. Do not optimise combinations. Hold original exit clock constant for entry comparisons. Delay five minutes. Pullback requires trading back to the level from a prior close above. Reclaim requires a close above after a probe closing at or below. Second attempt requires initial close above, subsequent close at or below and then close above. Confirm on completed 5m bars in the next 15 minutes only. Also report the original below-or-equal group without waiting. Describe marginal context by initial range, London penetration, opening distance, rejection, bar strength, time and trailing 15 and 60 minute direction. Descriptive median splits use all observations and are never traded.

Check nearby levels two points either side with identical rules. Compare with the first upward crossing of a prior 5m high on a different day of the same expiry at the same time, matching pre-event 15m range as closely as possible when available. Controls are retrospective diagnostics. No claims of causality.

Risk comparisons use v1 entries. Let R be the larger of 4 points or the last completed 15-minute range, including the signal. Test a stop R below entry, a trail R below peak updating next minute with initial R stop, and a fixed initial R stop with half-profit protection after reaching R (half peak locked next minute, rounded down to tick). MES proxy caps size at 10, floor of $250 divided by ($5 times R plus $4), skipping zero. Evaluate this sizing on time-only, R stop, trail and profit protection. The time-only sizing has no loss cap. Also skip R above 20 points on one ES as a volatility diagnostic. No joint tuning. Compare full-year net, peak-to-trough risk, stressed costs and per-expiry frequency including zeros. Stop gaps at open, no intraminute stop updates. $4 round trip per micro, $6.50 stress. MES uses ES prices. These are research assumptions, not account settings.
