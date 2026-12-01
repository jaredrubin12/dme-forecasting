"""Follow-up questions from profiling raw.cms_dme_rfr (read-only).

A. Did the 2023 catheter spike (DQ-005) flow through a few referring NPIs?
B. Does that explain why provider-level dollar coverage of the Geography file jumped in 2023?
C. How concentrated is DME ordering among referring providers?

Provider names are deliberately not printed: a data pattern is not proof of wrongdoing.
"""
import duckdb

from common import DB_PATH
from profile_cms_dme_rfr import ALLOWED, CLAIMS, GEO, TABLE, show

CATHETERS = "('A4352', 'A4353')"

# A1. Catheter codes by year: how many referrers, and how much of the money do the top 10 get?
CATHETER_BY_YEAR = f"""
with npi_year as (
    select _data_year, rfrg_npi, sum({ALLOWED}) as allowed
    from {TABLE}
    where hcpcs_cd in {CATHETERS}
    group by all
),
ranked as (
    select *, row_number() over (partition by _data_year order by allowed desc) as rnk
    from npi_year
)
select
    _data_year as year,
    count(*) as referring_npis,
    round(sum(allowed) / 1e6, 1) as allowed_m,
    round(100.0 * sum(allowed) filter (where rnk <= 10) / sum(allowed), 1) as pct_top10_npis,
    round(100.0 * sum(allowed) filter (where rnk <= 100) / sum(allowed), 1) as pct_top100_npis,
    count(*) filter (where allowed >= 1e6) as npis_over_1m
from ranked
group by 1
order by 1
"""

# A2. The top 15 catheter referrers of 2023: who are they, and what did they order before and after?
TOP_CATHETER_NPIS_2023 = f"""
with cath as (
    select _data_year, rfrg_npi, sum({ALLOWED}) as allowed, sum({CLAIMS}) as claims,
           max(try_cast(tot_suplrs as integer)) as max_suppliers
    from {TABLE}
    where hcpcs_cd in {CATHETERS}
    group by all
),
top15 as (
    select rfrg_npi from cath where _data_year = 2023 order by allowed desc limit 15
),
attrs as (
    select distinct rfrg_npi, rfrg_prvdr_spclty_desc as specialty_2023, rfrg_prvdr_state_abrvtn as state_2023
    from {TABLE}
    where _data_year = 2023
)
select
    t.rfrg_npi,
    a.specialty_2023,
    a.state_2023,
    round(coalesce(max(c.allowed) filter (where c._data_year = 2022), 0) / 1e6, 2) as cath_allowed_2022_m,
    round(max(c.allowed) filter (where c._data_year = 2023) / 1e6, 2) as cath_allowed_2023_m,
    round(coalesce(max(c.allowed) filter (where c._data_year = 2024), 0) / 1e6, 2) as cath_allowed_2024_m,
    max(c.claims) filter (where c._data_year = 2023) as cath_claims_2023,
    max(c.max_suppliers) filter (where c._data_year = 2023) as suppliers_2023
from top15 as t
join attrs as a using (rfrg_npi)
left join cath as c using (rfrg_npi)
group by all
order by cath_allowed_2023_m desc
"""

# B. Coverage of the Geography file, catheters vs everything else
COVERAGE_SPLIT = f"""
with rfr as (
    select _data_year, hcpcs_cd in {CATHETERS} as is_catheter, sum({ALLOWED}) as allowed
    from {TABLE} group by all
),
geo as (
    select _data_year, hcpcs_cd in {CATHETERS} as is_catheter, sum({ALLOWED}) as allowed
    from {GEO} where rfrg_prvdr_geo_lvl = 'National' group by all
)
select
    _data_year as year,
    round(100.0 * max(rfr.allowed / geo.allowed) filter (where is_catheter), 1) as pct_covered_catheters,
    round(100.0 * max(rfr.allowed / geo.allowed) filter (where not is_catheter), 1) as pct_covered_all_other,
    round(100.0 * sum(rfr.allowed) / sum(geo.allowed), 1) as pct_covered_total
from geo
join rfr using (_data_year, is_catheter)
group by 1
order by 1
"""

# C1. Concentration: share of allowed dollars from the top 1% / 5% / 20% of referring NPIs
def concentration_sql(exclude_catheters: bool) -> str:
    where = f"where hcpcs_cd not in {CATHETERS}" if exclude_catheters else ""
    return f"""
with npi_year as (
    select _data_year, rfrg_npi, sum({ALLOWED}) as allowed
    from {TABLE} {where}
    group by all
),
ranked as (
    select *, percent_rank() over (partition by _data_year order by allowed desc) as pct_rank
    from npi_year
)
select
    _data_year as year,
    count(*) as npis,
    round(100.0 * sum(allowed) filter (where pct_rank < 0.01) / sum(allowed), 1) as pct_top1,
    round(100.0 * sum(allowed) filter (where pct_rank < 0.05) / sum(allowed), 1) as pct_top5,
    round(100.0 * sum(allowed) filter (where pct_rank < 0.20) / sum(allowed), 1) as pct_top20,
    round(median(allowed)) as median_npi_allowed
from ranked
group by 1
order by 1
"""


# C2. Who is in the top 1% (2024, excluding catheters), by specialty?
TOP1_SPECIALTIES_2024 = f"""
with npi as (
    select rfrg_npi, any_value(rfrg_prvdr_spclty_desc) as specialty, sum({ALLOWED}) as allowed
    from {TABLE}
    where _data_year = 2024 and hcpcs_cd not in {CATHETERS}
    group by 1
),
ranked as (
    select *, percent_rank() over (order by allowed desc) as pct_rank from npi
)
select
    specialty,
    count(*) filter (where pct_rank < 0.01) as top1_npis,
    round(100.0 * count(*) filter (where pct_rank < 0.01) / sum(count(*) filter (where pct_rank < 0.01)) over (), 1) as pct_of_top1,
    count(*) as all_npis,
    round(100.0 * count(*) filter (where pct_rank < 0.01) / count(*), 1) as pct_of_specialty_in_top1
from ranked
group by 1
order by top1_npis desc
limit 10
"""


def main() -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        show(con, "A1. Catheter codes A4352/A4353 by year", CATHETER_BY_YEAR)
        show(con, "A2. Top 15 catheter referrers of 2023 (names withheld)", TOP_CATHETER_NPIS_2023)
        show(con, "B. % of Geography-file allowed $ covered by provider rows", COVERAGE_SPLIT)
        show(con, "C1a. Concentration of allowed $ among referring NPIs (all codes)", concentration_sql(False))
        show(con, "C1b. Concentration of allowed $ among referring NPIs (excluding catheters)", concentration_sql(True))
        show(con, "C2. Specialties in the top 1% of referrers, 2024 (excluding catheters)", TOP1_SPECIALTIES_2024)


if __name__ == "__main__":
    main()
