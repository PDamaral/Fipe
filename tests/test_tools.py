"""Seam 1: agent tools, called in-process against a DuckDB built by the real dbt project."""

import pandas as pd
import pytest

from fipe_pipeline.extract import COLUMNS
from fipe_pipeline.snapshots import write_snapshot
from fleet_intelligence.assumptions import Assumptions
from fleet_intelligence.plan import get_renewal_plan
from fleet_intelligence.tools import explain_vehicle_cost, list_renewal_candidates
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
        "ano_modelo": pd.array([None, 2027, *range(2025, 2012, -1)], dtype="Int64"),
        "is_zero_km": [True] + [False] * 14,
        "combustivel": "Flex",
        "sigla_combustivel": "F",
        "mes_referencia": "dezembro de 2026",
        "valor": [
            100_000.0, 102_000.0,  # 0 km, next year's model
            85_000.0, 75_000.0, 68_000.0, 63_000.0, 59_000.0,  # ages 1-5
            56_000.0, 54_000.0, 52_000.0, 50_500.0, 49_500.0,  # ages 6-10
            48_800.0, 48_300.0, 47_900.0,  # ages 11-13
        ],
    }
)[COLUMNS]

GOLDEN_CATALOG = {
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
GOLDEN_CATALOG["implements"] = {
    "refrigerated_box": {
        "label": "Refrigerated Box",
        "vehicle_classes": ["light_utility"],
        "share_of_vehicles": 1.0,
        "new_price": 60_000.0,
        "useful_life_years": 10,
        "maintenance_rate": 0.03,
        "maintenance_growth_per_year": 0.25,
        "transfer_cost": 4_000.0,
        "resale_factor": 0.5,
    },
    "tail_lift": {
        "label": "Tail Lift",
        "vehicle_classes": ["light_utility"],
        "share_of_vehicles": 0.0,
        "new_price": 20_000.0,
        "useful_life_years": 5,
        "maintenance_rate": 0.02,
        "maintenance_growth_per_year": 0.10,
        "transfer_cost": 1_500.0,
        "resale_factor": 0.4,
    },
}
GOLDEN_ASSUMPTIONS = Assumptions.from_dict(GOLDEN_CATALOG)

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
    #   (Downtime days: 4.0 in year 1, 5.4 in year 2)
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
            "downtime_days": 4.0,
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
            "downtime_days": 5.4,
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


# B: same FIPE Model, one year old (model year 2025), with a year of history in which it
# ran exactly the class mileage, fuel, preventive and tire costs, but twice the class's
# Corrective Maintenance (300 vs 150 a month) and Downtime (8 days vs 4 in the year).
LEMON_FLEET = [
    *GOLDEN_FLEET,
    {
        "plate": "LEM0N25",
        "vehicle_class": "light_utility",
        "codigo_fipe": "001234-5",
        "combustivel": "Flex",
        "ano_modelo": 2025,
    },
]
LEMON_HISTORY = [
    {
        "plate": "LEM0N25",
        "month": f"2025-{month:02d}",
        "km": 1_000.0,
        "fuel_liters": 100.0,
        "fuel_cost": 600.0,
        "preventive_cost": 100.0,
        "corrective_cost": 300.0,
        "tire_cost": 50.0,
        "downtime_days": 1.0 if month <= 8 else 0.0,
    }
    for month in range(1, 13)
]


def test_a_vehicle_that_wears_faster_than_its_class_reaches_economic_life_sooner(warehouse):
    # Worked by hand with the class curve scaled by B's factors (corrective x2, downtime x2):
    # EAC(n) for n = 1..10 is lowest at n = 4 (44,785.12); A, on the class curve, at n = 6.
    # B has completed 1 year: 15,000 + 7,200 + 1,200 + 3,600 + 600 + 9,200 + 2,400 = 39,200.
    build(warehouse, GOLDEN_ASSUMPTIONS, fleet=LEMON_FLEET, history=LEMON_HISTORY)

    with connect(warehouse) as con:
        lemon = explain_vehicle_cost(con, "LEM0N25")
        normal = explain_vehicle_cost(con, "RIO2A24")

    assert lemon["cost_vs_class"] == {
        "fuel": 1.0,
        "preventive_maintenance": 1.0,
        "corrective_maintenance": 2.0,
        "tires": 1.0,
        "downtime": 2.0,
    }
    assert lemon["yearly_costs"] == [
        {
            "year_of_life": 1,
            "depreciation": 15_000.0,
            "fuel": 7_200.0,
            "preventive_maintenance": 1_200.0,
            "corrective_maintenance": 3_600.0,
            "tires": 600.0,
            "fixed_costs": 9_200.0,
            "downtime_days": 8.0,
            "downtime_cost": 2_400.0,
            "total": 39_200.0,
        }
    ]
    assert lemon["equivalent_annual_cost"] == pytest.approx(49_200.00, abs=0.01)
    assert lemon["economic_life"]["years"] == 4
    assert lemon["economic_life"]["equivalent_annual_cost"] == pytest.approx(44_785.12, abs=0.01)
    assert normal["economic_life"]["years"] == 6


def test_unknown_plate_is_reported_not_invented(warehouse):
    build(warehouse, GOLDEN_ASSUMPTIONS, fleet=GOLDEN_FLEET)

    with connect(warehouse) as con, pytest.raises(LookupError, match="XYZ9Z99"):
        explain_vehicle_cost(con, "XYZ9Z99")


STRADA = FIORINO.assign(codigo_fipe="005678-9", modelo="Strada Endurance 1.3")
SEEDED_ASSUMPTIONS = Assumptions.from_dict(
    {
        **GOLDEN_CATALOG,
        "classes": {
            "light_utility": {
                **GOLDEN_CATALOG["classes"]["light_utility"],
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


def catalog_snapshot(assumptions):
    """A FIPE Snapshot with one FIPE Model per Vehicle Class of the catalog, named after the
    class's first keyword and priced at 0 km and at every age up to 15."""
    frames = []
    for number, vehicle_class in enumerate(assumptions.classes.values()):
        ages = range(1, 16)
        new_price = 50_000.0 * (number + 1)
        frames.append(
            pd.DataFrame(
                {
                    "tipo_veiculo": vehicle_class.fipe_vehicle_type,
                    "codigo_fipe": f"9{number:05d}-0",
                    "marca": "Test",
                    "modelo": f"{vehicle_class.fipe_model_keywords[0]} Test",
                    "ano_modelo": pd.array([None, *(2026 - a for a in ages)], dtype="Int64"),
                    "is_zero_km": [True] + [False] * len(ages),
                    "combustivel": "Diesel" if vehicle_class.fuel == "diesel" else "Flex",
                    "sigla_combustivel": "D",
                    "mes_referencia": "dezembro de 2026",
                    "valor": [new_price, *(new_price * 0.88**a for a in ages)],
                }
            )[COLUMNS]
        )
    return frames


def test_the_catalog_fleet_covers_every_vehicle_class_with_history(catalog_warehouse):
    catalog = Assumptions.load()
    path, plates = catalog_warehouse

    assert len(plates) == 100
    with connect(path) as con:
        answers = [explain_vehicle_cost(con, plate) for plate in plates]
    by_class = {}
    for answer in answers:
        by_class[answer["vehicle_class"]] = by_class.get(answer["vehicle_class"], 0) + 1
    assert by_class == {c.label: c.fleet_size for c in catalog.classes.values()}
    for answer in answers:
        assert len(answer["yearly_costs"]) == answer["age"]
        assert 1 <= answer["economic_life"]["years"] <= catalog.max_horizon_years
    # History moves Vehicles away from their class curve, in both directions.
    corrective = [a["cost_vs_class"]["corrective_maintenance"] for a in answers]
    assert min(corrective) < 0.9
    assert max(corrective) > 1.1


# --- Renewal Candidates: Defender vs Challenger ------------------------------------------

# A FIPE Model that FIPE no longer prices at 0 km: its Vehicles have no Challenger.
NO_ZERO_KM = pd.DataFrame(
    {
        "tipo_veiculo": "carros",
        "codigo_fipe": "002222-2",
        "marca": "Fiat",
        "modelo": "Fiorino Old Generation",
        "ano_modelo": pd.array(range(2025, 2019, -1), dtype="Int64"),
        "is_zero_km": False,
        "combustivel": "Flex",
        "sigla_combustivel": "F",
        "mes_referencia": "dezembro de 2026",
        "valor": [80_000.0, 70_000.0, 62_000.0, 56_000.0, 51_000.0, 47_000.0],
    }
)[COLUMNS]


def fiorino(plate, model_year, codigo_fipe="001234-5"):
    return {
        "plate": plate,
        "vehicle_class": "light_utility",
        "codigo_fipe": codigo_fipe,
        "combustivel": "Flex",
        "ano_modelo": model_year,
    }


RENEWAL_FLEET = [
    fiorino("RIO2A24", 2024),  # A: on its class curve
    fiorino("LEM0N25", 2025),  # B: young, Corrective Maintenance and Downtime 2x its class
    fiorino("OLD2B18", 2018),  # C: old but very reliable
    fiorino("OLD3C18", 2018),  # D: old, on its class curve
    fiorino("GONE0A20", 2020, codigo_fipe="999999-9"),  # E: FIPE Model not in the snapshot
    fiorino("NOZK1A22", 2022, codigo_fipe="002222-2"),  # F: no 0 km price, no Challenger
]
RELIABLE_HISTORY = [
    {
        "plate": "OLD2B18",
        "month": f"2025-{month:02d}",
        "km": 1_000.0,
        "fuel_liters": 140.0,
        "fuel_cost": 840.0,
        "preventive_cost": 100.0,
        "corrective_cost": 250.0,
        "tire_cost": 50.0,
        "downtime_days": 1.0 if month <= 6 else 0.0,
    }
    for month in range(1, 13)
]


RENEWAL_IMPLEMENTS = [
    # On B since new; at Renewal in 2027 it is 2 of its 10 years old.
    {"implement_id": "BOX-001", "plate": "LEM0N25", "implement_type": "refrigerated_box",
     "installed_year": 2025},
    # Moved onto D in 2019; at Renewal in 2027 it is 8 of its 10 years old.
    {"implement_id": "BOX-002", "plate": "OLD3C18", "implement_type": "refrigerated_box",
     "installed_year": 2019},
    # On D since 2020: at Renewal in 2027 it is 7 years into a 5-year life.
    {"implement_id": "LIFT-001", "plate": "OLD3C18", "implement_type": "tail_lift",
     "installed_year": 2020},
]


def build_renewal_warehouse(path):
    con = duckdb.connect(str(path))
    write_snapshot(con, SNAPSHOT_DATE, [FIORINO, NO_ZERO_KM])
    con.close()
    build(
        path,
        GOLDEN_ASSUMPTIONS,
        fleet=RENEWAL_FLEET,
        history=LEMON_HISTORY + RELIABLE_HISTORY,
        implements=RENEWAL_IMPLEMENTS,
    )
    return path



def test_renewal_candidates_are_defenders_that_cost_more_than_their_challenger(
    renewal_warehouse,
):
    # Worked by hand. Challenger: a new Fiorino on its class curve, lowest EAC 39,365.95 at
    # 6 years. Keeping a Defender through 2027, in year of life t:
    #   V(t-1) x 1.1 - V(t) + its operating and Fixed Costs in year t
    #   A (2024, t=4, class curve)            35,636.03  -> keep
    #   B (2025, t=3, corrective/downtime x2) 42,123.00  -> renew, saves  2,757.05
    #   C (2018, t=10, very reliable history) 32,456.20  -> keep, though old and cheap
    #   D (2018, t=10, class curve)           68,445.80  -> renew, saves 29,079.84
    with connect(renewal_warehouse) as con:
        answer = list_renewal_candidates(con, 2027)

    assert answer["year"] == 2027
    assert answer["fipe_snapshot_date"] == SNAPSHOT_DATE
    assert answer["currency"] == "BRL"
    assert [c["plate"] for c in answer["candidates"]] == ["OLD3C18", "LEM0N25"]
    worst, young = answer["candidates"]
    assert worst["vehicle_class"] == "Light Utility"
    assert worst["year_of_life"] == 10
    assert worst["keep_one_more_year_cost"] == pytest.approx(68_445.80, abs=0.01)
    assert worst["savings_from_renewing"] == pytest.approx(29_079.84, abs=0.01)
    assert worst["challenger"]["fipe_model"] == "Fiorino Endurance 1.4"
    assert worst["challenger"]["equivalent_annual_cost"] == pytest.approx(39_365.95, abs=0.01)
    assert worst["challenger"]["economic_life_years"] == 6
    assert young["keep_one_more_year_cost"] == pytest.approx(42_123.00, abs=0.01)
    assert young["savings_from_renewing"] == pytest.approx(2_757.05, abs=0.01)


def test_vehicles_that_cannot_be_evaluated_are_reported_never_kept(renewal_warehouse):
    with connect(renewal_warehouse) as con:
        answer = list_renewal_candidates(con, 2027)
        gone = explain_vehicle_cost(con, "GONE0A20")

    reasons = {v["plate"]: v["reason"] for v in answer["not_evaluable"]}
    assert set(reasons) == {"GONE0A20", "NOZK1A22"}
    assert "not in the latest FIPE Snapshot" in reasons["GONE0A20"]
    assert "no Challenger" in reasons["NOZK1A22"]
    assert gone["evaluable"] is False
    assert "not in the latest FIPE Snapshot" in gone["reason"]


def test_renewal_candidates_can_be_filtered_by_vehicle_class(renewal_warehouse):
    with connect(renewal_warehouse) as con:
        light = list_renewal_candidates(con, 2027, vehicle_class="light utility")
        with pytest.raises(LookupError, match="Light Utility"):
            list_renewal_candidates(con, 2027, vehicle_class="Heavy Truck")

    assert [c["plate"] for c in light["candidates"]] == ["OLD3C18", "LEM0N25"]


def test_renewals_are_only_planned_after_the_fipe_snapshot(renewal_warehouse):
    with connect(renewal_warehouse) as con, pytest.raises(ValueError, match="2027 or later"):
        list_renewal_candidates(con, 2026)


def test_renewal_says_whether_to_transfer_each_implement_or_buy_new(renewal_warehouse):
    # Worked by hand. Refrigerated Box: new 60,000, 10-year life, maintenance 3% of the new
    # price x 1.25^age a year, transfer 4,000, used boxes resell at 50% of book value.
    #   Buy new: EAC over 10 years                                      14,824.12
    #   Transfer at age a: (resale forgone + 4,000 + maintenance over the remaining years)
    #     annuitized over the remaining 10 - a years
    #     B's box, age 2:  11,506.49 -> transfer, saves 3,317.64
    #     D's box, age 8:  17,767.98 -> buy new,  saves 2,943.86
    with connect(renewal_warehouse) as con:
        candidates = {c["plate"]: c for c in list_renewal_candidates(con, 2027)["candidates"]}

    (young_box,) = candidates["LEM0N25"]["implements"]
    assert young_box["implement_id"] == "BOX-001"
    assert young_box["implement"] == "Refrigerated Box"
    assert young_box["age"] == 2
    assert young_box["decision"] == "transfer"
    assert young_box["transfer_equivalent_annual_cost"] == pytest.approx(11_506.49, abs=0.01)
    assert young_box["new_equivalent_annual_cost"] == pytest.approx(14_824.12, abs=0.01)
    assert young_box["savings"] == pytest.approx(3_317.64, abs=0.01)

    old_box, _ = candidates["OLD3C18"]["implements"]
    assert old_box["age"] == 8
    assert old_box["decision"] == "buy new"
    assert old_box["transfer_equivalent_annual_cost"] == pytest.approx(17_767.98, abs=0.01)
    assert old_box["savings"] == pytest.approx(2_943.86, abs=0.01)


def test_an_implement_past_its_useful_life_must_be_replaced(renewal_warehouse):
    with connect(renewal_warehouse) as con:
        candidates = {c["plate"]: c for c in list_renewal_candidates(con, 2027)["candidates"]}

    _, lift = candidates["OLD3C18"]["implements"]
    assert lift["implement_id"] == "LIFT-001"
    assert lift["age"] == 7
    assert lift["decision"] == "buy new"
    assert lift["transfer_equivalent_annual_cost"] is None
    assert "can't be transferred" in lift["note"]


def test_implement_costs_are_tracked_apart_from_the_vehicle(renewal_warehouse):
    # B's box today (2026): 1 year old. Book value 60,000 x (1 - 1/10) = 54,000;
    # maintenance this year 60,000 x 3% x 1.25 = 2,250. B's own costs don't include it.
    with connect(renewal_warehouse) as con:
        lemon = explain_vehicle_cost(con, "LEM0N25")

    assert lemon["implements"] == [
        {
            "implement_id": "BOX-001",
            "implement": "Refrigerated Box",
            "age": 1,
            "book_value": 54_000.0,
            "maintenance_this_year": 2_250.0,
        }
    ]
    assert lemon["yearly_costs"][0]["total"] == 39_200.0


# --- Renewal Plan ---------------------------------------------------------------------

# Worked by hand. Capital of a Renewal at the start of year Y = Challenger 0 km price
# - Defender's resale (its FIPE Price at that age) + each Implement's capital (transfer:
# the transfer cost; buy new: new price - the old one's resale, book x resale factor).
#   2027  D: 100,000 - 50,500 + box bought new (60,000 - 6,000) + lift (20,000) = 123,500
#         B: 100,000 - 75,000 + box transferred (4,000)                          =  29,000
#   2028  B: 100,000 - 68,000 + box transferred (4,000)                          =  36,000
#         D: 100,000 - 49,500 + box bought new (60,000 - 3,000) + lift (20,000) = 127,500
# In 2028 A and C are still cheaper to keep than their Challenger.


def test_renewal_plan_says_what_to_renew_each_year_and_the_capital_it_takes(renewal_warehouse):
    with connect(renewal_warehouse) as con:
        plan = get_renewal_plan(con, 2027, 2028)

    assert plan["fipe_snapshot_date"] == SNAPSHOT_DATE
    assert plan["currency"] == "BRL"
    assert plan["capital_cap_per_year"] is None
    first, second = plan["years"]
    assert first["year"] == 2027
    assert [r["plate"] for r in first["renewals"]] == ["OLD3C18", "LEM0N25"]
    worst, young = first["renewals"]
    assert worst["challenger"] == {"fipe_model": "Fiorino Endurance 1.4", "price": 100_000.0}
    assert worst["defender_resale_value"] == 50_500.0
    assert [(i["implement_id"], i["decision"], i["capital"]) for i in worst["implements"]] == [
        ("BOX-002", "buy new", 54_000.0),
        ("LIFT-001", "buy new", 20_000.0),
    ]
    assert worst["capital"] == 123_500.0
    assert young["capital"] == 29_000.0
    assert first["total_capital"] == 152_500.0
    assert second == {"year": 2028, "renewals": [], "total_capital": 0.0, "deferred": []}
    assert plan["not_renewed_within_horizon"] == []


def test_renewals_that_dont_fit_the_capital_cap_move_to_a_later_year(renewal_warehouse):
    # Cap 130,000 a year. 2027: D (biggest savings, 123,500) fits; B (29,000) no longer does
    # and moves to 2028, where it is still a Renewal Candidate and takes 36,000.
    with connect(renewal_warehouse) as con:
        plan = get_renewal_plan(con, 2027, 2028, capital_cap_per_year=130_000)

    first, second = plan["years"]
    assert plan["capital_cap_per_year"] == 130_000
    assert [r["plate"] for r in first["renewals"]] == ["OLD3C18"]
    assert first["total_capital"] == 123_500.0
    assert [(d["plate"], d["capital"]) for d in first["deferred"]] == [("LEM0N25", 29_000.0)]
    assert [r["plate"] for r in second["renewals"]] == ["LEM0N25"]
    assert second["renewals"][0]["capital"] == 36_000.0
    assert second["deferred"] == []
    assert plan["not_renewed_within_horizon"] == []


def test_a_renewal_bigger_than_the_cap_is_reported_not_silently_dropped(renewal_warehouse):
    # Cap 100,000 a year: D takes 123,500 in 2027 and 127,500 in 2028, never fits. B fits
    # in 2027 even though D has the bigger savings.
    with connect(renewal_warehouse) as con:
        plan = get_renewal_plan(con, 2027, 2028, capital_cap_per_year=100_000)

    first, second = plan["years"]
    assert [r["plate"] for r in first["renewals"]] == ["LEM0N25"]
    assert [d["plate"] for d in first["deferred"]] == ["OLD3C18"]
    assert second["renewals"] == []
    assert [(d["plate"], d["capital"]) for d in second["deferred"]] == [("OLD3C18", 127_500.0)]
    assert [v["plate"] for v in plan["not_renewed_within_horizon"]] == ["OLD3C18"]


# A FIPE Model whose price drops hard between ages 6 and 7 (say, at the end of the
# warranty): its Challenger is unchanged (lowest EAC 39,365.95 at 6 years), but a 2024
# Defender jumps from not worth renewing in 2029 to the biggest new saving in 2030.
FIORINO_FACELIFT = FIORINO.assign(
    codigo_fipe="003333-3",
    modelo="Fiorino Facelift",
    valor=[
        100_000.0, 102_000.0,
        85_000.0, 75_000.0, 68_000.0, 63_000.0, 59_000.0,
        56_000.0, 44_000.0, 43_000.0, 42_000.0, 41_000.0,
        40_500.0, 40_000.0, 39_600.0,
    ],
)


def test_a_deferred_renewal_goes_first_the_next_year(tmp_path):
    # Worked by hand. Cap 55,000 a year, plan 2029-2030.
    #   2029: D saves 66,152.04 but takes 131,200: deferred. B (7,284.73, 41,000) fits.
    #         C (601.58, 51,200) no longer fits the 14,000 left: deferred.
    #   2030: deferred first. D (131,700) still doesn't fit; C (51,700) does.
    #         Z, new in 2030, saves more (13,083.07) but takes 44,000: only 3,300 left.
    # Re-ranking by savings alone would have renewed Z and left C waiting again.
    # Savings are taken against the Challenger's EAC as the mart stores it, in cents
    # (39,365.95, exactly 39,365.9538): C's 6,599.3249 + 0.0038 rounds to 6,599.33.
    path = tmp_path / "deferred.duckdb"
    con = duckdb.connect(str(path))
    write_snapshot(con, SNAPSHOT_DATE, [FIORINO, FIORINO_FACELIFT])
    con.close()
    build(
        path,
        GOLDEN_ASSUMPTIONS,
        fleet=[
            fiorino("LEM0N25", 2025),
            fiorino("OLD2B18", 2018),
            fiorino("OLD3C18", 2018),
            fiorino("ZED7A24", 2024, codigo_fipe="003333-3"),
        ],
        history=LEMON_HISTORY + RELIABLE_HISTORY,
        implements=RENEWAL_IMPLEMENTS,
    )

    with connect(path) as con:
        plan = get_renewal_plan(con, 2029, 2030, capital_cap_per_year=55_000)

    first, second = plan["years"]
    assert [r["plate"] for r in first["renewals"]] == ["LEM0N25"]
    assert [d["plate"] for d in first["deferred"]] == ["OLD3C18", "OLD2B18"]
    assert [r["plate"] for r in second["renewals"]] == ["OLD2B18"]
    assert second["renewals"][0]["capital"] == 51_700.0
    assert second["renewals"][0]["savings_from_renewing"] == 6_599.33
    assert [(d["plate"], d["deferred_since"]) for d in second["deferred"]] == [
        ("OLD3C18", 2029),
        ("ZED7A24", 2030),
    ]
    zed = second["deferred"][1]
    assert zed["savings_from_renewing"] == pytest.approx(13_083.07, abs=0.01)
    assert zed["capital"] == 44_000.0


def test_the_uncapped_plan_is_the_tested_mart_and_the_cap_rule_reproduces_it(
    renewal_warehouse,
):
    # ADR 0009: with no cap, the plan is read from mart_renewal_plan; applying the
    # question-time rule with a cap no Renewal reaches must give exactly the same plan.
    with connect(renewal_warehouse) as con:
        from_mart = get_renewal_plan(con, 2027, 2030)
        by_rule = get_renewal_plan(con, 2027, 2030, capital_cap_per_year=10**12)

    def summary(plan):
        return [
            (y["year"], [r["plate"] for r in y["renewals"]], y["total_capital"])
            for y in plan["years"]
        ]

    assert summary(from_mart) == summary(by_rule)
    assert summary(from_mart)[0] == (2027, ["OLD3C18", "LEM0N25"], 152_500.0)


def test_renewal_candidates_show_the_defenders_age_and_economic_life(renewal_warehouse):
    # Worked by hand (same model as above). D is 8 and on its class curve: Economic Life 6
    # years (39,365.95). B is 1 and wears twice its class: Economic Life 4 years (44,785.12).
    with connect(renewal_warehouse) as con:
        candidates = {c["plate"]: c for c in list_renewal_candidates(con, 2027)["candidates"]}

    assert candidates["OLD3C18"]["age"] == 8
    assert candidates["OLD3C18"]["economic_life"] == {
        "years": 6,
        "equivalent_annual_cost": 39_365.95,
    }
    assert candidates["LEM0N25"]["age"] == 1
    assert candidates["LEM0N25"]["economic_life"] == {
        "years": 4,
        "equivalent_annual_cost": 44_785.12,
    }
