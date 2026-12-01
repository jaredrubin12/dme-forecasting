"""Load every NPPES Deactivated NPI Report snapshot into DuckDB table raw.nppes_deactivated.

Each monthly zip holds one Excel file whose first row is a title ("NPPES Deactivated Records as of
...") and whose second row is the header. Every cell is read as text, as in the other raw tables.
"""
import re
import zipfile

import duckdb
import pandas as pd

from common import DB_PATH, RAW_ROOT

SOURCE_DIR = RAW_ROOT / "nppes_deactivated"
EXPECTED_COLUMNS = ["NPI", "NPPES Deactivation Date"]
TITLE_START = "NPPES Deactivated Records as of"


def read_snapshot(zip_path) -> pd.DataFrame:
    """Read the one .xlsx in a monthly zip: all text, title row skipped, header checked."""
    with zipfile.ZipFile(zip_path) as archive:
        (xlsx_name,) = [n for n in archive.namelist() if n.lower().endswith(".xlsx")]
        with archive.open(xlsx_name) as xlsx:
            title = pd.read_excel(xlsx, header=None, nrows=1, dtype=str).iat[0, 0]
        with archive.open(xlsx_name) as xlsx:
            # keep_default_na=False: text such as "NA" stays text; only truly empty cells become NULL below
            df = pd.read_excel(xlsx, skiprows=1, dtype=str, keep_default_na=False)
    if not str(title).startswith(TITLE_START):
        raise ValueError(f"{zip_path.name}: unexpected title row {title!r}")
    if list(df.columns) != EXPECTED_COLUMNS:
        raise ValueError(f"{zip_path.name}: unexpected columns {list(df.columns)}")
    snapshot = re.search(r"(\d{4})(\d{2})(\d{2})", xlsx_name)   # e.g. "... Report 20261109.xlsx"
    df = df.replace("", None)
    df["_snapshot_date"] = f"{snapshot[1]}-{snapshot[2]}-{snapshot[3]}"
    df["_source_file"] = zip_path.name
    return df


def main() -> None:
    snapshots = pd.concat([read_snapshot(z) for z in sorted(SOURCE_DIR.glob("*.zip"))], ignore_index=True)
    with duckdb.connect(str(DB_PATH)) as con:
        con.execute("create schema if not exists raw")
        con.register("snapshots", snapshots)
        con.execute("""
            create or replace table raw.nppes_deactivated as
            select * replace (cast(_snapshot_date as date) as _snapshot_date), current_timestamp as _loaded_at
            from snapshots
        """)
        counts = con.execute(
            "select _snapshot_date, count(*) from raw.nppes_deactivated group by 1 order by 1"
        ).fetchall()
        n_cols = len(con.execute("describe raw.nppes_deactivated").fetchall())
    for snapshot, n in counts:
        print(f"snapshot {snapshot}  {n:>9,} rows")
    print(f"total {sum(n for _, n in counts):>9,} rows, {n_cols} columns loaded into raw.nppes_deactivated")


if __name__ == "__main__":
    main()
