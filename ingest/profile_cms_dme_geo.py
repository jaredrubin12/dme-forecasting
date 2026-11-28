"""Profile raw.cms_dme_geo: run data quality checks and print the results (read-only)."""
from pathlib import Path

import duckdb
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse" / "dme.duckdb"
TABLE = "raw.cms_dme_geo"

COUNT_COLS = ["Tot_Rfrg_Prvdrs", "Tot_Suplrs", "Tot_Suplr_Benes", "Tot_Suplr_Clms", "Tot_Suplr_Srvcs"]
AMOUNT_COLS = ["Avg_Suplr_Sbmtd_Chrg", "Avg_Suplr_Mdcr_Alowd_Amt",
               "Avg_Suplr_Mdcr_Pymt_Amt", "Avg_Suplr_Mdcr_Stdzd_Amt"]

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", None)
pd.set_option("display.max_rows", 200)


def show(con, title: str, sql: str) -> None:
    """Run a query and print its result under a heading."""
    df = con.sql(sql).df()
    print(f"\n=== {title} ===")
    print(df.to_string(index=False) if len(df) else "(no rows: nothing found)")


def nulls_by_year(con, columns: list[str]) -> None:
    """Print null counts per column (rows) per year (columns), for columns with any nulls."""
    counts = ",\n    ".join(f'count(*) filter (where "{c}" is null) as "{c}"' for c in columns)
    df = con.sql(f"select _data_year as year,\n    {counts}\nfrom {TABLE} group by 1 order by 1").df()
    pivot = df.set_index("year").T
    pivot = pivot[pivot.sum(axis=1) > 0]
    print("\n=== 4. Null (blank) values by column and year: only columns with any ===")
    print(pivot.to_string() if len(pivot) else "(no nulls in any column)")


def numeric_checks_sql(columns: list[str]) -> str:
    """One row of checks per numeric column, stacked with union all."""
    parts = []
    for i, c in enumerate(columns):
        v = f'try_cast("{c}" as double)'
        parts.append(f"""
    select {i} as pos, '{c}' as column_name,
        count("{c}") as non_null,
        count(*) filter (where "{c}" is not null and {v} is null) as non_numeric,
        any_value("{c}") filter (where "{c}" is not null and {v} is null) as example_bad_value,
        count(*) filter (where {v} < 0) as negative,
        count(*) filter (where {v} = 0) as zero,
        count(*) filter (where {v} <> floor({v})) as has_decimals,
        min({v}) as min_value,
        max({v}) as max_value
    from {TABLE}""")
    return "select * exclude (pos) from (" + "\n    union all".join(parts) + "\n) order by pos"


def whitespace_sql(columns: list[str]) -> str:
    """Columns that contain values with leading or trailing spaces."""
    parts = [f"""select '{c}' as column_name, count(*) filter (where "{c}" <> trim("{c}")) as padded_values
    from {TABLE}""" for c in columns]
    return "select * from (" + "\n    union all ".join(parts) + ") where padded_values > 0"


ROWS_BY_LEVEL = f"""
select
    _data_year as year,
    count(*) filter (where rfrg_prvdr_geo_lvl = 'National') as national_rows,
    count(*) filter (where rfrg_prvdr_geo_lvl = 'State') as state_rows,
    count(*) filter (where rfrg_prvdr_geo_lvl is null
                        or rfrg_prvdr_geo_lvl not in ('National', 'State')) as other_rows
from {TABLE}
group by 1
order by 1
"""

GEOGRAPHIES = f"""
select
    rfrg_prvdr_geo_cd as geo_code,
    rfrg_prvdr_geo_desc as geo_name,
    count(distinct _data_year) as years_present,
    count(*) as total_rows
from {TABLE}
where rfrg_prvdr_geo_lvl = 'State'
group by 1, 2
order by 1 nulls last, 2
"""

DUPLICATES = f"""
with keyed as (
    select _data_year, rfrg_prvdr_geo_lvl, rfrg_prvdr_geo_cd, rfrg_prvdr_geo_desc,
           hcpcs_cd, suplr_rentl_ind, count(*) as n
    from {TABLE}
    group by all
)
select
    count(*) as distinct_keys,
    count(*) filter (where n > 1) as duplicated_keys,
    coalesce(sum(n) filter (where n > 1), 0) as rows_in_duplicated_keys
from keyed
"""

NATIONAL_VS_STATES = f"""
with totals as (
    select
        _data_year as year,
        rfrg_prvdr_geo_lvl as lvl,
        sum(try_cast(tot_suplr_clms as double)) as claims,
        sum(try_cast(avg_suplr_mdcr_alowd_amt as double)
            * try_cast(tot_suplr_srvcs as double)) as allowed_amt
    from {TABLE}
    group by all
)
select
    n.year,
    n.claims as national_claims,
    s.claims as state_claims,
    round(100 * s.claims / n.claims, 2) as pct_claims_in_states,
    round(n.allowed_amt / 1e9, 3) as national_allowed_billions,
    round(100 * s.allowed_amt / n.allowed_amt, 2) as pct_allowed_in_states
from totals as n
join totals as s on s.year = n.year
where n.lvl = 'National' and s.lvl = 'State'
order by n.year
"""

NATIONAL_ONLY_CODES = f"""
with national as (
    select distinct _data_year, hcpcs_cd, suplr_rentl_ind
    from {TABLE} where rfrg_prvdr_geo_lvl = 'National'
),
state as (
    select distinct _data_year, hcpcs_cd, suplr_rentl_ind
    from {TABLE} where rfrg_prvdr_geo_lvl = 'State'
)
select
    n._data_year as year,
    count(*) as national_code_rental_pairs,
    count(*) filter (where s.hcpcs_cd is null) as pairs_with_no_state_rows
from national as n
left join state as s using (_data_year, hcpcs_cd, suplr_rentl_ind)
group by 1
order by 1
"""

CODE_CHURN = f"""
with codes as (
    select distinct _data_year as year, hcpcs_cd from {TABLE}
),
current_year as (
    select
        c.year,
        count(*) as hcpcs_codes,
        count(*) filter (where p.hcpcs_cd is null) as new_vs_prior_year,
        count(*) filter (where c.hcpcs_cd like 'WW%') as ww_codes
    from codes as c
    left join codes as p on p.year = c.year - 1 and p.hcpcs_cd = c.hcpcs_cd
    group by 1
),
dropped as (
    select
        p.year + 1 as year,
        count(*) filter (where c.hcpcs_cd is null) as dropped_vs_prior_year
    from codes as p
    left join codes as c on c.year = p.year + 1 and c.hcpcs_cd = p.hcpcs_cd
    group by 1
)
select
    cy.year, cy.hcpcs_codes, cy.new_vs_prior_year,
    d.dropped_vs_prior_year, cy.ww_codes
from current_year as cy
left join dropped as d using (year)
order by cy.year
"""

CODE_MEANING_DRIFT = f"""
with per_code as (
    select
        hcpcs_cd,
        count(distinct hcpcs_desc) as n_descriptions,
        count(distinct rbcs_id) as n_rbcs_ids
    from {TABLE}
    group by 1
),
within_year as (
    select _data_year, hcpcs_cd
    from {TABLE}
    group by all
    having count(distinct rbcs_id) > 1
)
select
    count(*) as distinct_hcpcs_codes,
    count(*) filter (where n_descriptions > 1) as codes_whose_description_changed,
    count(*) filter (where n_rbcs_ids > 1) as codes_whose_rbcs_category_changed,
    (select count(*) from within_year) as code_years_with_2plus_rbcs_ids
from per_code
"""

RBCS_CHANGE_EXAMPLES = f"""
select
    hcpcs_cd,
    string_agg(distinct rbcs_id, ' -> ' order by rbcs_id) as rbcs_ids_seen,
    min(_data_year) as first_year,
    max(_data_year) as last_year
from {TABLE}
group by 1
having count(distinct rbcs_id) > 1
order by 1
limit 10
"""

CATEGORY_VALUES = f"""
select 'suplr_rentl_ind' as column_name, suplr_rentl_ind as value, count(*) as total_rows
from {TABLE} group by 1, 2
union all
select 'rbcs_lvl', rbcs_lvl, count(*)
from {TABLE} group by 1, 2
order by 1, 2
"""


def main() -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        cms_columns = [c for c in con.table(TABLE).columns if not c.startswith("_")]
        show(con, "1. Rows by year and geography level", ROWS_BY_LEVEL)
        show(con, "2. Geography values (State level)", GEOGRAPHIES)
        show(con, "3. Duplicates on grain: year + level + geography + HCPCS + rental flag", DUPLICATES)
        nulls_by_year(con, cms_columns)
        show(con, "5. Numeric columns: validity and ranges", numeric_checks_sql(COUNT_COLS + AMOUNT_COLS))
        show(con, "6. Values with leading/trailing spaces", whitespace_sql(cms_columns))
        show(con, "7. National vs sum of States (additive measures)", NATIONAL_VS_STATES)
        show(con, "8. National HCPCS/rental pairs with no State rows", NATIONAL_ONLY_CODES)
        show(con, "9. HCPCS code churn by year", CODE_CHURN)
        show(con, "10. HCPCS meaning drift across years", CODE_MEANING_DRIFT)
        show(con, "10b. Examples: codes whose RBCS category changed", RBCS_CHANGE_EXAMPLES)
        show(con, "11. Category values", CATEGORY_VALUES)


if __name__ == "__main__":
    main()
