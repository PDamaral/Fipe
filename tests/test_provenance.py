"""Seam 1: every answer says which FIPE Snapshot and which Pipeline Run it is based on
(story 42)."""

import copy
import datetime as dt

import pytest

from fleet_intelligence.assumptions import Assumptions
from fleet_intelligence.events import (
    list_operational_events,
    preview_operational_event,
    record_operational_event,
)
from fleet_intelligence.plan import get_renewal_plan
from fleet_intelligence.simulation import simulate_scenario
from fleet_intelligence.tools import (
    compare_with_peers,
    explain_vehicle_cost,
    get_class_cost_breakdown,
    get_equivalent_annual_cost_curve,
    list_renewal_candidates,
)
from fleet_intelligence.warehouse import build, connect, connect_for_writing
from tests.test_tools import (
    GOLDEN_CATALOG,
    LEMON_HISTORY,
    RELIABLE_HISTORY,
    RENEWAL_FLEET,
    RENEWAL_IMPLEMENTS,
    SNAPSHOT_DATE,
)

pytest.importorskip("duckdb")
pytest.importorskip("dbt")

TODAY = dt.date(2026, 12, 15)


def every_answer(path):
    with connect(path) as con:
        answers = [
            explain_vehicle_cost(con, "RIO2A24"),
            explain_vehicle_cost(con, "GONE0A20"),  # not evaluable: still says where from
            list_renewal_candidates(con, 2027),
            get_renewal_plan(con, 2027, 2028),
            get_renewal_plan(con, 2027, 2028, capital_cap_per_year=130_000),
            compare_with_peers(con, "RIO2A24"),
            get_equivalent_annual_cost_curve(con, "RIO2A24"),
            get_class_cost_breakdown(con),
            list_operational_events(con, "RIO2A24"),
        ]
    with connect_for_writing(path) as con:
        preview = preview_operational_event(
            con,
            {"type": "odometer_reading", "plate": "RIO2A24", "date": "2026-12-10",
             "odometer_km": 30_000},
            today=TODAY,
        )
        answers += [preview, record_operational_event(con, preview["preview_id"], today=TODAY)]
    return answers


def rebuild(path, assumptions=None):
    build(
        path,
        assumptions or Assumptions.from_dict(GOLDEN_CATALOG),
        fleet=RENEWAL_FLEET,
        history=LEMON_HISTORY + RELIABLE_HISTORY,
        implements=RENEWAL_IMPLEMENTS,
    )


def test_every_answer_names_the_fipe_snapshot_and_the_pipeline_run(writable_renewal_warehouse):
    answers = every_answer(writable_renewal_warehouse)

    runs = {a["pipeline_run"]["run_id"] for a in answers}
    assert len(runs) == 1
    for answer in answers:
        assert answer["fipe_snapshot_date"] == SNAPSHOT_DATE
        run = answer["pipeline_run"]
        assert run["fleet"] == "provided"  # these tests hand the Fleet in
        assert run["seed"] is None
        assert len(run["assumptions_hash"]) == 12
        assert dt.datetime.fromisoformat(run["finished_at"])


def test_a_new_build_is_a_new_pipeline_run(writable_renewal_warehouse):
    with connect(writable_renewal_warehouse) as con:
        before = explain_vehicle_cost(con, "RIO2A24")["pipeline_run"]

    rebuild(writable_renewal_warehouse)
    with connect(writable_renewal_warehouse) as con:
        same_catalog = explain_vehicle_cost(con, "RIO2A24")["pipeline_run"]

    catalog = copy.deepcopy(GOLDEN_CATALOG)
    catalog["discount_rate"] = 0.11
    rebuild(writable_renewal_warehouse, Assumptions.from_dict(catalog))
    with connect(writable_renewal_warehouse) as con:
        other_catalog = explain_vehicle_cost(con, "RIO2A24")["pipeline_run"]

    assert same_catalog["run_id"] != before["run_id"]
    assert same_catalog["finished_at"] >= before["finished_at"]
    assert same_catalog["assumptions_hash"] == before["assumptions_hash"]
    assert other_catalog["assumptions_hash"] != before["assumptions_hash"]


def test_a_scenario_says_which_pipeline_run_it_started_from(renewal_warehouse):
    with connect(renewal_warehouse) as con:
        official = explain_vehicle_cost(con, "RIO2A24")["pipeline_run"]

    answer = simulate_scenario(renewal_warehouse, 2027, discount_rate=0.15)

    assert answer["pipeline_run"] == official
    assert answer["simulation"] is True


def test_answers_say_whether_their_fipe_snapshot_is_the_full_table(renewal_warehouse, tmp_path):
    import duckdb

    from fipe_pipeline.snapshots import write_snapshot
    from tests.test_tools import SNAPSHOT_DATE, catalog_snapshot

    with connect(renewal_warehouse) as con:
        full = explain_vehicle_cost(con, "RIO2A24")

    catalog = Assumptions.load()
    path = tmp_path / "partial.duckdb"
    scope = "Partial FIPE crawl: carros brands 21; motos not crawled; caminhoes not crawled"
    con = duckdb.connect(str(path))
    write_snapshot(con, SNAPSHOT_DATE, catalog_snapshot(catalog), scope=scope)
    con.close()
    plates = build(path, catalog, seed=42)
    with connect(path) as con:
        partial = explain_vehicle_cost(con, plates[0])

    assert full["fipe_snapshot_full"] is True
    assert full["fipe_snapshot_scope"] is None
    assert partial["fipe_snapshot_full"] is False
    assert partial["fipe_snapshot_scope"] == scope
