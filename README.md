# JoinLens

Predict CSV join sizes and investigate duplicate or unmatched keys without
building the joined table. Run from the project root with Python 3.11 or newer.

```sh
python3 -m joinlens examples/orders.csv examples/customers.csv --on customer_id
python3 -m joinlens examples/orders.csv examples/customers.csv --on customer_id --format json
```

The installed command is `joinlens`. Both inputs must have the same exact key
header. Keys are literal, case-sensitive strings. Empty keys never match.
Reports can contain identifiers. Review them before sharing.

## JSON schema v1

The example below shows every required field for v0.1.x. Counts are integers.
Zero counts and empty example arrays remain present. Successful JSON output
contains one report. Invalid arguments or input produce an error on stderr
and exit code 2 with no report.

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
