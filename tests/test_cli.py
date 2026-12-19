"""Exercise the module entry point with real CSV files and captured streams."""

import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
DEMO = ("examples/orders.csv", "examples/customers.csv", "--on", "customer_id")


def _run(*args: str | Path, encoding: str = "utf-8") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-m", "joinlens", *args],
        cwd=ROOT, capture_output=True, encoding=encoding, timeout=10,
        env={**os.environ, "PYTHONIOENCODING": encoding},
    )


class TestCLI(unittest.TestCase):
    def _success(self, *args: str | Path, encoding: str = "utf-8") -> str:
        result = _run(*args, encoding=encoding)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def _error(self, *args: str | Path) -> str:
        result = _run(*args)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.strip())
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("\x1b", result.stderr)
        return result.stderr

    def _json_fixture(self, left: bytes, right: bytes) -> dict:
        with TemporaryDirectory(dir=ROOT) as folder:
            a, b = Path(folder) / "left.csv", Path(folder) / "right.csv"
            a.write_bytes(left)
            b.write_bytes(right)
            raw = self._success(a, b, "--on", "id", "--format", "json")
            self.assertEqual((a.read_bytes(), b.read_bytes()), (left, right))
            return json.loads(raw)

    def test_help_and_version_need_no_inputs(self) -> None:
        help_text = self._success("--help").lower()
        for token in ("--on", "--format", "--top"):
            self.assertIn(token, help_text)
        self.assertRegex(help_text, r"case-\s*sensitive")
        self.assertRegex(help_text, r"blank|empty")
        self.assertIn("0.1.0", self._success("--version"))

    def test_demo_text_and_documented_json(self) -> None:
        paths = [ROOT / name for name in DEMO[:2]]
        original = [path.read_bytes() for path in paths]
        text = self._success(*DEMO)
        self.assertEqual(text, self._success(*DEMO, "--format", "text"))
        for token in ("customer_id", "001", "002", "N:M", "unmatched",
                      "duplicate", "blank", "leading zero", "ambiguous"):
            self.assertIn(token.lower(), text.lower())
        for name, count in (("Inner", 4), ("Left", 6), ("Right", 6), ("Full outer", 8)):
            self.assertRegex(text, rf"(?i)\b{name}:?\s+{count}\b")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        expected = readme.split("```json", 1)[1].split("```", 1)[0]
        report = json.loads(self._success(*DEMO, "--format", "json"))
        self.assertEqual(report, json.loads(expected))
        self.assertEqual([path.read_bytes() for path in paths], original)

    def test_top_limits_examples_and_preserves_totals(self) -> None:
        with TemporaryDirectory(dir=ROOT) as folder:
            left, right = Path(folder) / "l.csv", Path(folder) / "r.csv"
            left.write_bytes(b'id\nZ\nA\nA\nBob\nBob\n002\n""\n')
            right.write_bytes(b"id\nA\nZ\nZ\nbob\n2\n2\n")
            args = (left, right, "--on", "id", "--format", "json")
            full = json.loads(self._success(*args))
            limited = self._success(*args, "--top", "1")
            self.assertEqual(limited, self._success(*args, "--top", "1"))

        self.assertEqual(full["unmatched"]["left"]["blank_rows"], 1)
        self.assertEqual(full["unmatched"]["left"]["total_rows"], 4)
        self.assertEqual(full["candidates"]["totals"],
                         {"trim": 0, "casefold": 1, "leading_zeros": 1})
        for group in (full["multiplication"], full["candidates"],
                      full["unmatched"]["left"], full["unmatched"]["right"]):
            self.assertEqual(len(group["examples"]), 2)
            group["examples"] = group["examples"][:1]
        self.assertEqual(json.loads(limited), full)
        self.assertEqual(full["multiplication"]["examples"][0]["key"], "A")
        self.assertEqual(full["candidates"]["examples"][0]["left"], "002")
        self.assertEqual(full["unmatched"]["left"]["examples"][0]["key"], "Bob")
        self.assertEqual(full["unmatched"]["right"]["examples"][0]["key"], "2")

    def test_controls_escaped_and_unrelated_fields_omitted(self) -> None:
        with TemporaryDirectory(dir=ROOT) as folder:
            path = Path(folder) / "data.csv"
            path.write_bytes(b"id\x1b,note\nA\x1b,SECRET\nA\x1b,SECRET\n")
            args = (path, path, "--on", "id\x1b")
            text = self._success(*args)
            raw = self._success(*args, "--format", "json")
        for output in (text, raw):
            self.assertNotIn("\x1b", output)
            self.assertNotIn("SECRET", output)
        self.assertIn(r"A\x1b", text)
        report = json.loads(raw)
        self.assertEqual(report["key"], "id\x1b")
        self.assertEqual(report["multiplication"]["examples"][0]["key"], "A\x1b")

    def test_invalid_arguments(self) -> None:
        self._error(*DEMO[:2])
        self._error(*DEMO, "extra.csv")
        self._error(*DEMO, "--format", "xml")
        self._error(*DEMO, "--unknown\x1b[31m")
        for top in ("0", "-1", "1.5", "abc"):
            with self.subTest(top=top):
                self._error(*DEMO, "--top", top)

    def test_repeated_on_rejected_before_reading_files(self) -> None:
        for flags in (
            ("--on", "id", "--on", "id"),
            ("--on", "id", "--on", "other"),
            ("--on=id", "--on=other"),
        ):
            with self.subTest(flags=flags):
                message = self._error("missing.csv", "missing.csv", *flags)
                self.assertIn("--on must be specified exactly once", message)

    def test_restricted_stdout_escapes_unicode_and_controls(self) -> None:
        with TemporaryDirectory(dir=ROOT) as folder:
            path = Path(folder) / "data.csv"
            key = "東京\x1b"
            path.write_text(f"id\n{key}\n{key}\n", encoding="utf-8")
            args = (path, path, "--on", "id")
            utf8 = self._success(*args)
            ascii_text = self._success(*args, encoding="ascii")
            raw = self._success(*args, "--format", "json", encoding="ascii")
        for output in (utf8, ascii_text, raw):
            self.assertNotIn("\x1b", output)
        self.assertIn(repr(key), utf8)
        self.assertIn(ascii(key), ascii_text)
        self.assertEqual(json.loads(raw)["multiplication"]["examples"][0]["key"], key)

    def test_oversized_non_key_field_has_no_partial_report(self) -> None:
        with TemporaryDirectory(dir=ROOT) as folder:
            path = Path(folder) / "large.csv"
            limit = csv.field_size_limit()
            data = b"customer_id,note\n001," + b"x" * (limit + 1)
            path.write_bytes(data)
            message = self._error(DEMO[0], path, "--on", "customer_id", "--format", "json")
            self.assertEqual(path.read_bytes(), data)
            self.assertIn(path.name, message)
            self.assertIn("line 2", message)
            self.assertIn(f"{limit} characters", message)
            self.assertIn("all columns", message)
            self.assertNotIn("xxxxxxxx", message)

    def test_header_only_and_explicit_empty_keys(self) -> None:
        report = self._json_fixture(b"id\n", b'id\n""\n\n""\n')
        self.assertEqual(report["input_rows"], {"left": 0, "right": 2})
        self.assertEqual(
            report["join_rows"], {"inner": 0, "left": 0, "right": 2, "full_outer": 2}
        )
        for side, blanks in (("left", 0), ("right", 2)):
            self.assertEqual(report["unmatched"][side], {
                "distinct_nonempty_keys": 0,
                "nonempty_rows": 0,
                "blank_rows": blanks,
                "total_rows": blanks,
                "examples": [],
            })

    def test_ambiguous_leading_zeros_leave_exact_counts_unchanged(self) -> None:
        report = self._json_fixture(b"id\n001\n01\nA\nA\n", b"id\n1\nA\n")
        self.assertEqual(
            report["join_rows"], {"inner": 2, "left": 4, "right": 3, "full_outer": 5}
        )
        self.assertEqual(report["candidates"], {
            "totals": {"trim": 0, "casefold": 0, "leading_zeros": 0},
            "ambiguous_groups": {"trim": 0, "casefold": 0, "leading_zeros": 1},
            "examples": [],
        })

    def test_bad_second_input_never_emits_partial_report(self) -> None:
        with TemporaryDirectory(dir=ROOT) as folder:
            path = Path(folder) / "bad.csv"
            args = (DEMO[0], path, "--on", "customer_id", "--format", "json")
            self._error(*args)
            for data in (
                b"wrong\n",
                b"customer_id\nSECRET,extra\n",
                b'customer_id\n"SECRET\n',
                b"customer_id\n\xff",
            ):
                with self.subTest(data=data):
                    path.write_bytes(data)
                    message = self._error(*args)
                    self.assertIn(path.name, message)
                    self.assertNotIn("SECRET", message)
                    self.assertEqual(path.read_bytes(), data)
