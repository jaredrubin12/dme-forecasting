"""Download the HUD-USPS ZIP-to-county crosswalk (Q4 of each year) from the HUD User API.

One file per year: every ZIP code with the county (or counties) it falls in and the share of the
ZIP's residential, business, other, and total addresses in each county. Each API response is saved
as CSV with values unchanged. The token is read from .env and sent only in a request header.
"""
import csv
import time
from pathlib import Path

import requests

from common import RAW_ROOT, get_with_retry, read_env

API_URL = "https://www.huduser.gov/hudapi/public/usps"
ZIP_TO_COUNTY = 2           # HUD crosswalk type: ZIP -> county (ratios are shares of the ZIP)
QUARTER = 4                 # one quarter per year: the year-end picture
FIRST_YEAR, LAST_YEAR = 2014, 2024   # same years as the CMS claims
PAUSE_BETWEEN_CALLS = 3     # seconds; be polite to the server
DEST_DIR = RAW_ROOT / "hud_zip_county"


def fetch_results(year: int, token: str) -> list[dict]:
    """Return all ZIP-county rows for one year's Q4. Never lets the token appear in an error."""
    params = {"type": ZIP_TO_COUNTY, "query": "All", "year": year, "quarter": QUARTER}
    headers = {"Authorization": f"Bearer {token}"}
    try:
        response = get_with_retry(API_URL, params=params, headers=headers)
        data = response.json()["data"]
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        raise RuntimeError(f"HUD API failed for {year} Q{QUARTER}: {str(error).replace(token, '<token>')}") from None
    # Check the API answered the question we asked
    if str(data.get("year")) != str(year) or str(data.get("quarter")) != str(QUARTER):
        raise RuntimeError(f"Asked for {year} Q{QUARTER}, got {data.get('year')} Q{data.get('quarter')}")
    return data["results"]


def save_csv(rows: list[dict], dest: Path) -> None:
    """Write rows to dest via a temporary .part file; columns in the API's order, values unchanged."""
    columns = list(dict.fromkeys(key for row in rows for key in row))   # every field seen, first-seen order
    tmp = dest.with_name(dest.name + ".part")
    with open(tmp, "w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(dest)


if __name__ == "__main__":
    token = read_env("HUD_API_TOKEN")
    DEST_DIR.mkdir(parents=True, exist_ok=True)
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        dest = DEST_DIR / f"{year}_q{QUARTER}_hud_zip_county.csv"
        if dest.exists():
            print(f"{year}  skip (already downloaded)  {dest.name}", flush=True)
            continue
        rows = fetch_results(year, token)
        save_csv(rows, dest)
        print(f"{year}  {len(rows):>7,} rows  {dest.name}", flush=True)
        time.sleep(PAUSE_BETWEEN_CALLS)
