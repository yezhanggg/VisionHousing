# Network manners (`data/host_policy.py`)

## What it does

Every download goes through the project fetcher (`data/http.py`). This module reads
`assumptions/host_policy.yaml` and answers two questions for it:

- **How long to wait** (`gap_seconds`): at least one second between two requests to the same
  host, and longer where a host's robots file asks for it (HUD User: 10 seconds).
- **Whether to ask at all** (`refusal`): a host whose robots file disallows the paths the build
  would read is not asked. The fetcher raises a "host refused" error (`refused_error`, status
  451) without sending anything, and the build step leaves that input out with a note.

`load_policy` reads the file once.

## The hosts it refuses

| Host | What it would give | What the build does instead |
|---|---|---|
| `data.bls.gov` | county construction pay (report card only; no estimate reads it) | the cost table is written empty and the card says "not read" |
| `hazards.fema.gov` | flood-zone shares in the hazard tables (context only) | every flood share stays blank, as where FEMA has no digital map |
| `overpass-api.de` | street network tiles for walksheds | not listed as an endpoint; the registered mirror is used |

The first four states' packs (Pennsylvania, Vermont, Massachusetts, Wyoming) were built while
the first two hosts were read under an exception recorded in `DISCLOSURES.md`. The file keeps
that exception for those four states only, so their packs rebuild the same way. It is not
extended to any state added later. For a new state, construction pay and flood shares are
"not in this build". No other official route for the same data was allowed by its host's
robots file when checked.

## Where it is used

- `data/http.py`: the pause and the refusal, on the real network only (tests use fakes).
- `data/pack.py` and `features/hazards_build.py`: a refused input is left out, and the pack
  notes why.

Tests: `tests/test_host_policy.py`.
