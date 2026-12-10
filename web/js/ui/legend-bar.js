/**
 * The legend folded into one line (the "legend bar"), at the foot of the right column under the
 * results.
 *
 *   Legend   Little effect ■■■ Adds a lot                                  ⌃
 *
 * On a wide screen the legend starts folded, so the results above it get the column's full
 * height; the bar keeps what the colours mean readable in one line: the title "Legend", then the
 * map's colour classes as small swatches between the lowest and the highest class word (the
 * engine's own words, as the open legend shows them). A key with no plain colour classes (a
 * custom key, such as the projection's or the district's, or no reform on) shows its one line of
 * what the map shades instead. A press, Enter or Space opens the legend in place
 * (state/store.js `setLegendMin`, kept for this browser tab) and puts the focus on its fold
 * button; the fold button folds it back to this bar.
 *
 * It is a disclosure button: `aria-expanded` is false and `aria-controls` names the legend's
 * region (`LEGEND_PANEL_ID`, the open legend's wrapper in ui/shell.js), so a screen reader hears
 * "Legend, collapsed". Nothing here is computed: the words and colours are the map reply's.
 */
import { html } from "../lib/html.js";
import { setLegendMin } from "../state/store.js";
import { Icon } from "./icons.js";
import { CLASS_COLOURS, GAP_CLASSES, LIGHT_FILLS, MEASURE_COLOURS, measuresOf } from "./map.js";

/** The id of the open legend's region (ui/shell.js), named by the bar and the fold button. */
export const LEGEND_PANEL_ID = "map-legend-panel";

/**
 * The plain key's colour classes, in the legend's order: [{ id, word, fill }]. The same choice
 * the open legend (ui/map.js `MapLegend`) makes: a measure the reply carries uses its own
 * classes and palette; otherwise the reply's classes, only while a reform is on. `classes` and
 * `palette` give another map's classes (the back-test error map). The special classes (no
 * baseline, unknown, not measured) are left out: the bar shows the colour ramp only.
 */
export function keySwatches({ map = null, measure = "change", classes = null, palette = CLASS_COLOURS }) {
  let list = classes;
  let pal = palette;
  if (!list) {
    const spec = measure !== "change" && measuresOf(map).some(([id]) => id === measure)
      ? (map?.measures || []).find((x) => x.id === measure)
      : null;
    if (spec) {
      list = spec.classes;
      pal = MEASURE_COLOURS;
    } else if (map?.reforms?.length > 0) list = map?.classes || [];
    else return [];
  }
  return (list || [])
    .filter((c) => c.id !== "no_base" && !GAP_CLASSES.includes(c.id) && pal[c.id])
    .map((c) => ({ id: c.id, word: c.word || c.label || "", fill: pal[c.id] }));
}

/** The folded legend: one line, a button that opens the legend. */
export function LegendBar({ swatches = [], layer = "" }) {
  const lo = swatches[0];
  const hi = swatches.length > 1 ? swatches[swatches.length - 1] : null;
  return html`<button type="button" class="legend-bar" data-testid="legend-bar" data-zone="legend" aria-expanded="false"
      aria-controls=${LEGEND_PANEL_ID} title=${layer ? `Show the legend: ${layer}` : "Show the legend"}
      onClick=${() => {
        setLegendMin(false);
        requestAnimationFrame(() => document.querySelector('[data-testid="legend-fold"]')?.focus({ preventScroll: true }));
      }}>
    <span class="lb-name">Legend</span>
    ${lo
      ? html`<span class="lb-key" data-testid="legend-bar-key">
          ${lo.word && html`<span class="lb-word">${lo.word}</span>`}
          <span class="lb-ramp" aria-hidden="true">${swatches.map(
            (s) => html`<i key=${s.id} data-class=${s.id} class=${LIGHT_FILLS.has(s.fill) ? "is-light" : ""} style=${`background: var(${s.fill})`}></i>`,
          )}</span>
          ${hi?.word && html`<span class="visually-hidden"> to </span><span class="lb-word">${hi.word}</span>`}
        </span>`
      : html`<span class="lb-layer" data-testid="legend-bar-layer">${layer || "No reform on"}</span>`}
    <span class="visually-hidden">${lo && layer ? `. ${layer}` : ""}. Show the legend</span>
    <${Icon} name="chevronUp" size=${14} />
  </button>`;
}
