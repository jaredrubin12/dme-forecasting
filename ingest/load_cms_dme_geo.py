"""Load the raw CMS DME by Geography & Service CSVs into DuckDB table raw.cms_dme_geo."""
from common import load_raw_csvs

if __name__ == "__main__":
    load_raw_csvs(table="cms_dme_geo", source="cms_dme_geo")
