import argparse
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd

from extract_rates import TIMESTAMP_FORMAT, ExchangeType, extract_rates, parse_rates

PROJECT_DIR = Path(__file__).resolve().parent
DB_PATH = PROJECT_DIR / "kursy.duckdb"
SQL_DIR = PROJECT_DIR / "sql"


def read_rates(path: Path) -> pd.DataFrame:
    """Recover the original UTC timestamp even when replaying a file later."""
    code, timestamp = path.stem.split("_", 1)
    loaded_at = datetime.strptime(timestamp, TIMESTAMP_FORMAT).replace(tzinfo=UTC)
    data = parse_rates(path.read_bytes(), ExchangeType(code))
    return pd.DataFrame(
        {
            "code": data.code,
            "rate_date": rate.effectiveDate,
            "mid": rate.mid,
            "loaded_at": loaded_at,
        }
        for rate in data.rates
    )


def create_table(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute((SQL_DIR / "create_tables.sql").read_text(encoding="utf-8"))


def load_data(conn: duckdb.DuckDBPyConnection, df: pd.DataFrame) -> None:
    conn.register("incoming_rates", df)
    conn.begin()
    try:
        conn.execute((SQL_DIR / "upsert_rates.sql").read_text(encoding="utf-8"))
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def load_files(paths: list[Path]) -> int:
    """Validate all inputs and commit one batch containing all currencies."""
    df = pd.concat([read_rates(path) for path in paths], ignore_index=True)
    if df.duplicated(["code", "rate_date"]).any():
        raise ValueError("Duplicate currency and date in the input files")

    # dbt 2.0.20's embedded driver reads the DuckDB 1.x file format.
    config = {} if DB_PATH.exists() else {"storage_compatibility_version": "v1.0.0"}
    with duckdb.connect(DB_PATH, config=config) as conn:
        create_table(conn)
        load_data(conn, df)
    return len(df)


def load_currency(exchange: ExchangeType) -> int:
    """Run both stages for a single currency."""
    return load_files([extract_rates(exchange)])


def main() -> None:
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--files", type=Path, nargs="+", help="Load saved NBP JSON files")
    source.add_argument("--exchange", type=ExchangeType, help="Fetch and load EUR or USD")
    args = parser.parse_args()
    rows = load_files(args.files) if args.files else load_currency(args.exchange)
    print(f"Processed {rows} records")


if __name__ == "__main__":
    main()
