"""Download ACS 5-year population by sex and age (table B01001) from the Census API.

- Counties: one file per release year, from the first CMS claim year to the latest release.
- ZCTAs (ZIP code areas): the latest release only.

Each API response is saved as CSV with every value unchanged. The API key is read from .env
and never printed or written to disk outside .env.
"""
import csv
import time
from pathlib import Path

import requests

from census_catalog import AGE_TABLE, age_65_plus_variables, list_acs5_vintages
from common import RAW_ROOT, get_with_retry, read_env

FIRST_YEAR = 2014                 # first CMS claim year
TOTAL_POP = "B01001_001E"         # total population estimate
PAUSE_BETWEEN_CALLS = 2           # seconds; be polite to the server


def acs_variables(endpoint: str) -> list[str]:
    """NAME, total population and the 12 cells for age 65+, each estimate (E) with its margin of error (M)."""
    estimates = [TOTAL_POP] + age_65_plus_variables(endpoint)
    margins = [name[:-1] + "M" for name in estimates]
    return ["NAME"] + estimates + margins


def fetch_rows(endpoint: str, geography: str, key: str) -> list[list[str]]:
    """Call the API; return its rows (first row = column names). Never lets the key appear in an error."""
    params = {"get": ",".join(acs_variables(endpoint)), "for": geography, "key": key}
    try:
        response = get_with_retry(endpoint, params=params)
    except requests.RequestException as error:
        raise RuntimeError(str(error).replace(key, "<key>")) from None
    # An invalid key redirects to an HTML page with status 200, so check we really got data
    if "json" not in response.headers.get("Content-Type", ""):
        raise RuntimeError(f"No data from {endpoint} for {geography}: is CENSUS_API_KEY in .env valid and activated?")
    return response.json()


def save_csv(rows: list[list[str]], dest: Path) -> None:
    """Write rows to dest via a temporary .part file, values unchanged."""
    tmp = dest.with_name(dest.name + ".part")
    with open(tmp, "w", newline="", encoding="utf-8") as out:
        csv.writer(out).writerows(rows)
    tmp.replace(dest)


def download(year: int, endpoint: str, geography: str, label: str, key: str) -> None:
    """Save one release x geography level as data/raw/census_acs_<label>/<year>_acs5_b01001_<label>.csv."""
    dest_dir = RAW_ROOT / f"census_acs_{label}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{year}_acs5_{AGE_TABLE.lower()}_{label}.csv"
    if dest.exists():
        print(f"{year}  {label:<6}  skip (already downloaded)  {dest.name}", flush=True)
        return
    rows = fetch_rows(endpoint, geography, key)
    save_csv(rows, dest)
    print(f"{year}  {label:<6}  {len(rows) - 1:>6,} rows  {dest.name}", flush=True)
    time.sleep(PAUSE_BETWEEN_CALLS)


if __name__ == "__main__":
    key = read_env("CENSUS_API_KEY")
    vintages = list_acs5_vintages()
    latest = max(vintages)
    for year in range(FIRST_YEAR, latest + 1):
        download(year, vintages[year], "county:*", "county", key)
    download(latest, vintages[latest], "zip code tabulation area:*", "zcta", key)
