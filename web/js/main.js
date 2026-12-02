/**
 * Entry point. Mounts the app: the top menu bar (ui/topbar.js, on every page), then the intro
 * page at the bare address ("#/"), else the shell
 * (one full-screen map with the side panels, chat box and legend, ui/shell.js), the Methods &
 * GitHub page (screens/method.js `MethodPage`, a plain document at #/method) and the toast. The slides view covers the shell, which stays mounted
 * underneath, so the map is not drawn again when the slides close.
 * Vite bundles this file, everything it imports and the stylesheets below into web/dist/.
 * The stylesheets are imported here, in this order, so the cascade is the same in
 * `npm run dev` and in the build.
 */
import "maplibre-gl/dist/maplibre-gl.css";
import "../css/fonts.css";
import "../css/tokens.css";
import "../css/app.css";
import "../css/slides.css";
import "../css/shell.css";
import "../css/topbar.css";
import "../css/theme.css";
import "../css/layout.css";
import "../css/legend.css";
import { stateName } from "./content/states.js";
import { html, render, useEffect } from "./lib/html.js";
import { CompareMode } from "./screens/compare.js";
import { IntroScreen } from "./screens/intro.js";
import { MethodPage } from "./screens/method.js";
import { PlaceMode } from "./screens/place.js";
import { ReformMode } from "./screens/reform.js";
import { SlidesScreen } from "./screens/slides.js";
import { StateMode } from "./screens/state.js";
import { atIntro, enableIntro, navigate, route, scenario, startRouter } from "./state/store.js";
import { Shell } from "./ui/shell.js";
import { Toast } from "./ui/toast.js";
import { openTour, SiteBar } from "./ui/topbar.js";

const MODES = {
  state: StateMode,
  reform: ReformMode,
  compare: CompareMode,
  place: PlaceMode,
};

const TITLES = { state: "State", reform: "Reform", compare: "Compare", place: "Place", method: "Methods & GitHub", slides: "Slides" };

let shellSeen = false;

function App() {
  const intro = atIntro.value;
  const name = route.value.name;
  const title = intro ? "Welcome" : TITLES[name] || "State";
  const place = stateName(scenario.value.state);
  useEffect(() => {
    document.title = `${title} · ${place} · VisionHousing`;
    document.body.dataset.route = intro ? "intro" : name;
  }, [name, title, place, intro]);
  const slides = !intro && name === "slides";
  // Methods & GitHub is a plain page: no map, no panels.
  const method = !intro && name === "method";
  // The shell mounts the first time a tool screen is shown and then stays (hidden under the
  // slides and the Methods page), so going back to the tool needs no new map.
  if (!intro && !slides && !method) shellSeen = true;
  return html`<a class="skip-link" href="#main" onClick=${(e) => {
      e.preventDefault();
      document.getElementById("main")?.focus();
    }}>Skip to content</a>
    <${SiteBar} />
    ${intro && html`<${IntroScreen} onOpen=${() => navigate("state")} onTour=${openTour} />`}
    ${!intro && shellSeen && html`<${Shell} modes=${MODES} hidden=${slides || method} />`}
    ${slides && html`<${SlidesScreen} />`}
    ${method && html`<${MethodPage} />`}
    <${Toast} />`;
}

enableIntro();
startRouter();
const root = document.getElementById("app");
root.textContent = ""; // remove the "Loading…" note before the first render
render(html`<${App} />`, root);
