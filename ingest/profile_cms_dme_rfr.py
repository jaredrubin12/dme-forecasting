"""Profile raw.cms_dme_rfr: run data quality checks and print the results (read-only)."""
import duckdb
import pandas as pd

from common import DB_PATH

TABLE = "raw.cms_dme_rfr"
GEO = "raw.cms_dme_geo"

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", None)
pd.set_option("display.max_rows", 200)

# Expressions reused below: totals are average x services (DQ-003)
CLAIMS = "try_cast(tot_suplr_clms as double)"
ALLOWED = "try_cast(avg_suplr_mdcr_alowd_amt as double) * try_cast(tot_suplr_srvcs as double)"


def show(con, title: str, sql: str) -> None:
    """Run a query and print its result under a heading."""
    df = con.sql(sql).df()
    print(f"\n=== {title} ===")
    print(df.to_string(index=False) if len(df) else "(no rows: nothing found)")


def nulls_by_year(con, columns: list[str]) -> None:
    """Share of blank values per column (rows) per year (columns), for columns with any blanks."""
    shares = ",\n    ".join(
        f'round(100.0 * count(*) filter (where "{c}" is null) / count(*), 1) as "{c}"' for c in columns
    )
    df = con.sql(f"select _data_year as year,\n    {shares}\nfrom {TABLE} group by 1 order by 1").df()
    pivot = df.set_index("year").T
    pivot = pivot[pivot.sum(axis=1) > 0]
    print("\n=== 3. % blank by column and year: only columns with any blanks ===")
    print(pivot.to_string() if len(pivot) else "(no blanks in any column)")


# 1. Is year + NPI + HCPCS + rental unique? (our expected grain)
DUPLICATES = f"""
select count(*) as duplicate_keys
from (
    select _data_year, rfrg_npi, hcpcs_cd, suplr_rentl_ind
    from {TABLE}
    group by all
    having count(*) > 1
)
"""

# 2. NPI shape: 10 digits starting with 1 or 2
NPI_FORMAT = f"""
select
    count(*) filter (where rfrg_npi is null) as blank_npi,
    count(*) filter (where not regexp_full_match(rfrg_npi, '[12][0-9]{{9}}')) as malformed_npi,
    any_value(rfrg_npi) filter (where not regexp_full_match(rfrg_npi, '[12][0-9]{{9}}')) as example_bad,
    count(distinct rfrg_npi) as distinct_npis_all_years
from {TABLE}
"""

# 4. Numeric columns: anything non-numeric, negative, or below the suppression floor?
NUMERIC_CHECKS = f"""
unpivot (
    select tot_suplrs, tot_suplr_benes, tot_suplr_clms, tot_suplr_srvcs,
           avg_suplr_sbmtd_chrg, avg_suplr_mdcr_alowd_amt, avg_suplr_mdcr_pymt_amt, avg_suplr_mdcr_stdzd_amt
    from {TABLE}
) on columns(*) into name column_name value raw_value
"""
NUMERIC_SUMMARY = f"""
select
    column_name,
    count(*) filter (where try_cast(raw_value as double) is null) as non_numeric,
    count(*) filter (where try_cast(raw_value as double) < 0) as negative,
    count(*) filter (where try_cast(raw_value as double) = 0) as zero,
    min(try_cast(raw_value as double)) as min_value,
    max(try_cast(raw_value as double)) as max_value
from ({NUMERIC_CHECKS})
group by 1
order by 1
"""

# 5. Provider rows and distinct providers per year, by entity type and specialty source
PROVIDERS_BY_YEAR = f"""
select
    _data_year as year,
    count(*) as rows,
    count(distinct rfrg_npi) as npis,
    round(count(*) / count(distinct rfrg_npi), 1) as rows_per_npi,
    count(distinct rfrg_npi) filter (where rfrg_prvdr_ent_cd = 'I') as individual_npis,
    count(distinct rfrg_npi) filter (where rfrg_prvdr_ent_cd = 'O') as org_npis,
    count(distinct rfrg_npi) filter (where rfrg_prvdr_ent_cd not in ('I', 'O') or rfrg_prvdr_ent_cd is null) as other_ent,
    count(distinct rfrg_npi) filter (where rfrg_prvdr_spclty_srce like 'NPPES%') as nppes_spclty_npis
from {TABLE}
group by 1
order by 1
"""

CATEGORY_VALUES = f"""
select 'ent_cd' as col, rfrg_prvdr_ent_cd as value, count(*) as rows from {TABLE} group by all
union all
select 'spclty_srce', rfrg_prvdr_spclty_srce, count(*) from {TABLE} group by all
union all
select 'cntry', rfrg_prvdr_cntry, count(*) from {TABLE} group by all
union all
select 'ruca_cat', rfrg_prvdr_ruca_cat, count(*) from {TABLE} group by all
union all
select 'rentl_ind', suplr_rentl_ind, count(*) from {TABLE} group by all
order by col, rows desc
"""

# 6. State codes outside the 50 states + DC (FIPS 01-56)
NON_STATE_CODES = f"""
select
    rfrg_prvdr_state_abrvtn as state,
    rfrg_prvdr_state_fips as fips,
    rfrg_prvdr_cntry as country,
    count(distinct _data_year) as years,
    count(*) as rows,
    round(sum({CLAIMS})) as claims
from {TABLE}
where try_cast(rfrg_prvdr_state_fips as integer) is null
   or try_cast(rfrg_prvdr_state_fips as integer) > 56
group by all
order by rows desc
"""

# 7. ZIP shape
ZIP_FORMAT = f"""
select
    count(*) filter (where rfrg_prvdr_zip5 is null) as blank_zip,
    count(*) filter (where not regexp_full_match(rfrg_prvdr_zip5, '[0-9]{{5}}')) as malformed_zip,
    any_value(rfrg_prvdr_zip5) filter (where not regexp_full_match(rfrg_prvdr_zip5, '[0-9]{{5}}')) as example_bad,
    count(distinct rfrg_prvdr_zip5) as distinct_zips
from {TABLE}
"""

# 8. Top specialties in the latest year, by claims
TOP_SPECIALTIES = f"""
select
    rfrg_prvdr_spclty_desc as specialty,
    count(distinct rfrg_npi) as npis,
    round(sum({CLAIMS})) as claims,
    round(100.0 * sum({CLAIMS}) / sum(sum({CLAIMS})) over (), 1) as pct_claims
from {TABLE}
where _data_year = 2024
group by 1
order by claims desc
limit 15
"""

# 9. Within one year, does an NPI ever have more than one state / ZIP / specialty?
WITHIN_YEAR_CONFLICTS = f"""
select
    count(*) filter (where n_state > 1) as npi_years_multi_state,
    count(*) filter (where n_zip > 1) as npi_years_multi_zip,
    count(*) filter (where n_spclty > 1) as npi_years_multi_specialty,
    count(*) filter (where n_name > 1) as npi_years_multi_name
from (
    select _data_year, rfrg_npi,
        count(distinct rfrg_prvdr_state_abrvtn) as n_state,
        count(distinct rfrg_prvdr_zip5) as n_zip,
        count(distinct rfrg_prvdr_spclty_cd) as n_spclty,
        count(distinct rfrg_prvdr_last_name_org) as n_name
    from {TABLE}
    group by all
)
"""

# 10. Year over year: of NPIs present in both years, how many changed state / ZIP / specialty?
#     If addresses were a snapshot at publication time, files from the same release would never differ.
YEAR_OVER_YEAR_CHANGES = f"""
with npi_year as (
    select distinct _data_year, rfrg_npi,
        rfrg_prvdr_state_abrvtn as state, rfrg_prvdr_zip5 as zip, rfrg_prvdr_spclty_cd as spclty,
        regexp_extract(_source_file, 'ry[0-9]+_p[0-9]+_v[0-9]+') as release
    from {TABLE}
)
select
    prev._data_year || '->' || curr._data_year as years,
    prev.release || ' -> ' || curr.release as releases,
    count(*) as npis_in_both,
    round(100.0 * count(*) filter (where prev.state <> curr.state) / count(*), 2) as pct_state_changed,
    round(100.0 * count(*) filter (where prev.zip <> curr.zip) / count(*), 2) as pct_zip_changed,
    round(100.0 * count(*) filter (where prev.spclty <> curr.spclty) / count(*), 2) as pct_spclty_changed
from npi_year as prev
join npi_year as curr
    on curr.rfrg_npi = prev.rfrg_npi
   and curr._data_year = prev._data_year + 1
group by all
order by 1
"""

# 11. Reconciliation with the Geography file: how much of the national total do providers cover?
RECONCILE_NATIONAL = f"""
with rfr as (
    select _data_year, sum({CLAIMS}) as claims, sum({ALLOWED}) as allowed
    from {TABLE} group by 1
),
geo as (
    select _data_year, sum({CLAIMS}) as claims, sum({ALLOWED}) as allowed
    from {GEO} where rfrg_prvdr_geo_lvl = 'National' group by 1
)
select
    geo._data_year as year,
    round(geo.claims / 1e6, 2) as geo_claims_m,
    round(rfr.claims / 1e6, 2) as rfr_claims_m,
    round(100.0 * rfr.claims / geo.claims, 1) as pct_claims_covered,
    round(geo.allowed / 1e9, 2) as geo_allowed_b,
    round(rfr.allowed / 1e9, 2) as rfr_allowed_b,
    round(100.0 * rfr.allowed / geo.allowed, 1) as pct_allowed_covered
from geo
join rfr using (_data_year)
order by 1
"""

# 12. Same, by state for 2024: lowest coverage first
RECONCILE_STATES = f"""
with rfr as (
    select rfrg_prvdr_state_fips as fips, sum({CLAIMS}) as claims
    from {TABLE} where _data_year = 2024 group by 1
),
geo as (
    select rfrg_prvdr_geo_cd as fips, rfrg_prvdr_geo_desc as state, sum({CLAIMS}) as claims
    from {GEO} where rfrg_prvdr_geo_lvl = 'State' and _data_year = 2024 group by all
)
select
    geo.fips, geo.state,
    round(geo.claims) as geo_claims,
    round(rfr.claims) as rfr_claims,
    round(100.0 * rfr.claims / geo.claims, 1) as pct_covered
from geo
left join rfr using (fips)
order by pct_covered nulls first
"""


def main() -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        source_cols = [r[0] for r in con.execute(f"describe {TABLE}").fetchall() if not r[0].startswith("_")]
        show(con, "1. Duplicate keys on year + NPI + HCPCS + rental (expect 0)", DUPLICATES)
        show(con, "2. NPI format (expect 0 blank, 0 malformed)", NPI_FORMAT)
        nulls_by_year(con, source_cols)
        show(con, "4. Numeric columns", NUMERIC_SUMMARY)
        show(con, "5a. Rows and providers by year", PROVIDERS_BY_YEAR)
        show(con, "5b. Category values (all years)", CATEGORY_VALUES)
        show(con, "6. State codes outside the 50 states + DC", NON_STATE_CODES)
        show(con, "7. ZIP format", ZIP_FORMAT)
        show(con, "8. Top 15 specialties by claims, 2024", TOP_SPECIALTIES)
        show(con, "9. Within-year conflicts per NPI (expect 0)", WITHIN_YEAR_CONFLICTS)
        show(con, "10. Year-over-year changes for NPIs present in both years", YEAR_OVER_YEAR_CHANGES)
        show(con, "11. Reconciliation with Geography file, national", RECONCILE_NATIONAL)
        show(con, "12. Reconciliation by state, 2024 (lowest coverage first)", RECONCILE_STATES)


if __name__ == "__main__":
    main()
