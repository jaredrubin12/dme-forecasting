"""Load the raw ACS 5-year B01001 CSVs into DuckDB: raw.census_acs_county and raw.census_acs_zcta."""
from common import load_raw_csvs

if __name__ == "__main__":
    load_raw_csvs(table="census_acs_county", source="census_acs_county")
    load_raw_csvs(table="census_acs_zcta", source="census_acs_zcta")
