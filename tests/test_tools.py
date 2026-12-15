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
        "ano_modelo": pd.array([None, 2027, *range(2025, 2015, -1)], dtype="Int64"),
        "is_zero_km": [True] + [False] * 11,
        "combustivel": "Flex",
        "sigla_combustivel": "F",
        "mes_referencia": "dezembro de 2026",
        "valor": [
            100_000.0, 102_000.0,  # 0 km, next year's model
            85_000.0, 75_000.0, 68_000.0, 63_000.0, 59_000.0,  # ages 1-5
            56_000.0, 54_000.0, 52_000.0, 50_500.0, 49_500.0,  # ages 6-10
        ],
    }
)[COLUMNS]

GOLDEN_ASSUMPTIONS = Assumptions.from_dict(
    {
        "discount_rate": 0.10,
        "max_horizon_years": 20,
        "history_months": 60,
        "fuel_prices": {"gasoline": 6.00, "diesel": 7.00},
        "classes": {
            "light_utility": {
                "label": "Light Utility",
                "fipe_vehicle_type": "carros",
                "fipe_model_keywords": ["Fiorino"],
                "fleet_size": 1,
                "age_range": [1, 3],
                "km_per_month": 1_000,
                "fuel": "gasoline",
                "km_per_liter": 10.0,
                "consumption_worsening_per_year": 0.05,
                "preventive_cost_per_km": 0.10,
                "corrective_cost_per_km_new": 0.15,
                "corrective_growth_per_year": 0.35,
                "tire_cost_per_km": 0.05,
                "downtime_days_per_year_new": 4.0,
                "downtime_growth_per_year": 0.35,
                "rental_day_rate": 300.0,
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


def test_explains_a_vehicles_full_cost_and_economic_life(warehouse):
    # Worked by hand from the spec's formulas (independent of this code): 12,000 km a year,
    # bought new at the 0 km price (100,000), now age 2 (model year 2024), no history, so it
    # follows its Vehicle Class curve exactly.
    #   fuel        = 12,000 km x 0.1 L/km x 1.05^(t-1) x 6.00
    #   preventive  = 12,000 x 0.10            corrective = 12,000 x 0.15 x 1.35^(t-1)
    #   tires       = 12,000 x 0.05            downtime   = 4 days x 1.35^(t-1) x 300
    #   fixed costs = 9% x value at start of year + 200
    # EAC(n) = (100,000 - V(n)/1.1^n + sum of yearly costs/1.1^t) x CRF(10%, n), lowest at
    # n = 6 (39,365.95) among n = 1..10: that is the Economic Life.
    build(warehouse, GOLDEN_ASSUMPTIONS, fleet=GOLDEN_FLEET)

    with connect(warehouse) as con:
        answer = explain_vehicle_cost(con, "RIO2A24")

    assert answer["plate"] == "RIO2A24"
    assert answer["vehicle_class"] == "Light Utility"
    assert answer["age"] == 2
    assert answer["fipe_snapshot_date"] == SNAPSHOT_DATE
    assert answer["currency"] == "BRL"
    assert answer["yearly_costs"] == [
        {
            "year_of_life": 1,
            "depreciation": 15_000.0,
            "fuel": 7_200.0,
            "preventive_maintenance": 1_200.0,
            "corrective_maintenance": 1_800.0,
            "tires": 600.0,
            "fixed_costs": 9_200.0,
            "downtime_cost": 1_200.0,
            "total": 36_200.0,
        },
        {
            "year_of_life": 2,
            "depreciation": 10_000.0,
            "fuel": 7_560.0,
            "preventive_maintenance": 1_200.0,
            "corrective_maintenance": 2_430.0,
            "tires": 600.0,
            "fixed_costs": 7_850.0,
            "downtime_cost": 1_620.0,
            "total": 31_260.0,
        },
    ]
    assert answer["equivalent_annual_cost"] == pytest.approx(43_133.33, abs=0.01)
    assert answer["economic_life"]["years"] == 6
    assert answer["economic_life"]["equivalent_annual_cost"] == pytest.approx(39_365.95, abs=0.01)
    assert answer["cost_vs_class"] == {
        "fuel": 1.0,
        "preventive_maintenance": 1.0,
        "corrective_maintenance": 1.0,
        "tires": 1.0,
        "downtime": 1.0,
    }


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
