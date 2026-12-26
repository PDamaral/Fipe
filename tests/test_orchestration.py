"""Seam 1: the scheduled pipeline (FIPE crawl, Fleet generation, dbt) as the DAG and the
local build run it (#15)."""

import dataclasses
import shutil

import pytest

from fleet_intelligence.assumptions import Assumptions
from fleet_intelligence.tools import explain_vehicle_cost
from fleet_intelligence.warehouse import build, connect
from tests.test_tools import (
    GOLDEN_CATALOG,
    LEMON_HISTORY,
    RELIABLE_HISTORY,
    RENEWAL_FLEET,
    RENEWAL_IMPLEMENTS,
)


@pytest.fixture
def catalog_copy(catalog_warehouse, tmp_path):
    path, plates = catalog_warehouse
    copy_path = tmp_path / "catalog.duckdb"
    shutil.copyfile(path, copy_path)
    copy_path.chmod(0o644)
    return copy_path, plates


def pipeline_run(path, plate):
    with connect(path) as con:
        return explain_vehicle_cost(con, plate)["pipeline_run"]


def test_the_first_build_generates_the_fleet(catalog_warehouse):
    path, plates = catalog_warehouse

    run = pipeline_run(path, plates[0])

    assert run["fleet"] == "synthetic"
    assert run["fleet_generated"] is True


def test_a_rebuild_with_the_same_seed_and_catalog_keeps_the_fleet(catalog_copy):
    path, plates = catalog_copy

    rebuilt = build(path, Assumptions.load(), seed=42)

    run = pipeline_run(path, plates[0])
    assert run["fleet_generated"] is False
    assert run["seed"] == 42
    assert rebuilt == plates


def test_a_new_seed_or_a_changed_catalog_generates_the_fleet_again(catalog_copy):
    path, _ = catalog_copy

    new_seed = build(path, Assumptions.load(), seed=7)
    seed_run = pipeline_run(path, new_seed[0])

    catalog = Assumptions.load()
    first, vehicle_class = next(iter(catalog.classes.items()))
    more_km = dataclasses.replace(vehicle_class, km_per_month=vehicle_class.km_per_month + 100)
    build(path, dataclasses.replace(catalog, classes={**catalog.classes, first: more_km}), seed=7)
    catalog_run = pipeline_run(path, new_seed[0])

    assert seed_run["fleet_generated"] is True
    assert seed_run["seed"] == 7
    assert catalog_run["fleet_generated"] is True
    assert catalog_run["assumptions_hash"] != seed_run["assumptions_hash"]


def test_a_failing_data_test_fails_the_build_and_answers_keep_the_last_good_run(
    writable_renewal_warehouse,
):
    before = pipeline_run(writable_renewal_warehouse, "RIO2A24")
    duplicated_plate = [*RENEWAL_FLEET, RENEWAL_FLEET[0]]  # breaks mart_vehicles' unique plate

    with pytest.raises(RuntimeError, match="dbt build failed"):
        build(
            writable_renewal_warehouse,
            Assumptions.from_dict(GOLDEN_CATALOG),
            fleet=duplicated_plate,
            history=LEMON_HISTORY + RELIABLE_HISTORY,
            implements=RENEWAL_IMPLEMENTS,
        )

    assert pipeline_run(writable_renewal_warehouse, "RIO2A24")["run_id"] == before["run_id"]
