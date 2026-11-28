"""Load the raw CMS DME by Geography & Service CSVs into DuckDB table raw.cms_dme_geo."""
from pathlib import Path

import duckdb

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse" / "dme.duckdb"
RAW_GLOB = (PROJECT_DIR / "data" / "raw" / "cms_dme_geo" / "*.csv").as_posix()

LOAD_SQL = f"""
create or replace table raw.cms_dme_geo as
select
    * exclude (filename),
    cast(left(parse_filename(filename), 4) as integer) as _data_year,
    parse_filename(filename) as _source_file,
    current_timestamp as _loaded_at
from read_csv(
    '{RAW_GLOB}',
    header = true,
    delim = ',',
    quote = '"',
    all_varchar = true,
    union_by_name = true,
    filename = true
)
"""


def main() -> None:
    with duckdb.connect(str(DB_PATH)) as con:
        con.execute("create schema if not exists raw")
        con.execute(LOAD_SQL)
        counts = con.execute(
            "select _data_year, count(*) from raw.cms_dme_geo group by 1 order by 1"
        ).fetchall()
    for year, n in counts:
        print(f"{year}  {n:>8,} rows")
    print(f"total {sum(n for _, n in counts):>8,} rows loaded into raw.cms_dme_geo")


if __name__ == "__main__":
    main()
