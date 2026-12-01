# DME Demand Forecasting & Sales Territory Targeting

An end-to-end analytics project that mirrors real work at a medical supply distributor.
It combines public CMS Medicare durable medical equipment (DMEPOS) claims, the NPPES
provider registry, and Census demographics to answer two business questions:

1. **Where will demand be?** Forecast DME demand by product category and region.
2. **Who should sales call on?** Score referring providers to prioritize sales targeting
   within each territory.

## Architecture

```
Public sources              Warehouse (DuckDB)                     Consumption
--------------              ---------------------------------      -----------------
CMS DMEPOS claims  --+
NPPES NPI registry --+-->   raw  -->  staging  -->  intermediate  -->  marts  -->  Power BI report
Census ACS (65+)   --+      (Python    (dbt)        (dbt)              (dbt)   -->  Forecasting &
HUD ZIP-county     --+       ingest)                                            provider scoring (Python)
```

- **Ingest (Python):** download each source and load it into DuckDB exactly as published.
- **Transform (dbt):** clean and standardize (staging), join sources (intermediate),
  and publish tested fact and dimension tables (marts).
- **Model (Python):** demand forecasts and provider scores, written back as mart tables.
- **Report (Power BI):** dashboards built on the marts.

## Data sources

All sources are public. Raw files are downloaded by scripts in `ingest/` and never edited.

| Source | Publisher | Years | Access | Status |
|---|---|---|---|---|
| [Medicare DME, Devices & Supplies – by Geography and Service](https://data.cms.gov/provider-summary-by-type-of-service/medicare-durable-medical-equipment-devices-supplies/medicare-durable-medical-equipment-devices-supplies-by-geography-and-service) | CMS | 2014–2024 | Open | Loaded and profiled (`raw.cms_dme_geo`) |
| [Medicare DME, Devices & Supplies – by Referring Provider and Service](https://data.cms.gov/provider-summary-by-type-of-service/medicare-durable-medical-equipment-devices-supplies/medicare-durable-medical-equipment-devices-supplies-by-referring-provider-and-service) | CMS | 2014–2024 | Open | Loaded and profiled (`raw.cms_dme_rfr`, 17.6M rows) |
| [NPPES Deactivated NPI Report](https://download.cms.gov/nppes/NPI_Files.html) | CMS | Monthly snapshot (first: 2026-11-09) | Open | Loaded and profiled (`raw.nppes_deactivated`); full registry not needed (decision 30) |
| [Census ACS 5-year](https://www.census.gov/programs-surveys/acs): population by age (table B01001) | U.S. Census Bureau | 2014–2024 releases (county), 2024 (ZCTA) | Free API key | Loaded and profiled (`raw.census_acs_county`, `raw.census_acs_zcta`) |
| [HUD-USPS ZIP code crosswalk](https://www.huduser.gov/portal/datasets/usps_crosswalk.html): ZIP → county | HUD | Q4 of 2014–2024 | Free account + API token | Loaded and profiled (`raw.hud_zip_county`) |

CMS data are U.S. Government Works (public domain). Key caveats, such as suppression of small
counts, fee-for-service-only coverage, provider-level coverage of only ~75% of claims, and a 2022–2024 catheter billing anomaly, are documented in the
[data quality log](docs/data_quality.md).

## Tech stack

| Layer | Tool |
|---|---|
| Ingestion & modeling | Python 3.13 (pandas, requests, statsmodels, scikit-learn) |
| Warehouse | DuckDB (`warehouse/dme.duckdb`) |
| Transformation & testing | dbt Core 1.x with dbt-duckdb |
| Dashboard | Power BI (`.pbip` project format) |
| Version control | Git |

## Repo layout

```
data/raw/          files exactly as downloaded, never edited (not in git)
data/reference/    small lookups: crosswalks, code lists
ingest/            download + load scripts, one per source
dbt/               dbt project: staging -> intermediate -> marts
models/            forecasting + provider scoring
dashboard/         Power BI report
warehouse/         DuckDB database file (not in git; rebuilt from source)
docs/              decision log, data quality log, data dictionary
```

## Getting started

Requirements: Windows, Python 3.11+, Git. Power BI Desktop is needed only for the dashboard.

```powershell
git clone <repo-url>
cd dme-forecasting
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

cd dbt
dbt debug          # checks the configuration and connects to warehouse/dme.duckdb
cd ..
```

Load and profile the source data (from the project root, with the environment activated):

```powershell
python ingest\download_cms_dme_geo.py      # download the yearly CSVs to data/raw/ (skips existing files)
python ingest\load_cms_dme_geo.py          # load them into DuckDB table raw.cms_dme_geo
python ingest\profile_cms_dme_geo.py       # print data quality checks
python ingest\investigate_cms_dme_geo.py   # print the evidence behind the data quality log

python ingest\download_cms_dme_rfr.py      # ~6.8 GB; CMS rate-limits, so expect 30+ minutes with retries
python ingest\load_cms_dme_rfr.py          # load into raw.cms_dme_rfr (~30 seconds)
python ingest\profile_cms_dme_rfr.py
python ingest\investigate_cms_dme_rfr.py

python ingest\download_census_acs.py       # needs CENSUS_API_KEY in .env (see below)
python ingest\load_census_acs.py
python ingest\profile_census_acs.py

python ingest\download_hud_zip_county.py   # needs HUD_API_TOKEN in .env (see below)
python ingest\load_hud_zip_county.py
python ingest\profile_hud_zip_county.py

python ingest\download_nppes_deactivated.py   # latest monthly file; earlier months are kept
python ingest\load_nppes_deactivated.py
python ingest\profile_nppes_deactivated.py
```

Two sources need free credentials, stored in a file named `.env` in the project root:

- **Census API key:** request one at https://api.census.gov/data/key_signup.html and activate it
  from the confirmation email.
- **HUD User API token:** register at https://www.huduser.gov/portal/dataset/uspszip-api.html
  (dataset: USPS ZIP Code Crosswalk), then create a token.

```
CENSUS_API_KEY=your-key-here
HUD_API_TOKEN=your-token-here
```

`.env` is git-ignored, so keys never reach GitHub.

Downloads are safe to re-run: finished files are skipped, and a partial download is never
mistaken for a complete one. The DuckDB file grows to about 1.2 GB.

`requirements.txt` pins every package version for reproducibility. The packages chosen
directly are: duckdb, dbt-duckdb, pandas, openpyxl, requests, statsmodels, scikit-learn. The rest
are their dependencies.

## Project status

| Phase | Status |
|---|---|
| 1. Project setup: repo, environment, dbt skeleton, docs | Done |
| 2. Ingest & profile source data | Done: 5 sources loaded and profiled, 30 data quality findings logged |
| 3. dbt staging, intermediate and mart models with tests | Planned |
| 4. Demand forecasting | Planned |
| 5. Provider scoring for sales targeting | Planned |
| 6. Power BI dashboard | Planned |

## Documentation

- [Decision log](docs/decisions.md): design choices and why they were made
- [Data quality log](docs/data_quality.md): issues found in the source data and how each was handled
- [Data dictionary](docs/data_dictionary.md): definitions of the final tables and columns
