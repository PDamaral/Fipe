"""`make demo`: a scripted Fleet Manager conversation, replayed against the real tools.

No network and no API key: the demo builds the golden warehouse the tests and the LLM
evaluations use (six Fiorinos priced in a FIPE Snapshot, every figure worked out by hand),
then calls each tool through the MCP server, as a client would. What an LLM would write is
replaced by a plain summary of each answer; the figures are the tools' own. Charts are saved
as PNG files.
"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

DEMO_EVENT = {
    "type": "maintenance",
    "plate": "RIO2A24",
    "date": "2026-12-03",
    "kind": "corrective",
    "cost": 546.75,
    "downtime_days": 1,
    "note": "Clutch replaced",
}


def brl(value: float) -> str:
    """R$ 29.079,84"""
    us = f"{value:,.2f}"
    return "R$ " + us.replace(",", "_").replace(".", ",").replace("_", ".")


@dataclass(frozen=True)
class Step:
    says: str
    tool: str
    args: dict


SCRIPT = [
    Step("Which vehicles should we renew in 2027?", "list_renewal_candidates", {"year": 2027}),
    Step(
        "LEM0N25 is only a year old. Why is it on the list?",
        "explain_vehicle_cost",
        {"plate": "LEM0N25"},
    ),
    Step(
        "And RIO2A24, when is the best time to replace it?",
        "get_equivalent_annual_cost_curve",
        {"plate": "RIO2A24"},
    ),
    Step(
        "We can spend at most R$ 130.000 a year on renewals. What's the plan for 2027-2028?",
        "get_renewal_plan",
        {"first_year": 2027, "last_year": 2028, "capital_cap_per_year": 130_000},
    ),
    Step(
        "What if our cost of capital went up to 15%?",
        "simulate_scenario",
        {"year": 2027, "discount_rate": 0.15},
    ),
    Step(
        "Log it: RIO2A24 had its clutch replaced on 3 December, R$ 546,75, one day off the road.",
        "preview_operational_event",
        {"event": DEMO_EVENT},
    ),
]


class Demo:
    def __init__(self, server, out: TextIO, charts: Path, pace: float):
        self.server, self.out, self.charts, self.pace = server, out, charts, pace

    def say(self, text: str = "") -> None:
        print(text, file=self.out)

    def call(self, tool: str, args: dict) -> dict:
        self.say(f"  ⚙ {tool}({', '.join(f'{k}={v!r}' for k, v in args.items())})")
        result = asyncio.run(self.server.call_tool(tool, args))
        answer = json.loads(result.content[0].text)
        for image in result.content[1:]:
            path = self.charts / f"{tool}.png"
            path.write_bytes(base64.b64decode(image.data))
            self.say(f"  📈 chart saved to {path}")
        return answer

    def run(self) -> None:
        self.say("Fleet Intelligence demo: a Fleet Manager talks to the agent; every figure")
        self.say("comes from the real tools, over the golden Fleet (six Fiorinos).")
        for step in SCRIPT:
            time.sleep(self.pace)
            self.say()
            self.say(f"🧑 Fleet Manager: {step.says}")
            answer = self.call(step.tool, step.args)
            getattr(self, step.tool)(answer)
        time.sleep(self.pace)
        self.say()
        self.say("🧑 Fleet Manager: Yes, record it.")
        recorded = self.call("record_operational_event", {"preview_id": self.preview_id})
        self.say(f"🤖 {recorded['message']} (event {recorded['event_id'][:8]})")

    def cites(self, answer: dict) -> str:
        scope = "" if answer.get("fipe_snapshot_full", True) else " (partial crawl)"
        return f"FIPE Snapshot {answer['fipe_snapshot_date']}{scope}"

    # One summary per tool: what the agent would tell the Fleet Manager.

    def list_renewal_candidates(self, answer: dict) -> None:
        self.say(f"🤖 Based on the {self.cites(answer)}, renew:")
        for c in answer["candidates"]:
            self.say(
                f"   • {c['plate']} (age {c['age']}, Economic Life {c['economic_life']['years']}"
                f" years): keeping it costs {brl(c['keep_one_more_year_cost'])}, a new one"
                f" {brl(c['challenger']['equivalent_annual_cost'])} a year;"
                f" renewing saves {brl(c['savings_from_renewing'])}."
            )
        for v in answer["not_evaluable"]:
            self.say(f"   • {v['plate']} can't be evaluated: {v['reason']}")

    def explain_vehicle_cost(self, answer: dict) -> None:
        first = answer["yearly_costs"][0]
        worse = {k: v for k, v in answer["cost_vs_class"].items() if v >= 1.5}
        self.say(
            f"🤖 Its first year cost {brl(first['total'])}, with {first['downtime_days']:g} days"
            " off the road. Against its Vehicle Class it runs "
            + ", ".join(f"{k.replace('_', ' ')} {v:g}x" for k, v in worse.items())
            + f", so it reaches its Economic Life at {answer['economic_life']['years']} years"
            f" ({brl(answer['economic_life']['equivalent_annual_cost'])} a year) instead of"
            " the class's 6."
        )

    def get_equivalent_annual_cost_curve(self, answer: dict) -> None:
        life = answer["economic_life"]
        self.say(
            f"🤖 Its Equivalent Annual Cost is lowest if kept {life['years']} years:"
            f" {brl(life['equivalent_annual_cost'])} a year. It is {answer['age']} today,"
            " so it is not due yet."
        )

    def get_renewal_plan(self, answer: dict) -> None:
        self.say(f"🤖 With a cap of {brl(answer['capital_cap_per_year'])} a year:")
        for year in answer["years"]:
            renewals = ", ".join(f"{r['plate']} ({brl(r['capital'])})" for r in year["renewals"])
            deferred = ", ".join(d["plate"] for d in year["deferred"])
            self.say(
                f"   • {year['year']}: renew {renewals or 'nothing'},"
                f" {brl(year['total_capital'])} in all"
                + (f"; deferred: {deferred}" if deferred else "")
            )

    def simulate_scenario(self, answer: dict) -> None:
        self.say("🤖 Simulation only, the official figures don't change. At 15% a year:")
        for c in answer["renewal_candidates"]:
            self.say(f"   • {c['plate']} still worth renewing: saves {brl(c['savings_from_renewing'])}.")

    def preview_operational_event(self, answer: dict) -> None:
        event = answer["event"]
        self.preview_id = answer["preview_id"]
        self.say(
            f"🤖 Here is what I'd record: {event['kind']} maintenance on {event['plate']},"
            f" {event['date']}, {brl(event['cost'])}, {event['downtime_days']:g} day off the"
            f" road (\"{event['note']}\"). Shall I record it?"
        )


def main(out: TextIO = sys.stdout, charts: Path | None = None, pace: float = 0.0) -> None:
    from fleet_intelligence.mcp_server import create_server
    from tests.test_tools import build_renewal_warehouse

    charts = charts or Path("demo_output")
    charts.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fleet-demo-") as tmp:
        print("Building the golden warehouse (dbt build)...", file=out)
        warehouse = build_renewal_warehouse(Path(tmp) / "demo.duckdb")
        Demo(create_server(warehouse), out, charts, pace).run()
