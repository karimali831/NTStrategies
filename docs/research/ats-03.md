# ATS-03 | Direction before exits

15 December 2026. Fixed before scoring on the explored ATS-01/02 dates. Offline only. One ES signal per rule per day, first qualifying five-minute end 09:35–15:00 New York inclusive. Both directions symmetrically. Enter next minute open. No blending. Displacement is close minus first open divided by window range. Zero denominators skip.

1. **Drive** follows 30-minute absolute displacement at least 0.75.
2. **Fade** opposes that strength when the close also exceeds the overnight range in the direction of the drive.
3. **Coil** follows a five-minute close outside the preceding 15-minute range when that range is at most half the previous disjoint 15-minute range.
4. **Inventory** follows the overnight move at 09:35 if overnight absolute displacement is at least 0.50. Overnight is 18:00 to 09:30.
5. **Failure** fades a five-minute wick strictly through the preceding 30-minute extreme closing back strictly inside that range. Exclude both edges breached.
6. **Pullback** follows a 30-minute drive of at least 0.75 followed by a ten-minute net retracement of 20–50% of its net move and a five-minute close beyond both pullback bars in the drive direction. This is a net retracement, not a bound on intrabar extremes.

Primary response is positive signed return at 30 minutes, flats counted as misses. Compare against that side at that clock across all eligible sessions of the same expiry. Recompute the reference on each replicate. Use 10,000 circular 20-session block replicates with simultaneous 95% max absolute standardised errors over six rules. Require a positive lower limit, positive net after costs in both full years, activity in every expiry and positive net excluding five best trades for further consideration. Diagnostics only for 15/60, side, stricter calendar and previous Asia High and overnight high-first controls. No tuning. No inference of independence across rules. Report raw counts including zeros.

For risk compare 60-minute timed exits and 4/8 point stop/target on one ES or five MES, then 8/16 on five MES. Include 8/16 ES to isolate exit geometry. Costs per round trip assumed $30 ES or $4 per MES, stress $55 or $6.50 each. Also compare friction-free and equal $30 total. Use ES path proxy, gaps through stop at open, target at limit on touch, stop first if ambiguous. Report opposite ordering sensitivity. Include cases when ES stop is followed by a wider net win and wider losses. Drawdown follows open equity with favourable-before-adverse minute ordering where feasible. Costs at exit. Continuous account without resets, Relay or cessation at breach. This is a diagnostics study, not a search over bracket distances.
