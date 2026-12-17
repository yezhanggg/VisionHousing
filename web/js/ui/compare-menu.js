/**
 * "Compare with other reforms": the right panel's header button beside Story (ui/dock.js
 * `ResultActions`), shown while a reform is on. It opens a small menu: "All reforms", then one
 * checkbox per other reform this state offers (the five benchmarks and, in Pennsylvania, its
 * bills), then "Compare", which opens the comparison (screens/compare.js) in the right panel
 * for the reforms switched on plus the ones ticked. The comparison reads saved results only
 * (each reform alone from the five-reform run, each bill from its own run), so no choice here
 * starts a new engine run.
 *
 * The address holds the choice: `#/compare/<ids>?…` names the reforms compared (ids joined by
 * commas); `#/compare` with none is every reform offered, so older links keep working.
 *
 * Keyboard: the button opens the menu with the keyboard on its first box; Tab moves through it;
 * Esc closes it and gives the button the keyboard back. A press outside closes it too.
 */
import "../../css/compare-menu.css";
import { reformsFor } from "../content/reforms.js";
import { html, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { engage, hrefFor, route, scenario } from "../state/store.js";
import { Icon } from "./icons.js";

/** The reforms a comparison can show in this state, in the switches' order. */
export function comparable(state) {
  return reformsFor(state).map((r) => r.id);
}

/**
 * The reforms a comparison shows: those the address names (`param`, ids joined by commas; none
 * = every reform offered) plus the ones switched on, in the switches' order; only reforms this
 * state offers.
 */
export function compareSet(sc, param = "") {
  const all = comparable(sc.state);
  const named = param ? param.split(",") : all;
  return all.filter((id) => named.includes(id) || sc.reforms.includes(id));
}

/** The address of a comparison of `ids` (every reform offered: the plain `#/compare`). */
export function compareHref(ids, sc = scenario.value) {
  const all = comparable(sc.state);
  const set = all.filter((id) => ids.includes(id));
  return hrefFor("compare", set.length === all.length ? "" : set.join(","), sc);
}

/** The button and its menu. Nothing while no reform is on. */
export function CompareButton() {
  const sc = scenario.value;
  const r = route.value;
  const [open, setOpen] = useState(false);
  const [ticked, setTicked] = useState([]);
  const root = useRef(null);
  const button = useRef(null);
  const panel = useRef(null);
  useLayoutEffect(() => {
    if (!open) return undefined;
    panel.current?.querySelector("input")?.focus();
    const onDown = (e) => {
      if (root.current && !root.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [open]);
  if (!sc.reforms.length) return null;
  const all = comparable(sc.state);
  const others = reformsFor(sc.state).filter((x) => !sc.reforms.includes(x.id));
  const onView = r.name === "compare";
  const close = (refocus) => {
    setOpen(false);
    if (refocus) button.current?.focus();
  };
  const openMenu = () => {
    // On the comparison itself the boxes show what it compares; elsewhere they start empty.
    setTicked(onView ? compareSet(sc, r.param).filter((id) => !sc.reforms.includes(id)) : []);
    setOpen(true);
  };
  const allOn = others.length > 0 && others.every((x) => ticked.includes(x.id));
  const some = ticked.length > 0 && !allOn;
  const flip = (id) => setTicked((t) => (t.includes(id) ? t.filter((x) => x !== id) : [...t, id]));
  const set = all.filter((id) => sc.reforms.includes(id) || ticked.includes(id));
  const go = () => {
    engage();
    setOpen(false);
    location.hash = compareHref(set, sc);
  };
  const onKey = (e) => {
    if (e.key !== "Escape") return;
    e.preventDefault();
    e.stopPropagation();
    close(true);
  };
  const id = "compare-menu";
  return html`<div class="menu cmp-pick" ref=${root} onKeyDown=${onKey}>
    <button type="button" class=${`btn btn-quiet btn-xs ra-btn ra-compare ${onView ? "is-on" : ""}`} ref=${button}
        aria-expanded=${open ? "true" : "false"} aria-controls=${open ? id : undefined} data-testid="compare-button"
        title="Compare these results with other reforms, each alone" onClick=${() => (open ? close(false) : openMenu())}>
      <${Icon} name="compare" size=${15} /><span class="btn-label">Compare with other reforms</span>
    </button>
    ${open &&
    html`<div class="menu-panel is-compact cmp-menu" id=${id} ref=${panel} role="group" aria-labelledby="compare-menu-head"
        data-testid="compare-menu">
      <p class="cmp-menu-head" id="compare-menu-head">Compare with</p>
      <label class="cmp-opt is-all">
        <input type="checkbox" checked=${allOn} indeterminate=${some} data-testid="compare-all"
          onChange=${() => setTicked(allOn ? [] : others.map((x) => x.id))} />
        <span>All reforms</span>
      </label>
      <div class="menu-sep" role="separator"></div>
      ${others.map((x) => html`<label class="cmp-opt" key=${x.id} title=${x.line}>
        <input type="checkbox" checked=${ticked.includes(x.id)} data-testid="compare-option" data-reform=${x.id}
          onChange=${() => flip(x.id)} />
        <span>${x.name}</span>
      </label>`)}
      <div class="cmp-menu-foot">
        <button type="button" class="btn btn-primary btn-xs" data-testid="compare-go" disabled=${set.length < 2}
          onClick=${go}>Compare</button>
      </div>
    </div>`}
  </div>`;
}
