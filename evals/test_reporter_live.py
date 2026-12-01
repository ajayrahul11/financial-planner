"""Layer 2 (live, needs Bedrock): generate reports for the golden set, apply deterministic
checks, score with the LLM judge, and compare against baseline.json.

Run:   pytest -m live
Reset: UPDATE_BASELINE=1 pytest -m live   (only after a human reviewed the new scores)
"""
import asyncio
import json
import os
import statistics
from pathlib import Path

import pytest
from agents import Agent, Runner

from conftest import load_agent_module, read_jsonl
from reporter_checks import check_report

BASELINE = Path(__file__).parent / "baseline.json"
MAX_AVG_DROP = 5.0      # judge points (0-100)
MAX_PASS_DROP = 0.0     # deterministic pass rate must not drop at all


async def _generate(reporter, judge, case):
    model, tools, task, ctx = reporter.create_agent("eval", case["portfolio"], case["user"], db=None)
    from templates import REPORTER_INSTRUCTIONS  # noqa: resolved via loader path below
    agent = Agent(name="Report Writer", instructions=REPORTER_INSTRUCTIONS, model=model, tools=tools)
    out = await Runner.run(agent, input=task, context=ctx, max_turns=10)
    text = out.final_output
    ev = await judge.evaluate(REPORTER_INSTRUCTIONS, task, text)
    return text, ev


@pytest.mark.live
def test_reporter_regression():
    import sys
    from conftest import BACKEND
    sys.path.insert(0, str(BACKEND / "reporter"))
    sys.path.insert(1, str(BACKEND / "database"))
    reporter = load_agent_module("reporter")
    judge = load_agent_module("reporter", "judge.py", name="reporter_judge")

    results = []
    for case in read_jsonl("reporter_golden.jsonl"):
        text, ev = asyncio.run(_generate(reporter, judge, case))
        fails = check_report(case, text)
        results.append({"id": case["id"], "fails": fails, "score": ev.score, "feedback": ev.feedback})

    summary = {
        "pass_rate": sum(not r["fails"] for r in results) / len(results),
        "avg_judge": statistics.mean(r["score"] for r in results),
    }
    Path(__file__).parent.joinpath("last_run.json").write_text(json.dumps({"summary": summary, "cases": results}, indent=2))

    if os.getenv("UPDATE_BASELINE"):
        BASELINE.write_text(json.dumps(summary, indent=2))
        return
    base = json.loads(BASELINE.read_text())
    assert summary["pass_rate"] >= base["pass_rate"] - MAX_PASS_DROP, [r for r in results if r["fails"]]
    assert summary["avg_judge"] >= base["avg_judge"] - MAX_AVG_DROP
