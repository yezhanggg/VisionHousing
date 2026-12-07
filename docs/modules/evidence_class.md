# Module: Evidence classes (`src/visionhousing/ledger/evidence_class.py`)

**What it does.** Says, for every Assumption Ledger entry and every reform result, what it rests on in a given state: local evidence, official law, transferred data, judgement, not measured, or a setting of the Challenge. It also tags each headline range as back-tested or as a simulation range.

**Why.** A reader should see what data a state had, what the model used, and which numbers are the team's assumptions. The labels come from fields the project already keeps, by fixed rules, so no label is typed by hand.

## Terms

- **Evidence class.** One of six labels, each with a one-sentence meaning, kept in `assumptions/evidence_classes.yaml`:

  | Id | Label | Meaning |
  |---|---|---|
  | `local_evidence` | Local evidence | Measured or read for this state |
  | `official_law` | Official law | Set by an enacted state statute or rule, read from its official text; the share of lots it reaches may still rest on team judgement |
  | `transferred` | Transferred data | Measured elsewhere and borrowed, or a national default range |
  | `judgement` | Judgement | Team judgement, with a deliberately wide range |
  | `not_measured` | Not measured | Not measured in this state, so no range is shown; never the same as zero |
  | `challenge_setting` | Set by the Challenge | Set by the Challenge Handbook's definition of the benchmark reform |

- **Rule.** A test on existing fields. The rules are read in order and the first that matches gives the class:
  1. the entry's `kind` is `benchmark` → set by the Challenge;
  2. a state calibration file (`assumptions/calibration/adu_legal_share*.yaml`, `already_legal_*.yaml`) replaces the entry for this state → local evidence, or official law when the file is a reading of state law (the file lists which);
  3. a state-law application block for this state (`assumptions/law/statutory_rights.yaml`, blocks ending in `_application`) names the entry → official law;
  4. `assumptions/transfer.yaml` says the entry's range was measured in this state → local evidence;
  5. the same file widens the entry here because it was borrowed → transferred;
  6. a sourced entry whose source was measured inside this state → local evidence;
  7. any other sourced or fitted entry → transferred;
  8. the entry's `kind` is `judgement` → judgement.

  Two ids that a law block names are not law readings and are listed as such in the rule file (an id every state reads, and a map stand-in). A tornado input that is not a ledger entry (the baseline's own range, `engine.baseline_cycle_position`) takes the class the rule file gives it (local evidence: built from the state's own permit history).

  A reform result whose range is not shown (the engine's `shown` flag, or its transit status view) is **not measured**.
- **Range kind.** `back_tested_range` for the baseline, with the reliability words its formula already carries ("caught 8 of 8 overlapping past windows ..."), or "No back-test count for this state yet."; `simulation_range` for a reform's added homes and the package, with the tag "simulation range, not checked against past reforms". Both are still shown as a "likely range".

## Where the labels appear

| Reply | Field | What it holds |
|---|---|---|
| `GET /api/v1/ledger?state=XX` (and `ledger.json`) | `parameters[].evidence_class`, `evidence_words` (`label`, `meaning`), `evidence_rule` | The class in that state and the rule that gave it; without `state`, the national ledger (no state rule applies) |
| `POST /api/v1/run`, `GET .../export/json` (and saved runs) | `evidence.reforms.<k>.evidence_mix` | `counts` (number of the reform's assumption ids in each class), `top_inputs` (each of the reform's top three tornado inputs with its class; empty when the drivers were not worked out), `result_class` (`not_measured` or `null`), `unlisted_ids` (only when an id is not in the ledger) |
| the same | `evidence.baseline`, `evidence.reforms.<k>`, `evidence.package` | `range_kind`, `range_tag`, `range_words` for the baseline, each reform's added homes and the package total (`package` is `null` without a package) |
| the same | `evidence.rules` | The rule file's id |

The labels sit in their own `evidence` block, beside the engine's records, never inside one: the reply minus its added blocks still equals the engine's result (`tests/test_api_consistency.py`).

## Files and functions

| Function | What it does |
|---|---|
| `load_facts(path=None)` | Reads the rule file and every fact its rules test (calibration files, transfer rules, law blocks); cached |
| `classify(pid, entry, state, facts=None)` | The class of one entry in one state |
| `classify_with_rule(...)` | The class and the id of the rule that gave it; a gap in the rules is an error, never a guess |
| `words(cls)` | The class's label and meaning |
| `label_ledger_rows(rows, ledger, state)` | Adds the three fields to ledger export rows (`api.service.ledger_entries`) |
| `label_run(reply, ledger)` | Adds the `evidence` block to a run reply (`api.app`, after the status views) |
| `check_rules()` | Problems in the rule file: a class without words, a rule naming an unknown test |

The code holds no state code and no number; everything it tests is in the YAML or in the files the YAML names. The rule file is a `words` file for the fingerprints (`engine.hashes`): it never changes a number.

## Tests

`tests/test_evidence_classes.py`: six labelled classes; one class per entry in each of the ten shipped states, Testland and the national ledger; the nine benchmark entries are set by the Challenge; Pennsylvania's already-legal share is local evidence (Massachusetts and Vermont: official law); an Oregon-only law share is official law in Oregon only; a borrowed range is local where measured; a hidden result is not measured; a Testland run reply carries the labels and its headline triples equal the engine's own run at the same seed and draws; the code has no state code and no number.

## Limits

- The classes describe where a range comes from, not how good it is: a law reading can still carry a judgement share of the lots it reaches.
- A sourced entry counts as measured in a state only where `sourced_measured_in` in the rule file says so.
