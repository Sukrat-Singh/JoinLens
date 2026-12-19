# JoinLens contributor guidelines

JoinLens is a local command-line tool for explaining CSV equijoins.

## Development principles

- Support Python 3.11 and newer. Use only the standard library at runtime.
- Read input files without modifying them. Preserve literal identifiers, including whitespace and leading zeros.
- Count key frequencies to predict join sizes. Never build the joined table.
- Empty keys never match, even each other. Keep formatting suggestions separate from exact counts.
- Preserve deterministic ordering and JSON compatibility. Escape terminal controls and avoid printing source rows.
- Use only synthetic data in examples, tests and bug reports.

## Verification

Include a focused regression test for each bug fix. Check cardinality changes against independently enumerated small joins. Run the suite and demo from the project root.

```sh
python3 -m unittest discover -s tests -v
python3 -m joinlens examples/orders.csv examples/customers.csv --on customer_id
```

The demo predicts 4 inner, 6 left, 6 right and 8 full outer rows.

Keep contributions focused. Document changes to user-facing behavior and update the changelog when appropriate.
