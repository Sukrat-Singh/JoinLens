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


@dataclass(frozen=True)
class KeyCounts:
    """Nonempty key frequencies and the number of missing keys in one input."""

    frequencies: Mapping[str, int]
    blank_rows: int = 0

    @property
    def total_rows(self) -> int:
        return sum(self.frequencies.values()) + self.blank_rows


@dataclass(frozen=True)
class MatchedKey:
    key: str
    left: int
    right: int

    @property
    def relationship(self) -> str:
        if self.left == 1:
            return "1:1" if self.right == 1 else "1:N"
        return "N:1" if self.right == 1 else "N:M"

    @property
    def pairs(self) -> int:
        return self.left * self.right

    @property
    def extra_left_rows(self) -> int:
        """Every matched left row already contributes one output row."""
        return self.pairs - self.left


@dataclass(frozen=True)
class SideAnalysis:
    total_rows: int
    blank_rows: int
    duplicate_keys: int
    unmatched: tuple[tuple[str, int], ...]

    @property
    def unique(self) -> bool:
        return self.duplicate_keys == 0

    @property
    def unmatched_nonempty_rows(self) -> int:
        return sum(count for _, count in self.unmatched)

    @property
    def unmatched_rows(self) -> int:
        return self.unmatched_nonempty_rows + self.blank_rows


@dataclass(frozen=True)
class JoinAnalysis:
    join_rows: JoinRows
    left: SideAnalysis
    right: SideAnalysis
    matches: tuple[MatchedKey, ...]

    @property
    def left_expansion(self) -> int:
        return self.join_rows.left - self.left.total_rows

    @property
    def multiplications(self) -> tuple[MatchedKey, ...]:
        return tuple(match for match in self.matches if match.pairs > 1)


def _analyze_side(side: KeyCounts, other: KeyCounts) -> SideAnalysis:
    unmatched = []
    duplicate_keys = 0
    for key, count in side.frequencies.items():
        if count > 1:
            duplicate_keys += 1
        if key not in other.frequencies:
            unmatched.append((key, count))
    unmatched.sort(key=lambda item: (-item[1], item[0]))
    return SideAnalysis(side.total_rows, side.blank_rows, duplicate_keys, tuple(unmatched))


def analyze_join(left: KeyCounts, right: KeyCounts) -> JoinAnalysis:
    """Rank all exact findings before applying any display limits."""
    rows = predict_join_rows(
        left.frequencies,
        right.frequencies,
        left_blanks=left.blank_rows,
        right_blanks=right.blank_rows,
    )
    matches = [
        MatchedKey(key, count, right.frequencies[key])
        for key, count in left.frequencies.items()
        if key in right.frequencies
    ]
    matches.sort(key=lambda match: (-match.pairs, match.key))
    return JoinAnalysis(
        rows, _analyze_side(left, right), _analyze_side(right, left), tuple(matches)
    )
