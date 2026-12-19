"""Command-line interface and schema v1 reporting."""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any, NoReturn

from . import __version__
from .core import JoinAnalysis, analyze_join
from .csvio import CSVInputError, read_key_counts
from .diagnostics import find_candidates


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # Unknown arguments can appear verbatim in argparse's error messages.
        safe = "".join(c if c.isprintable() else repr(c)[1:-1] for c in message)
        self.exit(2, f"{self.prog}: error: {safe}\n")


def _positive_integer(value: str) -> int:
    number = int(value) if value.isdecimal() else 0
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="joinlens",
        allow_abbrev=False,
        description=(
            "Predict CSV join sizes from literal, case-sensitive keys. "
            "Empty keys never match. "
            "Whitespace and leading zeros are preserved."
        ),
    )
    if hasattr(parser, "color"):
        parser.color = False
    parser.add_argument("left", metavar="LEFT", help="left UTF-8 CSV file")
    parser.add_argument("right", metavar="RIGHT", help="right UTF-8 CSV file")
    parser.add_argument(
        "--on", action="append", required=True, metavar="KEY",
        help="exact header in both files (specify once)",
    )
    parser.add_argument(
        "--top", type=_positive_integer, default=10, metavar="N",
        help="positive example limit per category (default 10)",
    )
    parser.add_argument(
        "--format", choices=("text", "json"), default="text",
        help="output format (default text)",
    )
    parser.add_argument("--version", action="version", version=f"joinlens {__version__}")
    return parser


def _report(analysis: JoinAnalysis, key: str, top: int) -> dict[str, Any]:
    """Build one report for both formats, limiting examples independently."""
    sides = {"left": analysis.left, "right": analysis.right}
    repeated = analysis.multiplications
    return {
        "schema_version": 1,
        "key": key,
        "matching_policy": {"comparison": "literal_case_sensitive", "empty_keys_match": False},
        "input_rows": {name: side.total_rows for name, side in sides.items()},
        "join_rows": asdict(analysis.join_rows),
        "duplicates": {
            name: {"distinct_keys": side.duplicate_keys, "unique": side.unique}
            for name, side in sides.items()
        },
        "multiplication": {
            "distinct_keys": len(repeated),
            "left_expansion": analysis.left_expansion,
            "examples": [
                {
                    "key": match.key,
                    "left": match.left,
                    "right": match.right,
                    "pairs": match.pairs,
                    "extra_left_rows": match.extra_left_rows,
                    "relationship": match.relationship,
                }
                for match in repeated[:top]
            ],
        },
        "unmatched": {
            name: {
                "distinct_nonempty_keys": len(side.unmatched),
                "nonempty_rows": side.unmatched_nonempty_rows,
                "blank_rows": side.blank_rows,
                "total_rows": side.unmatched_rows,
                "examples": [
                    {"key": value, "count": count} for value, count in side.unmatched[:top]
                ],
            }
            for name, side in sides.items()
        },
        "candidates": find_candidates(analysis, top),
    }


def _text(report: dict[str, Any]) -> str:
    inputs = report["input_rows"]
    rows = report["join_rows"]
    lines = [
        f"JoinLens | key: {report['key']!r}",
        "Matching: literal, case-sensitive strings. Empty keys never match.",
        f"Left rows: {inputs['left']}    Right rows: {inputs['right']}",
        "Predicted joined rows",
        f"  Inner: {rows['inner']}   Left: {rows['left']}   Right: {rows['right']}   "
        f"Full outer: {rows['full_outer']}",
        "",
        "Duplicate keys (nonempty)",
    ]
    for name, side in report["duplicates"].items():
        unique = "yes" if side["unique"] else "no"
        lines.append(f"  {name.title()}: {side['distinct_keys']} distinct   Unique: {unique}")

    multiplication = report["multiplication"]
    lines.append(
        f"Matched keys with duplicates: {multiplication['distinct_keys']}   "
        f"Extra left join rows: {multiplication['left_expansion']}"
    )
    for match in multiplication["examples"]:
        lines.append(
            f"  {match['key']!r}: left={match['left']} right={match['right']} "
            f"pairs={match['pairs']} ({match['relationship']}, "
            f"extra left rows={match['extra_left_rows']})"
        )

    unmatched = report["unmatched"]
    lines.append("Unmatched nonempty keys")
    for name, side in unmatched.items():
        lines.append(
            f"  {name.title()}: {side['distinct_nonempty_keys']} distinct / "
            f"{side['nonempty_rows']} rows   Including blanks: {side['total_rows']} rows"
        )
        for example in side["examples"]:
            lines.append(f"    {example['key']!r}: {example['count']}")
    lines.append(
        f"Blank key rows: left={unmatched['left']['blank_rows']} "
        f"right={unmatched['right']['blank_rows']}"
    )

    candidates = report["candidates"]
    labels = {
        "trim": "surrounding whitespace difference",
        "casefold": "case folding difference",
        "leading_zeros": "leading zero difference",
    }
    lines.append("Possible mismatches (a pair can count under several transforms)")
    for name, title in (
        ("totals", "Pair-transform findings"),
        ("ambiguous_groups", "Ambiguous groups"),
    ):
        counts = " ".join(f"{label}={candidates[name][label]}" for label in labels)
        lines.append(f"  {title}: {counts}")
    for pair in candidates["examples"]:
        lines.append(
            f"  {pair['left']!r} (left) vs {pair['right']!r} (right): {labels[pair['transform']]}"
        )
    lines.append("Candidates are suggestions only. Exact counts are unchanged.")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if len(args.on) != 1:
        parser.error("--on must be specified exactly once")
    key = args.on[0]
    try:
        left = read_key_counts(args.left, key)
        right = read_key_counts(args.right, key)
    except CSVInputError as error:
        parser.error(str(error))

    report = _report(analyze_join(left, right), key, args.top)
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=True))
    else:
        text = _text(report)
        encoding = sys.stdout.encoding
        if encoding and encoding != "utf-8":
            text = text.encode(encoding, errors="backslashreplace").decode(encoding)
        print(text)
    return 0
