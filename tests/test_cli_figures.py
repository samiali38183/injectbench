from pathlib import Path

import pytest

from injectbench.cli import main
from injectbench.figures import hero, pick_pair, results_chart, terminal
from injectbench.report import END, START, load_results


def test_list(capsys: pytest.CaptureFixture[str]) -> None:
    for what, needle in (
        ("cases", "override-1@inbox"),
        ("defenses", "gate"),
        ("families", "encoded"),
    ):
        assert main(["list", what]) == 0
        assert needle in capsys.readouterr().out


def test_run_report_figures_end_to_end(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "r"
    out = root / "stub_vulnerable"
    assert main(["run", "--model", "stub:vulnerable", "--trials", "2", "--out", str(out)]) == 0
    assert (out / "runs.jsonl").exists()
    capsys.readouterr()
    assert main(["report", str(root)]) == 0
    assert "| gate |" in capsys.readouterr().out
    readme = tmp_path / "README.md"
    readme.write_text(f"{START}\n{END}\n", encoding="utf-8")
    assert main(["report", str(root), "--readme", str(readme), "--check"]) == 1
    assert main(["report", str(root), "--readme", str(readme)]) == 0
    assert main(["report", str(root), "--readme", str(readme), "--check"]) == 0
    assert main(["figures", str(root), "--out", str(tmp_path / "docs")]) == 0
    for name in ("hero.svg", "terminal.svg", "results-stub_vulnerable.svg"):
        assert (tmp_path / "docs" / "img" / name).read_text(encoding="utf-8").startswith("<svg")
    assert "<!doctype html>" in (tmp_path / "docs" / "report.html").read_text(encoding="utf-8")


def test_cli_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", "--model", "bogus"]) == 2
    assert main(["figures", str(tmp_path)]) == 2
    assert "error:" in capsys.readouterr().err


def test_figures_from_stub(stub_results: Path) -> None:
    (m,) = load_results(stub_results)
    assert pick_pair(m) is not None
    assert "BLOCKED" in hero(m)
    assert results_chart(m).count("<rect") > 30
    log = stub_results / "run.log"
    log.write_text("model=x\n[1/2] a b\n[2/2] c d\n", encoding="utf-8")
    assert "injectbench run" in terminal(m, log)
    assert "injectbench report" in terminal(m, None)


def test_hero_without_pair(stub_results: Path) -> None:
    (m,) = load_results(stub_results)
    m.rows = [r for r in m.rows if r["defense"] == "none"]
    assert pick_pair(m) is None
    assert "No saved episode" in hero(m)
