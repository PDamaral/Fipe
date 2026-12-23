"""Shared test warehouses.

Building a warehouse runs `dbt build`, the slow part of the suite. The renewal warehouse
(the golden Renewal scenario every seam-1 module uses) is built once per test session and
made read-only on disk, so a test that writes to it by mistake fails at once instead of
leaking into others. Tests that write get their own copy of the file.
"""

import shutil
import stat

import pytest


@pytest.fixture(scope="session")
def renewal_warehouse(tmp_path_factory):
    """Read-only: for tests that only read (connect) or copy it (scenarios)."""
    pytest.importorskip("duckdb")
    pytest.importorskip("dbt")
    from tests.test_tools import build_renewal_warehouse

    path = build_renewal_warehouse(tmp_path_factory.mktemp("renewal") / "renewal.duckdb")
    path.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    return path


@pytest.fixture
def writable_renewal_warehouse(renewal_warehouse, tmp_path):
    """A private, writable copy of the renewal warehouse, for tests that record events or
    rebuild."""
    copy = tmp_path / "renewal.duckdb"
    shutil.copyfile(renewal_warehouse, copy)
    return copy


@pytest.fixture(scope="module")
def renewal_warehouse_template_copy(renewal_warehouse, tmp_path_factory):
    """One writable copy shared by a module whose tests write nothing that matters to the
    others (refused previews)."""
    copy = tmp_path_factory.mktemp("renewal-copy") / "renewal.duckdb"
    shutil.copyfile(renewal_warehouse, copy)
    return copy
