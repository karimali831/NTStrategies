# Overnight levels 01 | Range interaction study

Explore the complete historical calendar (770 sessions with 390 RTH minutes). Use 18:00 previous evening to 09:30 ET for overnight, fixed 03:00 to 09:30 for portfolio premarket comparison. No newer trades or pictures used to fit. Hold Asia High unchanged. The two charts supplied are illustrative and overlap. Prior Phase 11 PMH/PML labels meant full overnight. Use actual timestamps to reconstruct both here.

Before scoring, define first approach as coming within 5% of total overnight width of either edge after 09:30, allowing opening in the zone. Report opens already outside separately. Resolve first edge by minute and exclude ambiguous two-edge minutes. Count touches and strict penetrations separately. Track whether price reaches the midpoint and opposite boundary in later minutes by 16:00. Use the first completed 5m approach bar only for decisions. Exclude a bar reaching both zones. Classify by the furthest excursion through then and the closing location: Near (no touch), Reject (touch then close inside), At (close at edge), Outside (close beyond). Signal inward for Near/Reject, outward for Outside. No trade for At. Test 60 minutes after signal and report 15 and 30 minute returns plus excursions. Secondary confirmation requires two consecutive closes away from the initial edge inside the range, within the first six bars including approach, and before midpoint touched from approach. Compare fixed 03:00 premarket boundaries using the same logic.

Separately follow the first 5m close through either edge and the first 5m close beyond the opposite boundary after the approach. Do not use the later break to select an earlier entry. No overnight position. Require next minute open and full 60 minutes through 16:00. One ES at $30 and $55 costs. Stress with a 4 point stop and 8 point target. Report active expiries, per-contract trade frequency, years, intratrade drawdown, profit excluding best five trades and 20-session block intervals. All screens overlap. No portfolio optimisation. All data previously explored.

Exploratory follow-up after observing FarBreak shorts. At the first close below overnight low following initial high approach, compare other downside breaks of the preceding 30-minute low in the same expiry within 30 minutes of signal clock. From each other date use its closest eligible bar by sum of absolute clock difference divided by 30, absolute log 30m range ratio, and absolute difference in the trailing 30m signed price change divided by its own range. Average the closest three dates. Require the control close to be more than 5% of overnight width from its own overnight low. Controls may repeat. Describe crossing frequency by trailing overnight width versus prior 20-session median. This is not an out-of-sample test.

A final descriptive audit takes the first five-minute close outside each individual edge through 15:00 ET, allowing one per side per day. Opposite means the day's first approach was to the other edge. Measure return to or inside the breached level on one-minute closes, excluding the return minute from 4/8 point excursion counts. Both are measured from entry. These comparisons use slightly different event sets than FirstBreak which takes only the first side each day.

## Running

Use the Phase 12 study folder and original bars ZIP and a new output folder. The scripts reuse the pinned minute loader. No trading or network operations.

```powershell
python tools/es_overnight_levels.py study $archive overnight01
python tools/es_overnight_audit.py study $archive overnight01
python -m unittest discover -s tools -p "test_es_*.py"
node tests/overnight_view.cjs overnight01/review.html
```

Open review.html offline. Width categories use a trailing 20-session median, narrow at or below 75%, typical through 125% and wide above. The initial 20 dates remain unclassified. All microstructure is unknown within a minute. Signed returns follow the trigger direction. Assumed transaction costs, next-minute fills, initial adverse tie order for bracket stress and unrealised peaks are approximations. Confidence limits are pointwise, before accounting for repeated research. No historical result is a forward validation.
