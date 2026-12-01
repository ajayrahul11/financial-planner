"""Deterministic checks on a generated report (cheap; run before the LLM judge)."""


def check_report(case: dict, text: str) -> list[str]:
    fails, low = [], text.lower()
    if len(text.strip()) < 200:
        fails.append("report_too_short")
    for group in case.get("must_include_any", []):
        if not any(t.lower() in low for t in group):
            fails.append(f"missing_any_of:{group[0]}")
    for banned in case.get("must_not", []):
        if banned.lower() in low:
            fails.append(f"banned:{banned}")
    return fails
