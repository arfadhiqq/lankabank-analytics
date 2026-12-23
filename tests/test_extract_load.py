"""Pipeline tests. Need the source Postgres running (make up) and seeded (make seed).

Run:  uv run pytest -v
"""
import importlib
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "generator"), str(ROOT / "extract_load")]

from common import get_conn


def _db_available():
    try:
        with get_conn() as c:
            return c.execute("SELECT count(*) FROM core.transactions").fetchone()[0] > 0
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_available(), reason="source Postgres not running / not seeded")


@pytest.fixture
def el(tmp_path, monkeypatch):
    """Import extract_load pointed at a throw-away DuckDB file (never touches your real warehouse)."""
    monkeypatch.setenv("WAREHOUSE_PATH", str(tmp_path / "test.duckdb"))
    import extract_load
    importlib.reload(extract_load)
    return extract_load


def test_full_load_matches_source_counts(el):
    el.main(full=True)
    with get_conn() as pg, duckdb.connect(str(el.WAREHOUSE), read_only=True) as duck:
        for t in ["branches", "customers", "accounts", "loans", "transactions"]:
            src = pg.execute(f"SELECT count(*) FROM core.{t}").fetchone()[0]
            dst = duck.execute(f"SELECT count(DISTINCT {el.TABLES[t][0]}) FROM raw.{t}").fetchone()[0]
            assert src == dst, f"{t}: source {src} != raw {dst}"


def test_second_run_is_idempotent(el):
    el.main(full=True)
    assert el.main() == 0, "re-running without source changes must load 0 rows"


def test_money_keeps_exact_decimals(el):
    el.main(full=True)
    with get_conn() as pg, duckdb.connect(str(el.WAREHOUSE), read_only=True) as duck:
        src = pg.execute("SELECT sum(amount) FROM core.transactions").fetchone()[0]
        dst = duck.execute("SELECT sum(amount) FROM raw.transactions").fetchone()[0]
        assert src == dst   # Decimal == Decimal, to the cent
