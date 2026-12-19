# JoinLens

Why would a left join turn four orders into six rows and still miss two
customers? JoinLens predicts the size of a CSV join and shows which keys
explain the result. It reads two local files without building the joined table.

## Try it from a checkout

Run this from the project root with **Python 3.11 or newer**. The command uses
only the standard library and needs no installation.

```sh
python3 -m joinlens examples/orders.csv examples/customers.csv --on customer_id
```

The first lines of the report identify the extra rows.

```text
JoinLens | key: 'customer_id'
Matching: literal, case-sensitive strings. Empty keys never match.
Left rows: 4    Right rows: 4
Predicted joined rows
  Inner: 4   Left: 6   Right: 6   Full outer: 8

Duplicate keys (nonempty)
  Left: 1 distinct   Unique: no
  Right: 1 distinct   Unique: no
Matched keys with duplicates: 1   Extra left join rows: 2
  '001': left=2 right=2 pairs=4 (N:M, extra left rows=2)
```

Two [orders](https://github.com/Sukrat-Singh/JoinLens/blob/main/examples/orders.csv)
have customer ID `001`. Each matches two
[customer records](https://github.com/Sukrat-Singh/JoinLens/blob/main/examples/customers.csv),
giving **4 inner rows**.
The left join keeps two unmatched orders and the right join keeps two
unmatched customer records, giving **6 rows each**. The full outer join
keeps both sets of unmatched rows, giving **8 rows**.

The report also flags `002` versus `2`. Check the source system's ID rules
before treating them as the same customer. JoinLens leaves them unmatched.

## Install the command locally

For a standalone `joinlens` command, run these steps from the checkout in a
POSIX shell. Installation may download build tools such as setuptools.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
joinlens --version
joinlens --help
```

## Input and matching rules

- Supply two comma-delimited UTF-8 files (optional BOM, LF or CRLF). Use
  double quotes around fields containing commas or newlines and double any
  embedded quotes.
- Select one exact header shared by both files with `--on`. Header names must
  be nonempty and unique. Header-only files are valid. Empty files, invalid
  UTF-8 and records with the wrong field count fail.
- Blank lines outside quoted fields are skipped. An empty field counts as a
  missing key and never matches, even against another missing key.
- Whitespace, leading zeros, case and Unicode sequences are preserved.
  `NULL`, `NA` and `None` are literal strings. Other tools may give different
  counts if they infer types, normalize keys or match missing values.
- Python's strict CSV reader catches unfinished quoted fields but also accepts
  bare CR line endings and literal quotes inside unquoted fields.

JoinLens reads records incrementally. Memory grows with the number and length
of distinct keys, including temporary groups for diagnostics. Ranking can take
O(d log d) comparisons for d distinct keys. A large number of distinct keys can
exhaust memory even with a small `--top` limit.

**Privacy.** Analysis runs offline and leaves input files unchanged. Reports
include key values and errors can include file paths. Review both before sharing.

## Output and exit codes

Text is the default. Use `--format json` for scripts.

```sh
python3 -m joinlens examples/orders.csv examples/customers.csv --on customer_id --format json
```

Exit code **0** means the command succeeded, even if it found duplicates or
unmatched rows. Invalid arguments, unreadable files and malformed inputs produce
exit code **2**, an error on stderr and no report. Treat any other nonzero
exit as a failure.

## JSON schema v1

The demo produces one JSON object with the following fields for v0.1.x.
Counts are integers. Zero counts and empty example arrays remain present.

```json
{
  "schema_version": 1,
  "key": "customer_id",
  "matching_policy": {"comparison": "literal_case_sensitive", "empty_keys_match": false},
  "input_rows": {"left": 4, "right": 4},
  "join_rows": {"inner": 4, "left": 6, "right": 6, "full_outer": 8},
  "duplicates": {
    "left": {"distinct_keys": 1, "unique": false},
    "right": {"distinct_keys": 1, "unique": false}
  },
  "multiplication": {
    "distinct_keys": 1,
    "left_expansion": 2,
    "examples": [{"key": "001", "left": 2, "right": 2, "pairs": 4, "extra_left_rows": 2, "relationship": "N:M"}]
  },
  "unmatched": {
    "left": {"distinct_nonempty_keys": 2, "nonempty_rows": 2, "blank_rows": 0, "total_rows": 2, "examples": [{"key": "002", "count": 1}, {"key": "003", "count": 1}]},
    "right": {"distinct_nonempty_keys": 2, "nonempty_rows": 2, "blank_rows": 0, "total_rows": 2, "examples": [{"key": "004", "count": 1}, {"key": "2", "count": 1}]}
  },
  "candidates": {
    "totals": {"trim": 0, "casefold": 0, "leading_zeros": 1},
    "ambiguous_groups": {"trim": 0, "casefold": 0, "leading_zeros": 0},
    "examples": [{"left": "002", "right": "2", "transform": "leading_zeros"}]
  }
}
```

Duplicate counts include unmatched nonempty keys. Multiplication examples
cover matched keys repeated on either side, sorted by decreasing pair count,
then key. Unmatched examples on each side use decreasing frequency, then key.
Unmatched total rows include blanks.

Candidates compare distinct unmatched nonempty keys independently by trimming
outer whitespace, Unicode case folding and removing leading zeros from ASCII
digit strings (keeping one zero for all-zero keys). Empty results are ignored.
A transformed value present on both sides with multiple distinct originals on
either side counts as one ambiguous group and produces no suggested pair.
Totals count pair-transform findings, so one pair may contribute more than once.
Examples sort by left key, right key, then the transform order above.
Suggestions never change exact counts or establish that identifiers are equivalent.

`--top N` (positive integer, default 10) caps each example array independently,
with one shared cap across candidate transforms. Totals always cover all keys.

## Contributing and testing

The matching rules and synthetic demo come from the JoinLens product specification.
Include a small synthetic regression case with changes. Run the
suite from the project root to check your changes against the fixtures and
seeded, independently enumerated joins.

```sh
python3 -m unittest discover -s tests -v
```

## License

JoinLens is distributed under the [MIT License](https://github.com/Sukrat-Singh/JoinLens/blob/main/LICENSE).
