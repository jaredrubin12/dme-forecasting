"""Load the raw CMS DME by Referring Provider & Service CSVs into DuckDB table raw.cms_dme_rfr."""
from common import load_raw_csvs

if __name__ == "__main__":
    load_raw_csvs(table="cms_dme_rfr", source="cms_dme_rfr")
