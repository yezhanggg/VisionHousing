/**
 * Plain-language definitions. Each technical word on screen links here through the
 * glossary tooltip (ui/popover.js). Words only: no figures.
 */
export const GLOSSARY = {
  unit: {
    term: "Unit",
    text: "One home: a house, an apartment or an accessory dwelling. The permit survey counts housing units; on screen a count of them says homes.",
  },
  permits: {
    term: "Units authorized by permits",
    text: "New housing units that local governments approve through building permits. This is the outcome the tool measures.",
  },
  permitted: {
    term: "Homes permitted",
    text: "All the new units a reform gets authorized by building permits, before counting any existing homes torn down to build them.",
  },
  after_removed: {
    term: "After homes removed",
    text: "What a reform adds to the stock of homes once the existing homes demolished to make room are taken into account.",
  },
  removed: {
    term: "Homes removed",
    text: "Existing homes demolished on the lots or land a reform redevelops. Drawn hatched, apart from the homes added.",
  },
  baseline: {
    term: "Baseline",
    text: "What the model expects over the next five years if current law and economics stay the same.",
  },
  range: {
    term: "Likely range",
    text: "The span a result is likely to fall in. The low and high ends come from re-running the model across the sourced range of every assumption.",
  },
  middle: {
    term: "Middle",
    text: "The middle of the likely range: half of the simulated futures fall below it, half above. Read it with its range, never alone.",
  },
  added: {
    term: "Homes added",
    text: "The extra units authorized by building permits over five years that a rule change brings, against the baseline.",
  },
  current_law: {
    term: "Current law",
    text: "The rules in force on the frozen-at date. The baseline assumes current law; a reform is measured against it. Bills that did not pass are shown as what-ifs, never as current law.",
  },
  evidence_grade: {
    term: "Evidence grade",
    text: "How much evidence backs a number: Good, Partial or Thin for each county's coverage, and the outside evidence for each reform type. The chip beside a headline number links to it.",
  },
  funnel: {
    term: "Funnel",
    text: "The four steps from sites a reform makes eligible to homes actually built in five years. Each step keeps only part of the one before.",
  },
  feasible: {
    term: "Financially feasible",
    text: "A project whose expected value covers its land, building, fee and financing costs, so a builder would likely go ahead.",
  },
  takeup: {
    term: "Take-up",
    text: "The share of feasible sites where owners actually build within the five years.",
  },
  overlap: {
    term: "Overlap",
    text: "When two reforms open up the same sites, their combined effect is smaller than the sum of each one alone.",
  },
  tier: {
    term: "Data tier",
    text: "How complete a state's data is. The tier says which inputs are measured and which are assumed.",
  },
  adu: {
    term: "Accessory dwelling unit (ADU)",
    text: "A small second home on a lot that already has a house. It can be attached, detached or inside the house.",
  },
  ledger: {
    term: "Assumption Ledger",
    text: "The one list of every assumption the model uses, each with a low, central and high value, a source and a reason.",
  },
};

/**
 * One vocabulary (PRODUCT_SPINE.md §2 rule 5): the words the glossary retires, each with the
 * word that replaces it. The word check (web/scripts/word-check.mjs, run by `make docs` and by
 * tests/test_word_check.py) fails when a retired word is back in a web/js string.
 */
export const RETIRED = {
  "today's rules": "current law",
  "current rules": "current law",
  "existing law": "current law",
  "status quo": "baseline",
  "no-change baseline": "baseline",
  "central estimate": "middle",
  "median estimate": "middle",
  "point estimate": "middle",
  "best guess": "middle",
  "credible interval": "likely range",
  "confidence interval": "likely range",
  "uncertainty band": "likely range",
  "plausible range": "likely range",
  "80% range": "likely range",
  "extra homes": "homes added",
  "additional homes": "homes added",
  "net new homes": "homes added",
  "confidence grade": "evidence grade",
  "confidence score": "evidence grade",
  "evidence quality": "evidence grade",
  "evidence strength": "evidence grade",
};

/** The glossary entries in alphabetical order, for the Methods & GitHub page. */
export function glossaryList() {
  return Object.entries(GLOSSARY)
    .map(([id, e]) => ({ id, ...e }))
    .sort((a, b) => a.term.localeCompare(b.term));
}
