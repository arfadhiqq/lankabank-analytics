"""Phase 3 - Incremental Extract & Load: Postgres (source) -> DuckDB (raw layer).

Usage (from project root):
    uv run python extract_load/extract_load.py            # incremental (normal run)
    uv run python extract_load/extract_load.py --full     # wipe raw + reload everything

Key ideas you should be able to explain in an interview:

1. WATERMARKS. We remember "how far we got" per table in raw._watermarks.
   - transactions are APPEND-ONLY  -> watermark = max(transaction_id)
   - customers/accounts/loans/branches are MUTABLE -> watermark = max(updated_at)

2. RAW IS A CHANGE LOG. For mutable tables we APPEND each new version of a row
   (never update raw). raw.customers can hold several versions of the same customer.
   The dbt staging layer picks the latest version; history is never lost.

3. IDEMPOTENCY. Running this twice in a row must not create duplicates.
   - append-only: id > watermark
   - mutable:     updated_at >= watermark, then skip (id, updated_at) pairs we already have
     ('>=' not '>' so rows sharing the exact watermark timestamp are never missed)
   - data insert + watermark update happen in ONE DuckDB transaction:
     if anything fails, both roll back together.
"""
import argparse
import os
import sys
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))
from common import get_conn

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = Path(os.getenv("WAREHOUSE_PATH", ROOT / "data" / "warehouse.duckdb"))

# table -> (primary key, watermark column, mode)
TABLES = {
    "branches":     ("branch_id",      "updated_at",     "mutable"),
    "customers":    ("customer_id",    "updated_at",     "mutable"),
    "accounts":     ("account_id",     "updated_at",     "mutable"),
    "loans":        ("loan_id",        "updated_at",     "mutable"),
    "transactions": ("transaction_id", "transaction_id", "append"),
}
BATCH = 100_000


def ensure_meta(duck):
    duck.execute("CREATE SCHEMA IF NOT EXISTS raw")
    duck.execute("""CREATE TABLE IF NOT EXISTS raw._watermarks (
                        table_name VARCHAR PRIMARY KEY, wm_column VARCHAR, wm_value VARCHAR,
                        updated_at TIMESTAMP)""")
    duck.execute("""CREATE TABLE IF NOT EXISTS raw._load_log (
                        run_id VARCHAR, table_name VARCHAR, rows_loaded BIGINT,
                        started_at TIMESTAMP, finished_at TIMESTAMP)""")


PG_TO_DUCK = {
    "integer": "INTEGER", "bigint": "BIGINT", "smallint": "SMALLINT",
    "character varying": "VARCHAR", "character": "VARCHAR", "text": "VARCHAR",
    "date": "DATE", "timestamp without time zone": "TIMESTAMP", "boolean": "BOOLEAN",
}


def create_raw_table(duck, pg, table):
    """Create raw.<table> with EXPLICIT types read from the Postgres catalog.
    Never trust type inference for money: NUMERIC(14,2) must stay DECIMAL(14,2)."""
    cols = pg.execute("""
        SELECT column_name, data_type, numeric_precision, numeric_scale
        FROM information_schema.columns
        WHERE table_schema = 'core' AND table_name = %s ORDER BY ordinal_position""", [table]).fetchall()
    ddl = []
    for name, dtype, prec, scale in cols:
        t = f"DECIMAL({prec},{scale})" if dtype == "numeric" else PG_TO_DUCK[dtype]
        ddl.append(f"{name} {t}")
    ddl += ["_loaded_at TIMESTAMP", "_run_id VARCHAR"]
    duck.execute(f"CREATE TABLE IF NOT EXISTS raw.{table} ({', '.join(ddl)})")


def get_watermark(duck, table):
    r = duck.execute("SELECT wm_value FROM raw._watermarks WHERE table_name = ?", [table]).fetchone()
    return r[0] if r else None


def extract(pg, table, wm_col, wm_value):
    """Read new/changed rows from Postgres in batches (server-side cursor = low memory)."""
    where, params = "", []
    if wm_value is not None:
        op = ">" if wm_col.endswith("_id") else ">="
        where, params = f"WHERE {wm_col} {op} %s", [wm_value]
    sql = f"SELECT * FROM core.{table} {where} ORDER BY {wm_col}"
    with pg.cursor(name=f"cur_{table}") as cur:   # named cursor = streams rows, doesn't load all at once
        cur.itersize = BATCH
        cur.execute(sql, params)
        cols = None
        while True:
            rows = cur.fetchmany(BATCH)
            if cols is None and cur.description:
                cols = [d.name for d in cur.description]
            if not rows:
                break
            df = pd.DataFrame(rows, columns=cols)
            # Postgres NUMERIC arrives as Python Decimal. If DuckDB scans those it guesses a
            # too-small DECIMAL from the first values. Passing them as text makes DuckDB cast
            # into the raw table's declared DECIMAL(14,2) exactly, with no float rounding.
            for c in df.columns:
                if df[c].map(lambda v: isinstance(v, Decimal)).any():
                    df[c] = df[c].map(lambda v: None if v is None else str(v))
            yield df


def load_table(duck, pg, table, run_id):
    pk, wm_col, mode = TABLES[table]
    started = datetime.now()
    wm = get_watermark(duck, table)
    loaded, new_wm = 0, wm

    create_raw_table(duck, pg, table)
    duck.execute("BEGIN TRANSACTION")
    try:
        for df in extract(pg, table, wm_col, wm):
            df["_loaded_at"] = started
            df["_run_id"] = run_id
            duck.register("batch_df", df)
            if mode == "append":
                n = duck.execute(f"INSERT INTO raw.{table} BY NAME SELECT * FROM batch_df").fetchone()[0]
            else:
                # skip versions we already hold -> safe to re-run
                n = duck.execute(f"""
                    INSERT INTO raw.{table} BY NAME
                    SELECT b.* FROM batch_df b
                    WHERE NOT EXISTS (SELECT 1 FROM raw.{table} r
                                      WHERE r.{pk} = b.{pk} AND r.updated_at = b.updated_at)
                """).fetchone()[0]
            duck.unregister("batch_df")
            loaded += n
            new_wm = str(df[wm_col].max())

        if new_wm is not None:
            duck.execute("""INSERT OR REPLACE INTO raw._watermarks VALUES (?, ?, ?, ?)""",
                         [table, wm_col, new_wm, datetime.now()])
        duck.execute("INSERT INTO raw._load_log VALUES (?, ?, ?, ?, ?)",
                     [run_id, table, loaded, started, datetime.now()])
        duck.execute("COMMIT")
    except Exception:
        duck.execute("ROLLBACK")
        raise
    print(f"  {table:<13} +{loaded:>9,} rows   watermark: {wm} -> {new_wm}")
    return loaded


def main(full: bool = False):
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now().strftime("%Y%m%dT%H%M%S")
    t0 = time.time()
    with duckdb.connect(str(WAREHOUSE)) as duck, get_conn() as pg:
        if full:
            duck.execute("DROP SCHEMA IF EXISTS raw CASCADE")
            print("  raw schema dropped (full reload)")
        ensure_meta(duck)
        total = sum(load_table(duck, pg, t, run_id) for t in TABLES)
    print(f"Run {run_id}: {total:,} rows in {time.time() - t0:.1f}s -> {WAREHOUSE}")
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    main(full=ap.parse_args().full)
