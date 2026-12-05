# Discovery basket — ES

The May 2024 sample manifest from Windows matches the prior pilot (1,624,590 records, 6,219,816 reported volume, SHA-256 accepted raw records 1f028b579ced0c581d1db2ca80aa9ec18f5e7a46d850da28b31bd2d594e7a237). 78,095,728 source bytes -> 13,137,723 Parquet bytes; ingestion 29.844s. Manifest only: actual Parquet readback and exchange coverage not yet certified.

Use the existing research roll convention in AiQuarterlyResearchWindow.cs (Monday of third-Friday expiry week; new contract active preceding Sunday 18:00 ET). Windows are half-open; stop old contract at Friday 17:00 ET. Preserve the original 2023-09-10 ET basket start, including pre-December warmup; the research target is evaluated over complete periods, not partial annualized PnL. Discovery ends before 2025-09-01 00:00 ET. This includes Sunday Aug 31 18:00–midnight ET if ticks exist; later data must remain sealed.

Export each dated contract as Tick / Last, one native text file per contract. Use global timezone ET. Select the following inclusive ET dates in the export UI; the UTC plan is authoritative and rejects overlap. Use a fresh directory (not the existing sample folder), since ES 06-24.Last.txt must contain the full quarter this time.

| Contract | From ET date | Through ET date |
| --- | --- | --- |
| ES 12-23 | 2023-09-10 | 2023-12-08 |
| ES 03-24 | 2023-12-10 | 2024-03-08 |
| ES 06-24 | 2024-03-10 | 2024-06-14 |
| ES 09-24 | 2024-06-16 | 2024-09-13 |
| ES 12-24 | 2024-09-15 | 2024-12-13 |
| ES 03-25 | 2024-12-15 | 2025-03-14 |
| ES 06-25 | 2025-03-16 | 2025-06-13 |
| ES 09-25 | 2025-06-15 | 2025-08-31 |

No need to export ES 12-25 or later until the research freeze. Preserve existing files. Actual exchange holidays, partial sessions, provider coverage and anomalous gaps must be audited independently before discovery. File start/end observations need review; planned dates alone cannot establish completeness.

From repository root:

    python .\research\EdgeLab\ingest_ticks.py --plan .\research\EdgeLab\plans\es-discovery-basket.json --input-dir "C:\PATH\TO\FULL-EXPORTS" --output-dir "$env:USERPROFILE\Downloads\Ninjex\EdgeLab\TickStore"

All eight files must exist before starting. This version publishes one dataset only on successful completion; no incremental resume. Keep raw files and resulting Parquet locally. Send only edgelab-ingestion.json. Inspect free space first; one sample week was 78 MB text and 13 MB Parquet but volume varies. Do not infer full data size or runtime from a single week as a guarantee.

A successful manifest is not a validated trading dataset. Next step: independent Parquet readback and gap/coverage audit, then universal tick execution simulator, outcome generation and ML discovery.
