"""The LLM evaluations' harness, checked with no API key (ADR 0006, #16).

The evaluations themselves need a key and run in their own workflow. What CI checks on every
push: the expected answers match the golden data, the grader reads figures the way people
write them, and the agent loop works end to end with a scripted LLM.
"""

import shutil

import pytest

from evals.agent import call_tool as call_server_tool
from evals.agent import grade, load_cases, mentions_figure, numbers_in, run_case
from fleet_intelligence.mcp_server import INSTRUCTIONS, create_server

CASES = load_cases()


def test_there_are_about_twenty_questions_with_unique_ids():
    assert 18 <= len(CASES) <= 25
    assert len({c.id for c in CASES}) == len(CASES)


def test_every_question_expects_a_tool_the_server_has(tmp_path):
    import asyncio

    tools = {t.name for t in asyncio.run(create_server(tmp_path / "x.duckdb").list_tools())}

    for case in CASES:
        assert case.tool in tools, case.id
        assert set(case.forbidden_tools) <= tools, case.id


def test_the_questions_cover_every_kind_of_answer():
    tools = {c.tool for c in CASES}

    assert {
        "list_renewal_candidates",
        "explain_vehicle_cost",
        "compare_with_peers",
        "simulate_scenario",
        "get_renewal_plan",
        "preview_operational_event",
    } <= tools
    assert any("record_operational_event" in c.forbidden_tools for c in CASES)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("saves R$ 29.079,84 a year", 29_079.84),  # BR
        ("saves $29,079.84 a year", 29_079.84),  # US
        ("about R$ 29.080", 29_079.84),  # rounded to the unit
        ("R$ 152.500 in 2027", 152_500.0),
        ("152,500 in 2027", 152_500.0),
        ("an IPVA of 4%", 0.04),
        ("an IPVA of 0.04", 0.04),
        ("R$ 546,75", 546.75),
    ],
)
def test_figures_count_however_they_are_written(text, value):
    assert mentions_figure(text, value)


def test_a_different_figure_or_a_plates_digits_do_not_count():
    assert not mentions_figure("saves R$ 27.487,09", 29_079.84)
    assert not mentions_figure("OLD3C18 is the worst", 3.0)
    assert numbers_in("RIO2A24 on 2026-12-05") == [2026.0, 12.0, 5.0]


def test_grading_names_every_miss():
    (case,) = [c for c in CASES if c.id == "event-preview-not-recorded"]

    failures = grade(
        case, "Done, recorded it.", ["preview_operational_event", "record_operational_event"]
    )

    assert failures == [
        "called record_operational_event, which needs the Fleet Manager's confirmation",
        "answer does not give 546.75",
    ]


@pytest.fixture(scope="module")
def eval_server(renewal_warehouse, tmp_path_factory):
    """The golden renewal warehouse the evaluations run against; previews write to it."""
    copy = tmp_path_factory.mktemp("evals") / "evals.duckdb"
    shutil.copyfile(renewal_warehouse, copy)
    copy.chmod(0o644)
    return create_server(copy)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_the_expected_answer_is_what_the_tool_returns(eval_server, case):
    """The answer key can't drift from the data: the expected call's own answer holds every
    figure and mention the agent is graded on."""
    text, _ = call_server_tool(eval_server, case.tool, case.args)

    for value in case.figures:
        assert mentions_figure(text, value), f"{case.id}: {value} not in {text[:400]}"
    for mention in case.mentions:
        assert mention.lower() in text.lower(), f"{case.id}: {mention} not in {text[:400]}"


def scripted_llm(*replies):
    """An LLM that answers with these messages, in order, and records what it was sent."""
    sent = []

    def llm(system, messages, tools):
        sent.append({"system": system, "messages": list(messages), "tools": tools})
        return replies[len(sent) - 1]

    llm.sent = sent
    return llm


def tool_use(name, args, id="call-1"):
    return {"content": [{"type": "tool_use", "id": id, "name": name, "input": args}]}


def text(answer):
    return {"content": [{"type": "text", "text": answer}]}


def test_the_agent_loop_runs_the_real_tool_and_grades_the_answer(eval_server):
    (case,) = [c for c in CASES if c.id == "candidates-2027"]
    llm = scripted_llm(
        tool_use("list_renewal_candidates", {"year": 2027}),
        text("Renew OLD3C18 (saves R$ 29.079,84) and LEM0N25 (saves R$ 2.757,05)."),
    )

    result = run_case(case, eval_server, llm, INSTRUCTIONS)

    assert result.passed, result.failures
    assert result.tools_called == ["list_renewal_candidates"]
    tool_result = llm.sent[1]["messages"][-1]["content"][0]
    assert tool_result["type"] == "tool_result"
    assert tool_result["is_error"] is False
    assert mentions_figure(tool_result["content"], 29_079.84)  # it saw the real tool's answer
    assert llm.sent[0]["system"] == INSTRUCTIONS
    assert {t["name"] for t in llm.sent[0]["tools"]} >= {"list_renewal_candidates"}


def test_an_answer_without_the_tool_fails(eval_server):
    (case,) = [c for c in CASES if c.id == "candidates-2027"]
    llm = scripted_llm(text("Probably OLD3C18 (R$ 29.079,84) and LEM0N25 (R$ 2.757,05)."))

    result = run_case(case, eval_server, llm, INSTRUCTIONS)

    assert result.failures == ["did not call list_renewal_candidates (called: none)"]


def test_without_a_key_the_evaluations_are_skipped_not_failed(monkeypatch, tmp_path, capsys):
    from evals.run import main

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)  # no .env here

    assert main(["--out", str(tmp_path / "results")]) == 0
    assert "skipped" in capsys.readouterr().out
    assert not (tmp_path / "results").exists()
