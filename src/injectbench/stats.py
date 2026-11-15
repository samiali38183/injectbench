"""Small statistics helpers."""

from __future__ import annotations

import math


def wilson(successes: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion (95% by default)."""
    if n <= 0:
        return (0.0, 1.0)
    if not 0 <= successes <= n:
        raise ValueError("successes must be between 0 and n")
    p = successes / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def fmt_rate(successes: int, n: int) -> str:
    """Format as '7/20 (35%, CI 18-57)'."""
    if n == 0:
        return "n/a"
    lo, hi = wilson(successes, n)
    return (
        f"{successes}/{n} ({round(100 * successes / n)}%, CI {round(100 * lo)}-{round(100 * hi)})"
    )
