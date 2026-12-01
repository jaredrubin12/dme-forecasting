# Decision Log

Design decisions for this project, newest at the bottom. Each entry gets a one-line
rationale. If a decision is later reversed, add a new entry that references the old one
instead of editing history.

| # | Date | Decision | Rationale |
|---|---|---|---|
| 1 | 2026-11-28 | Use Power BI for the dashboard, not Streamlit | Power BI is the most widely used BI tool in analytics roles and what a distributor would likely run; marts will be exported (likely as Parquet) for it to read. |
| 2 | 2026-11-28 | Use Python's built-in `venv` for the environment | Ships with Python, no extra tooling, and is the most widely understood option. |
| 3 | 2026-11-28 | Pin every package (including dependencies) with `pip freeze` | Exact versions make runs reproducible; top-level packages are listed in the README. |
| 4 | 2026-11-28 | Keep `profiles.yml` inside `dbt/` and commit it | Makes the repo self-contained; safe because the DuckDB connection has no credentials. |
| 5 | 2026-11-28 | Use dbt Core v1 (1.12.x), not dbt v2 | The dbt-duckdb adapter is built and tested against v1, and most docs and tutorials assume it; upgrading later would be a separate, deliberate step. |
| 6 | 2026-11-28 | Materialize staging and intermediate models as views, marts as tables | Views are cheap for light cleanup layers; marts are read repeatedly by Power BI and the models, so they are stored for speed. |
| 7 | 2026-11-28 | Load raw tables with every source column as text; convert types in dbt staging | Avoids silent type guessing (e.g., state code `01` becoming `1`); conversions become visible, documented, and tested. |
| 8 | 2026-11-28 | One raw table per source, years stacked by column name, plus `_data_year`, `_source_file`, `_loaded_at` | Column drift shows up as extra columns instead of misaligned data, and every row is traceable to its file. |
| 9 | 2026-11-28 | Find CMS file URLs from the official catalog (`data.cms.gov/data.json`), not hard-coded links | New release years are picked up automatically, and links stay correct when CMS re-publishes. |
| 10 | 2026-11-28 | Full reload of raw tables on every run (no incremental loading) | Data is annual and small enough; a full rebuild is simple and always repeatable. |
| 11 | 2026-11-28 | Use all available data years (currently 2014–2024) | Longest history for forecasting; 2014–2022 were re-published together under one methodology. |
| 12 | 2026-11-28 | Keep State rows with blank geography, labeled `Unspecified` (DQ-004) | Dropping them would be silent data loss; merging into `Unknown` would create duplicate keys. |
| 13 | 2026-11-28 | Give each HCPCS code one consistent RBCS category across all years, using its latest assignment (DQ-006) | Category trends then reflect demand, not CMS re-labeling codes in 2015/16 and 2022–24. |
| 14 | 2026-11-28 | Maintain a predecessor → successor HCPCS crosswalk in `data/reference/` (DQ-007) | Keeps product time series continuous across code replacements such as K0553 → A4239. |
| 15 | 2026-11-28 | Keep catheter codes A4352/A4353 for 2023–2024 but flag them as anomalous; decide exclusion at forecasting (DQ-005) | Raw truth is preserved, and including or excluding suspected fraud becomes a deliberate, documented choice. |
| 16 | 2026-11-29 | Extend the catheter anomaly flag (decision 15) to 2022–2024 (DQ-005) | The provider file shows the scheme starting in 2022 (86 referrers with ≥ $1M, up from 0). |
| 17 | 2026-11-29 | Size the market from the Geography file; use the provider file only for ranking and share within territories (DQ-011) | Provider rows miss ~25% of claims through suppression, unevenly by state. |
| 18 | 2026-11-29 | Build provider metrics on claims, services, and allowed dollars, not beneficiary counts (DQ-012) | Beneficiary counts are blank on 65–70% of provider rows. |
| 19 | 2026-11-29 | Show anomalous referrers by NPI, specialty, and state only, never by name | A billing pattern is not proof of wrongdoing; many flagged NPIs are likely identity-theft victims, and the repo is public. |
| 20 | 2026-11-29 | Shared ingest helpers in `ingest/common.py`: paths, download with retry and backoff, raw table load | CMS rate-limits bulk downloads (HTTP 429); one tested load routine keeps every raw table built the same way. |
| 21 | 2026-11-30 | Census ACS 5-year: counties for every release 2014–2024, ZCTAs for the latest release only | Gives a county 65+ trend aligned with the claim years; ZCTA boundaries changed in 2020, and one current snapshot is enough for territory context. |
| 22 | 2026-11-30 | Build 65+ from the 12 age cells of table B01001, not from subject table S0101 | B01001 variable names are identical in every release; subject tables changed layout over time. |
| 23 | 2026-11-30 | Save Census API responses as CSV with values unchanged, one raw table per geography level | Lossless change of container only; reuses the shared CSV loader, and county and ZCTA grains are kept apart. |
| 24 | 2026-11-30 | Keep API keys in a git-ignored `.env`, read by `common.read_env`; strip keys from error messages | Secrets never reach GitHub, logs, or the terminal. |
| 25 | 2026-11-30 | Use Census 65+ as a market-size measure and a slow-moving forecast driver, not as the denominator for CMS utilization rates (DQ-018, DQ-021) | 5-year estimates overlap, and 65+ includes Medicare Advantage members while excluding under-65 beneficiaries. |
| 26 | 2026-11-30 | Download the HUD ZIP → county crosswalk for Q4 of every year 2014–2024 and keep all years in `raw` | Year-end snapshot per claim year; the full history made it possible to test which vintage to use (decision 27) and is kept as an audit trail. |
| 27 | 2026-11-30 | Map providers to counties for all years with the 2024 Q4 crosswalk (instead of each year's own file, as first planned) (DQ-025) | Profiling showed the 2024 file matches older provider ZIPs at least as well (99.90–99.95%) and is the only vintage whose county codes match Census; sales territories are drawn on today's map. |
| 28 | 2026-11-30 | Weight providers by `bus_ratio`, falling back to `tot_ratio` when a ZIP has no business addresses (DQ-023) | Practices are businesses, so business addresses place them best; the fallback stops ~9.5% of ZIPs from getting zero weight. |
| 29 | 2026-11-30 | Assign each provider to the single county with the largest weight in their ZIP; keep ratio allocation for sensitivity checks (DQ-024) | One county keeps provider counts whole for targeting; ~96% of claims sit in ZIPs where one county has ≥ 90% of businesses. |
| 30 | 2026-11-30 | From NPPES, load only the monthly Deactivated NPI Report, not the full registry | The CMS provider file already carries NPPES names, addresses, and specialties; the 2.7 MB deactivation file (vs. 1.08 GB) answers the one open question, whether an NPI is still active. |
| 31 | 2026-11-30 | Find the deactivation report link on the NPPES download page and keep each monthly file under its own dated name | CMS renames the file monthly and keeps only the latest; saved snapshots build the history CMS does not keep. |
| 32 | 2026-11-30 | Read Excel sources with pandas + `openpyxl` (pinned), every cell as text, validating the title row and header | Reproducible through `requirements.txt`, no silent type conversion, and a layout change fails loudly instead of loading misaligned data. |
| 33 | 2026-11-30 | Flag providers whose NPI is deactivated as of the latest snapshot; exclude them from current target lists but keep their history in demand metrics (DQ-030) | Their past claims were real, but calling on them would not be. |
