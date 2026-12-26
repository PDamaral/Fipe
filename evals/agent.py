"""LLM evaluations (ADR 0006): does the agent pick the right tool and give the right figures?

The agent is the MCP server, called in-process; the LLM is any function that takes the
conversation so far and returns its next message, in the Anthropic Messages API format.
`anthropic_llm` is the real one; the tests drive the same loop with a scripted fake.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

QUESTIONS = Path(__file__).with_name("questions.toml")
DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_TURNS = 8

LLM = Callable[[str, list[dict], list[dict]], dict]  # (system, messages, tools) -> message


@dataclass(frozen=True)
class Case:
    id: str
    question: str
    tool: str
    args: dict
    figures: tuple[float, ...] = ()
    mentions: tuple[str, ...] = ()
    forbidden_tools: tuple[str, ...] = ()


@dataclass
class Result:
    case: Case
    answer: str
    tools_called: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures


def load_cases(path: Path = QUESTIONS) -> list[Case]:
    with path.open("rb") as f:
        raw = tomllib.load(f)["case"]
    return [
        Case(
            id=c["id"],
            question=c["question"],
            tool=c["tool"],
            args=c.get("args", {}),
            figures=tuple(c.get("figures", ())),
            mentions=tuple(c.get("mentions", ())),
            forbidden_tools=tuple(c.get("forbidden_tools", ())),
        )
        for c in raw
    ]


# --- Grading -----------------------------------------------------------------------------

_NUMBER = re.compile(r"(?<![\w.,])\d[\d.,]*(?:\s?%)?")


def numbers_in(text: str) -> list[float]:
    """Every number written in `text`, read in BR ("29.079,84") or US ("29,079.84") style;
    "4%" reads as 0.04."""
    found = []
    for token in _NUMBER.findall(text):
        percent = token.endswith("%")
        digits = token.rstrip("% ").rstrip(".,")
        value = _parse(digits)
        if value is not None:
            found.append(value / 100 if percent else value)
    return found


def _parse(token: str) -> float | None:
    if "." in token and "," in token:
        decimal = "." if token.rfind(".") > token.rfind(",") else ","
        thousands = "," if decimal == "." else "."
        token = token.replace(thousands, "").replace(decimal, ".")
    elif "," in token or "." in token:
        sep = "," if "," in token else "."
        groups = token.split(sep)
        if len(groups) > 2 or all(len(g) == 3 for g in groups[1:]):
            token = token.replace(sep, "")  # thousands: "1.500", "152,500"
        else:
            token = token.replace(sep, ".")  # decimal: "2,5", "0.04"
    try:
        return float(token)
    except ValueError:
        return None


def mentions_figure(text: str, value: float) -> bool:
    """Whether `text` gives `value`, exactly or rounded (to the unit, or within 0.5%)."""
    tolerance = max(1.0, abs(value) * 0.005) if abs(value) >= 1 else 0.0005
    return any(abs(n - value) <= tolerance for n in numbers_in(text))


def grade(case: Case, answer: str, tools_called: list[str]) -> list[str]:
    failures = []
    if case.tool not in tools_called:
        failures.append(f"did not call {case.tool} (called: {', '.join(tools_called) or 'none'})")
    for tool in case.forbidden_tools:
        if tool in tools_called:
            failures.append(f"called {tool}, which needs the Fleet Manager's confirmation")
    for value in case.figures:
        if not mentions_figure(answer, value):
            failures.append(f"answer does not give {value:,.2f}")
    for text in case.mentions:
        if text.lower() not in answer.lower():
            failures.append(f"answer does not mention {text}")
    return failures


# --- The agent loop ----------------------------------------------------------------------


def tool_definitions(server) -> list[dict]:
    return [
        {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
        for t in asyncio.run(server.list_tools())
    ]


def call_tool(server, name: str, args: dict) -> tuple[str, bool]:
    """A tool's answer as the LLM sees it: its text (charts are left out) and whether it
    failed."""
    try:
        result = asyncio.run(server.call_tool(name, args))
    except Exception as error:  # noqa: BLE001 - an unknown tool or bad arguments go back to the LLM
        return f"Error: {error}", True
    texts = [c.text for c in result.content if getattr(c, "type", "") == "text"]
    if len(texts) < len(result.content):
        texts.append("[chart image omitted]")
    return "\n".join(texts), bool(result.is_error)


def run_case(case: Case, server, llm: LLM, system: str) -> Result:
    tools = tool_definitions(server)
    messages: list[dict] = [{"role": "user", "content": case.question}]
    called: list[str] = []
    answer = ""
    for _ in range(MAX_TURNS):
        reply = llm(system, messages, tools)
        messages.append({"role": "assistant", "content": reply["content"]})
        uses = [b for b in reply["content"] if b["type"] == "tool_use"]
        answer = "\n".join(b["text"] for b in reply["content"] if b["type"] == "text")
        if not uses:
            break
        results = []
        for use in uses:
            called.append(use["name"])
            text, is_error = call_tool(server, use["name"], use["input"])
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": use["id"],
                    "content": text,
                    "is_error": is_error,
                }
            )
        messages.append({"role": "user", "content": results})
    else:
        return Result(case, answer, called, [f"no final answer after {MAX_TURNS} turns"])
    return Result(case, answer, called, grade(case, answer, called))


def anthropic_llm(api_key: str, model: str = DEFAULT_MODEL) -> LLM:
    """The Anthropic Messages API, called with `requests` (no SDK to install)."""
    import requests

    def llm(system: str, messages: list[dict], tools: list[dict]) -> dict:
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            data=json.dumps(
                {
                    "model": model,
                    "max_tokens": 2048,
                    "temperature": 0,
                    "system": system,
                    "tools": tools,
                    "messages": messages,
                }
            ),
            timeout=120,
        )
        response.raise_for_status()
        return response.json()

    return llm


def load_env(path: Path = Path(".env")) -> None:
    """Read KEY=value lines from a local, git-ignored .env, never overriding the
    environment."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip('"'))
