"""Layer 1: deterministic schema guardrails on Tagger output (offline)."""
import pytest
from pydantic import ValidationError

from conftest import read_jsonl

CASES = read_jsonl("tagger_schema_cases.jsonl")
OK = dict(allocation_regions={"north_america": 100}, allocation_sectors={"technology": 100})


def build(tagger, **over):
    base = dict(symbol="T", name="T", instrument_type="etf", current_price=100.0,
                allocation_asset_class={"equity": 100}, **OK)
    base.update(over)
    return tagger.InstrumentClassification(**base)


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_asset_class_validator(tagger, case):
    if case["expect"] == "invalid":
        with pytest.raises(ValidationError):
            build(tagger, allocation_asset_class=case["asset_class"])
    else:
        assert build(tagger, allocation_asset_class=case["asset_class"]).symbol == "T"


def test_regions_must_sum_to_100(tagger):
    with pytest.raises(ValidationError):
        build(tagger, allocation_regions={"north_america": 40})


def test_price_must_be_positive(tagger):
    with pytest.raises(ValidationError):
        build(tagger, current_price=0)


def test_extra_fields_rejected(tagger):
    with pytest.raises(ValidationError):
        build(tagger, surprise="x")
