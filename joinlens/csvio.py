"""Read one key column using the standard CSV reader's strict dialect.

Strict mode catches malformed quoting such as unfinished quoted fields.
It still accepts literal quotes inside unquoted fields and bare CR line ends.
"""

import csv
from pathlib import Path

from .core import KeyCounts


class CSVInputError(ValueError):
    """A file could not be read or did not satisfy the input contract."""


def read_key_counts(path: str | Path, key: str) -> KeyCounts:
    """Count literal keys incrementally, skipping only empty CSV records."""
    name = repr(str(path))
    frequencies: dict[str, int] = {}
    blank_rows = 0
    width = 0
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as source:
            reader = csv.reader(source, strict=True)
            for row in reader:
                if not row:
                    continue
                if not width:
                    location = f"{name}, line {reader.line_num}"
                    if "" in row:
                        raise CSVInputError(f"{location}: empty header name")
                    if len(set(row)) != len(row):
                        raise CSVInputError(f"{location}: duplicate header name")
                    if key not in row:
                        raise CSVInputError(f"{location}: missing key column {key!r}")
                    column = row.index(key)
                    width = len(row)
                    continue
                if len(row) != width:
                    raise CSVInputError(
                        f"{name}, line {reader.line_num}: expected {width} fields, "
                        f"found {len(row)}"
                    )
                value = row[column]
                if value == "":
                    blank_rows += 1
                else:
                    frequencies[value] = frequencies.get(value, 0) + 1
    except csv.Error as error:
        # The CSV reader has no dedicated exception type for oversized fields.
        if str(error).startswith("field larger than field limit"):
            raise CSVInputError(
                f"{name}, line {reader.line_num}: CSV field exceeds the limit of "
                f"{csv.field_size_limit()} characters. Check all columns, including "
                "those outside the join key."
            ) from error
        raise CSVInputError(
            f"{name}, line {reader.line_num}: invalid CSV ({error})"
        ) from error
    except UnicodeDecodeError as error:
        raise CSVInputError(f"{name}: invalid UTF-8 encoding") from error
    except OSError as error:
        raise CSVInputError(f"{name}: cannot read file ({error.strerror})") from error
    if not width:
        raise CSVInputError(f"{name}: missing CSV header")
    return KeyCounts(frequencies, blank_rows)
