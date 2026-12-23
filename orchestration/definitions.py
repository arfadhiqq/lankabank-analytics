"""Phase 6 - Orchestration with Dagster.

Run the UI:   uv run dagster dev -f orchestration/definitions.py     ->  http://localhost:3000

Asset graph (Dagster draws this for you):

  core_banking_day  ->  raw/branches, raw/customers, ... (extract_load)  ->  dbt models, snapshot, tests

Why Dagster thinks in ASSETS (tables) instead of TASKS (like Airflow):
  you declare WHAT should exist (raw.customers, marts.fct_transactions) and what it depends on;
  Dagster works out the order, shows lineage, and tracks when each table was last updated.
"""
import sys
from pathlib import Path

from dagster import (
    AssetExecutionContext,
    AssetSpec,
    Definitions,
    MaterializeResult,
    ScheduleDefinition,
    asset,
    define_asset_job,
    multi_asset,
)
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

ROOT = Path(__file__).resolve().parents[1]


def _use_project_code():
    """Make generator/ and extract_load/ importable. Called inside each asset because
    Dagster runs every step in a fresh subprocess."""
    for folder in ("generator", "extract_load"):
        p = str(ROOT / folder)
        if p not in sys.path:
            sys.path.insert(0, p)

RAW_TABLES = ["branches", "customers", "accounts", "loans", "transactions"]


# ---------------------------------------------------------------- source simulation
@asset(group_name="source", description="Simulates one business day in the core banking Postgres DB.")
def core_banking_day(context: AssetExecutionContext) -> MaterializeResult:
    _use_project_code()
    from common import get_conn
    from simulate_day import simulate_one_day
    with get_conn() as conn:
        simulate_one_day(conn)
        last = conn.execute("SELECT max(txn_ts)::date FROM core.transactions").fetchone()[0]
    return MaterializeResult(metadata={"business_date": str(last)})


# ---------------------------------------------------------------- extract & load
# One Python function produces five assets. Their keys (raw/<table>) match dbt's
# default key for `source('raw', '<table>')`, so Dagster links them to the dbt models automatically.
@multi_asset(
    specs=[AssetSpec(["raw", t], deps=[core_banking_day], group_name="raw") for t in RAW_TABLES],
    description="Incremental, idempotent Postgres -> DuckDB load (watermarks).",
)
def raw_tables(context: AssetExecutionContext):
    _use_project_code()
    import extract_load
    rows = extract_load.main(full=False)
    context.log.info(f"loaded {rows:,} rows")
    for t in RAW_TABLES:
        yield MaterializeResult(asset_key=["raw", t])


# ---------------------------------------------------------------- dbt
dbt_project = DbtProject(project_dir=ROOT / "warehouse", profiles_dir=ROOT / "warehouse")
dbt_project.prepare_if_dev()   # in `dagster dev`, builds dbt's manifest.json automatically


@dbt_assets(manifest=dbt_project.manifest_path)
def lankabank_dbt(context: AssetExecutionContext, dbt: DbtCliResource):
    # `dbt build` = run models + snapshots + tests in dependency order.
    # A failing test stops everything downstream of it (bad data never reaches the dashboard).
    yield from dbt.cli(["build"], context=context).stream()


# ---------------------------------------------------------------- jobs & schedules
daily_job = define_asset_job("daily_bank_pipeline", selection="*")
daily_schedule = ScheduleDefinition(
    job=daily_job,
    cron_schedule="0 19 * * *",          # every day 19:00 (after the bank's end-of-day batch)
    execution_timezone="Asia/Colombo",
)

defs = Definitions(
    assets=[core_banking_day, raw_tables, lankabank_dbt],
    jobs=[daily_job],
    schedules=[daily_schedule],
    resources={"dbt": DbtCliResource(project_dir=dbt_project)},
)
