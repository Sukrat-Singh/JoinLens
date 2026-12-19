"""Suggest independent formatting differences between exact unmatched keys."""

from collections.abc import Callable

from .core import JoinAnalysis, SideAnalysis


def _leading_zeros(key: str) -> str:
    if key.isascii() and key.isdigit():
        return key.lstrip("0") or "0"
    return ""


_TRANSFORMS = (
    ("trim", str.strip),
    ("casefold", str.casefold),
    ("leading_zeros", _leading_zeros),
)


def _groups(side: SideAnalysis, transform: Callable[[str], str]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for key, _ in side.unmatched:
        normalized = transform(key)
        if normalized:
            groups.setdefault(normalized, []).append(key)
    return groups


def find_candidates(analysis: JoinAnalysis, top: int) -> dict:
    """Count each pair-transform finding before capping examples globally."""
    totals = {}
    ambiguous = {}
    findings = []
    for index, (name, transform) in enumerate(_TRANSFORMS):
        totals[name] = ambiguous[name] = 0
        left = _groups(analysis.left, transform)
        right = _groups(analysis.right, transform)
        for value, left_keys in left.items():
            right_keys = right.get(value)
            if not right_keys:
                continue
            if len(left_keys) > 1 or len(right_keys) > 1:
                ambiguous[name] += 1
            elif left_keys[0] != right_keys[0]:
                totals[name] += 1
                findings.append((left_keys[0], right_keys[0], index))

    findings.sort()
    return {
        "totals": totals,
        "ambiguous_groups": ambiguous,
        "examples": [
            {"left": a, "right": b, "transform": _TRANSFORMS[index][0]}
            for a, b, index in findings[:top]
        ],
    }
