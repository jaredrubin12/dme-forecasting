"""Download the CMS DME by Geography & Service CSVs, one per data year, unchanged."""
from pathlib import Path

import requests

from cms_catalog import GEO_SERIES, list_cms_files

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "cms_dme_geo"


def download(url: str, dest: Path) -> None:
    """Stream url to dest via a temporary .part file, so a failed download never looks complete."""
    tmp = dest.with_name(dest.name + ".part")
    with requests.get(url, stream=True, timeout=120) as response:
        response.raise_for_status()
        with open(tmp, "wb") as out:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                out.write(chunk)
    tmp.replace(dest)


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for f in list_cms_files(GEO_SERIES):
        original_name = f["url"].rsplit("/", 1)[-1]
        dest = RAW_DIR / f"{f['year']}_{original_name}"
        if dest.exists():
            print(f"{f['year']}  skip (already downloaded)  {dest.name}")
            continue
        download(f["url"], dest)
        print(f"{f['year']}  {dest.stat().st_size / 1_000_000:6.1f} MB  {dest.name}")


if __name__ == "__main__":
    main()
