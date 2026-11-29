/**
 * The steering bar at the top of the left column, over the left panel (there is no top bar).
 *
 *   BackHome      a small, quiet back button (a chevron): it goes to the home page (the intro,
 *                 "#/"), which also holds Method & data ("#method").
 *   ModeSwitcher  State · Reform · Compare · Place, a compact segmented row beside it. A soft
 *                 pill glides under the current screen; a light highlight follows the pointer.
 *                 The map stays put when the screen changes; only the side panels change
 *                 (ui/shell.js). Method & data lives on the home page now; its old route
 *                 ("#/method?...") still opens the screen for links and bookmarks, with no tab
 *                 lit.
 *
 * The top centre of the map is "Map shows" (ui/map-shows.js), the one layer control.
 * The links are plain links to the routes (#/state, #/reform/adu ...), so share links, Back
 * and Forward keep working.
 */
import { html, useEffect, useLayoutEffect, useRef } from "../lib/html.js";
import { defaultReform, hrefFor, INTRO_METHOD_HASH, route } from "../state/store.js";
import { Icon } from "./icons.js";
import { reducedMotion } from "./motion.js";

export const TABS = [
  { name: "state", label: "State", icon: "sliders" },
  { name: "reform", label: "Reform", icon: "funnel" },
  { name: "compare", label: "Compare", icon: "compare" },
  { name: "place", label: "Place", icon: "pin" },
];

/** The home page (the intro) and its Method & data section (store.js `INTRO_METHOD_HASH`). */
export const HOME_HREF = "#/";
export const METHOD_HREF = INTRO_METHOD_HASH;

export function tabHref(name) {
  return name === "reform" ? hrefFor("reform", defaultReform()) : hrefFor(name);
}

/** Slide `pill` under the element of `row` that matches `selector` (first placement instant). */
function useGlide(row, pill, current) {
  const placed = useRef(false);
  const place = () => {
    const box = row.current;
    const p = pill.current;
    if (!box || !p) return;
    const on = box.querySelector('[aria-current="page"]');
    if (!on || !on.offsetWidth) {
      p.style.opacity = "0";
      return;
    }
    p.classList.toggle("is-instant", !placed.current || reducedMotion());
    p.style.opacity = "1";
    p.style.width = `${on.offsetWidth}px`;
    p.style.transform = `translateX(${on.offsetLeft}px)`;
    placed.current = true;
    on.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  };
  useLayoutEffect(place, [current]);
  useEffect(() => {
    const again = () => {
      placed.current = false;
      place();
    };
    window.addEventListener("resize", again);
    document.fonts?.ready?.then(again).catch(() => {});
    return () => window.removeEventListener("resize", again);
  }, []);
}

/** The back button: home page. Icon only, with its name for screen readers and on hover. */
export function BackHome() {
  return html`<a class="back-home" href=${HOME_HREF} aria-label="Back to the home page" title="Back to the home page" data-zone="brand">
    <${Icon} name="chevronLeft" size=${18} />
  </a>`;
}

export function ModeSwitcher() {
  const current = route.value.name;
  const row = useRef(null);
  const glide = useRef(null);
  const halo = useRef(null);
  useGlide(row, glide, current);
  const over = (e) => {
    const tab = e.target.closest?.(".tab");
    const h = halo.current;
    if (!tab || !h) return;
    h.classList.toggle("is-instant", !h.classList.contains("is-on") || reducedMotion());
    h.style.width = `${tab.offsetWidth}px`;
    h.style.transform = `translateX(${tab.offsetLeft}px)`;
    h.classList.add("is-on");
  };
  return html`<nav class="switcher tabs" aria-label="Screens" ref=${row} data-zone="switch" onPointerOver=${over}
      onPointerLeave=${() => halo.current?.classList.remove("is-on")}>
    <span class="tabs-hover" aria-hidden="true" ref=${halo}></span>
    <span class="tabs-glide" aria-hidden="true" ref=${glide}></span>
    ${TABS.map(
      (t) => html`<a class="tab" href=${tabHref(t.name)} aria-current=${current === t.name ? "page" : undefined}>
        <span class="tab-label">${t.label}</span></a>`,
    )}
  </nav>`;
}
