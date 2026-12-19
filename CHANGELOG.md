# Changelog

## 0.1.0 (unreleased)

- Predict inner, left, right and full outer join sizes for two local CSVs
  without building the joined table.
- Explain row multiplication, duplicate keys, blank keys and unmatched rows.
- Suggest possible whitespace, case and leading-zero differences while
  keeping exact counts unchanged.
- Report results as text or JSON schema v1 with configurable example limits.
- Reject repeated `--on` arguments, explain oversized CSV fields and safely
  escape characters that the terminal cannot display.
