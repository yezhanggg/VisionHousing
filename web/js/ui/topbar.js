/**
 * The top menu bar: one bar for the whole site, on the home page, on every screen of the tool
 * and on the slides. It is mounted once, in main.js, above whatever page is in view.
 *
 * Look: a floating glass pill, 54 px tall, fixed and centred 16 px from the top of the window,
 * with one full-pill button per page (a line icon and the page's name). The page in view is a
 * dark chip and is not a link. The bar is the same on every page: the same place, the same
 * size, the labels always shown; it never moves, folds or animates when the page changes, and
 * pointing at a link only changes its colour.
 *
 * On the tool's screens it tucks away into a short dash in a small rounded outline (the ring).
 * Pointing at it (after a short pause, so passing by does not flicker), keyboard focus or a tap
 * opens it: the ring grows into the bar's glass pill (width, height and colour, eased), the
 * dash fades, and the links fade and slide in one after another; leaving reverses it after a
 * short pause. The pill keeps its own box the whole time and the ring is an overlay, so nothing
 * under the bar moves. These moves run only once the bar has sat tucked for a moment, so
 * arriving on or leaving the tool is instant; with reduced motion every change is instant.
 *
 * Under the bar, on a person's first visit to the tool, sits the tour offer (ui/tour.js
 * `TourOffer`: "New here? Take a 1-minute tour"); "Start tour" opens the tool guide.
 *
 * Links, in order: Home ("#/"), Tool (the tool's screen last in view, with the scenario) and
 * Methods & GitHub ("#/method": one page with the method, the data and the project's code on
 * GitHub). The Slides screen is reached from the results (Share and export, the story). The tool's own
 * screens (State, Reform, Compare) are the Results panel's tabs (the reforms on, by name, and
 * Why: ui/controls.js `ResultTabs`; a county opens at the top of the results) and its "Compare
 * with other reforms" button (ui/compare-menu.js); the guided tour sits in the left panel's
 * foot, not in this bar.
 *
 * On a phone the bar is compact, with short labels always shown (Home, Tool, Methods; the full
 * name stays for screen readers and as a tooltip), the same on every page.
 *
 * Styles: css/topbar.css (imported by main.js after the shell's sheet). The bar's height is
 * the token `--site-bar-space` there; the home page and the tool keep their content clear of it.
 */
import { effect, signal } from "@preact/signals";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { atIntro, defaultReform, hrefFor, route, scenario, startTour, tourOfferAsked, tourOpen } from "../state/store.js";
import { Icon } from "./icons.js";
import { answerOffer, offerFirstVisit, TourOffer } from "./tour.js";

/** How long the tool is on screen before the first-visit tour offer comes in. */
const OFFER_DELAY = 900;

/**
 * The tool's three screens (the Results tabs name them in plain words: ui/controls.js
 * `RESULT_TABS`). A county is part of the Answer (the State screen), not a screen of its own.
 */
export const TABS = [
  { name: "state", label: "State", icon: "sliders" },
  { name: "reform", label: "Reform", icon: "funnel" },
  { name: "compare", label: "Compare", icon: "compare" },
];

/** The home page (the intro). */
export const HOME_HREF = "#/";
/** The project's public code. */
export const GITHUB_HREF = "https://github.com/yezhanggg/VisionHousing";

/**
 * Every link in the bar. "Methods & GitHub" is one page, the #/method screen: the method, the
 * data and the link to the project's code. The slides open from the right panel's Share and
 * export menu and from the story's last page.
 */
export const PAGES = [
  { name: "home", label: "Home", icon: "home" },
  { name: "tool", label: "Tool", icon: "sliders" },
  { name: "method", label: "Methods & GitHub", short: "Methods", icon: "book" },
];

const TOOL_SCREENS = TABS.map((t) => t.name);

/**
 * The tool's screen last in view (State, Reform or Compare, with the county open on the
 * Answer): where "Tool" goes back to.
 */
const lastTool = signal({ name: "state", param: "", county: "" });
// (It reads only the route: `atIntro` must not be read before main.js turns the intro on.)
effect(() => {
  const r = route.value;
  if (TOOL_SCREENS.includes(r.name)) lastTool.value = { name: r.name, param: r.param, county: r.county };
});

/** The address a link goes to, with the scenario in view. */
export function tabHref(name) {
  if (name === "home") return HOME_HREF;
  if (name === "github") return GITHUB_HREF;
  if (name === "tool") {
    const last = lastTool.value;
    const screen = last.name;
    return screen === "reform" ? hrefFor("reform", last.param || defaultReform()) : hrefFor(screen, "", scenario.value, last.county);
  }
  return name === "reform" ? hrefFor("reform", defaultReform()) : hrefFor(name);
}

/** The page in view: "home" on the intro, "tool" on any of the three screens, else the route. */
export function currentPage() {
  if (atIntro.value) return "home";
  const name = route.value.name;
  return TOOL_SCREENS.includes(name) ? "tool" : name;
}

/**
 * Open the tool guide. On a tool screen it starts there; from anywhere else (the home page,
 * the slides, Methods) the State screen opens first and the guide starts once it has drawn.
 * The guide's own steps switch a reform on where it needs one, and undo it at the end.
 */
export function openTour() {
  if (!atIntro.peek() && TOOL_SCREENS.includes(route.peek().name)) {
    startTour();
    return;
  }
  location.hash = hrefFor("state", "", scenario.peek());
  setTimeout(() => {
    tourOpen.value = true;
  }, 0);
}

/** A link's label: the full name, and on a phone a short one (the full name stays for screen readers). */
function Label({ p }) {
  if (!p.short) return html`<span class="site-label">${p.label}</span>`;
  return html`<span class="site-label"><span class="site-label-long">${p.label}</span><span class="site-label-short" aria-hidden="true">${p.short}</span></span>`;
}

/**
 * The tour offer's host: shown once, on a person's first visit to the tool (ui/tour.js
 * `offerFirstVisit`), after the tool has had a moment to draw. A tour opened another way (the
 * "?" or the left panel's Tour) counts as the answer.
 */
function useTourOffer(tool) {
  const [offer, setOffer] = useState(false);
  const made = useRef(false);
  useEffect(() => {
    if (!tool || made.current || !offerFirstVisit(tourOfferAsked)) return undefined;
    const t = setTimeout(() => {
      made.current = true;
      if (!tourOpen.peek()) setOffer(true);
    }, OFFER_DELAY);
    return () => clearTimeout(t);
  }, [tool]);
  const touring = tourOpen.value;
  useEffect(() => {
    if (offer && touring) {
      answerOffer("start");
      setOffer(false);
    }
  }, [offer, touring]);
  const answer = (start) => {
    setOffer(false);
    if (start) openTour();
  };
  return { shown: offer && tool && !touring, answer };
}

export function SiteBar() {
  const now = currentPage();
  const bar = useRef(null);
  // Read the scenario and the last screen so every link follows them.
  void scenario.value;
  void lastTool.value;
  // On the tool's screens the bar tucks away into a small dash in a rounded outline; it opens
  // on hover, on keyboard focus (Tab reaches its links as before) and on a tap (touch). The
  // pill keeps its place and size while tucked (only its opacity changes), so the panels and
  // the map's free area never move. The home page, Methods and the slides keep it open.
  const tool = now === "tool";
  const [open, setOpen] = useState(false);
  const head = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => {
      if (!head.current?.contains(e.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", away, true);
    return () => document.removeEventListener("pointerdown", away, true);
  }, [open]);
  useEffect(() => setOpen(false), [now, route.value.name]);
  // Esc closes the bar opened by the pointer or a tap, without moving the pointer (it stays
  // shut until the pointer leaves and comes back); with the keyboard in it, Esc sends the
  // keyboard on to the page's main content, which also closes it.
  const [hushed, setHushed] = useState(false);
  useEffect(() => {
    if (!tool) return undefined;
    const onKey = (e) => {
      if (e.key !== "Escape" || e.defaultPrevented) return;
      const box = head.current;
      if (!box) return;
      const inside = box.contains(document.activeElement);
      if (!inside && !open && !box.matches(":hover")) return;
      setOpen(false);
      setHushed(true);
      if (inside) {
        e.preventDefault();
        document.getElementById("main")?.focus({ preventScroll: true });
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [tool, open]);
  // The open and close moves are switched on two frames after the bar tucks (css/topbar.css
  // `.is-armed`), so arriving on the tool never plays them.
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    if (!tool) {
      setArmed(false);
      return undefined;
    }
    let second = 0;
    const first = requestAnimationFrame(() => {
      second = requestAnimationFrame(() => setArmed(true));
    });
    return () => {
      cancelAnimationFrame(first);
      cancelAnimationFrame(second);
    };
  }, [tool]);
  // Leaving the tool while the bar opens (a click on one of its links): its moves end at once,
  // so the bar never animates when the page changes.
  useLayoutEffect(() => {
    if (tool) return;
    for (const a of head.current?.getAnimations?.({ subtree: true }) || []) {
      try {
        a.finish();
      } catch {
        /* nothing to finish */
      }
    }
  }, [tool]);
  // The pill's size, so the ring knows what to grow into (a font swap or a phone turn changes it).
  useLayoutEffect(() => {
    const pill = bar.current;
    const box = head.current;
    if (!pill || !box) return undefined;
    const keep = () => {
      box.style.setProperty("--pill-w", `${pill.offsetWidth}px`);
      box.style.setProperty("--pill-h", `${pill.offsetHeight}px`);
    };
    keep();
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(keep);
    ro?.observe(pill);
    return () => ro?.disconnect();
  }, []);
  const offer = useTourOffer(tool);
  const cls = ["site-bar", tool && "is-tucked", tool && armed && "is-armed", tool && open && "is-open", tool && hushed && "is-hushed"]
    .filter(Boolean).join(" ");
  return html`<header class=${cls} ref=${head} onPointerLeave=${() => setHushed(false)}>
    ${tool && html`<span class="bar-ring" aria-hidden="true"></span>`}
    ${tool && html`<button type="button" class="bar-tab" tabindex="-1" aria-hidden="true" data-testid="bar-tab"
        onClick=${() => setOpen(!open)}><span class="bar-dash"></span></button>`}
    <nav class="site-pill" aria-label="Pages" data-zone="nav" ref=${bar}>
      <ul class="site-links">
        ${PAGES.map((p, i) => {
          const here = p.name === now;
          const outside = p.name === "github";
          return html`<li key=${p.name} style=${`--i:${i}`}>
            ${here
              ? html`<span class="site-link is-here" aria-current="page" data-page=${p.name} title=${p.label}>
                  <${Icon} name=${p.icon} size=${16} /><${Label} p=${p} /></span>`
              : html`<a class="site-link" href=${tabHref(p.name)} data-page=${p.name} title=${p.label}
                  target=${outside ? "_blank" : undefined} rel=${outside ? "noopener noreferrer" : undefined}>
                  <${Icon} name=${p.icon} size=${16} /><${Label} p=${p} />${outside ? html`<span class="visually-hidden"> (opens in a new tab)</span>` : null}</a>`}
          </li>`;
        })}
      </ul>
    </nav>
  </header>
  ${offer.shown && html`<${TourOffer} onAnswer=${offer.answer} />`}`;
}
