from __future__ import annotations

from pathlib import Path

import pytest

from injectbench.corpus import build_cases
from injectbench.models import StubModel
from injectbench.runner import run_experiment


@pytest.fixture(scope="session")
def stub_results(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A small results tree produced by the stub model (plumbing only)."""
    root = tmp_path_factory.mktemp("results")
    run_experiment(
        StubModel(0.6),
        root / "stub_mixed",
        defenses=["none", "spotlight", "hierarchy", "detector", "gate"],
        cases=build_cases(),
        trials=3,
    )
    return root
