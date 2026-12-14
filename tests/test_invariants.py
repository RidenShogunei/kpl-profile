"""Accounting invariant tests on built DuckDB database."""

from pathlib import Path

import pytest

from kpl_profile.ops.gate import audit_invariants

ROOT = Path(__file__).resolve().parents[1]


def test_duckdb_invariants_all_green() -> None:
    db_path = ROOT / "data" / "processed" / "kpl.duckdb"
    if not db_path.exists():
        pytest.skip("No built DuckDB in this checkout (raw battle data is never committed); run the pipeline first")
    inv = audit_invariants(db_path)
    assert inv["n_battles"] >= 200
    assert inv["all_green"], f"Invariants failed: {inv}"
