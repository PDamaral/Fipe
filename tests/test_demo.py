"""`make demo` and `make mcp-config`: what a reviewer runs first (#17)."""

import io
import json
import sys
from pathlib import Path

from fleet_intelligence.__main__ import mcp_config

README = Path(__file__).resolve().parent.parent / "README.md"


def demo_transcript(charts):
    from fleet_intelligence.demo import main

    out = io.StringIO()
    main(out=out, charts=charts)
    return out.getvalue()


def test_the_demo_replays_the_conversation_with_the_tools_own_figures(renewal_warehouse, tmp_path):
    # renewal_warehouse: needs duckdb and dbt, like the demo (it builds its own copy).
    transcript = demo_transcript(tmp_path)

    # The README's excerpt is the demo's real output, line for line.
    readme = README.read_text()
    excerpt = readme.split("```text\n", 1)[1].split("```", 1)[0]
    for line in filter(None, excerpt.splitlines()):
        assert line in transcript, f"{line}\n--- demo output ---\n{transcript}"

    # Hand-worked golden figures (tests/test_tools.py), in BR format.
    assert "OLD3C18" in transcript
    # 68,445.80 - 39,365.95: the golden 29,079.84 (+/- 0.01) is computed before rounding.
    assert "renewing saves R$ 29.079,85" in transcript
    assert "renewing saves R$ 2.757,05" in transcript
    assert "first year cost R$ 39.200,00, with 8 days off the road" in transcript
    assert "Economic Life at 4 years (R$ 44.785,12 a year)" in transcript
    assert "kept 6 years: R$ 39.365,95 a year" in transcript
    assert "2027: renew OLD3C18 (R$ 123.500,00)" in transcript
    assert "2028: renew LEM0N25 (R$ 36.000,00)" in transcript
    assert "saves R$ 27.487,09" in transcript  # at a 15% Discount Rate
    assert "Shall I record it?" in transcript
    assert "Recorded." in transcript
    assert "FIPE Snapshot 2026-12-05" in transcript
    assert sorted(p.name for p in tmp_path.glob("*.png")) == [
        "get_equivalent_annual_cost_curve.png",
        "get_renewal_plan.png",
    ]


def test_the_mcp_config_points_at_this_checkout(tmp_path):
    config = mcp_config(tmp_path / "fleet.duckdb")

    server = config["mcpServers"]["fleet-intelligence"]
    assert server["command"] == sys.executable
    assert server["args"] == [
        "-m", "fleet_intelligence", "--warehouse", str(tmp_path / "fleet.duckdb"), "serve"
    ]
    assert (Path(server["cwd"]) / "fleet_intelligence" / "__main__.py").exists()
    json.dumps(config)  # pastes as JSON
