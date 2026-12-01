"""Load the raw HUD-USPS ZIP-to-county crosswalk CSVs into DuckDB table raw.hud_zip_county."""
from common import load_raw_csvs

if __name__ == "__main__":
    load_raw_csvs(table="hud_zip_county", source="hud_zip_county")
