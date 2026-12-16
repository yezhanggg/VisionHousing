/**
 * The app's state, held in signals. The address is the single source of truth:
 * the route and the whole scenario are read from `location.hash`, and every change to the
 * scenario is written back to it. So a copied link always reopens the same view.
 */
import { computed, signal } from "@preact/signals";
import { BILL_STATES, offeredIn, REFORM_ALIASES, REFORM_IDS, reformById } from "../content/reforms.js";
import { STATE_CODES, stateName } from "../content/states.js";
import { decodeScenario, encodeScenario, parseRoute, PLACE } from "./codec.js";

const KNOWN = { states: STATE_CODES, reforms: REFORM_IDS, aliases: REFORM_ALIASES };

/**
 * `tour=1` in the address starts the tool guide (ui/tour.js) once, even in an automated
 * browser; `tour=offer` shows its first-visit offer (for tests). The flag is read and taken out
 * of the address before anything else reads the address, so the router never sees it and a
 * reload does not start the guide again.
 */
const tourFlag = (() => {
  const m = typeof location === "undefined" ? null : /[?&]tour=(1|offer)\b/.exec(location.hash);
  if (!m) return "";
  try {
    history.replaceState(null, "", location.hash.replace(/([?&])tour=(?:1|offer)(&|$)/, (_, a, b) => (b ? a : "")));
  } catch {
    // No history: the flag stays in the address, harmless.
  }
  return m[1];
})();
export const tourAsked = tourFlag === "1";
export const tourOfferAsked = tourFlag === "offer";

/** The raw address hash. Updated on every `hashchange`. */
export const hash = signal(typeof location === "undefined" ? "" : location.hash);

export const route = computed(() => parseRoute(hash.value));

/**
 * A state bill is another state's law: the engine refuses it anywhere else (HTTP 400,
 * `reform_not_available`; engine/registry.py REFORM_STATES). A link that switches one on with a
 * state that does not offer it leaves the bill out and says so in the link note, so nothing
 * asks the engine for it. (A Reform address that names such a bill says so on its own screen.)
 */
function withoutForeignBills(out) {
  const sc = out.scenario;
  const foreign = sc.reforms.filter((id) => !offeredIn(id, sc.state));
  if (!foreign.length) return out;
  return {
    scenario: { ...sc, reforms: sc.reforms.filter((id) => !foreign.includes(id)) },
    dropped: [
      ...out.dropped,
      ...foreign.map((id) => `${reformById(id)?.name || id} (a Pennsylvania bill; not available in ${stateName(sc.state)})`),
    ],
  };
}

const decoded = computed(() => withoutForeignBills(decodeScenario(route.value.query, KNOWN)));
export const scenario = computed(() => decoded.value.scenario);
/** What the decoder had to drop from the address now in view, in plain words. */
export const dropped = computed(() => decoded.value.dropped);
/**
 * What was dropped from the last link that was opened (typed, pasted or followed). The router
 * rewrites the address in its canonical form at once, which removes the dropped parts, so the
 * list is kept here for the link note (ui/static-note.js) until the next link is opened.
 */
export const linkDropped = signal([]);

/**
 * The last screen that was not the slides view (with the county open on it), so Esc in the
 * slides can go back to it.
 */
export const lastScreen = signal({ name: "state", param: "", county: "" });

/**
 * The county last opened on the Answer (on the map, in a list or by search), with its state:
 * the Answer tab, pressed on Compare or Why, opens the Answer on it again
 * (ui/controls.js `tabLink`). Closing the county on the Answer lets it go.
 */
export const lastCounty = signal({ state: "", fips: "" });

/** The county (or tract) open on the Answer: the address's `c=` on #/state, else "". */
export const openCounty = computed(() => (route.value.name === "state" ? route.value.county : ""));

/** The slide the Slides view opens at (set by a card in the Brief preview, then reset to 0). */
export const slideStart = signal(0);

/** True while the guided tour (ui/tour.js) is open. The shell mounts it; buttons set it. */
export const tourOpen = signal(false);

/**
 * Build an address for a route, keeping the current (or a given) scenario. `county` (the
 * Answer only) opens that county (or tract) on it: `#/state?…&c=42003`. The old Place
 * screen's address is the Answer's now: `hrefFor("place", "42003")` is the Answer with
 * county 42003 open, and `hrefFor("place")` the Answer.
 */
export function hrefFor(name, param = "", sc = scenario.value, county = "") {
  if (name === "place") return hrefFor("state", "", sc, param);
  const path = param ? `${name}/${param}` : name;
  const c = name === "state" && PLACE.test(county || "") ? `&c=${county}` : "";
  return `#/${path}?${encodeScenario(sc, KNOWN)}${c}`;
}

/** Go to a screen; adds a history entry so Back works. */
export function navigate(name, param = "") {
  location.hash = hrefFor(name, param);
}

/**
 * Open a county (or a tract, 11 digits) on the Answer, from any screen: the Results stay on
 * the Answer and its county section shows it. Opened from the Answer with no county open, it
 * adds a history entry (Back closes it again); moving from one county to another replaces it,
 * so a walk over the map does not flood Back.
 */
export function showCounty(geoid) {
  // Opened from a control (the map, a list, a search box; not a list box, whose arrow keys
  // change the tract as they move): the county section takes the keyboard when it draws
  // (screens/place.js), even if that control is gone by then (the county table's row).
  const at = typeof document === "undefined" ? null : document.activeElement;
  countyFocus.wanted = Boolean(at && at !== document.body && at.tagName !== "SELECT");
  const next = hrefFor("state", "", scenario.value, geoid);
  if (openCounty.peek()) replaceHash(next);
  else location.hash = next;
}

/** Whether the county section should take the keyboard when it next draws (`showCounty`). */
export const countyFocus = { wanted: false };

/** Close the county open on the Answer: the Answer shows the state again. */
export function closeCounty() {
  if (route.peek().name === "state" && route.peek().county) replaceHash(hrefFor("state"));
}

function replaceHash(next) {
  if (next !== location.hash) {
    history.replaceState(null, "", next);
    hash.value = location.hash;
  }
}

/**
 * Has the reader asked for results yet? The right panel stays empty ("Pick a state on the left
 * to see results") until they act: pick a state or a reform, press a Show row, or pick a county
 * on the map or in the table. A link that names a scenario (a shared link, a bookmark, a reload
 * of a page already in use: any address with `s=`, `r=` or `a=`, or a Compare, Reform or Place
 * address) opens with its results at once. Moving from the home page into the tool is not an
 * action on the left, so the panel waits there too. Per page load; never stored.
 */
export const engaged = signal(
  typeof location === "undefined" || /[?&](s|r|a|c)=|^#\/(reform|compare|place|slides)\b/.test(location.hash || ""),
);

/** The reader acted: show the results from now on. */
export function engage() {
  if (!engaged.peek()) engaged.value = true;
}

/**
 * Change part of the scenario. Replaces the history entry, so toggles do not flood Back.
 * A change made by the page itself (`{ auto: true }`, the local app moving to a state it holds)
 * is not the reader's action, so it does not open the results.
 */
export function updateScenario(patch, { auto = false } = {}) {
  if (!auto) engage();
  const next = { ...scenario.value, ...patch };
  // A state bill is another state's law: moving to a state that does not offer it drops it
  // (the engine refuses it there; engine/registry.py REFORM_STATES).
  if (patch.state && !BILL_STATES.includes(next.state)) {
    next.reforms = next.reforms.filter((r) => reformById(r)?.group !== "bill");
  }
  // The county open on the Answer stays open while the reforms change; another state closes it.
  const keep = next.state === scenario.value.state ? route.value.county : "";
  // The last reform switched off on Compare or Why: those tabs hide, so the Answer shows.
  const name = needsReform(route.value.name) && !next.reforms.length ? "state" : route.value.name;
  replaceHash(hrefFor(name, name === route.value.name ? route.value.param : "", next, keep));
}

/**
 * Compare and Why read the reforms switched on: with none on, their tabs are hidden
 * (ui/controls.js `RESULT_TABS`) and an address that names one opens the Answer instead.
 */
export function needsReform(name) {
  return name === "compare" || name === "reform";
}

/**
 * Switch one reform on or off. Reforms of the same family reach the same lots (the ADU
 * reform and the Pennsylvania ADU bills), so switching one on switches the others off.
 */
export function toggleReform(id) {
  const on = scenario.value.reforms.includes(id);
  const family = reformById(id)?.family;
  const reforms = on
    ? scenario.value.reforms.filter((r) => r !== id)
    : [...scenario.value.reforms.filter((r) => reformById(r)?.family !== family), id];
  updateScenario({ reforms });
}

/** Set the reforms switched on (for example "all five benchmarks"). */
export function setReforms(reforms) {
  updateScenario({ reforms });
}

/**
 * Open the tool guide on the screen in view. Its own steps switch a reform on and open the
 * results where they need to, and the shell puts everything back when it ends.
 */
export function startTour() {
  tourOpen.value = true;
}

/** Turn every reform off and clear assumption overrides. */
export function backToBaseline() {
  updateScenario({ reforms: [], overrides: {} });
}

/**
 * The intro page. When the build holds one (screens/intro.js), an address with no route
 * ("#/" or nothing) shows it; any route ("#/state", a shared link) opens the tool directly.
 * "#method" (no slash; the home page's old method section) now opens the Methods &
 * GitHub screen ("#/method?..."), which holds that content.
 */
export const INTRO_METHOD_HASH = "#method";
let introOn = false;
export function enableIntro() {
  introOn = true;
}
const bare = (h) => /^#?\/?$/.test(h || "");
export const atIntro = computed(() => introOn && bare(hash.value));

/** Start listening to the address and write it in its canonical form. */
export function startRouter() {
  window.addEventListener("hashchange", () => {
    hash.value = location.hash;
    canonical();
  });
  canonical();
}

function canonical() {
  if (introOn && bare(location.hash)) return;
  if (location.hash === INTRO_METHOD_HASH) {
    replaceHash(hrefFor("method"));
    hash.value = location.hash;
  }
  linkDropped.value = [...dropped.value];
  // The old Place screen's address (`#/place`, `#/place/<geoid>`) opens the Answer with that
  // county open: an old link, a bookmark or an old brief's link never breaks.
  if (route.value.name === "place") replaceHash(hrefFor("place", route.value.param));
  // Compare or Why with no reform on (an old link, a bookmark): the Answer, same scenario.
  if (needsReform(route.value.name) && !scenario.value.reforms.length) replaceHash(hrefFor("state"));
  const r = route.value;
  let param = r.name === "reform" && !r.param ? defaultReform() : r.param;
  if (r.name === "reform" && REFORM_ALIASES[param]) param = REFORM_ALIASES[param];
  if (r.name !== "slides") lastScreen.value = { name: r.name, param, county: r.county };
  replaceHash(hrefFor(r.name, param, scenario.value, r.county));
}

/** The reform the Reform tab opens: the first one switched on, else the first benchmark. */
export function defaultReform() {
  return scenario.value.reforms[0] || REFORM_IDS[0];
}

/** Transient messages ("Link copied"). Read by ui/toast.js. */
export const toast = signal(null);
let toastTimer = 0;

/** Show a short status message for a moment. */
export function showToast(text, ms = 1800) {
  clearTimeout(toastTimer);
  toast.value = { text, id: Date.now() };
  toastTimer = setTimeout(() => {
    toast.value = null;
  }, ms);
}

/**
 * Layout preferences: which floating cards are folded. They belong to this browser, not to
 * the scenario, so they live in localStorage and never in the address (a shared link opens
 * the same scenario in the reader's own layout). Unreadable or blocked storage falls back to
 * everything open.
 */
const PREFS_KEY = "visionhousing.layout.v1";
/**
 * leftMin / rightMin: the side panel is folded into its small box. chatOpen: the chat box is
 * open. (The right panel's width is dragged by its edge: see `panelSize` below.)
 */
const PREF_DEFAULTS = { scenarioOpen: true, resultsOpen: true, leftMin: false, rightMin: false, chatOpen: false };

function readPrefs() {
  try {
    const saved = JSON.parse(localStorage.getItem(PREFS_KEY) || "{}");
    const out = { ...PREF_DEFAULTS };
    for (const k of Object.keys(PREF_DEFAULTS)) {
      if (typeof PREF_DEFAULTS[k] === typeof saved[k] && (typeof saved[k] !== "number" || Number.isFinite(saved[k]))) {
        out[k] = saved[k];
      }
    }
    return out;
  } catch {
    return { ...PREF_DEFAULTS };
  }
}

export const prefs = signal(typeof window === "undefined" ? { ...PREF_DEFAULTS } : readPrefs());

/** Change one or more layout preferences and remember them in this browser. */
export function setPref(patch) {
  prefs.value = { ...prefs.value, ...patch };
  try {
    localStorage.setItem(PREFS_KEY, JSON.stringify(prefs.value));
  } catch {
    // Storage blocked: the layout lasts for this page only.
  }
}

/**
 * The Look closer views' full detail (Compare, Place and Why): false (the
 * default) shows the short view; true ("Expand", the button at its end) shows the full detail
 * under it, in the same panel. The panel never changes width: the reader scrolls down. One
 * choice for every view, kept for this browser tab (sessionStorage), so a new visit opens on
 * the short view again. The storage key keeps its earlier name, so a tab's choice carries over.
 */
const MORE_KEY = "visionhousing.panel.wide";

function readMore() {
  try {
    return window.sessionStorage.getItem(MORE_KEY) === "1";
  } catch {
    return false;
  }
}

export const lookMore = signal(typeof window === "undefined" ? false : readMore());

export function setLookMore(on) {
  lookMore.value = Boolean(on);
  try {
    window.sessionStorage.setItem(MORE_KEY, on ? "1" : "0");
  } catch {
    // Storage blocked: the choice lasts for this page only.
  }
}

/**
 * The right panel's dragged width ({ preview }, px, or null for its own width). The reader
 * drags the panel's left edge (ui/dock.js `PanelGrip`); a double-click on the edge (or Enter on
 * it) gives the panel its own width back. Kept for this browser tab, like `lookMore`;
 * css/shell.css caps it so the map keeps its free area.
 */
const SIZE_KEY = "visionhousing.panel.size";

function readSize() {
  try {
    const saved = JSON.parse(window.sessionStorage.getItem(SIZE_KEY) || "{}");
    const ok = (n) => (Number.isFinite(n) && n > 0 && n < 4000 ? Math.round(n) : null);
    return { preview: ok(saved.preview) };
  } catch {
    return { preview: null };
  }
}

export const panelSize = signal(typeof window === "undefined" ? { preview: null } : readSize());

export function setPanelSize(form, px) {
  panelSize.value = { ...panelSize.value, [form]: Number.isFinite(px) ? Math.round(px) : null };
  try {
    window.sessionStorage.setItem(SIZE_KEY, JSON.stringify(panelSize.value));
  } catch {
    // Storage blocked: the width lasts for this page only.
  }
}

/**
 * The legend folded into its one-line bar (true) or open (false); null until the reader picks,
 * and then the screen decides: on a wide screen the legend starts folded, so the results get
 * the right column's full height (ui/legend-bar.js); on a phone its compact row of classes
 * shows. The reader's choice is kept for this browser tab (sessionStorage), like `lookMore`.
 */
const LEGEND_KEY = "visionhousing.legend.min";
export const legendMin = signal(
  typeof window === "undefined"
    ? null
    : (() => {
        try {
          const saved = window.sessionStorage.getItem(LEGEND_KEY);
          return saved === "1" ? true : saved === "0" ? false : null;
        } catch {
          return null;
        }
      })(),
);

export function setLegendMin(on) {
  legendMin.value = Boolean(on);
  try {
    window.sessionStorage.setItem(LEGEND_KEY, on ? "1" : "0");
  } catch {
    // Storage blocked: the choice lasts for this page only.
  }
}

/**
 * The left panel's "Map" section (ui/map-shows.js) is folded by default, under the scenario's
 * own controls; opened, it stays open for this browser tab (sessionStorage).
 */
const MAP_OPEN_KEY = "visionhousing.map.open";

function readMapOpen() {
  try {
    return window.sessionStorage.getItem(MAP_OPEN_KEY) === "1";
  } catch {
    return false;
  }
}

export const mapOpen = signal(typeof window === "undefined" ? false : readMapOpen());

export function setMapOpen(on) {
  mapOpen.value = Boolean(on);
  try {
    window.sessionStorage.setItem(MAP_OPEN_KEY, on ? "1" : "0");
  } catch {
    // Storage blocked: the choice lasts for this page only.
  }
}

/**
 * The story (ui/story.js): null when closed, else the element that opened it (focus goes back
 * there when it closes).
 */
export const storyOpen = signal(null);

/**
 * A short-lived request to draw the reader's eye to a card (for example "Choose in
 * Scenario" from the map's prompt). The card with that id flashes and takes focus.
 */
export const attention = signal({ id: "", n: 0 });

export function callAttention(id) {
  attention.value = { id, n: attention.value.n + 1 };
}
