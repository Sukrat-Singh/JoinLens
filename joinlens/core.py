"""Pure join predictions from pre-counted keys."""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class JoinRows:
    """Exact output row counts for the four join types."""

    inner: int
    left: int
    right: int
    full_outer: int


def predict_join_rows(
    left: Mapping[str, int],
    right: Mapping[str, int],
    *,
    left_blanks: int = 0,
    right_blanks: int = 0,
) -> JoinRows:
    """Predict counts without modifying the maps or constructing row pairs.

    Each map contains positive counts of nonempty literal strings. Only ""
    is missing. Its occurrences are counted separately and never match.
    Each side's total is the sum of its frequencies plus its blank count.
    Both blank counts must be nonnegative.
    """
    if left_blanks < 0 or right_blanks < 0:
        raise ValueError("blank counts must be nonnegative")

    inner = 0
    left_only = left_blanks
    for key, left_count in left.items():
        right_count = right.get(key, 0)
        if right_count:
            inner += left_count * right_count
        else:
            left_only += left_count

    right_only = right_blanks
    for key, right_count in right.items():
        if key not in left:
            right_only += right_count

    return JoinRows(
        inner=inner,
        left=inner + left_only,
        right=inner + right_only,
        full_outer=inner + left_only + right_only,
    )
