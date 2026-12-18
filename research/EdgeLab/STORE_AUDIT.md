# Discovery basket readback

Windows ingestion manifest (2026-11-30): 218,164,453 Last records, 715,564,175 reported volume, eight contracts; 10,483,882,680 raw bytes, 1,810,071,730 Parquet bytes, 3,399.719 summed processing seconds. Planned endpoints matched, no training cutoff breach. 503 gaps >20m; 477 follow normal daily/weekend closure shape, 24 resemble special-session/holiday closures (not all independently verified), two surround unexpected Sunday 2025-08-24 12:37:27–12:43:16 ET ES 09-25 ticks. 218,164,452 fallback-shaped quotes; all quote features disabled. Preserve raw records.

Run from repository root using the actual full basket folder:

    python -m pip install -r .\research\EdgeLab\requirements-ingestion.txt
    python .\research\EdgeLab\audit_store.py --manifest "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\TickStore\ticks-f39764a3ba74\edgelab-ingestion.json" --output "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\edgelab-store-audit.json"

Readback checks Parquet hashes, required columns, record counts, volume, timestamp/source-line ordering, 100ns precision, endpoints, gap endpoints, quote diagnostics. Minute occupancy flags off-hours records and absent minutes during the regular schedule. Holiday exceptions are review-only, not certified; actual historical exchange hours must be checked before constructing a session mask. No raw mutation or automatic exclusions. Output is JSON only. Discovery remains disabled. Send the audit JSON, not Parquet data. Do not rerun ingestion.

CME regular hours: https://www.cmegroup.com/markets/equities/sp-500-and-nasdaq-100-futures.html
Carter day of mourning: https://investor.cmegroup.com/news-releases/news-release-details/cme-group-announces-trading-hours-us-national-day-mourning-honor
