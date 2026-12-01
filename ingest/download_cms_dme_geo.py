"""Download the CMS DME by Geography & Service CSVs, one per data year, unchanged."""
from cms_catalog import GEO_SERIES, download_cms_series
from common import RAW_ROOT

if __name__ == "__main__":
    download_cms_series(GEO_SERIES, RAW_ROOT / "cms_dme_geo")
