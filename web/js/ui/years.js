/**
 * The past years of the timeline (ui/projection.js): homes permitted in each year 2000-2025,
 * county by county.
 *
 * Data: GET /states/ST/permit-years (`api.permitYears`; the saved ST/permit-years.json first).
 * The server adds up the permit table's building sizes, divides by each county's housing units
 * and puts every county-year in one of four fixed classes (breaks in assumptions/decision.yaml);
 * the browser divides nothing. A county-year with no permit record has no class ("nodata",
 * hatched on the map) and no number.
 */
import { api } from "../lib/api.js";
import { useJson } from "../lib/data.js";

/** The permit-years reply while the timeline is on (loaded once per state; nothing while off). */
export function usePermitYears(state, on) {
  return useJson(on ? `permit-years:${state}` : "", () => api.permitYears(state), state);
}

/**
 * One past year of a county row: {cls, units, imputed}. `units` is the server's text for the
 * homes permitted ("" when the year has no record); `cls` is "nodata" then.
 */
export function pastCell(reply, row, year) {
  const i = (reply?.years || []).indexOf(year);
  const units = i >= 0 ? row?.units?.[i] : null;
  const shown = i >= 0 ? row?.shown?.units?.[i] : "";
  const has = units !== null && units !== undefined && shown && shown !== "—";
  return {
    cls: (i >= 0 && row?.class?.[i]) || "nodata",
    units: has ? String(shown) : "",
    imputed: Boolean(i >= 0 && row?.imputed?.[i]),
  };
}

/** Each county's class in a past year (for the map). */
export function pastClasses(reply, year) {
  const out = {};
  for (const row of reply?.counties || []) out[row.fips] = pastCell(reply, row, year).cls;
  return out;
}

/** The state's homes permitted in a past year (the server's sum), or null. */
export function pastTotal(reply, year) {
  const r = (reply?.state_past || []).find((x) => x.year === year);
  return r && Number.isFinite(r.units) ? r.units : null;
}
