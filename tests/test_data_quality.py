"""Data tests on the marts the agent reads: broken inputs fail the build instead of
reaching the Fleet Manager (story 50)."""

import copy

import pytest

from fleet_intelligence.assumptions import Assumptions
from fleet_intelligence.warehouse import build
from tests.test_tools import (
    GOLDEN_CATALOG,
    LEMON_HISTORY,
    RELIABLE_HISTORY,
    RENEWAL_FLEET,
    RENEWAL_IMPLEMENTS,
    build_renewal_warehouse,
)

pytest.importorskip("duckdb")
pytest.importorskip("dbt")


def test_a_negative_renewal_capital_fails_the_build(tmp_path):
    # A catalog typo (a negative transfer cost) would make transferring B's box "pay" money
    # at Renewal. The capital is a figure finance acts on: the build must stop.
    path = build_renewal_warehouse(tmp_path / "renewal.duckdb")
    catalog = copy.deepcopy(GOLDEN_CATALOG)
    catalog["implements"]["refrigerated_box"]["transfer_cost"] = -4_000.0

    with pytest.raises(RuntimeError, match="assert_implement_capital_is_not_negative"):
        build(
            path,
            Assumptions.from_dict(catalog),
            fleet=RENEWAL_FLEET,
            history=LEMON_HISTORY + RELIABLE_HISTORY,
            implements=RENEWAL_IMPLEMENTS,
        )
