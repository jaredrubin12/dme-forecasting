"""Shared paths and web helpers for the ingest scripts."""
import os
import time
from pathlib import Path

import duckdb
import requests

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse" / "dme.duckdb"
RAW_ROOT = PROJECT_DIR / "data" / "raw"

RETRY_STATUSES = {429, 500, 502, 503, 504}   # "slow down" + temporary server errors


def wait_seconds(response: requests.Response, attempt: int) -> int:
    """Use the server's Retry-After header if given, else 60s, 120s, 240s, ... (exponential backoff)."""
    retry_after = response.headers.get("Retry-After", "")
    return int(retry_after) if retry_after.isdigit() else 60 * 2 ** (attempt - 1)


def read_env(name: str) -> str:
    """Return a setting from the environment, else from the project's .env file (KEY=value lines, git-ignored)."""
    if os.environ.get(name):
        return os.environ[name]
    env_file = PROJECT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name:
                return value.strip()
    raise RuntimeError(f"{name} not set: add a line {name}=... to {env_file}")


def get_with_retry(url: str, params: dict | None = None, headers: dict | None = None,
                   stream: bool = False, max_attempts: int = 6) -> requests.Response:
    """GET url (optional query params and headers); on rate limits and temporary server errors, wait and retry."""
    for attempt in range(1, max_attempts + 1):
        response = requests.get(url, params=params, headers=headers, stream=stream, timeout=120)
        if response.status_code in RETRY_STATUSES and attempt < max_attempts:
            wait = wait_seconds(response, attempt)
            print(f"      HTTP {response.status_code} for {url.rsplit('/', 1)[-1]}: "
                  f"waiting {wait}s, then retry {attempt + 1}/{max_attempts}", flush=True)
            response.close()
            time.sleep(wait)
            continue
        response.raise_for_status()
        return response


def download_file(url: str, dest: Path) -> None:
    """Stream url to dest via a temporary .part file, so a failed download never looks complete."""
    tmp = dest.with_name(dest.name + ".part")
    with get_with_retry(url, stream=True) as response, open(tmp, "wb") as out:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            out.write(chunk)
    tmp.replace(dest)


def load_raw_csvs(table: str, source: str) -> None:
    """Full reload of raw.<table> from every CSV in data/raw/<source>/: all text, years stacked by name."""
    csv_glob = (RAW_ROOT / source / "*.csv").as_posix()
    load_sql = f"""
        create or replace table raw.{table} as
        select
            * exclude (filename),
            cast(left(parse_filename(filename), 4) as integer) as _data_year,
            parse_filename(filename) as _source_file,
            current_timestamp as _loaded_at
        from read_csv(
            '{csv_glob}',
            header = true,
            delim = ',',
            quote = '"',
            all_varchar = true,
            union_by_name = true,
            filename = true
        )
    """
    with duckdb.connect(str(DB_PATH)) as con:
        con.execute("create schema if not exists raw")
        con.execute(load_sql)
        counts = con.execute(
            f"select _data_year, count(*) from raw.{table} group by 1 order by 1"
        ).fetchall()
        n_cols = len(con.execute(f"describe raw.{table}").fetchall())
    for year, n in counts:
        print(f"{year}  {n:>10,} rows")
    print(f"total {sum(n for _, n in counts):>10,} rows, {n_cols} columns loaded into raw.{table}")
