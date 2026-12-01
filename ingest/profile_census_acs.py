"""Profile raw.census_acs_county and raw.census_acs_zcta, incl. join tests to the CMS tables (read-only)."""
import duckdb

from common import DB_PATH
from profile_cms_dme_rfr import CLAIMS, show

COUNTY = "raw.census_acs_county"
ZCTA = "raw.census_acs_zcta"
CMS_GEO = "raw.cms_dme_geo"
CMS_RFR = "raw.cms_dme_rfr"

# The 12 estimate cells for age 65+ (male 020-025, female 044-049); same names in every release
CELLS_65 = [f"B01001_{n:03d}" for n in [*range(20, 26), *range(44, 50)]]
POP = "try_cast(B01001_001E as double)"
POP_65 = "(" + " + ".join(f"try_cast({c}E as double)" for c in CELLS_65) + ")"   # parentheses matter in a * x / y
# Census approximation for the margin of a sum: square root of the summed squared margins
MOE_65 = "sqrt(" + " + ".join(f"try_cast({c}M as double) ^ 2" for c in CELLS_65) + ")"
ZCTA_COL = '"zip code tabulation area"'

# 1. Keys: unique and well-formed
COUNTY_KEYS = f"""
select
    count(*) - count(distinct (_data_year, state, county)) as duplicate_keys,
    count(*) filter (where not regexp_full_match(state, '[0-9]{{2}}')) as bad_state,
    count(*) filter (where not regexp_full_match(county, '[0-9]{{3}}')) as bad_county,
    count(distinct state) as states_incl_dc_pr
from {COUNTY}
"""
ZCTA_KEYS = f"""
select
    count(*) - count(distinct {ZCTA_COL}) as duplicate_keys,
    count(*) filter (where not regexp_full_match({ZCTA_COL}, '[0-9]{{5}}')) as bad_zcta,
    count(*) filter (where {POP} = 0) as zero_population
from {ZCTA}
"""

# 2. Values: non-numeric, special negative codes (estimates vs margins)
def special_values_sql(table: str) -> str:
    return f"""
select
    case when name like '%E' then 'estimate' else 'margin' end as kind,
    count(*) filter (where try_cast(value as double) is null) as non_numeric_or_blank,
    count(*) filter (where try_cast(value as double) < 0) as negative_codes,
    string_agg(distinct value, ', ') filter (where try_cast(value as double) < 0) as codes_seen
from (unpivot (select columns('^B01001') from {table}) on columns(*) into name name value value)
group by 1
order by 1
"""

# 3. National totals by year (sum of counties) and the 65+ share
NATIONAL_BY_YEAR = f"""
select
    _data_year as year,
    count(*) as counties,
    round(sum({POP}) / 1e6, 2) as pop_m,
    round(sum({POP_65}) / 1e6, 2) as pop_65_m,
    round(100.0 * sum({POP_65}) / sum({POP}), 1) as pct_65,
    count(*) filter (where {POP_65} > {POP}) as counties_65_exceeds_total
from {COUNTY}
group by 1
order by 1
"""

# 4. Spread of the 65+ share across counties (latest year)
SHARE_SPREAD = f"""
select
    round(min(100.0 * {POP_65} / {POP}), 1) as min_pct_65,
    round(median(100.0 * {POP_65} / {POP}), 1) as median_pct_65,
    round(max(100.0 * {POP_65} / {POP}), 1) as max_pct_65,
    arg_min(name, 100.0 * {POP_65} / {POP}) as youngest_county,
    arg_max(name, 100.0 * {POP_65} / {POP}) as oldest_county
from {COUNTY}
where _data_year = 2024
"""

# 5. Reliability: coefficient of variation of the 65+ estimate (> 30% is a common "unreliable" cut-off)
RELIABILITY = f"""
with c as (
    select _data_year, name, {POP_65} as pop_65, {MOE_65} as moe_65
    from {COUNTY}
)
select
    _data_year as year,
    count(*) filter (where (moe_65 / 1.645) / pop_65 > 0.30) as counties_cv_over_30,
    count(*) filter (where (moe_65 / 1.645) / pop_65 > 0.15) as counties_cv_over_15,
    round(median(100.0 * (moe_65 / 1.645) / pop_65), 1) as median_cv_pct,
    round(max(100.0 * (moe_65 / 1.645) / pop_65), 1) as max_cv_pct
from c
group by 1
order by 1
"""

# 6. Counties that appear or disappear between consecutive releases
COUNTY_CHANGES = f"""
with k as (select distinct _data_year, state || county as fips, name from {COUNTY})
select
    coalesce(curr._data_year, prev._data_year + 1) as year,
    case when prev.fips is null then 'added' else 'removed' end as change,
    coalesce(curr.fips, prev.fips) as fips,
    coalesce(curr.name, prev.name) as name
from (select * from k where _data_year < 2024) as prev
full join (select * from k where _data_year > 2014) as curr
    on curr.fips = prev.fips and curr._data_year = prev._data_year + 1
where prev.fips is null or curr.fips is null
order by 1, 2, 3
"""

# 7. Join test: CMS Geography state codes vs Census state codes (2024), weighted by claims
STATE_JOIN = f"""
with cms as (
    select rfrg_prvdr_geo_cd as fips, any_value(rfrg_prvdr_geo_desc) as cms_name, sum({CLAIMS}) as claims
    from {CMS_GEO}
    where rfrg_prvdr_geo_lvl = 'State' and _data_year = 2024
    group by 1
),
census as (select distinct state as fips from {COUNTY} where _data_year = 2024)
select
    case when census.fips is null then 'CMS only' when cms.fips is null then 'Census only' else 'both' end as match,
    count(*) as codes,
    string_agg(coalesce(cms_name, census.fips), ', ' order by coalesce(cms.fips, census.fips))
        filter (where census.fips is null or cms.fips is null) as unmatched,
    round(100.0 * sum(claims) / (select sum(claims) from cms), 3) as pct_cms_claims
from cms
full join census using (fips)
group by 1
order by 1
"""

# 8. Join test: CMS provider ZIPs vs ZCTAs (2024)
ZIP_JOIN = f"""
with p as (
    select rfrg_npi, rfrg_prvdr_zip5 as zip, sum({CLAIMS}) as claims
    from {CMS_RFR}
    where _data_year = 2024
    group by all
),
z as (select {ZCTA_COL} as zcta from {ZCTA})
select
    count(distinct zip) as provider_zips,
    count(distinct zip) filter (where z.zcta is not null) as zips_matching_zcta,
    round(100.0 * count(*) filter (where z.zcta is not null) / count(*), 1) as pct_npis_matched,
    round(100.0 * sum(claims) filter (where z.zcta is not null) / sum(claims), 1) as pct_claims_matched
from p
left join z on z.zcta = p.zip
"""


def main() -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        show(con, "1a. County keys (expect 0 duplicates, 0 malformed)", COUNTY_KEYS)
        show(con, "1b. ZCTA keys (expect 0 duplicates, 0 malformed)", ZCTA_KEYS)
        show(con, "2a. Special values, counties", special_values_sql(COUNTY))
        show(con, "2b. Special values, ZCTAs", special_values_sql(ZCTA))
        show(con, "3. National totals by release (sum of counties)", NATIONAL_BY_YEAR)
        show(con, "4. Spread of 65+ share across counties, 2024", SHARE_SPREAD)
        show(con, "5. Reliability of county 65+ estimates", RELIABILITY)
        show(con, "6. Counties added or removed between releases", COUNTY_CHANGES)
        show(con, "7. CMS state codes vs Census state codes, 2024", STATE_JOIN)
        show(con, "8. CMS provider ZIPs vs Census ZCTAs, 2024", ZIP_JOIN)


if __name__ == "__main__":
    main()
