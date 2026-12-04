"""Agreement between two judges' verdicts on the same hints."""

from collections import Counter
from collections.abc import Hashable, Sequence


def cohen_kappa(a: Sequence[Hashable], b: Sequence[Hashable]) -> float | None:
    """Chance-corrected agreement; None when undefined (no items or one shared label)."""
    if len(a) != len(b):
        raise ValueError("Both raters must label the same items")
    n = len(a)
    if n == 0:
        return None
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    count_a, count_b = Counter(a), Counter(b)
    expected = sum(count_a[label] * count_b[label] for label in count_a) / (n * n)
    if expected == 1.0:
        return None
    return (observed - expected) / (1 - expected)


def agreement(a: Sequence[Hashable], b: Sequence[Hashable]) -> dict:
    n = len(a)
    kappa = cohen_kappa(a, b)
    return {
        "n": n,
        "percent_agreement": round(sum(x == y for x, y in zip(a, b, strict=True)) / n, 4)
        if n
        else None,
        "cohen_kappa": None if kappa is None else round(kappa, 4),
    }
