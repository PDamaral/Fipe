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


def test_the_only_tools_that_write_are_previewing_and_recording_operational_events(tmp_path):
    # The agent can't add, remove or edit Vehicles, Implements, costs or metrics (ADR 0005).
    server = create_server(tmp_path / "fleet.duckdb")

    tools = asyncio.run(server.list_tools())
    writers = sorted(t.name for t in tools if not t.annotations.read_only_hint)

    assert writers == ["preview_operational_event", "record_operational_event"]
    by_name = {t.name: t for t in tools}
    assert by_name["record_operational_event"].input_schema["required"] == ["preview_id"]
    assert by_name["record_operational_event"].annotations.destructive_hint is False
    assert "confirm" in by_name["record_operational_event"].description
    assert by_name["list_operational_events"].annotations.read_only_hint is True


def test_the_simulation_is_exposed_as_read_only(tmp_path):
    server = create_server(tmp_path / "fleet.duckdb")

    tools = {tool.name: tool for tool in asyncio.run(server.list_tools())}

    assert tools["simulate_scenario"].annotations.read_only_hint is True
    assert tools["simulate_scenario"].input_schema["required"] == ["year"]
    assert "simulation" in tools["simulate_scenario"].description


def test_charts_reach_the_client_as_images_and_data_as_text(renewal_warehouse):
    server = create_server(renewal_warehouse)

    curve = asyncio.run(server.call_tool("get_equivalent_annual_cost_curve", {"plate": "RIO2A24"}))
    explained = asyncio.run(server.call_tool("explain_vehicle_cost", {"plate": "RIO2A24"}))

    assert [c.type for c in curve.content] == ["text", "image"]
    assert curve.content[1].mime_type == "image/png"
    assert "chart" not in json.loads(curve.content[0].text)
    assert [c.type for c in explained.content] == ["text"]


def test_the_assumptions_are_exposed_as_read_only(tmp_path):
    server = create_server(tmp_path / "fleet.duckdb")

    tools = {tool.name: tool for tool in asyncio.run(server.list_tools())}

    assert tools["get_assumptions"].annotations.read_only_hint is True
    assert "source" in tools["get_assumptions"].description


def test_a_refusal_reaches_the_client_with_its_reason(renewal_warehouse):
    """Found by the LLM evaluations: an unknown plate came back as a bare "Error executing
    tool", so the agent couldn't say the plate doesn't exist. The server raises a ToolError,
    which MCP sends to the client as an error result carrying this message."""
    from mcp.server.mcpserver.exceptions import ToolError

    server = create_server(renewal_warehouse)

    with pytest.raises(ToolError, match="XYZ9Z99"):
        asyncio.run(server.call_tool("explain_vehicle_cost", {"plate": "XYZ9Z99"}))
