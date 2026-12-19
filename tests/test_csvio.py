"""Synthetic CSV inputs, failure messages, and end-to-end frequency analysis."""

import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from joinlens.core import JoinRows, KeyCounts, MatchedKey, analyze_join
from joinlens.csvio import CSVInputError, read_key_counts


class TestCSVInput(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "input.csv"

    def read_fixture(self, data: bytes, key: str = "id") -> KeyCounts:
        self.path.write_bytes(data)
        try:
            return read_key_counts(self.path, key)
        finally:
            self.assertEqual(self.path.read_bytes(), data)

    def test_bom_quotes_unicode_and_embedded_newlines(self) -> None:
        data = (
            '\ufeffnote,id\r\n'
            '"a,b","A, ""B"""\r\n'
            'other,"one\r\n\r\ntwo"\r\n'
            '"line\nbreak",東京\r\n'
            'more,東京'
        )
        counts = self.read_fixture(data.encode("utf-8"))
        self.assertEqual(counts.frequencies, {'A, "B"': 1, "one\r\n\r\ntwo": 1, "東京": 2})
        self.assertEqual(counts.total_rows, 4)

    def test_literal_keys_and_only_completely_empty_records_skipped(self) -> None:
        counts = self.read_fixture(b'\n\nid\n\n""\n \n A \n001\n1\nNA\nNULL\nNone\n\x1b\n')
        self.assertEqual(counts.blank_rows, 1)
        self.assertEqual(counts.total_rows, 9)
        self.assertEqual(
            counts.frequencies,
            dict.fromkeys([" ", " A ", "001", "1", "NA", "NULL", "None", "\x1b"], 1),
        )
        self.assertEqual(self.read_fixture(b"id,other\n,\n,abc\n\n"), KeyCounts({}, 2))

    def test_header_only_and_blank_only(self) -> None:
        empty = self.read_fixture(b"id,note\n\n")
        blanks = self.read_fixture(b'id\n""\n""\n')
        self.assertEqual(empty, KeyCounts({}))
        self.assertEqual(analyze_join(empty, empty).join_rows, JoinRows(0, 0, 0, 0))
        self.assertEqual(analyze_join(empty, blanks).join_rows, JoinRows(0, 0, 2, 2))
        self.assertEqual(analyze_join(blanks, empty).join_rows, JoinRows(0, 2, 0, 2))
        self.assertEqual(analyze_join(blanks, blanks).join_rows, JoinRows(0, 2, 2, 4))

    def test_invalid_files_identify_path_reason_and_available_line(self) -> None:
        cases = [
            (b"", "missing CSV header"),
            (b"\n\r\n", "missing CSV header"),
            (b"id,,note\n", "line 1: empty header"),
            (b"\nid,note,note\n", "line 2: duplicate header"),
            (b"ID,note\n", "line 1: missing key column 'id'"),
            (b"id ,note\n", "line 1: missing key column 'id'"),
            (b'id,note\n"a\nb",x\nSECRET\n', "line 4: expected 2 fields, found 1"),
            (b"id\n\nSECRET,extra\n", "line 3: expected 1 fields, found 2"),
            (b'id\n"SECRET"x\n', "line 2: invalid CSV"),
            (b'id\n"SECRET\n', "line 2: invalid CSV"),
            (b"id\nSECRET\xff\n", "invalid UTF-8"),
        ]
        for data, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaises(CSVInputError) as failure:
                    self.read_fixture(data)
                message = str(failure.exception)
                self.assertIn(self.path.name, message)
                self.assertIn(reason, message)
                self.assertNotIn("SECRET", message)

    def test_field_limit_counts_characters_in_every_column(self) -> None:
        limit = csv.field_size_limit()
        field = "é" * limit
        for key in ("id", "note"):
            with self.subTest(key=key):
                data = f"id,note\n001,{field}".encode("utf-8")
                expected = "001" if key == "id" else field
                self.assertEqual(self.read_fixture(data, key), KeyCounts({expected: 1}))
                with self.assertRaisesRegex(CSVInputError, f"{limit} characters"):
                    self.read_fixture(data + b"x", key)
                self.assertEqual(csv.field_size_limit(), limit)

    def test_unreadable_paths(self) -> None:
        for path in (self.path, self.path.parent):
            with self.assertRaises(CSVInputError) as failure:
                read_key_counts(str(path), "id")
            self.assertIn(path.name, str(failure.exception))
            self.assertIn("cannot read file", str(failure.exception))
        self.assertFalse(self.path.exists())

    def test_control_characters_escaped_in_errors(self) -> None:
        self.path = self.path.with_name("bad\nname.csv")
        with self.assertRaises(CSVInputError) as failure:
            self.read_fixture(b"id\n", key="missing\x1b")
        message = str(failure.exception)
        self.assertIn(r"bad\nname", message)
        self.assertIn(r"missing\x1b", message)
        self.assertTrue(message.isprintable())


class TestDemo(unittest.TestCase):
    def test_customer_id_fixture(self) -> None:
        examples = Path(__file__).resolve().parents[1] / "examples"
        orders = examples / "orders.csv"
        customers = examples / "customers.csv"
        original = orders.read_bytes(), customers.read_bytes()
        left = read_key_counts(orders, "customer_id")
        right = read_key_counts(customers, "customer_id")
        result = analyze_join(left, right)
        self.assertEqual((orders.read_bytes(), customers.read_bytes()), original)
        self.assertEqual(result.join_rows, JoinRows(4, 6, 6, 8))
        self.assertEqual(result.multiplications, (MatchedKey("001", 2, 2),))
        self.assertEqual(result.left_expansion, 2)
        self.assertEqual(result.left.unmatched, (("002", 1), ("003", 1)))
        self.assertEqual(result.right.unmatched, (("004", 1), ("2", 1)))
        for side in (result.left, result.right):
            self.assertEqual(side.total_rows, 4)
            self.assertEqual(side.duplicate_keys, 1)
            self.assertEqual(side.blank_rows, 0)
            self.assertEqual(side.unmatched_nonempty_rows, 2)
