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
 * Links, in order: Home ("#/"), Tool (the tool's screen last in view, with the scenario) and
 * Methods & GitHub ("#/method": one page with the method, the data and the project's code on
 * GitHub). The Slides screen is reached from the results (Share and export, the story). The tool's own
 * screens (State, Reform, Compare, Place) and the guided tour are controls of the tool: they sit
 * at the top of the tool's left panel (`ToolNav`, below), not in this bar.
 *
 * On a phone the bar is compact, with short labels always shown (Home, Tool, Methods; the full
 * name stays for screen readers and as a tooltip), the same on every page.
 *
 * Styles: css/topbar.css (imported by main.js after the shell's sheet). The bar's height is
 * the token `--site-bar-space` there; the home page and the tool keep their content clear of it.
 */
import { effect, signal } from "@preact/signals";
import { html, useLayoutEffect, useRef } from "../lib/html.js";
import { atIntro, defaultReform, hrefFor, route, scenario, startTour, tourOpen } from "../state/store.js";
import { Icon } from "./icons.js";

/** The tool's four screens, in the order the left panel's screen switch shows them. */
export const TABS = [
  { name: "state", label: "State", icon: "sliders" },
  { name: "reform", label: "Reform", icon: "funnel" },
  { name: "compare", label: "Compare", icon: "compare" },
  { name: "place", label: "Place", icon: "pin" },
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

/** The tool's screen last in view (State, Reform, Compare or Place): where "Tool" goes back to. */
const lastTool = signal({ name: "state", param: "" });
// (It reads only the route: `atIntro` must not be read before main.js turns the intro on.)
effect(() => {
  const r = route.value;
  if (TOOL_SCREENS.includes(r.name)) lastTool.value = { name: r.name, param: r.param };
});

/** The address a link goes to, with the scenario in view. */
export function tabHref(name) {
  if (name === "home") return HOME_HREF;
  if (name === "github") return GITHUB_HREF;
  if (name === "tool") {
    const last = lastTool.value;
    const screen = last.name;
    return screen === "reform" ? hrefFor("reform", last.param || defaultReform()) : hrefFor(screen, screen === "place" ? last.param : "");
  }
  return name === "reform" ? hrefFor("reform", defaultReform()) : hrefFor(name);
}

/** The page in view: "home" on the intro, "tool" on any of the four screens, else the route. */
export function currentPage() {
  if (atIntro.value) return "home";
  const name = route.value.name;
  return TOOL_SCREENS.includes(name) ? "tool" : name;
}

/**
 * Open the guided tour. It walks through the State screen, so from any other page (the home
 * page, another screen, the slides) the State screen opens first, with the ADU reform on when
 * no reform is, and the tour starts once the screen has drawn.
 */
export function openTour() {
  if (!atIntro.peek() && route.peek().name === "state") {
    startTour();
    return;
  }
  const sc = scenario.peek();
  location.hash = hrefFor("state", "", sc.reforms.length ? sc : { ...sc, reforms: ["adu"] });
  setTimeout(() => {
    tourOpen.value = true;
  }, 0);
}

/** A link's label: the full name, and on a phone a short one (the full name stays for screen readers). */
function Label({ p }) {
  if (!p.short) return html`<span class="site-label">${p.label}</span>`;
  return html`<span class="site-label"><span class="site-label-long">${p.label}</span><span class="site-label-short" aria-hidden="true">${p.short}</span></span>`;
}

export function SiteBar() {
  const now = currentPage();
  const bar = useRef(null);
  // Read the scenario and the last screen so every link follows them.
  void scenario.value;
  void lastTool.value;
  return html`<header class="site-bar">
    <nav class="site-pill" aria-label="Pages" data-zone="nav" ref=${bar}>
      <ul class="site-links">
        ${PAGES.map((p) => {
          const here = p.name === now;
          const outside = p.name === "github";
          return html`<li key=${p.name}>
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
  </header>`;
}

/**
 * The tool's screen switch, at the top of the left panel on every screen of the tool: State,
 * Reform, Compare and Place (plain links with the scenario, so Back and a new tab work), and
 * the guided tour. The screen in view carries aria-current="page".
 */
/** The screen whose tab was pressed with the focus on it (ToolNav gives it the focus back). */
let refocusScreen = "";

export function ToolNav() {
  const name = route.value.name;
  void scenario.value;
  const nav = useRef(null);
  // A screen switch mounts a new left panel (and so a new screen switch): the tab just pressed
  // takes the focus back, so a keyboard user stays on the switch instead of falling to the page.
  useLayoutEffect(() => {
    if (!refocusScreen) return;
    const el = nav.current?.querySelector(`[data-screen="${refocusScreen}"]`);
    if (!el) return;
    refocusScreen = "";
    el.focus({ preventScroll: true });
  }, [name]);
  return html`<nav class="tool-nav" aria-label="Screens" data-testid="tool-nav" ref=${nav}>
    <div class="tool-tabs">
      ${TABS.map((t) => html`<a key=${t.name} class="tool-tab" href=${tabHref(t.name)} data-screen=${t.name}
          onClick=${(e) => {
            if (t.name !== name && e.currentTarget.contains(document.activeElement)) refocusScreen = t.name;
          }}
          aria-current=${t.name === name ? "page" : undefined}>
        <${Icon} name=${t.icon} size=${15} /><span>${t.label}</span></a>`)}
    </div>
    <button type="button" class="tool-tour tour-btn" title="Take the guided tour" onClick=${openTour}>
      <${Icon} name="play" size=${13} /><span class="visually-hidden">Take the tour</span>
    </button>
  </nav>`;
}
