"""Find and download the yearly CSV files for a CMS dataset series via the data.cms.gov catalog."""
import time
from pathlib import Path

from common import download_file, get_with_retry

CATALOG_URL = "https://data.cms.gov/data.json"
GEO_SERIES = "Medicare Durable Medical Equipment, Devices & Supplies - by Geography and Service"
RFR_SERIES = "Medicare Durable Medical Equipment, Devices & Supplies - by Referring Provider and Service"
PAUSE_BETWEEN_FILES = 15  # seconds; be polite to the server


def list_cms_files(series_title: str) -> list[dict]:
    """Return one {"year", "url"} dict per data year for a CMS series, oldest first."""
    response = get_with_retry(CATALOG_URL)

    files = []
    for dataset in response.json()["dataset"]:
        series = dataset.get("inSeries", [])
        if not series or series[0]["title"] != series_title:
            continue
        year = int(dataset["temporal"][0]["startDate"][:4])
        csv_urls = [
            dist["downloadURL"]
            for dist in dataset["distribution"]
            if dist.get("mediaType") == "text/csv"
        ]
        if len(csv_urls) != 1:
            raise ValueError(f"{year}: expected 1 CSV file, found {len(csv_urls)}")
        files.append({"year": year, "url": csv_urls[0]})

    return sorted(files, key=lambda f: f["year"])


def download_cms_series(series_title: str, dest_dir: Path) -> None:
    """Download every yearly CSV of a CMS series to dest_dir as <year>_<original name>, skipping existing files."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    for f in list_cms_files(series_title):
        dest = dest_dir / f"{f['year']}_{f['url'].rsplit('/', 1)[-1]}"
        if dest.exists():
            print(f"{f['year']}  skip (already downloaded)  {dest.name}", flush=True)
            continue
        download_file(f["url"], dest)
        print(f"{f['year']}  {dest.stat().st_size / 1_000_000:8.1f} MB  {dest.name}", flush=True)
        time.sleep(PAUSE_BETWEEN_FILES)


if __name__ == "__main__":
    files = list_cms_files(GEO_SERIES)
    print(f"{len(files)} yearly files for: {GEO_SERIES}\n")
    for f in files:
        print(f"{f['year']}  {f['url']}")
