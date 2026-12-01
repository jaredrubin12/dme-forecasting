"""Download the current NPPES monthly Deactivated NPI Report, unchanged.

CMS keeps only the latest month online and changes the file name each month, so the link is read
from the NPPES download page. Each month's file is kept under its own dated name, which builds up
the history that CMS does not keep.
"""
import re
from urllib.parse import urljoin

from common import RAW_ROOT, download_file, get_with_retry

PAGE_URL = "https://download.cms.gov/nppes/NPI_Files.html"
LINK_PATTERN = re.compile(r"""href\s*=\s*["']?([^"'\s>]*NPPES_Deactivated_NPI_Report_[^"'\s>]+\.zip)""", re.IGNORECASE)
DEST_DIR = RAW_ROOT / "nppes_deactivated"


def current_report_url() -> str:
    """Return the absolute URL of the one deactivation report linked on the NPPES page."""
    links = sorted(set(LINK_PATTERN.findall(get_with_retry(PAGE_URL).text)))
    if len(links) != 1:
        raise ValueError(f"Expected 1 deactivation report link on {PAGE_URL}, found {len(links)}: {links}")
    return urljoin(PAGE_URL, links[0])


if __name__ == "__main__":
    url = current_report_url()
    dest = DEST_DIR / url.rsplit("/", 1)[-1]
    DEST_DIR.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        print(f"skip (already downloaded)  {dest.name}")
    else:
        download_file(url, dest)
        print(f"{dest.stat().st_size / 1_000_000:6.1f} MB  {dest.name}")
