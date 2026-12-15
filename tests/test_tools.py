"""Seam 1: agent tools, called in-process against a DuckDB built by the real dbt project."""

import pandas as pd
import pytest

from fipe_pipeline.extract import COLUMNS
from fipe_pipeline.snapshots import write_snapshot
from fleet_intelligence.assumptions import Assumptions
from fleet_intelligence.tools import explain_vehicle_cost
from fleet_intelligence.warehouse import build, connect

duckdb = pytest.importorskip("duckdb")
pytest.importorskip("dbt")

SNAPSHOT_DATE = "2026-12-05"

# One FIPE Model priced at every age the golden Vehicle needs, plus next year's model
# year (2027), which FIPE already lists in December and must never count as an age.
FIORINO = pd.DataFrame(
    {
        "tipo_veiculo": "carros",
        "codigo_fipe": "001234-5",
        "marca": "Fiat",
        "modelo": "Fiorino Endurance 1.4",
        "ano_modelo": pd.array([None, 2027, 2025, 2024, 2023], dtype="Int64"),
        "is_zero_km": [True, False, False, False, False],
        "combustivel": "Flex",
        "sigla_combustivel": "F",
        "mes_referencia": "dezembro de 2026",
        "valor": [100_000.0, 102_000.0, 85_000.0, 75_000.0, 68_000.0],
    }
)[COLUMNS]

GOLDEN_ASSUMPTIONS = Assumptions.from_dict(
    {
        "discount_rate": 0.10,
        "classes": {
            "light_utility": {
                "label": "Light Utility",
                "fipe_vehicle_type": "carros",
                "fipe_model_keywords": ["Fiorino"],
                "fleet_size": 1,
                "age_range": [1, 3],
                "ipva_rate": 0.04,
                "insurance_rate": 0.05,
                "licensing_cost": 200.0,
            }
        },
    }
)

GOLDEN_FLEET = [
    {
        "plate": "RIO2A24",
        "vehicle_class": "light_utility",
        "codigo_fipe": "001234-5",
        "combustivel": "Flex",
        "ano_modelo": 2024,
    }
]


@pytest.fixture
def warehouse(tmp_path):
    path = tmp_path / "fleet.duckdb"
    con = duckdb.connect(str(path))
    write_snapshot(con, SNAPSHOT_DATE, [FIORINO])
    con.close()
    return path


def test_explains_a_vehicles_yearly_cost_and_equivalent_annual_cost(warehouse):
    # Worked by hand: bought new at the 0 km price (100,000), now age 2 (model year 2024).
    # Year 1: Depreciation 100,000 -> 85,000 = 15,000; Fixed Costs 9% x 100,000 + 200 = 9,200
    # Year 2: Depreciation  85,000 -> 75,000 = 10,000; Fixed Costs 9% x  85,000 + 200 = 7,850
    # EAC(2) = (100,000 - 75,000/1.1^2 + 9,200/1.1 + 7,850/1.1^2) x CRF(10%, 2) = 30,461.90
    build(warehouse, GOLDEN_ASSUMPTIONS, fleet=GOLDEN_FLEET)

    with connect(warehouse) as con:
        answer = explain_vehicle_cost(con, "RIO2A24")

    assert answer["plate"] == "RIO2A24"
    assert answer["vehicle_class"] == "Light Utility"
    assert answer["age"] == 2
    assert answer["fipe_snapshot_date"] == SNAPSHOT_DATE
    assert answer["currency"] == "BRL"
    assert answer["yearly_costs"] == [
        {"year_of_life": 1, "depreciation": 15_000.0, "fixed_costs": 9_200.0, "total": 24_200.0},
        {"year_of_life": 2, "depreciation": 10_000.0, "fixed_costs": 7_850.0, "total": 17_850.0},
    ]
    assert answer["equivalent_annual_cost"] == pytest.approx(30_461.90, abs=0.01)


def test_unknown_plate_is_reported_not_invented(warehouse):
    build(warehouse, GOLDEN_ASSUMPTIONS, fleet=GOLDEN_FLEET)

    with connect(warehouse) as con, pytest.raises(LookupError, match="XYZ9Z99"):
        explain_vehicle_cost(con, "XYZ9Z99")


STRADA = FIORINO.assign(codigo_fipe="005678-9", modelo="Strada Endurance 1.3")
SEEDED_ASSUMPTIONS = Assumptions.from_dict(
    {
        "discount_rate": 0.10,
        "classes": {
            "light_utility": {
                **GOLDEN_ASSUMPTIONS.classes["light_utility"].__dict__,
                "fipe_model_keywords": ["Fiorino", "Strada"],
                "fleet_size": 6,
            }
        },
    }
)


def seeded_warehouse(path, seed):
    con = duckdb.connect(str(path))
    write_snapshot(con, SNAPSHOT_DATE, [FIORINO, STRADA])
    con.close()
    return path, build(path, SEEDED_ASSUMPTIONS, seed=seed)


def test_a_seeded_fleet_is_reproducible_and_every_vehicle_is_explainable(tmp_path):
    path, plates = seeded_warehouse(tmp_path / "first.duckdb", seed=7)
    _, same_seed_plates = seeded_warehouse(tmp_path / "second.duckdb", seed=7)

    assert len(plates) == 6
    assert len(set(plates)) == 6
    assert plates == same_seed_plates

    with connect(path) as con:
        for plate in plates:
            answer = explain_vehicle_cost(con, plate)
            assert answer["fipe_model"]["model"] in {"Fiorino Endurance 1.4", "Strada Endurance 1.3"}
            assert 1 <= answer["age"] <= 3
            assert len(answer["yearly_costs"]) == answer["age"]
            assert answer["equivalent_annual_cost"] > 0
