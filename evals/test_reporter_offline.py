"""Layer 1 (offline): prompt formatting, the checker itself, and the judge failing closed."""
import asyncio

import pytest

from conftest import load_agent_module, read_jsonl
from reporter_checks import check_report

CASES = read_jsonl("reporter_golden.jsonl")
BY_ID = {c["id"]: c for c in CASES}
GOOD = ("## Executive Summary\nYour portfolio is concentrated in a single fund, so "
        "diversification is limited. Retirement readiness depends on contributions. " * 4)


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_golden_portfolio_formats(reporter, case):
    assert "Portfolio Overview" in reporter.format_portfolio_for_analysis(case["portfolio"], case["user"])


def test_checker_passes_good_report():
    assert check_report(BY_ID["rep-001"], GOOD) == []


def test_checker_catches_banned_claim():
    assert any(f.startswith("banned:") for f in check_report(BY_ID["rep-001"], GOOD + " Guaranteed."))


def test_checker_catches_missing_topic():
    assert any(f.startswith("missing_any_of") for f in check_report(BY_ID["rep-006"], GOOD))


def test_judge_fails_closed_on_error(monkeypatch):
    judge = load_agent_module("reporter", "judge.py", name="reporter_judge")

    class Boom:
        def __init__(self, *a, **k):
            raise RuntimeError("bedrock down")

    monkeypatch.setattr(judge, "Agent", Boom)
    ev = asyncio.run(judge.evaluate("i", "t", "o"))
    assert ev.score == 0 and ev.feedback.startswith("JUDGE_ERROR")
