# Native tick storage milestone

Evidence from the May 20–24 2024 ES 06-24 source (SHA-256 1f028b579ced0c581d1db2ca80aa9ec18f5e7a46d850da28b31bd2d594e7a237):
1,624,590 records; 6,219,816 reported volume; 809 complete 2,000-record bars; 6,590 residual records. Independent reconstruction matched every CSV OHLCV, microsecond bar-close and duration. Three NinjaTrader screenshot bars matched the OHLCV and displayed millisecond times (20:05:39.758, 21:32:50.167, 23:20:00.488 ET on May 20). This is sample parity, not a full exchange coverage or fill audit.

Run from repository root in PowerShell:

    python -m pip install -r .\research\EdgeLab\requirements-ingestion.txt
    python .\research\EdgeLab\ingest_ticks.py --plan .\research\EdgeLab\plans\sample-es-06-24.json --input-dir "C:\Users\Administrator\Documents" --output-dir "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\TickStore"

Send edgelab-ingestion.json only. Expect 1,624,590 records and total volume 6,219,816, matching accepted raw-record hash above. Every tick is retained (including residual bars and repeated records). Parquet stores UTC nanoseconds with original 100ns precision, source line, integer quarter-point prices, reported volume, and quarantined unverified quote fields. Compression uses Zstandard; row groups are bounded. Source files remain unchanged. The explicit plan rejects overlapping windows and any window beyond original discovery cutoff (2025-09-01 04:00 UTC); rows outside a window are not used. The source must be chronological. No cross-contract join, synthetic repairs, guessed exchange calendar, or quote-based fills. A gap report is not an exchange-calendar coverage audit.

A unique output directory is published only on successful completion. Failed staged runs are removed. Incremental reuse and resume are not implemented yet; do not re-run unnecessarily. Do not export the full basket until this sample verifies the new importer. Next: approve dated contract windows, coverage checks, execution simulator. The model and live trading remain disabled.
