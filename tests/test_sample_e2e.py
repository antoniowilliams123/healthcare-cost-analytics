"""Sample-mode end-to-end test: ingest skipped, dbt models + analysis run
against the committed 200-row sample (data/sample/sample.csv). No network."""

import importlib
import os
from pathlib import Path

import duckdb
import pytest

from conftest import REPO_ROOT, run_dbt

SAMPLE_CSV = REPO_ROOT / "data" / "sample" / "sample.csv"


@pytest.fixture(scope="module")
def sample_warehouse(tmp_path_factory) -> Path:
    tmp = tmp_path_factory.mktemp("sample_wh")
    db_path = tmp / "sample.duckdb"
    run_dbt(SAMPLE_CSV, db_path)
    return db_path


def test_sample_file_is_committed_and_small():
    assert SAMPLE_CSV.exists(), "sample.csv must be committed for offline mode"
    with SAMPLE_CSV.open() as fh:
        n_rows = sum(1 for _ in fh) - 1
    assert n_rows == 200


def test_models_populate_from_sample(sample_warehouse):
    con = duckdb.connect(str(sample_warehouse))
    staged = con.execute("select count(*) from main_staging.stg_drug_spending").fetchone()[0]
    yoy = con.execute("select count(*) from main_marts.drug_spend_yoy").fetchone()[0]
    decomp = con.execute(
        "select count(*) from main_marts.unit_cost_vs_utilization"
    ).fetchone()[0]
    movers = con.execute("select count(*) from main_marts.top_movers").fetchone()[0]
    con.close()
    assert staged >= 200          # 200 drugs x observed years
    assert yoy == staged          # yoy keeps every drug-year
    assert 0 < decomp <= yoy
    assert 0 < movers <= 25


def test_decomposition_identity_on_real_cms_rows(sample_warehouse):
    con = duckdb.connect(str(sample_warehouse))
    bad = con.execute(
        """
        select count(*) from main_marts.unit_cost_vs_utilization
        where abs(price_effect + utilization_effect + cross_effect - spend_change)
              > 1e-6 * greatest(abs(spend_change), 1)
        """
    ).fetchone()[0]
    con.close()
    assert bad == 0


def test_analysis_produces_charts_and_findings(sample_warehouse, tmp_path, monkeypatch):
    monkeypatch.setenv("DUCKDB_PATH", str(sample_warehouse))
    monkeypatch.setenv("DOCS_DIR", str(tmp_path / "docs"))

    import analysis.cost_drivers as cd

    importlib.reload(cd)  # re-read env-derived module constants
    results = cd.run()

    docs = tmp_path / "docs"
    for chart in (
        "top15_spend.png",
        "top_movers_decomposition.png",
        "spend_concentration.png",
        "program_trend_indexed.png",
        "per_beneficiary_trend.png",
    ):
        assert (docs / "charts" / chart).stat().st_size > 10_000

    findings = (docs / "findings.md").read_text()
    assert "utilization" in findings
    assert "$" in findings
    assert len(results["top15"]) == 15
