"""Seam 1: compare a Vehicle with the other Vehicles of its Vehicle Class at the same age."""

import pytest

from fipe_pipeline.snapshots import write_snapshot
from fleet_intelligence.tools import compare_with_peers
from fleet_intelligence.warehouse import build, connect
from tests.test_tools import (
    FIORINO,
    GOLDEN_ASSUMPTIONS,
    LEMON_HISTORY,
    SNAPSHOT_DATE,
    fiorino,
)

duckdb = pytest.importorskip("duckdb")
pytest.importorskip("dbt")


def year_two_history(plate, factor):
    """2025 (year of life 2 for a 2024 model) at the class's expected fuel, preventive and
    tire costs, with Corrective Maintenance and Downtime at `factor` x the class: the class
    expects 12,000 x 0.15 x 1.35 / 12 = 202.5 a month and 4 x 1.35 / 12 = 0.45 days."""
    return [
        {
            "plate": plate,
            "month": f"2025-{month:02d}",
            "km": 1_000.0,
            "fuel_liters": 105.0,
            "fuel_cost": 630.0,
            "preventive_cost": 100.0,
            "corrective_cost": 202.5 * factor,
            "tire_cost": 50.0,
            "downtime_days": 0.45 * factor,
        }
        for month in range(1, 13)
    ]


@pytest.fixture(scope="module")
def peers_warehouse(tmp_path_factory):
    path = tmp_path_factory.mktemp("peers") / "peers.duckdb"
    con = duckdb.connect(str(path))
    write_snapshot(con, SNAPSHOT_DATE, [FIORINO])
    con.close()
    build(
        path,
        GOLDEN_ASSUMPTIONS,
        fleet=[
            fiorino("RIO2A24", 2024),  # A: on its class curve
            fiorino("PAR2B24", 2024),  # P: Corrective Maintenance and Downtime 2x its class
            fiorino("QUA3C24", 2024),  # Q: 0.5x its class
            fiorino("LEM0N25", 2025),  # 1 year old: its peers are the others at age 1
        ],
        history=year_two_history("PAR2B24", 2.0)
        + year_two_history("QUA3C24", 0.5)
        + LEMON_HISTORY,
    )
    return path


def test_compares_a_vehicle_with_its_peers_at_the_same_age(peers_warehouse):
    # Worked by hand: year of life 2 (A's latest complete year).
    #   A: corrective 2,430; Downtime Cost 1,620; total 31,260.
    #   P: corrective 4,860; Downtime Cost 3,240; total 35,310.
    #   Q: corrective 1,215; Downtime Cost   810; total 29,235.
    # A's peers (P and Q, never A itself): corrective (4,860 + 1,215) / 2 = 3,037.50 -> 0.8x;
    # Downtime Cost 2,025 -> 0.8x; total 32,272.50 -> 31,260 / 32,272.50 = 0.97x.
    # Fuel, preventive, tires, Fixed Costs and Depreciation are the same for all: 1.0x.
    with connect(peers_warehouse) as con:
        answer = compare_with_peers(con, "rio2a24")

    assert answer["plate"] == "RIO2A24"
    assert answer["vehicle_class"] == "Light Utility"
    assert answer["year_of_life"] == 2
    assert answer["peers"] == 2
    assert answer["fipe_snapshot_date"] == SNAPSHOT_DATE
    assert answer["currency"] == "BRL"
    corrective = answer["components"]["corrective_maintenance"]
    assert corrective == {"vehicle": 2_430.0, "peer_average": 3_037.5, "ratio": 0.8}
    assert answer["components"]["downtime_cost"] == {
        "vehicle": 1_620.0,
        "peer_average": 2_025.0,
        "ratio": 0.8,
    }
    assert answer["components"]["fuel"]["ratio"] == 1.0
    assert answer["components"]["depreciation"]["ratio"] == 1.0
    assert answer["total"] == {"vehicle": 31_260.0, "peer_average": 32_272.5, "ratio": 0.97}


def test_a_vehicle_well_above_its_peers_stands_out(peers_warehouse):
    # P against A and Q: corrective 4,860 vs (2,430 + 1,215) / 2 = 1,822.50 -> 2.67x.
    with connect(peers_warehouse) as con:
        answer = compare_with_peers(con, "PAR2B24")

    assert answer["components"]["corrective_maintenance"]["ratio"] == 2.67
    assert answer["total"]["ratio"] == pytest.approx(35_310 / 30_247.5, abs=0.005)


def test_peers_include_older_vehicles_when_they_were_the_same_age(peers_warehouse):
    # LEM0N25 has completed year of life 1; A, P and Q completed theirs in 2024. Their Cost
    # Factors scale their whole curve, so in year 1: corrective A 1,800, P 3,600, Q 900 ->
    # peer average 2,100; LEM0N25 (2x its class) 3,600 -> 1.71x.
    with connect(peers_warehouse) as con:
        answer = compare_with_peers(con, "LEM0N25")

    assert answer["year_of_life"] == 1
    assert answer["peers"] == 3
    assert answer["components"]["corrective_maintenance"] == {
        "vehicle": 3_600.0,
        "peer_average": 2_100.0,
        "ratio": 1.71,
    }


def test_a_vehicle_with_no_peers_is_told_so(tmp_path):
    path = tmp_path / "alone.duckdb"
    con = duckdb.connect(str(path))
    write_snapshot(con, SNAPSHOT_DATE, [FIORINO])
    con.close()
    build(path, GOLDEN_ASSUMPTIONS, fleet=[fiorino("RIO2A24", 2024)])

    with connect(path) as con:
        answer = compare_with_peers(con, "RIO2A24")

    assert answer["peers"] == 0
    assert answer["components"] is None
    assert "no other Light Utility" in answer["note"]
