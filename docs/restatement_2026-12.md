# Restatement of the results published on 2026-11-26

Several method fixes and data rebuilds changed numbers first published on
2026-11-26. They are restated once, together, in this document. Every changed number
has a row here: the published value, the restated value, and the cause.

## How to read the table

- Every number is a likely range: the middle value (P50) and, in brackets, the low
  (P10) and high (P90) ends over 2,000 model draws, seed 0.
- "Published" is the value in the static files of 2026-11-26. "Restated" is the value
  the tool shows now. Each carries its run id (state, result, the code, data and
  assumptions fingerprints, seed, draws), so it can be run again.
- The restatement first ran the old settings on the old data packs ("reproduce"),
  then turned the changes on one group at a time, in a fixed order: the as-of date,
  the baseline rule, the rebuilt data packs, the ADU headline scope. Every run shares
  the same draws, so a step's effect is the difference inside each draw, summarised
  afterwards. Ranges are never subtracted.
- Some changes kept no old setting. They are in every step. Where they move a row,
  the published value and the reproduced value differ, and the row names them. Their
  size is the one their own paired run reported when the change landed.
- Before the table was written, the restatement checked that every difference between
  the published and the reproduced values is explained by a listed cause.

The table and the cause lines below are written by `scripts/gen_docs_tables.py` from
`docs/restatement_2026-12.json` (written by `scripts/restatement.py --step table`) and
`assumptions/restatement_causes.yaml`. `make docs` fails if they are out of date.

<!-- generated: restatement_table -->
*Not run yet. This table is written by `scripts/restatement.py --step table --docs-copy docs/restatement_2026-12.json`.*
<!-- /generated: restatement_table -->

## Causes

<!-- generated: restatement_causes -->
*Not run yet. This table is written by `scripts/restatement.py --step table --docs-copy docs/restatement_2026-12.json`.*
<!-- /generated: restatement_causes -->
