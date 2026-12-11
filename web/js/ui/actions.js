/**
 * The scenario's actions: share the link, open the slides, export (brief, slides, CSV,
 * hearing brief). They sit in one "Share and export" menu.
 *
 * They used to sit in the top bar. The top bar now holds only the product name and the
 * screens, and these actions travel with the results instead: the State screen's Results
 * panel, the Reform screen's side panel, and the head of the Compare and Method pages. Every action works on the scenario on screen (`viewScenario()`), so wherever the
 * menu sits it exports what the reader is looking at:
 *   Reform   the reform shown, alone, with the scenario's assumption changes and cycle
 *            (the screen runs it alone even when it is not "Added to scenario")
 *   Compare  the package of the five benchmark reforms the screen runs
 *   others   the scenario in the address
 * The menu names that scenario at its top, so the reader sees what they will get.
 *
 *   `ScenarioActions`  the one "Share and export" menu button. Its items, in order:
 *                      Share link (copies the address) · Open slides (a link to the Slides
 *                      view) · Full record (HTML) · Slides (PDF) · Table (CSV) · Hearing brief (PDF).
 *                      `compact` draws a small button for a panel header;
 *                      `slides={false}` leaves "Open slides" out (the Slides view itself);
 *                      `more` adds a screen's own items at the end ({id, label, hint, run}:
 *                      the open county's "Print / save PDF" on the Answer), so a panel
 *                      header keeps one menu.
 *   `viewScenario()`   the scenario on screen, as above
 *   `ShareMenu`        the WAI-ARIA menu button: Enter, Space or Down opens it on the first
 *                      item, Up opens it on the last; Up / Down / Home / End move, Enter or
 *                      Space runs an item, Esc closes and returns focus to the button, Tab
 *                      leaves. A pointer press outside closes it.
 */
import { html, useId, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { BENCHMARK_IDS, offeredIn, reformById } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { downloadCsv, openBrief, openHearing } from "../lib/exports.js";
import { hrefFor, route, scenario, showToast } from "../state/store.js";
import { Icon } from "./icons.js";
import { closingProps, usePresence } from "./motion.js";

/** Copy the address (the full scenario) and say so. */
export async function shareLink() {
  const url = location.href;
  try {
    if (!navigator.clipboard) throw new Error("no clipboard");
    await navigator.clipboard.writeText(url);
    showToast("Link copied");
  } catch {
    // Fallback for browsers or contexts without the async clipboard.
    const box = document.createElement("textarea");
    box.value = url;
    box.setAttribute("readonly", "");
    box.style.position = "fixed";
    box.style.opacity = "0";
    document.body.appendChild(box);
    box.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    box.remove();
    showToast(ok ? "Link copied" : "Copy the address bar: it holds the full scenario", 3200);
  }
}

/**
 * The scenario the screen in view shows, which every export, the Slides link and the question
 * box use. The Reform screen runs its reform alone (`{reforms: [id]}`) and Compare runs the five
 * benchmarks together, whatever the address switches on; every other screen shows the address's
 * scenario. Assumption changes and the housing-cycle preset always come along.
 */
export function viewScenario(sc = scenario.value, r = route.value) {
  if (r.name === "reform" && offeredIn(r.param, sc.state)) return { ...sc, reforms: [r.param] };
  if (r.name === "compare") return { ...sc, reforms: [...BENCHMARK_IDS] };
  return sc;
}

/** The scenario in words, for the Share and export menu: "Development fee cut, Pennsylvania". */
export function scenarioWords(sc) {
  const list = sc.reforms || [];
  const same = list.length === BENCHMARK_IDS.length && BENCHMARK_IDS.every((id) => list.includes(id));
  const what = !list.length
    ? "Current law (the baseline only)"
    : same
      ? "All five reforms together"
      : list.map((id) => reformById(id)?.name || id).join(" + ");
  const changed = Object.keys(sc.overrides || {}).length || (sc.preset && sc.preset !== "central");
  return `${what}, ${stateName(sc.state)}${changed ? ", with your assumption changes" : ""}`;
}

/** The four exports. Each is made from the current scenario's engine run. */
export const EXPORTS = [
  // The download is an HTML page (print it to PDF); the Hearing brief is the short brief.
  { id: "brief", label: "Full record (HTML)", hint: "Every number with its source; print to PDF", ready: true },
  { id: "slides", label: "Slides (PDF)", hint: "One slide per page", ready: true },
  { id: "csv", label: "Table (CSV)", hint: "Every result with its range", ready: true },
  { id: "hearing", label: "Hearing brief (PDF)", hint: "Two pages: question, range, baseline, limits", ready: true },
];

/** Run an export of the scenario on screen. */
export function runExport(item) {
  const sc = viewScenario();
  if (item.id === "brief") openBrief(sc);
  else if (item.id === "hearing") openHearing(sc);
  else if (item.id === "csv") downloadCsv(sc);
  else if (item.id === "slides") {
    if (route.value.name !== "slides") location.hash = hrefFor("slides", "", sc);
    // Let the slides render before the print dialog opens.
    setTimeout(() => window.print(), 600);
  }
}

/**
 * The one "Share and export" menu. `slides` adds "Open slides" (a real link, so its address
 * can be copied or opened in a new tab like any link).
 */
export function ShareMenu({ compact = false, slides = true, more = [] }) {
  const [open, setOpen] = useState(false);
  // Which item takes focus when the menu opens: 0 (first) or -1 (last, from the Up key).
  const [start, setStart] = useState(0);
  const root = useRef(null);
  const button = useRef(null);
  const items = useRef([]);
  const menuId = `share-menu-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [shown, closing] = usePresence(open);
  const sc = viewScenario();
  // Named at the top of the menu (and in its label), so the reader sees what they will get.
  const words = scenarioWords(sc);
  // In a panel header the button sits near the panel's left edge, which clips anything that
  // hangs past it, so the compact menu opens to the right of its button (`.menu-panel.is-compact`
  // in css/app.css).

  const close = (refocus) => {
    setOpen(false);
    if (refocus) button.current?.focus();
  };
  const openAt = (at) => {
    setStart(at);
    setOpen(true);
  };

  useLayoutEffect(() => {
    if (!open) return undefined;
    const list = items.current.filter(Boolean);
    (start < 0 ? list[list.length - 1] : list[0])?.focus();
    const onDown = (e) => {
      if (root.current && !root.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [open]);

  const onMenuKey = (e) => {
    const list = items.current.filter(Boolean);
    const at = list.indexOf(document.activeElement);
    const go = (i) => list[(i + list.length) % list.length]?.focus();
    if (e.key === "ArrowDown") go(at + 1);
    else if (e.key === "ArrowUp") go(at - 1);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(list.length - 1);
    else if (e.key === "Escape") close(true);
    else if (e.key === "Tab") close(false);
    // A link does not run on Space by itself; a menu item should.
    else if (e.key === " " && document.activeElement?.tagName === "A") document.activeElement.click();
    else return;
    if (e.key !== "Tab") e.preventDefault();
    e.stopPropagation();
  };

  const onButtonKey = (e) => {
    if (open) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      openAt(0);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      openAt(-1);
    }
  };

  let n = 0;
  const slot = () => {
    const i = n++;
    return (el) => {
      items.current[i] = el;
    };
  };
  items.current = [];

  return html`<div class="menu share-menu" ref=${root}>
    <button type="button" class=${compact ? "btn btn-quiet btn-xs ra-btn" : "btn btn-primary"} ref=${button} aria-haspopup="menu"
      aria-expanded=${open ? "true" : "false"} aria-controls=${menuId} data-testid="share-menu-button"
      aria-label=${compact ? "Share and export" : undefined} title=${compact ? "Share the link, open the slides, or export a brief or a table" : undefined}
      onClick=${() => (open ? close(false) : openAt(0))} onKeyDown=${onButtonKey}>
      <${Icon} name="link" size=${compact ? 15 : 18} /><span class=${compact ? "btn-label" : ""}>${compact ? "Share & export" : "Share and export"}</span><${Icon} name="chevronDown" size=${14} />
    </button>
    ${shown &&
    html`<div class=${`menu-panel ${compact ? "is-compact" : ""} ${closing ? "is-closing" : ""}`} id=${closing ? undefined : menuId}
        role=${closing ? undefined : "menu"} aria-label=${closing ? undefined : `Share and export: ${words}`} onKeyDown=${onMenuKey}
        data-testid=${closing ? undefined : "share-menu"} ...${closingProps(closing)}>
      <p class="menu-hint menu-scope" aria-hidden="true"
        data-testid="export-scope">For: ${words}</p>
      <button type="button" role="menuitem" class="menu-item" tabindex="-1" ref=${slot()}
        onClick=${() => {
          close(true);
          shareLink();
        }}>
        <span class="menu-label">Share link</span>
        <span class="menu-hint">Copy an address that holds the whole scenario</span>
      </button>
      ${slides &&
      html`<a role="menuitem" class="menu-item" tabindex="-1" ref=${slot()} href=${hrefFor("slides", "", sc)}
          onClick=${() => setOpen(false)}>
        <span class="menu-label">Open slides</span>
        <span class="menu-hint">Present the results in the browser</span>
      </a>`}
      <div role="separator" class="menu-sep"></div>
      ${EXPORTS.map(
        (item) => html`<button type="button" role="menuitem" class="menu-item" tabindex="-1" ref=${slot()}
            aria-disabled=${item.ready ? undefined : "true"}
            onClick=${() => {
              close(true);
              runExport(item);
            }}>
          <span class="menu-label">${item.label}</span>
          <span class="menu-hint">${item.ready ? item.hint : "Available once results exist"}</span>
        </button>`,
      )}
      ${more.length > 0 && html`<div role="separator" class="menu-sep"></div>`}
      ${more.map(
        (item) => html`<button type="button" role="menuitem" class="menu-item" tabindex="-1" ref=${slot()}
            data-testid=${`menu-${item.id}`}
            onClick=${() => {
              close(true);
              item.run();
            }}>
          <span class="menu-label">${item.label}</span>
          <span class="menu-hint">${item.hint}</span>
        </button>`,
      )}
    </div>`}
  </div>`;
}

/** The scenario's one action button (the Share and export menu), for a panel header or a page head. */
export function ScenarioActions({ compact = false, slides = true, label = "Share and export", more = [] }) {
  return html`<div class=${`scenario-actions ${compact ? "is-compact" : ""}`} role="group" aria-label=${label}>
    <${ShareMenu} compact=${compact} slides=${slides} more=${more} />
  </div>`;
}
