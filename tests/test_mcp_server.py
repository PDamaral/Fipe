"""The MCP server is a thin adapter: it lists the tools and returns what they return."""

import asyncio
import json

import pytest

from fleet_intelligence.mcp_server import create_server


def test_server_lists_explain_vehicle_cost_as_read_only(tmp_path):
    server = create_server(tmp_path / "fleet.duckdb")

    tools = {tool.name: tool for tool in asyncio.run(server.list_tools())}

    assert "explain_vehicle_cost" in tools
    assert tools["explain_vehicle_cost"].annotations.read_only_hint is True
    assert "plate" in tools["explain_vehicle_cost"].input_schema["required"]


def test_server_returns_what_the_tool_returns(tmp_path):
    pytest.importorskip("duckdb")
    pytest.importorskip("dbt")
    import duckdb

    from fipe_pipeline.snapshots import write_snapshot
    from fleet_intelligence.tools import explain_vehicle_cost
    from fleet_intelligence.warehouse import build, connect
    from tests.test_tools import FIORINO, GOLDEN_ASSUMPTIONS, GOLDEN_FLEET, SNAPSHOT_DATE

    path = tmp_path / "fleet.duckdb"
    con = duckdb.connect(str(path))
    write_snapshot(con, SNAPSHOT_DATE, [FIORINO])
    con.close()
    build(path, GOLDEN_ASSUMPTIONS, fleet=GOLDEN_FLEET)
    with connect(path) as con:
        expected = explain_vehicle_cost(con, "RIO2A24")

    result = asyncio.run(
        create_server(path).call_tool("explain_vehicle_cost", {"plate": "RIO2A24"})
    )

    assert result.is_error is False
    assert json.loads(result.content[0].text) == expected


def test_server_lists_renewal_candidates_as_read_only(tmp_path):
    server = create_server(tmp_path / "fleet.duckdb")

    tools = {tool.name: tool for tool in asyncio.run(server.list_tools())}

    assert tools["list_renewal_candidates"].annotations.read_only_hint is True
    assert tools["list_renewal_candidates"].input_schema["required"] == ["year"]


def test_server_lists_the_renewal_plan_as_read_only(tmp_path):
    server = create_server(tmp_path / "fleet.duckdb")

    tools = {tool.name: tool for tool in asyncio.run(server.list_tools())}

    assert tools["get_renewal_plan"].annotations.read_only_hint is True
    assert tools["get_renewal_plan"].input_schema["required"] == ["first_year", "last_year"]
