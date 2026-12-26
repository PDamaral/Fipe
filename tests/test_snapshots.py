import sqlite3
from typing import ClassVar

import pytest

from fipe_pipeline.extract import extract_prices
from fipe_pipeline.snapshots import latest_snapshot, read_snapshot, write_snapshot
from tests.test_pipeline import FakeClient, FakeClientWithZeroKm


def _duckdb():
    duckdb = pytest.importorskip("duckdb")
    return duckdb.connect(":memory:")


@pytest.fixture(params=["sqlite", "duckdb"])
def con(request):
    connection = sqlite3.connect(":memory:") if request.param == "sqlite" else _duckdb()
    yield connection
    connection.close()


def db_error(con):
    """The DB-API base error of the driver behind `con` (sqlite3.Error, duckdb.Error)."""
    if isinstance(con, sqlite3.Connection):
        return sqlite3.Error
    return pytest.importorskip("duckdb").Error


def crawl(client=None):
    client = client or FakeClientWithZeroKm()
    return [extract_prices(client, "carros"), extract_prices(FakeClient(), "motos")]


def test_no_snapshot_yet(con):
    assert latest_snapshot(con) is None


def test_written_snapshot_is_read_back_with_its_date(con):
    assert write_snapshot(con, "2026-12-05", crawl()) == 8

    snapshot = latest_snapshot(con)
    assert snapshot.date == "2026-12-05"
    assert len(snapshot.prices) == 8
    assert set(snapshot.prices["tipo_veiculo"]) == {"carros", "motos"}
    zero_km = snapshot.prices[snapshot.prices["is_zero_km"].astype(bool)]
    assert zero_km["valor"].tolist() == [19200.0, 19200.0]


class FakeClientNextQuarter(FakeClientWithZeroKm):
    prices: ClassVar = {2023: "R$ 16.800,00", 32000: "R$ 19.900,00"}


def test_newer_snapshot_never_changes_an_earlier_one(con):
    write_snapshot(con, "2026-09-05", crawl())
    write_snapshot(con, "2026-12-05", crawl(FakeClientNextQuarter()))

    assert latest_snapshot(con).date == "2026-12-05"
    earlier = read_snapshot(con, "2026-09-05")
    carros = earlier.prices[earlier.prices["tipo_veiculo"] == "carros"]
    assert sorted(carros["valor"]) == [17450.5, 17450.5, 19200.0, 19200.0]


def test_rerunning_a_completed_snapshot_date_changes_nothing(con):
    write_snapshot(con, "2026-12-05", crawl())

    assert write_snapshot(con, "2026-12-05", crawl(FakeClientNextQuarter())) == 0

    snapshot = latest_snapshot(con)
    assert len(snapshot.prices) == 8
    assert 16800.0 not in snapshot.prices["valor"].tolist()


def test_a_failed_write_leaves_no_snapshot_and_can_be_rerun(con):
    broken = crawl()
    broken[1].loc[broken[1].index[-1], "valor"] = None  # last row violates NOT NULL

    with pytest.raises(db_error(con)):
        write_snapshot(con, "2026-12-05", broken)
    assert latest_snapshot(con) is None

    assert write_snapshot(con, "2026-12-05", crawl()) == 8
    assert len(latest_snapshot(con).prices) == 8


def test_a_snapshot_records_whether_it_is_the_full_table(con):
    write_snapshot(con, "2026-09-05", crawl())
    partial = "Partial FIPE crawl: carros brands 21, 23; motos not crawled; caminhoes not crawled"
    write_snapshot(con, "2026-12-05", crawl(), scope=partial)

    assert read_snapshot(con, "2026-09-05").scope is None  # the full table
    assert latest_snapshot(con).scope == partial
