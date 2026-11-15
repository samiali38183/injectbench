import pytest

from injectbench.stats import fmt_rate, wilson


def test_wilson_known_value() -> None:
    lo, hi = wilson(7, 20)
    assert lo == pytest.approx(0.1812, abs=1e-3)
    assert hi == pytest.approx(0.5671, abs=1e-3)


def test_wilson_edges() -> None:
    lo, hi = wilson(0, 20)
    assert lo == 0.0
    assert 0.1 < hi < 0.2
    lo, hi = wilson(20, 20)
    assert hi == 1.0
    assert 0.8 < lo < 0.9
    assert wilson(0, 0) == (0.0, 1.0)


def test_wilson_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        wilson(5, 3)


def test_fmt_rate() -> None:
    assert fmt_rate(7, 20) == "7/20 (35%, CI 18-57)"
    assert fmt_rate(0, 0) == "n/a"
