"""Shared helpers: load agent modules by file path (each agent folder has its own agent.py)."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
DATASETS = Path(__file__).parent / "datasets"
_SHARED = ("agent", "templates", "src", "judge", "observability")


def load_agent_module(folder: str, filename: str = "agent.py", name: str | None = None):
    mod_name = name or f"{folder}_{filename[:-3]}"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    saved_path = list(sys.path)
    saved_mods = {k: sys.modules.pop(k) for k in _SHARED if k in sys.modules}
    sys.path.insert(0, str(BACKEND / folder))
    sys.path.insert(1, str(BACKEND / "database"))  # provides `src.schemas`
    try:
        spec = importlib.util.spec_from_file_location(mod_name, BACKEND / folder / filename)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        for k in _SHARED:
            sys.modules.pop(k, None)
        sys.modules.update(saved_mods)


def read_jsonl(name: str):
    with open(DATASETS / name) as f:
        return [json.loads(line) for line in f if line.strip()]


@pytest.fixture(scope="session")
def tagger():
    return load_agent_module("tagger")


@pytest.fixture(scope="session")
def retirement():
    return load_agent_module("retirement")


@pytest.fixture(scope="session")
def reporter():
    return load_agent_module("reporter")
