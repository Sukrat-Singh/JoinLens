"""Formatting suggestions operate only on distinct exact unmatched keys."""

import unittest

from joinlens.core import JoinRows, KeyCounts, analyze_join
from joinlens.diagnostics import find_candidates


ZERO_COUNTS = {"trim": 0, "casefold": 0, "leading_zeros": 0}


class TestCandidates(unittest.TestCase):
    def test_repeated_keys_count_once_and_preserve_exact_analysis(self) -> None:
        left = KeyCounts({"ABC": 2, " A ": 1, "0007": 4, "007": 2}, 1)
        right = KeyCounts({"abc": 3, "A": 1, "7": 1, "007": 2}, 2)
        analysis = analyze_join(left, right)
        result = find_candidates(analysis, 10)
        self.assertEqual(result["totals"], {"trim": 1, "casefold": 1, "leading_zeros": 1})
        self.assertEqual(result["ambiguous_groups"], ZERO_COUNTS)
        self.assertEqual(result["examples"], [
            {"left": " A ", "right": "A", "transform": "trim"},
            {"left": "0007", "right": "7", "transform": "leading_zeros"},
            {"left": "ABC", "right": "abc", "transform": "casefold"},
        ])
        self.assertEqual(analysis.join_rows, JoinRows(4, 12, 11, 19))
        self.assertEqual(analysis, analyze_join(left, right))

    def test_collision_on_either_or_both_sides_suppresses_pairs(self) -> None:
        left = KeyCounts({"001": 1, "01": 1, "abc": 1, " a": 1, "a ": 1})
        right = KeyCounts({"1": 1, "ABC": 1, "Abc": 1, "a": 1, "  a": 1})
        for a, b in ((left, right), (right, left)):
            result = find_candidates(analyze_join(a, b), 10)
            self.assertEqual(result["ambiguous_groups"], {
                "trim": 1, "casefold": 1, "leading_zeros": 1,
            })
            self.assertEqual(result["totals"], ZERO_COUNTS)
            self.assertEqual(result["examples"], [])

    def test_no_shared_group_or_empty_result_or_combined_transforms(self) -> None:
        left = KeyCounts({" ": 1, "  ": 1, "a 01": 1, " A ": 1, "x": 1, "X": 1}, 1)
        right = KeyCounts({"\t": 1, "A 1": 1, "a": 1}, 1)
        result = find_candidates(analyze_join(left, right), 10)
        self.assertEqual(result, {
            "totals": ZERO_COUNTS, "ambiguous_groups": ZERO_COUNTS, "examples": [],
        })

    def test_unicode_casefold_and_whitespace_but_ascii_digits_only(self) -> None:
        left = KeyCounts({"Straße": 1, "\u2003Y": 1, "000": 1, "0７": 1, "0x": 1})
        right = KeyCounts({"STRASSE": 1, "Y": 1, "0": 1, "７": 1, "x": 1})
        result = find_candidates(analyze_join(left, right), 10)
        self.assertEqual(result["examples"], [
            {"left": "000", "right": "0", "transform": "leading_zeros"},
            {"left": "Straße", "right": "STRASSE", "transform": "casefold"},
            {"left": "\u2003Y", "right": "Y", "transform": "trim"},
        ])

    def test_global_cap_after_sorting_by_both_keys_preserves_totals(self) -> None:
        left = KeyCounts({" X ": 1, "02": 20, "03": 1, "003": 1})
        right = KeyCounts({"X": 1, " x ": 1, "2": 1, "3": 1})
        analysis = analyze_join(left, right)
        result = find_candidates(analysis, 1)
        self.assertEqual(result["examples"], [
            {"left": " X ", "right": " x ", "transform": "casefold"},
        ])
        self.assertEqual(result["totals"], {"trim": 1, "casefold": 1, "leading_zeros": 1})
        self.assertEqual(result["ambiguous_groups"]["leading_zeros"], 1)
        self.assertEqual(result, find_candidates(analysis, 1))
