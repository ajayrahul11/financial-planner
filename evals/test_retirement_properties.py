"""Layer 1: property tests for the deterministic Monte Carlo and allocation math."""
import random

import pytest

from conftest import read_jsonl

CASES = read_jsonl("retirement_cases.jsonl")


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_monte_carlo_cases(retirement, case):
    random.seed(42)
    r = retirement.run_monte_carlo_simulation(
        case["current_value"], case["years"], case["target_income"],
        case["allocation"], num_simulations=1000)
    assert 0 <= r["success_rate"] <= 100
    assert r["percentile_10"] <= r["median_final_value"] <= r["percentile_90"]
    if "min_success" in case:
        assert r["success_rate"] >= case["min_success"]
    if "max_success" in case:
        assert r["success_rate"] <= case["max_success"]


def test_higher_income_target_never_improves_success(retirement):
    alloc = {"equity": 0.7, "bonds": 0.3, "real_estate": 0, "cash": 0}
    rates = []
    for income in (30000, 60000, 120000):
        random.seed(7)
        rates.append(retirement.run_monte_carlo_simulation(
            200000, 25, income, alloc, num_simulations=1000)["success_rate"])
    assert rates[0] >= rates[1] >= rates[2]


def test_same_seed_reproducible(retirement):
    alloc = {"equity": 0.5, "bonds": 0.5, "real_estate": 0, "cash": 0}
    outs = []
    for _ in range(2):
        random.seed(1)
        outs.append(retirement.run_monte_carlo_simulation(100000, 20, 50000, alloc, 300))
    assert outs[0] == outs[1]


def _pf(alloc):
    return {"accounts": [{"cash_balance": 0, "positions": [{
        "quantity": 10, "instrument": {"current_price": 100, "allocation_asset_class": alloc}}]}]}


def test_allocation_sums_to_one_when_classified(retirement):
    out = retirement.calculate_asset_allocation(_pf({"equity": 70, "fixed_income": 30}))
    assert sum(out.values()) == pytest.approx(1.0)


@pytest.mark.xfail(strict=True, reason="KNOWN ISSUE: unclassified instrument counts in total value "
                   "but in no bucket, so weights sum <1 and returns are understated.")
def test_unclassified_instrument_weights_sum_to_one(retirement):
    assert sum(retirement.calculate_asset_allocation(_pf({})).values()) == pytest.approx(1.0)


@pytest.mark.xfail(strict=True, reason="KNOWN ISSUE: commodities are computed but the Monte Carlo "
                   "only reads equity/bonds/real_estate/cash, so commodity holdings earn nothing.")
def test_commodity_weight_used_by_monte_carlo(retirement):
    out = retirement.calculate_asset_allocation(_pf({"commodities": 100}))
    assert sum(out[k] for k in ("equity", "bonds", "real_estate", "cash")) == pytest.approx(1.0)
