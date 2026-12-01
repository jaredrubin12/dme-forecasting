"""Download the CMS DME by Referring Provider & Service CSVs, one per data year, unchanged."""
from cms_catalog import RFR_SERIES, download_cms_series
from common import RAW_ROOT

if __name__ == "__main__":
    download_cms_series(RFR_SERIES, RAW_ROOT / "cms_dme_rfr")
