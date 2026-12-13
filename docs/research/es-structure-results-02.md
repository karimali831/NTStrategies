# ES structural risk · Phase 6 decision

**Reject both primary portfolios.** No tick replay, Relay sizing or live trading is justified for these rules. See es-structure-02.md for the plan fixed before scoring. Historical minute simulations, USD for one ES, 18 September 2023 to 13 November 2026. All history was previously explored.

## What changed

48,510 decision times on 770 accepted sessions yielded 10,810 new observations. The priority rule assigned 6,354 to rejection, 1,442 to pullback and 3,014 to break. Of 4,413 with a 2–5 point stop, 1,331 had room for two units of reward per unit of risk and a tick of clearance. The prior 20-session movement budget retained 1,296 (A). Of the 35 removed, 28 lacked history and only seven exceeded the range estimate. The quality test retained 103 (B). These counts precede the portfolio scheduler.

| Portfolio | Entries | Gross | Net at $30 | Continuous DD | Best rolling year net |
|---|---:|---:|---:|---:|---:|
| Risk-eligible, fixed 5/10 | 1,737 | 3,912.50 | −48,197.50 | 48,397.50 | −2,517.50 |
| Same opportunities, structural 2R | 1,757 | 9,987.50 | −42,722.50 | 43,142.50 | −1,912.50 |
| Plus clearance | 1,009 | −13,125 | −43,395 | 44,330 | −6,345 |
| A · plus movement budget | 984 | −13,025 | −42,545 | 43,202.50 | −6,815 |
| B · A plus quality | 103 | −2,225 | −5,315 | 5,737.50 | 722.50 |
| Batch 01 confirmed, fixed | 837 | 7,637.50 | −17,472.50 | 20,700 | 4,390 |
| Batch 01 confirmed, structural gates | 55 | 1,362.50 | −287.50 | 1,322.50 | 1,355 |

Differences in holding times or wins and losses can change the subsequent set of entries. A was net negative on 12/13 contracts. Its smallest rate per 20 sessions was 14.83 versus a median 26.89. B had 10 inactive full months and a longest dry spell of 104 eligible days. The earlier confirmed signals under structural gates also had 10 inactive months and zero entries on at least one contract. That smaller drawdown cannot rescue the annual income objective.

| Primary policy | Partial 2023 | 2024 | 2025 | Partial 2026 |
|---|---:|---:|---:|---:|
| A | −1,145 | −16,100 | −9,085 | −16,215 |
| B | −492.50 | −380 | −217.50 | −4,225 |

## Do the entries beat their controls?

For each match, apply the same direction, distance and clock to the prior five eligible days of the same contract. The resulting trades can overlap. Do not multiply these per-observation results by portfolio counts.

| Comparison | Matched | Signal net | Control net | Difference | 97.5% block interval |
|---|---:|---:|---:|---:|---:|
| A | 1,191 | −48.24 | −32.86 | −15.38 | −27.85 to −1.59 |
| B | 97 | −43.66 | −25.28 | −18.38 | −79.44 to +42.34 |

The main setup underperformed the controls. B remains uncertain. Four-week resampling groups by signal week, with reuse of controls, so interpret intervals cautiously. There is no claim of causal effect. All five fixed brackets lost money per observation. Before room and quality gates, the 337 matched pullbacks with structural stops improved on their controls by $17.79 per signal but still averaged −$18.87 after costs. Only one eligible observation fell in the strict expansion category, leaving it unevaluable.

## Follow-up checks selected after looking at results

- Taking only A's first signal per day lost $25,815. Removing rejections attributed to swing levels lost $20,525. Flipping direction with unchanged stop and target distances lost $35,792.50. The reversed trades preserve original eligibility and no longer represent the original structural invalidation.
- Matching to the five closest ATR values at the same time in the previous 20 eligible sessions of the same contract still showed −$11.66 per signal versus controls for A.
- Removing any one contract left A down at least $35,440. At $55 per trade A lost $67,145 and B lost $7,890. A had one ambiguous trade. Giving targets priority still lost $42,225. B had no ambiguous exits.

## Limits and handoff

The risk distances use the completed signal price and move with the fill. Seven A entries lost intended clearance at the fill. The range budget measures the entire future hour's historical high–low spread, which can include moves in both directions. It was too permissive here. Intraminute sequencing, queue position and actual slippage are unknown. The continuous conservative drawdown includes open profit peaks and stops after gaps, with fees at exit. Post-breach totals are diagnostic. Complete-session requirements exclude shortened days and outages. The initial 20 accepted sessions still count for frequency. Legacy-only signals before 09:45 retain their original time, with the last two completed bars used for invalidation. The 09:35 case can therefore use the final premarket bar.

For the next independent test, measure direction-specific favourable movement before a fixed adverse excursion using separate London and New York samples. Compare with prior-session controls before adding more entry conditions. Require an effect large enough to absorb costs and support the annual objective at the observed activity rate. Confirm continuous minute coverage before using London. No strategy has qualified for tick validation.

## Files and reproduction

From the repository root with Python 3.10+, NumPy and tzdata on Windows, use the extracted study folder from ES-Session-Data.zip and the original mixed-run ZIP pinned in study/manifest.json.

```powershell
$archive = "$HOME\Downloads\overnight_edge_bars_ES_03-25_20261114T234707598Z_5378a02a.zip"
python tools/es_structure_trials.py study $archive phase6
python tools/es_structure_diagnostics.py study $archive phase6
python -m unittest discover -s tools -p "test_es_*.py"
```

Use a new results directory. results.csv contains complete portfolio comparisons, Light assumes $17.50, Stress assumes $55, BestFill favours targets on ambiguous minutes. periods.csv, contracts.csv and rolling.csv restart equity per row. influence.csv omits one contract at a time. grid.csv includes no-signal clocks. opportunities.csv is keyed by ID. Legacy means batch 01 confirmed triggers. trades.csv has separate portfolios with Start and End in minutes from 09:30 ET. Do not sum across policies. passage.csv and individual.csv.gz contain overlapping diagnostic observations. Group A and B in passage.csv are the primary matched tests. diagnostics.csv and atr_controls.csv are post hoc. hashes.json records main simulation source and input identities. The repository includes the separate diagnostic code.
