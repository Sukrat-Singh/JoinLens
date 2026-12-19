"""Synthetic cardinality examples and an independent row-by-row reference."""

import unittest
from collections import Counter
from random import Random

from joinlens.core import JoinRows, KeyCounts, MatchedKey, analyze_join, predict_join_rows


PRD_CASES = [
    (["A", "B"], ["A", "B"], JoinRows(2, 2, 2, 2)),
    (["A", "A", "B", "C"], ["A", "A", "A", "B", "D"], JoinRows(7, 8, 8, 9)),
    (["A", "B"], ["C", "D"], JoinRows(0, 2, 2, 4)),
    ([], ["A", "A"], JoinRows(0, 0, 2, 2)),
    (["", "A"], ["", "A"], JoinRows(1, 2, 2, 3)),
    (["001", "001", "002", "003"], ["001", "001", "2", "004"], JoinRows(4, 6, 6, 8)),
    (["A"] * 100, ["A"] * 100, JoinRows(10_000, 10_000, 10_000, 10_000)),
]


def _enumerate_joins(left: list[str], right: list[str]) -> JoinRows:
    """Count matches by row position, independently of key frequencies."""
    matched_left = set()
    matched_right = set()
    pairs = 0
    for i, left_key in enumerate(left):
        for j, right_key in enumerate(right):
            if left_key != "" and left_key == right_key:
                pairs += 1
                matched_left.add(i)
                matched_right.add(j)

    left_only = len(left) - len(matched_left)
    right_only = len(right) - len(matched_right)
    return JoinRows(pairs, pairs + left_only, pairs + right_only, pairs + left_only + right_only)


def _predict(left: list[str], right: list[str]) -> JoinRows:
    left_counts = Counter(left)
    right_counts = Counter(right)
    left_blanks = left_counts.pop("", 0)
    right_blanks = right_counts.pop("", 0)
    return predict_join_rows(
        dict(left_counts), dict(right_counts),
        left_blanks=left_blanks, right_blanks=right_blanks,
    )


class TestJoinRows(unittest.TestCase):
    def test_reference_against_prd(self) -> None:
        for left, right, expected in PRD_CASES:
            self.assertEqual(_enumerate_joins(left, right), expected, (left, right))

    def test_prd_examples(self) -> None:
        for left, right, expected in PRD_CASES:
            self.assertEqual(_predict(left, right), expected, (left, right))

    def test_empty_and_asymmetric_inputs(self) -> None:
        cases = [
            ([], [], JoinRows(0, 0, 0, 0)),
            (["A", "A"], [], JoinRows(0, 2, 0, 2)),
            (["", ""], [""], JoinRows(0, 2, 1, 3)),
            (["A"], ["A"] * 3, JoinRows(3, 3, 3, 3)),
            (["A"] * 3, ["A"], JoinRows(3, 3, 3, 3)),
            (["A", "A", "B", "B"], ["A", "C"], JoinRows(2, 4, 3, 5)),
            (["A", "C"], ["A", "A", "B", "B"], JoinRows(2, 3, 4, 5)),
        ]
        for left, right, expected in cases:
            self.assertEqual(_predict(left, right), expected, (left, right))

    def test_duplicates_with_unmatched_and_blank_rows(self) -> None:
        rows = predict_join_rows(
            {"A": 2, "B": 3},
            {"A": 4, "C": 1},
            left_blanks=2,
            right_blanks=1,
        )
        self.assertEqual(rows, JoinRows(8, 13, 10, 15))

    def test_negative_blank_counts(self) -> None:
        with self.assertRaises(ValueError):
            predict_join_rows({}, {}, left_blanks=-1)
        with self.assertRaises(ValueError):
            predict_join_rows({}, {}, right_blanks=-1)

    def test_literal_keys(self) -> None:
        literals = [" ", "NA", "NULL", "None", "é"]
        self.assertEqual(_predict(literals, literals), JoinRows(5, 5, 5, 5))
        for left, right in [("ABC", "abc"), (" A ", "A"), ("é", "e\u0301"), ("001", "1")]:
            self.assertEqual(_predict([left], [right]), JoinRows(0, 1, 1, 2), (left, right))

    def test_exact_large_integers_and_unchanged_inputs(self) -> None:
        count = 2**64 + 1
        left = {"A": count, "B": 2}
        right = {"A": 3, "C": 1}
        original = left.copy(), right.copy()
        result = predict_join_rows(left, right)
        self.assertEqual((left, right), original)
        pairs = 3 * count
        self.assertEqual(result, JoinRows(pairs, pairs + 2, pairs + 1, pairs + 3))
        for value in (result.inner, result.left, result.right, result.full_outer):
            self.assertIs(type(value), int)

    def test_seeded_small_joins(self) -> None:
        rng = Random(42)
        keys = ["", " ", "A", "a", " A", "1", "01", "NULL", "é", "e\u0301"]
        for trial in range(500):
            left = rng.choices(keys, k=rng.randrange(9))
            right = rng.choices(keys, k=rng.randrange(9))
            context = trial, left, right
            rows = _predict(left, right)
            self.assertEqual(rows, _enumerate_joins(left, right), context)
            self.assertGreaterEqual(rows.left, len(left), context)
            self.assertGreaterEqual(rows.right, len(right), context)
            self.assertGreaterEqual(rows.full_outer, max(rows.left, rows.right), context)
            self.assertEqual(rows.full_outer, rows.left + rows.right - rows.inner, context)
            swapped = JoinRows(rows.inner, rows.right, rows.left, rows.full_outer)
            self.assertEqual(_predict(right, left), swapped, context)
            self.assertEqual(_predict(left[::-1], right[::-1]), rows, context)


class TestJoinAnalysis(unittest.TestCase):
    def test_all_relationships_ranked_by_pairs_then_literal_key(self) -> None:
        left = KeyCounts({"B": 3, "A": 1, "D": 1, "C": 2})
        right = KeyCounts({"A": 3, "B": 1, "C": 2, "D": 1})
        analysis = analyze_join(left, right)
        self.assertEqual(analysis.join_rows, JoinRows(11, 11, 11, 11))
        self.assertEqual(
            analysis.matches,
            (
                MatchedKey("C", 2, 2),
                MatchedKey("A", 1, 3),
                MatchedKey("B", 3, 1),
                MatchedKey("D", 1, 1),
            ),
        )
        self.assertEqual(
            [(m.relationship, m.pairs, m.extra_left_rows) for m in analysis.matches],
            [("N:M", 4, 2), ("1:N", 3, 2), ("N:1", 3, 0), ("1:1", 1, 0)],
        )
        self.assertEqual(analysis.multiplications, analysis.matches[:3])
        self.assertEqual(analysis.left_expansion, 4)
        for side in (analysis.left, analysis.right):
            self.assertEqual(side.duplicate_keys, 2)
            self.assertFalse(side.unique)
            self.assertEqual(side.unmatched_rows, 0)

    def test_unmatched_duplicates_affect_uniqueness_and_coverage(self) -> None:
        left = KeyCounts({"b": 2, "a": 2, "c": 3, "x": 1}, blank_rows=2)
        right = KeyCounts({"x": 1, "d": 1}, blank_rows=3)
        analysis = analyze_join(left, right)
        self.assertEqual(analysis.left.unmatched, (("c", 3), ("a", 2), ("b", 2)))
        self.assertEqual(analysis.left.duplicate_keys, 3)
        self.assertFalse(analysis.left.unique)
        self.assertEqual(analysis.left.unmatched_nonempty_rows, 7)
        self.assertEqual(analysis.left.unmatched_rows, 9)
        self.assertEqual(analysis.right.unmatched, (("d", 1),))
        self.assertTrue(analysis.right.unique)
        self.assertEqual(analysis.right.unmatched_nonempty_rows, 1)
        self.assertEqual(analysis.right.unmatched_rows, 4)
        self.assertEqual(analysis.multiplications, ())
        self.assertEqual(analysis.left_expansion, 0)
        self.assertEqual(analysis.join_rows, JoinRows(1, 10, 5, 14))
        self.assertEqual(analyze_join(right, left).right, analysis.left)

    def test_no_matches_including_blank_only_and_empty(self) -> None:
        for left in (KeyCounts({}), KeyCounts({}, 3), KeyCounts({"A": 2}, 1)):
            right = KeyCounts({"a": 2}, 2)
            analysis = analyze_join(left, right)
            self.assertEqual(analysis.matches, ())
            self.assertEqual(analysis.left_expansion, 0)
            self.assertEqual(analysis.left.unmatched_rows, left.total_rows)
            self.assertEqual(analysis.right.unmatched_rows, right.total_rows)
            self.assertEqual(analysis.right.duplicate_keys, 1)

    def test_coverage_counts_source_occurrences_once(self) -> None:
        left = {"A": 2, "B": 3}
        right = {"A": 4, "C": 1}
        original = left.copy(), right.copy()
        analysis = analyze_join(KeyCounts(left, 2), KeyCounts(right, 1))
        self.assertEqual((left, right), original)
        self.assertEqual(analysis.join_rows, JoinRows(8, 13, 10, 15))
        self.assertEqual(analysis.left_expansion, 6)
        self.assertEqual(analysis.left.total_rows, 7)
        self.assertEqual(analysis.right.total_rows, 6)
        self.assertEqual(analysis.left.unmatched_rows, 5)
        self.assertEqual(analysis.right.unmatched_rows, 2)
        self.assertEqual(
            sum(m.left for m in analysis.matches) + analysis.left.unmatched_rows,
            analysis.left.total_rows,
        )
        self.assertEqual(
            sum(m.right for m in analysis.matches) + analysis.right.unmatched_rows,
            analysis.right.total_rows,
        )
