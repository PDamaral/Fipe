"""Run the LLM evaluations against the golden warehouse and write the results.

    ANTHROPIC_API_KEY=... python -m evals.run --out evals/results

With no key (a fork, or no .env) it says so and exits 0: skipped, not failed. The key is
only ever read from the environment or a git-ignored .env, never from the code.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

from evals.agent import DEFAULT_MODEL, Result, anthropic_llm, load_cases, load_env, run_case


def build_golden_warehouse(directory: Path) -> Path:
    from tests.test_tools import build_renewal_warehouse

    return build_renewal_warehouse(directory / "evals.duckdb")


def write_results(out: Path, results: list[Result], model: str) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    passed = sum(r.passed for r in results)
    summary = {
        "run_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "model": model,
        "passed": passed,
        "total": len(results),
        "cases": [
            {
                "id": r.case.id,
                "passed": r.passed,
                "tools_called": r.tools_called,
                "failures": r.failures,
                "question": r.case.question,
                "answer": r.answer,
            }
            for r in results
        ],
    }
    (out / "latest.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    rate = passed / len(results) if results else 0.0
    color = "brightgreen" if rate >= 0.9 else "yellow" if rate >= 0.8 else "red"
    (out / "badge.json").write_text(
        json.dumps(
            {"schemaVersion": 1, "label": "LLM evals", "message": f"{passed}/{len(results)}",
             "color": color}
        )
    )
    lines = [
        "# LLM evaluation results",
        "",
        (
            f"{passed} of {len(results)} Fleet Manager questions answered correctly by "
            f"`{model}`, {summary['run_at']} UTC. Questions and expected figures: "
            "[`evals/questions.toml`](../main/evals/questions.toml)."
        ),
        "",
        "| Case | Result | Tools called | What went wrong |",
        "|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| `{r.case.id}` | {'✅' if r.passed else '❌'} | "
            f"{', '.join(r.tools_called) or '-'} | {'; '.join(r.failures) or '-'} |"
        )
    (out / "latest.md").write_text("\n".join(lines) + "\n")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals.run")
    parser.add_argument("--out", type=Path, default=Path("evals/results"))
    parser.add_argument("--min-pass-rate", type=float, default=0.8)
    parser.add_argument("--case", action="append", help="run only these case ids")
    args = parser.parse_args(argv)

    load_env()
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        print("No ANTHROPIC_API_KEY: LLM evaluations skipped.")
        return 0
    model = os.environ.get("EVAL_MODEL", "").strip() or DEFAULT_MODEL

    from fleet_intelligence.mcp_server import INSTRUCTIONS, create_server

    cases = [c for c in load_cases() if not args.case or c.id in args.case]
    llm = anthropic_llm(api_key, model)
    with tempfile.TemporaryDirectory() as tmp:
        server = create_server(build_golden_warehouse(Path(tmp)))
        results = []
        for case in cases:
            result = run_case(case, server, llm, INSTRUCTIONS)
            mark = "pass" if result.passed else "FAIL: " + "; ".join(result.failures)
            print(f"{case.id}: {mark}")
            results.append(result)
    summary = write_results(args.out, results, model)
    print(f"{summary['passed']}/{summary['total']} passed.")
    return 0 if summary["passed"] >= args.min_pass_rate * summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
