# DME Demand Forecasting & Sales Territory Targeting

## What this project is
A portfolio project that mirrors real analytics work at a medical supply distributor.
It brings together public CMS durable medical equipment (DMEPOS) claims data, the NPPES
provider registry, and Census demographics. From those it builds a SQL warehouse,
forecasts DME demand by product category and region, and scores referring providers
for sales targeting.

Audience: hiring managers for business analytics / BI leadership roles. The repo should
read like professional work: clean structure, documented decisions, reproducible runs.

## How to work with me
- I want to understand every step. Before running anything substantial, explain what you
  are about to do and why, then wait for my OK.
- Use plan mode for each new phase. Keep plans short and numbered.
- Build in small pieces. One script or one model at a time, run it, check the output, then move on.
- When you make a design decision (grain, keys, how to handle a data issue), log it in
  `docs/decisions.md` with a one-line rationale.
- Never "fix" messy data silently. Profile it first, show me what you found, and record how
  we handled it in `docs/data_quality.md`.

## Stack
- Python 3.11+ for ingestion and modeling (pandas or polars, requests)
- DuckDB as the local warehouse (`warehouse/dme.duckdb`)
- dbt-core with dbt-duckdb for transformations
- Forecasting: statsmodels / scikit-learn first; only add heavier libraries if justified
- Dashboard: Power BI (see docs/decisions.md)
- Git for version control; commit at the end of each working step with a clear message

## Repo layout
```
data/raw/            # files exactly as downloaded, never edited (gitignored)
data/reference/      # small lookups: crosswalks, code lists
ingest/              # download + load scripts, one per source
dbt/                 # dbt project: staging -> intermediate -> marts
models/              # forecasting + provider scoring notebooks/scripts
dashboard/           # Power BI report (.pbip project format)
warehouse/           # DuckDB database file (gitignored)
docs/                # decisions.md, data_quality.md, data_dictionary.md
```

## Data sources (public)
1. CMS Medicare DME, Devices & Supplies - by Referring Provider and Service (multi-year)
2. CMS Medicare DME, Devices & Supplies - by Geography and Service
3. CMS Medicare DME, Devices & Supplies - by Supplier and Service (optional, later)
4. NPPES NPI Registry (provider specialty/taxonomy, location)
5. Census ACS 5-year: population 65+ by county/ZIP
6. HUD USPS ZIP-to-county crosswalk

## Known realities to handle on purpose
- Small cell counts are suppressed/redacted in CMS files
- Column names and formats drift between release years
- HCPCS codes are added, retired, and redefined over time
- Providers change NPIs, addresses, and specialties
- ZIP codes don't map cleanly to counties (one-to-many)

## Conventions
- SQL: lowercase, snake_case, CTEs over subqueries, one model per file
- dbt naming: `stg_<source>__<entity>`, `int_<description>`, `fct_` / `dim_` for marts
- Every mart model gets dbt tests (unique, not_null, relationships) and a description
- Large raw files stay out of git; scripts must be able to re-download them
