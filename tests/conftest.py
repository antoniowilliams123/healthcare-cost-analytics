"""Shared test helpers: a hand-computable fixture dataset and a dbt runner.

The fixture is built in code (not a committed CSV) so the expected values sit
next to their construction. All dbt runs go to throwaway DuckDB files under
pytest tmp dirs — the real warehouse is never touched.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import duckdb
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = REPO_ROOT / "dbt"
YEARS = [2020, 2021, 2022, 2023, 2024]

COLUMNS = ["Brnd_Name", "Gnrc_Name", "Tot_Mftr", "Mftr_Name"] + [
    f"{metric}_{y}"
    for y in YEARS
    for metric in (
        "Tot_Spndng",
        "Tot_Dsg_Unts",
        "Tot_Clms",
        "Tot_Benes",
        "Avg_Spnd_Per_Dsg_Unt_Wghtd",
        "Avg_Spnd_Per_Clm",
        "Avg_Spnd_Per_Bene",
        "Outlier_Flag",
    )
]

# Drug A: on the market all five years. spend / claims chosen so every
# decomposition term is a round number (see test_transforms for the math).
DRUG_A = {
    2020: dict(spend=1000.0, claims=100, benes=50),
    2021: dict(spend=1650.0, claims=110, benes=55),
    2022: dict(spend=2400.0, claims=120, benes=60),
    2023: dict(spend=2600.0, claims=130, benes=65),
    2024: dict(spend=3000.0, claims=100, benes=40),
}

# Drug B: launched in 2021 (2020 cells empty) — first-year rows must survive
# staging with null growth, and the 2020 row must be dropped.
DRUG_B = {
    2021: dict(spend=500.0, claims=50, benes=25),
    2022: dict(spend=600.0, claims=50, benes=25),
    2023: dict(spend=700.0, claims=70, benes=30),
    2024: dict(spend=900.0, claims=90, benes=35),
}

# Drug C: 2024 entrant — exactly one staged row, no YoY pair.
DRUG_C = {2024: dict(spend=250.0, claims=10, benes=5)}


def _row(brand: str, generic: str, tot_mftr: int, mftr: str, years: dict) -> dict:
    row = {c: "" for c in COLUMNS}
    row.update(Brnd_Name=brand, Gnrc_Name=generic, Tot_Mftr=str(tot_mftr), Mftr_Name=mftr)
    for y, v in years.items():
        row[f"Tot_Spndng_{y}"] = str(v["spend"])
        row[f"Tot_Dsg_Unts_{y}"] = str(v["claims"] * 30)
        row[f"Tot_Clms_{y}"] = str(v["claims"])
        row[f"Tot_Benes_{y}"] = str(v["benes"])
        row[f"Avg_Spnd_Per_Dsg_Unt_Wghtd_{y}"] = str(v["spend"] / (v["claims"] * 30))
        row[f"Avg_Spnd_Per_Clm_{y}"] = str(v["spend"] / v["claims"])
        row[f"Avg_Spnd_Per_Bene_{y}"] = str(v["spend"] / v["benes"])
        row[f"Outlier_Flag_{y}"] = "0"
    return row


def write_fixture_csv(path: Path) -> None:
    rows = [
        # Drug A has one manufacturer: CMS publishes an 'Overall' row plus a
        # manufacturer row with identical values — staging must keep only one.
        _row("Alphacor", "Alphastatin", 1, "Overall", DRUG_A),
        _row("Alphacor", "Alphastatin", 1, "Alpha Pharma", DRUG_A),
        _row("Betazine", "Betaprine", 2, "Overall", DRUG_B),
        _row("Betazine", "Betaprine", 2, "Beta Rx", DRUG_B),
        _row("Betazine", "Betaprine", 2, "Beta Labs", DRUG_B),
        _row("Gammavir", "Gammavudine", 1, "Overall", DRUG_C),
    ]
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def run_dbt(csv_path: Path, duckdb_path: Path) -> None:
    """dbt build against an arbitrary extract + warehouse path; fail loudly."""
    from dbt.cli.main import dbtRunner

    env_before = {k: os.environ.get(k) for k in ("DRUG_SPEND_CSV", "DUCKDB_PATH")}
    os.environ["DRUG_SPEND_CSV"] = str(csv_path)
    os.environ["DUCKDB_PATH"] = str(duckdb_path)
    try:
        result = dbtRunner().invoke(
            ["build", "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
        )
        assert result.success, f"dbt build failed: {result.exception}"
    finally:
        for key, val in env_before.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val


@pytest.fixture(scope="session")
def fixture_warehouse(tmp_path_factory) -> Path:
    """dbt models built over the synthetic fixture; returns the DuckDB path."""
    tmp = tmp_path_factory.mktemp("fixture_wh")
    csv_path = tmp / "fixture.csv"
    write_fixture_csv(csv_path)
    db_path = tmp / "test.duckdb"
    run_dbt(csv_path, db_path)
    return db_path


@pytest.fixture()
def con(fixture_warehouse):
    connection = duckdb.connect(str(fixture_warehouse))
    yield connection
    connection.close()
