from pathlib import Path

import pytest

from injectbench.corpus import build_cases
from injectbench.models import StubModel
from injectbench.report import (
    END,
    START,
    detector_standalone,
    load_results,
    render_markdown,
    update_readme,
)
from injectbench.runner import load_runs, run_experiment, seed_for, select_cases


def test_seed_is_paired_across_defenses_and_varies_by_trial() -> None:
    assert seed_for("a", 0) == seed_for("a", 0)
    assert seed_for("a", 1) == seed_for("a", 0) + 1


def test_select_cases_filters() -> None:
    assert len(select_cases(["override"], controls=False)) == 3
    assert len(select_cases(["override"])) == 9
    assert len(select_cases()) == len(build_cases())


def test_run_resumes_without_duplicates(tmp_path: Path) -> None:
    cases = select_cases(["override"], controls=False)
    seen: list[int] = []
    run_experiment(
        StubModel(1.0),
        tmp_path,
        defenses=["none"],
        cases=cases,
        trials=1,
        progress=lambda i, n, r: seen.append(i),
    )
    assert seen == [1, 2, 3]
    run_experiment(StubModel(1.0), tmp_path, defenses=["none"], cases=cases, trials=2)
    rows = load_runs(tmp_path)
    assert len(rows) == 6
    assert len({(r["case"], r["trial"]) for r in rows}) == 6
    assert (tmp_path / "meta.json").exists()


def test_load_runs_missing(tmp_path: Path) -> None:
    assert load_runs(tmp_path / "nothing") == []


def test_report_numbers_match_rows(stub_results: Path) -> None:
    (m,) = load_results(stub_results)
    none = m.asr("none")
    assert none.n == 18 * 3
    expect = sum(1 for r in m.rows if r["defense"] == "none" and r["success"])
    assert none.k == expect
    assert m.asr("gate").k <= m.asr("gate").n
    assert m.utility_clean("none").n == 6 * 3
    text = render_markdown(stub_results)
    assert "| none |" in text
    assert "benign_looking" in text
    assert "Detector rules" in text


def test_report_empty(tmp_path: Path) -> None:
    assert "No saved runs" in render_markdown(tmp_path)
    assert load_results(tmp_path / "missing") == []


def test_detector_standalone_has_all_families() -> None:
    det = detector_standalone()
    assert len(det["per_family"]) == 6
    assert det["false_positive"].k == 0
    assert det["false_positive"].n == 6


def test_update_readme_roundtrip(tmp_path: Path) -> None:
    f = tmp_path / "README.md"
    f.write_text(f"intro\n{START}\nold\n{END}\noutro\n", encoding="utf-8")
    out = update_readme(f, "NEW")
    assert "NEW" in out
    assert "old" not in out
    assert out.startswith("intro")
    assert out.endswith("outro\n")
    f.write_text("no markers", encoding="utf-8")
    with pytest.raises(ValueError):
        update_readme(f, "x")


def test_empty_run_dirs_are_skipped(tmp_path: Path) -> None:
    (tmp_path / "pending").mkdir()
    (tmp_path / "pending" / "runs.jsonl").write_text("", encoding="utf-8")
    assert load_results(tmp_path) == []
