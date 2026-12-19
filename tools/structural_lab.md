# Structural Lab

Open a generated HTML file locally. No installation, hosting, account connection or internet is needed to change parameters or export trades. Inputs and reports may contain private market data. Keep them outside the Git working tree.

## Build a new data file

On Windows use Python 3.10+ and double-click **Structural-Lab.cmd**. Select the ZIP containing the v1 reference data, or an ES PlaybackDates rth.csv, or dated ES Last tick exports. Select corresponding MES Last ticks in the same dialog to switch to tick execution. When files live in different folders, use the command line. The output opens in the browser and stays alongside the first source. The original ZIP stays intact.

Example with ES signals derived from the v1 archive and MES prices from the matching quarterly export

```powershell
python -B .\tools\structural_lab.py "D:\Research\Ninjex-ES-Structural-Replay-v1.zip" --mes "D:\Ticks\MES 12-26.Last.txt"
```

For fresh paired ES and MES data, use one dated expiry at a time. Start ES history at least one full session early. Choose Last, Tick and UTC text export in NinjaTrader. Windows users may need `python -m pip install tzdata` once. The importer reads timestamp, price and volume, optionally with bid and ask columns before volume. Bid, ask and volume do not affect fills. No binary database access is needed.

```powershell
python -B .\tools\structural_lab.py "D:\Ticks\ES 12-26.Last.txt" --mes "D:\Ticks\MES 12-26.Last.txt"
```

The time format is `yyyyMMdd HHmmss fffffff` or whole seconds. Prices must be on the 0.25 grid. Keep files in chronological order. Include the contract month and year in each tick filename. Multiple expiries must have non-overlapping ES sessions. For large tick exports build one contract at a time. Stream parsing retains distinct price changes inside signal windows for MES.

To extend an archive with later recorded setups, pass an ES rth.csv and an exclusive date cutoff for those CSV rows. The ZIP reader uses calendar.csv and bars.csv.gz only. An extracted reference directory works too.

```powershell
python -B .\tools\structural_lab.py "D:\Research\Ninjex-ES-Structural-Replay-v1.zip" "D:\Research\rth.csv" --rth-after 2026-11-13 --out "D:\Research\comparison.html"
```

An explicit output path must be new and suppresses browser launch. The ES CSV reader checks 390 ordered minutes per day. It cannot certify source signals or finalization on a faulted run. Use the existing paired checker for native validation. Missing dates and holidays need independent review.

## Interpretation

* Phase 5 uses 7 long and 4 short, a $1,400 realised long-only lock, and $4 per micro round trip. The original long has no initial stop. The frozen 10 MES comparison scales the same eligible trades. It keeps Phase 5 lock decisions.
* The exploratory 3 / 3 preset keeps prior-close longs and the two short setups, excludes Asia-high longs, sets a 20-point initial long stop, and blocks new longs after $600 of net long losses that day. The daily lock never forces an open trade out. The legacy 60-minute long reservation is preserved. Filtering an entry does not regenerate suppressed opportunities.
* An initial long stop and a trailing stop compete by price. The tighter price wins. Break-even means gross entry. The short stop and target stay at 48 and 72 ticks. A short yields to a retained long. Bars use the next open and the deadline close. Changes to stops become effective on the next minute. On ambiguous bars, stop wins. A short limit needs a trade through.
* With MES ticks, only sessions with all 390 MES minutes are included. The first distinct Last in the entry minute is the model entry. The final Last of the last holding minute is the time exit. A stop uses the first traded price through or at it. Queue priority, partial fills, spread, order latency and exchange acknowledgements remain unmodelled. Set extra ticks per side for a cost sensitivity check. It can change the daily lock, not trigger prices.
* A 252-session stress test resamples overlapping contiguous blocks of 20 observed sessions with replacement, retaining no-trade days. Results are conditional on this sample. Neither reviewing later data nor resampling it produces a clean forward test.

## Checks

Run `python -B -m unittest discover -s tools -p "test*structural*.py"` from the repository root. Node 18+ runs the optional JavaScript regression. Use `tests\es_structural\Check-3A.cmd` for the C# harness. Recheck the actual platform before relying on simulated execution. Changes in this lab never change NinjaScript settings.
