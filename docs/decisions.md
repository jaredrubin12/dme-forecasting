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
