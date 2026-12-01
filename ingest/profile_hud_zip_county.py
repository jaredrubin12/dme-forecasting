"""Profile raw.hud_zip_county, incl. join tests to CMS provider ZIPs and Census counties (read-only)."""
import duckdb

from common import DB_PATH
from profile_cms_dme_rfr import CLAIMS, show

HUD = "raw.hud_zip_county"
CMS_RFR = "raw.cms_dme_rfr"
CENSUS = "raw.census_acs_county"
RATIOS = ["res_ratio", "bus_ratio", "oth_ratio", "tot_ratio"]

# 1. Keys: unique and well-formed
KEYS = f"""
select
    count(*) - count(distinct (_data_year, zip, geoid)) as duplicate_keys,
    count(*) filter (where not regexp_full_match(zip, '[0-9]{{5}}')) as bad_zip,
    count(*) filter (where not regexp_full_match(geoid, '[0-9]{{5}}')) as bad_geoid
from {HUD}
"""

# 2. Ratio values: numeric and between 0 and 1
RATIO_VALUES = " union all ".join(f"""
select '{r}' as ratio,
    count(*) filter (where try_cast({r} as double) is null) as non_numeric,
    count(*) filter (where try_cast({r} as double) < 0 or try_cast({r} as double) > 1) as out_of_range,
    count(*) filter (where try_cast({r} as double) = 0) as zero_rows
from {HUD}""" for r in RATIOS)

# 3. Do each ZIP's ratios add up to 1? (per ratio type, all years)
RATIO_SUMS = " union all ".join(f"""
select '{r}' as ratio,
    count(*) as zip_years,
    count(*) filter (where abs(s - 1) <= 0.001) as sums_to_1,
    count(*) filter (where s = 0) as sums_to_0,
    count(*) filter (where s > 0 and abs(s - 1) > 0.001) as other_sum,
    round(min(s) filter (where s > 0), 4) as min_nonzero_sum,
    round(max(s), 4) as max_sum
from (select _data_year, zip, sum(try_cast({r} as double)) as s from {HUD} group by all)""" for r in RATIOS)

# 4. How many ZIPs span more than one county (or state)?
MULTI_COUNTY = f"""
with z as (
    select _data_year, zip,
        count(*) as counties,
        count(distinct left(geoid, 2)) as states,
        max(try_cast(bus_ratio as double)) as top_bus_ratio
    from {HUD}
    group by all
)
select
    _data_year as year,
    count(*) as zips,
    count(*) filter (where counties > 1) as multi_county_zips,
    round(100.0 * count(*) filter (where counties > 1) / count(*), 1) as pct_multi,
    max(counties) as max_counties,
    count(*) filter (where states > 1) as multi_state_zips,
    count(*) filter (where counties > 1 and top_bus_ratio >= 0.9) as multi_but_one_county_90pct_bus
from z
group by 1
order by 1
"""

# 5. CMS provider ZIPs: do they match the same year's HUD file? How much volume sits in split ZIPs?
PROVIDER_MATCH = f"""
with p as (
    select _data_year, rfrg_prvdr_zip5 as zip, rfrg_npi, sum({CLAIMS}) as claims
    from {CMS_RFR}
    group by all
),
z as (
    select _data_year, zip, count(*) as counties, max(try_cast(bus_ratio as double)) as top_bus_ratio
    from {HUD}
    group by all
)
select
    p._data_year as year,
    round(100.0 * count(*) filter (where z.zip is not null) / count(*), 2) as pct_npis_matched,
    round(100.0 * sum(claims) filter (where z.zip is not null) / sum(claims), 2) as pct_claims_matched,
    round(100.0 * sum(claims) filter (where z.counties > 1) / sum(claims), 1) as pct_claims_in_split_zips,
    round(100.0 * sum(claims) filter (where z.counties > 1 and z.top_bus_ratio < 0.9) / sum(claims), 1)
        as pct_claims_ambiguous
from p
left join z on z.zip = p.zip and z._data_year = p._data_year
group by 1
order by 1
"""

# 6. Unmatched provider ZIPs (2024), biggest first
UNMATCHED_ZIPS = f"""
select rfrg_prvdr_zip5 as zip, any_value(rfrg_prvdr_state_abrvtn) as state,
       count(distinct rfrg_npi) as npis, round(sum({CLAIMS})) as claims
from {CMS_RFR} as p
where _data_year = 2024
  and not exists (select 1 from {HUD} as h where h._data_year = 2024 and h.zip = p.rfrg_prvdr_zip5)
group by 1
order by claims desc
limit 10
"""

# 7. Do HUD county codes match the same year's Census counties?
CENSUS_JOIN = f"""
with h as (select distinct _data_year, geoid from {HUD}),
     c as (select distinct _data_year, state || county as geoid from {CENSUS})
select
    coalesce(h._data_year, c._data_year) as year,
    count(*) filter (where h.geoid is not null and c.geoid is not null) as both,
    count(*) filter (where c.geoid is null) as hud_only,
    count(*) filter (where h.geoid is null) as census_only,
    string_agg(coalesce(h.geoid, c.geoid), ' ' order by coalesce(h.geoid, c.geoid))
        filter (where (h.geoid is null or c.geoid is null) and left(coalesce(h.geoid, c.geoid), 2) not in ('60','66','69','72','78'))
        as unmatched_in_states
from h
full join c on c.geoid = h.geoid and c._data_year = h._data_year
group by 1
order by 1
"""

# 8. Connecticut: old counties (09001-09015) vs planning regions (09110-09190) by year
CONNECTICUT = f"""
select
    _data_year as year,
    count(distinct geoid) filter (where geoid between '09001' and '09015') as old_county_codes,
    count(distinct geoid) filter (where geoid between '09110' and '09190') as planning_region_codes
from {HUD}
where geoid like '09%'
group by 1
order by 1
"""

# 9. Territories and other non-state codes present in HUD
NON_STATES = f"""
select left(geoid, 2) as state_fips, count(distinct geoid) as counties, count(distinct zip) as zips
from {HUD}
where _data_year = 2024 and left(geoid, 2) not in (
    select distinct state from {CENSUS} where state <> '72')
group by 1
order by 1
"""


def main() -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        show(con, "1. Keys (expect 0 duplicates, 0 malformed)", KEYS)
        show(con, "2. Ratio values (expect 0 non-numeric, 0 out of range)", RATIO_VALUES)
        show(con, "3. Do each ZIP's ratios add up to 1? (all years)", RATIO_SUMS)
        show(con, "4. ZIPs spanning several counties", MULTI_COUNTY)
        show(con, "5. CMS provider ZIPs matched to the same year's HUD file", PROVIDER_MATCH)
        show(con, "6. Unmatched provider ZIPs, 2024 (top 10 by claims)", UNMATCHED_ZIPS)
        show(con, "7. HUD county codes vs same-year Census counties", CENSUS_JOIN)
        show(con, "8. Connecticut codes in HUD by year", CONNECTICUT)
        show(con, "9. Non-state codes in HUD (territories), 2024", NON_STATES)


if __name__ == "__main__":
    main()
