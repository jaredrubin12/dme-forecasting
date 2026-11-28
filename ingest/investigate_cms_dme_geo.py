"""Drill-downs behind the data quality findings for raw.cms_dme_geo (read-only)."""
import duckdb

from profile_cms_dme_geo import DB_PATH, TABLE, show

# Reusable expressions: text columns converted to numbers on the fly
CLAIMS = "try_cast(tot_suplr_clms as double)"
ALLOWED = "try_cast(avg_suplr_mdcr_alowd_amt as double) * try_cast(tot_suplr_srvcs as double)"

# A. State-level rows with no state code or name
BLANK_GEO_BY_YEAR = f"""
select
    _data_year as year,
    count(*) as blank_geo_rows,
    sum({CLAIMS}) as claims,
    round(100 * sum({CLAIMS}) / (select sum({CLAIMS}) from {TABLE} as t
        where t.rfrg_prvdr_geo_lvl = 'State' and t._data_year = b._data_year), 4) as pct_of_state_claims,
    count(*) filter (where exists (
        select 1 from {TABLE} as u
        where u._data_year = b._data_year and u.hcpcs_cd = b.hcpcs_cd
          and u.suplr_rentl_ind = b.suplr_rentl_ind and u.rfrg_prvdr_geo_cd = '9D'
    )) as also_has_unknown_9d_row
from {TABLE} as b
where rfrg_prvdr_geo_lvl = 'State' and rfrg_prvdr_geo_desc is null
group by 1
order by 1
"""

# B. Which codes drive the 2023 jump in national allowed dollars?
DOLLAR_JUMP_2023 = f"""
with national as (
    select
        hcpcs_cd,
        any_value(left(hcpcs_desc, 45)) as description,
        sum({ALLOWED}) filter (where _data_year = 2022) / 1e6 as allowed_2022_m,
        sum({ALLOWED}) filter (where _data_year = 2023) / 1e6 as allowed_2023_m,
        sum({ALLOWED}) filter (where _data_year = 2024) / 1e6 as allowed_2024_m,
        sum({CLAIMS}) filter (where _data_year = 2022) as claims_2022,
        sum({CLAIMS}) filter (where _data_year = 2023) as claims_2023
    from {TABLE}
    where rfrg_prvdr_geo_lvl = 'National'
    group by 1
)
select
    hcpcs_cd, description,
    round(allowed_2022_m, 1) as allowed_2022_m,
    round(allowed_2023_m, 1) as allowed_2023_m,
    round(allowed_2024_m, 1) as allowed_2024_m,
    round(coalesce(allowed_2023_m, 0) - coalesce(allowed_2022_m, 0), 1) as change_22_to_23_m,
    claims_2022, claims_2023
from national
order by change_22_to_23_m desc
limit 10
"""

TOTAL_JUMP_2023 = f"""
select
    round(sum({ALLOWED}) filter (where _data_year = 2022) / 1e6, 1) as total_allowed_2022_m,
    round(sum({ALLOWED}) filter (where _data_year = 2023) / 1e6, 1) as total_allowed_2023_m,
    round((sum({ALLOWED}) filter (where _data_year = 2023)
         - sum({ALLOWED}) filter (where _data_year = 2022)) / 1e6, 1) as total_change_m
from {TABLE}
where rfrg_prvdr_geo_lvl = 'National'
"""

# C. When do product categories (RBCS) change, and what is "Unknown"?
RBCS_CHANGES_BY_YEAR = f"""
with code_category as (
    select distinct _data_year as year, hcpcs_cd, rbcs_id from {TABLE}
)
select
    c.year,
    count(*) as codes_in_both_years,
    count(*) filter (where c.rbcs_id <> p.rbcs_id) as codes_changed_category
from code_category as c
join code_category as p on p.year = c.year - 1 and p.hcpcs_cd = c.hcpcs_cd
group by 1
order by 1
"""

RBCS_LEVEL_BY_YEAR = f"""
select
    _data_year as year,
    count(*) filter (where rbcs_lvl = 'Durable Medical Equipment') as dme,
    count(*) filter (where rbcs_lvl = 'Orthotic Devices') as orthotic,
    count(*) filter (where rbcs_lvl = 'Drugs Administered Through DME') as drugs,
    count(*) filter (where rbcs_lvl = 'Non-DME') as non_dme,
    count(*) filter (where rbcs_lvl = 'Unknown') as unknown,
    round(100 * sum({CLAIMS}) filter (where rbcs_lvl = 'Unknown') / sum({CLAIMS}), 1) as pct_claims_unknown
from {TABLE}
where rfrg_prvdr_geo_lvl = 'National'
group by 1
order by 1
"""

UNKNOWN_CATEGORY_CONTENTS = f"""
select
    rbcs_lvl, rbcs_id, rbcs_desc,
    count(distinct hcpcs_cd) as codes,
    min(_data_year) as first_year,
    max(_data_year) as last_year
from {TABLE}
where rbcs_lvl in ('Unknown', 'Non-DME')
group by all
order by codes desc
limit 10
"""

# D. What are the 149 codes that are new in 2024?
NEW_2024_SUMMARY = f"""
with new_codes as (
    select distinct hcpcs_cd from {TABLE} where _data_year = 2024
    except
    select distinct hcpcs_cd from {TABLE} where _data_year = 2023
)
select
    left(hcpcs_cd, 1) as code_prefix,
    rbcs_lvl,
    count(distinct hcpcs_cd) as new_codes,
    sum({CLAIMS}) as national_claims_2024
from {TABLE}
where _data_year = 2024 and rfrg_prvdr_geo_lvl = 'National'
  and hcpcs_cd in (select hcpcs_cd from new_codes)
group by all
order by new_codes desc
"""

NEW_2024_TOP = f"""
with new_codes as (
    select distinct hcpcs_cd from {TABLE} where _data_year = 2024
    except
    select distinct hcpcs_cd from {TABLE} where _data_year = 2023
)
select
    hcpcs_cd,
    any_value(left(hcpcs_desc, 55)) as description,
    sum({CLAIMS}) as national_claims_2024,
    round(sum({ALLOWED}) / 1e6, 1) as allowed_2024_m
from {TABLE}
where _data_year = 2024 and rfrg_prvdr_geo_lvl = 'National'
  and hcpcs_cd in (select hcpcs_cd from new_codes)
group by 1
order by national_claims_2024 desc
limit 10
"""


# E. CGM code replacement: K0553/K0554 retired end of 2022, replaced by A4239/E2103
CGM_CODE_HANDOFF = f"""
select
    hcpcs_cd,
    _data_year as year,
    round(sum({ALLOWED}) / 1e6, 1) as allowed_m,
    sum({CLAIMS}) as claims
from {TABLE}
where rfrg_prvdr_geo_lvl = 'National'
  and hcpcs_cd in ('K0553', 'K0554', 'A4239', 'E2103')
  and _data_year >= 2021
group by all
order by 1, 2
"""

# F. Catheter A4353: top 5 states by allowed $ (anomaly signature: unusual states spike)
CATHETER_TOP_STATES = f"""
with by_state as (
    select _data_year as year, rfrg_prvdr_geo_desc as state, sum({ALLOWED}) as allowed
    from {TABLE}
    where rfrg_prvdr_geo_lvl = 'State' and hcpcs_cd = 'A4353' and _data_year >= 2022
    group by all
)
select
    year,
    state,
    round(allowed / 1e6, 1) as allowed_m,
    round(100 * allowed / sum(allowed) over (partition by year), 1) as pct_of_year
from by_state
qualify row_number() over (partition by year order by allowed desc) <= 5
order by year, allowed desc
"""

# G. National allowed $ by year, with and without the two catheter codes
TOTALS_EXCL_CATHETERS = f"""
select
    _data_year as year,
    round(sum({ALLOWED}) / 1e9, 2) as all_codes_b,
    round(sum({ALLOWED}) filter (where hcpcs_cd not in ('A4352', 'A4353')) / 1e9, 2) as excl_catheters_b
from {TABLE}
where rfrg_prvdr_geo_lvl = 'National'
group by 1
order by 1
"""


def main() -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        show(con, "A. State rows with blank geography, by year", BLANK_GEO_BY_YEAR)
        show(con, "B1. Total national allowed $, 2022 vs 2023", TOTAL_JUMP_2023)
        show(con, "B2. Top 10 codes by allowed $ increase, 2022 -> 2023", DOLLAR_JUMP_2023)
        show(con, "C1. Codes whose RBCS category changed vs prior year", RBCS_CHANGES_BY_YEAR)
        show(con, "C2. RBCS level by year (national rows)", RBCS_LEVEL_BY_YEAR)
        show(con, "C3. What is in 'Unknown' and 'Non-DME'", UNKNOWN_CATEGORY_CONTENTS)
        show(con, "D1. Codes new in 2024, by prefix and RBCS level", NEW_2024_SUMMARY)
        show(con, "D2. Top 10 new 2024 codes by claims", NEW_2024_TOP)
        show(con, "E. CGM code handoff: K0553/K0554 -> A4239/E2103", CGM_CODE_HANDOFF)
        show(con, "F. Catheter A4353: top 5 states by allowed $", CATHETER_TOP_STATES)
        show(con, "G. National allowed $B, all codes vs excluding A4352/A4353", TOTALS_EXCL_CATHETERS)


if __name__ == "__main__":
    main()
