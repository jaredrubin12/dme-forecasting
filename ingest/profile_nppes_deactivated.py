"""Profile raw.nppes_deactivated and join it to the CMS referring providers (read-only)."""
import duckdb

from common import DB_PATH
from profile_cms_dme_rfr import ALLOWED, CLAIMS, show

DEACT = "raw.nppes_deactivated"
CMS_RFR = "raw.cms_dme_rfr"
LATEST = f"(select max(_snapshot_date) from {DEACT})"
# Deactivation date as a real date; try_strptime returns NULL instead of failing on a bad value
DEACT_DATE = """try_strptime("NPPES Deactivation Date", '%m/%d/%Y')::date"""

# Latest snapshot, one row per NPI, with the parsed date
DEACTIVATED = f"""
    select "NPI" as npi, {DEACT_DATE} as deact_date
    from {DEACT}
    where _snapshot_date = {LATEST}
"""

# 1. Keys and values
KEYS = f"""
select
    count(*) as rows,
    count(*) - count(distinct "NPI") as duplicate_npis,
    count(*) filter (where not regexp_full_match("NPI", '[12][0-9]{{9}}')) as malformed_npi,
    count(*) filter (where {DEACT_DATE} is null) as unparseable_date,
    min({DEACT_DATE}) as earliest,
    max({DEACT_DATE}) as latest
from {DEACT}
where _snapshot_date = {LATEST}
"""

# 2. Deactivations per year
BY_YEAR = f"""
select year(deact_date) as year, count(*) as npis_deactivated
from ({DEACTIVATED})
group by 1
order by 1
"""

# 3. Our referrers: how many are deactivated today, by the last year they appear in the CMS data
REFERRERS = f"""
with npi as (
    select rfrg_npi as npi, max(_data_year) as last_cms_year
    from {CMS_RFR}
    group by 1
)
select
    last_cms_year,
    count(*) as referrers,
    count(d.npi) as deactivated,
    round(100.0 * count(d.npi) / count(*), 1) as pct_deactivated
from npi
left join ({DEACTIVATED}) as d using (npi)
group by rollup (last_cms_year)
order by last_cms_year nulls last
"""

# 4. Volume by data year from NPIs that are deactivated today
VOLUME_BY_YEAR = f"""
select
    _data_year as year,
    round(100.0 * sum({CLAIMS}) filter (where d.npi is not null) / sum({CLAIMS}), 2) as pct_claims_now_deactivated,
    round(100.0 * sum({ALLOWED}) filter (where d.npi is not null) / sum({ALLOWED}), 2) as pct_allowed_now_deactivated
from {CMS_RFR} as r
left join ({DEACTIVATED}) as d on d.npi = r.rfrg_npi
group by 1
order by 1
"""

# 5. Claims in data years that start after the NPI's deactivation date
AFTER_DEACT = f"""
select
    r._data_year as year,
    count(distinct r.rfrg_npi) as npis,
    round(sum({CLAIMS})) as claims,
    round(sum({ALLOWED}) / 1e6, 2) as allowed_m,
    round(100.0 * sum({CLAIMS}) filter (where r.suplr_rentl_ind = 'Y') / sum({CLAIMS}), 1) as pct_claims_rental
from {CMS_RFR} as r
join ({DEACTIVATED}) as d on d.npi = r.rfrg_npi
where d.deact_date < make_date(r._data_year, 1, 1)
group by 1
order by 1
"""

# 6. Same, by years elapsed since deactivation: rentals should fade out as old orders end
AFTER_DEACT_GAP = f"""
select
    r._data_year - year(d.deact_date) as years_after_deactivation,
    count(distinct r.rfrg_npi) as npis,
    round(sum({CLAIMS})) as claims,
    round(100.0 * sum({CLAIMS}) filter (where r.suplr_rentl_ind = 'Y') / sum({CLAIMS}), 1) as pct_claims_rental
from {CMS_RFR} as r
join ({DEACTIVATED}) as d on d.npi = r.rfrg_npi
where d.deact_date < make_date(r._data_year, 1, 1)
group by 1
order by 1
"""

# 7. Catheter-anomaly referrers (>= $1M of A4352/A4353 in a year, DQ-005) vs everyone else
CATHETER_OVERLAP = f"""
with cath as (
    select distinct rfrg_npi as npi
    from (
        select _data_year, rfrg_npi, sum({ALLOWED}) as allowed
        from {CMS_RFR}
        where hcpcs_cd in ('A4352', 'A4353')
        group by all
    )
    where allowed >= 1e6
),
npi as (
    select distinct rfrg_npi as npi, rfrg_npi in (select npi from cath) as catheter_anomaly
    from {CMS_RFR}
)
select
    catheter_anomaly,
    count(*) as referrers,
    count(d.npi) as deactivated,
    round(100.0 * count(d.npi) / count(*), 1) as pct_deactivated,
    count(*) filter (where d.deact_date >= '2023-01-01') as deactivated_since_2023
from npi
left join ({DEACTIVATED}) as d using (npi)
group by 1
order by 1
"""

# 8. The current call list: 2024 top 1% of referrers by allowed $ (excluding catheters), deactivated today?
TOP_2024 = f"""
with npi as (
    select rfrg_npi as npi, sum({ALLOWED}) as allowed
    from {CMS_RFR}
    where _data_year = 2024 and hcpcs_cd not in ('A4352', 'A4353')
    group by 1
),
ranked as (select *, percent_rank() over (order by allowed desc) as pct_rank from npi)
select
    case when pct_rank < 0.01 then 'top 1%' when pct_rank < 0.20 then 'top 20%' else 'rest' end as tier,
    count(*) as referrers,
    count(d.npi) as deactivated_now,
    round(100.0 * count(d.npi) / count(*), 2) as pct_deactivated
from ranked
left join ({DEACTIVATED}) as d using (npi)
group by 1
order by min(pct_rank)
"""


def main() -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        show(con, "1. Keys and values (expect 0 duplicates, 0 malformed, 0 unparseable)", KEYS)
        show(con, "2. Deactivations per year", BY_YEAR)
        show(con, "3. Our referrers deactivated today, by last year seen in CMS data", REFERRERS)
        show(con, "4. Share of each year's volume from NPIs deactivated today", VOLUME_BY_YEAR)
        show(con, "5. Claims in years after the NPI's deactivation date", AFTER_DEACT)
        show(con, "6. Same, by years since deactivation", AFTER_DEACT_GAP)
        show(con, "7. Catheter-anomaly referrers vs all others", CATHETER_OVERLAP)
        show(con, "8. 2024 referrer tiers: deactivated today?", TOP_2024)


if __name__ == "__main__":
    main()
