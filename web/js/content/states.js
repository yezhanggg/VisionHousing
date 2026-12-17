/** United States: the 50 states and the District of Columbia, by postal code. */
export const STATES = [
  ["AL", "Alabama"], ["AK", "Alaska"], ["AZ", "Arizona"], ["AR", "Arkansas"],
  ["CA", "California"], ["CO", "Colorado"], ["CT", "Connecticut"], ["DE", "Delaware"],
  ["DC", "District of Columbia"], ["FL", "Florida"], ["GA", "Georgia"], ["HI", "Hawaii"],
  ["ID", "Idaho"], ["IL", "Illinois"], ["IN", "Indiana"], ["IA", "Iowa"],
  ["KS", "Kansas"], ["KY", "Kentucky"], ["LA", "Louisiana"], ["ME", "Maine"],
  ["MD", "Maryland"], ["MA", "Massachusetts"], ["MI", "Michigan"], ["MN", "Minnesota"],
  ["MS", "Mississippi"], ["MO", "Missouri"], ["MT", "Montana"], ["NE", "Nebraska"],
  ["NV", "Nevada"], ["NH", "New Hampshire"], ["NJ", "New Jersey"], ["NM", "New Mexico"],
  ["NY", "New York"], ["NC", "North Carolina"], ["ND", "North Dakota"], ["OH", "Ohio"],
  ["OK", "Oklahoma"], ["OR", "Oregon"], ["PA", "Pennsylvania"], ["RI", "Rhode Island"],
  ["SC", "South Carolina"], ["SD", "South Dakota"], ["TN", "Tennessee"], ["TX", "Texas"],
  ["UT", "Utah"], ["VT", "Vermont"], ["VA", "Virginia"], ["WA", "Washington"],
  ["WV", "West Virginia"], ["WI", "Wisconsin"], ["WY", "Wyoming"],
];

/**
 * Testland: the small synthetic state the engine ships for tests and offline demos. A link
 * may name it (`s=TL`); the State picker lists it only while it is the state in view, or when
 * the build has no real state.
 */
export const TESTLAND = ["TL", "Testland (synthetic)"];

/**
 * The demo state: a second tiny synthetic state with the hard cases of a decision demo
 * (tests/fixtures/demo_state). A link may name it (`s=DM`) when an export holds it.
 */
export const DEMO_STATE = ["DM", "Demo state (synthetic)"];

/**
 * The picker's tag for a state the server marks `thin` (no entry in the baseline reliability
 * study: no hold-out check of its range), and the tag's one-line
 * explanation. Its baseline rule is still picked by the same back-tested rule contest as
 * every other state's, and it has a baseline card; what is missing is the hold-out study.
 */
export const THIN = {
  tag: "thin data",
  note: "Thin data: this state's range was not checked in the hold-out study in this edition.",
};

export const STATE_CODES = [...STATES.map(([code]) => code), TESTLAND[0], DEMO_STATE[0]];

/** The state's name for a postal code, or the code itself if unknown. */
export function stateName(code) {
  const hit = [...STATES, TESTLAND, DEMO_STATE].find(([c]) => c === code);
  return hit ? hit[1] : code;
}
