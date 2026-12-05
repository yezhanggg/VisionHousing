/**
 * Downloads of the current scenario, made by the engine (never by the browser):
 *   csv   every state and county record of the run, each row stamped with the three
 *         fingerprints (GET /export/csv, or the exported file on the static site)
 *   html  the print-ready brief from the report writer (GET /export/html), saved as a page;
 *         open it and use the browser's Print to save a PDF
 *   hearing  the two-page hearing brief (GET /export/hearing, src/visionhousing/report/
 *         hearing.py), opened in a new tab to print; when this build cannot give it, the
 *         reason is said instead
 */
import { showToast } from "../state/store.js";
import { BENCHMARK_IDS } from "../content/reforms.js";
import { api, COMBO_ONLY, downloadName, hearingBrief, LOCAL_ONLY } from "./api.js";

function why(sc) {
  return Object.keys(sc.overrides || {}).length ? LOCAL_ONLY : COMBO_ONLY;
}

function follow(url, name = "") {
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

/**
 * Download `url` saved as `name` (the state and the reforms, `downloadName`). The back end's
 * own file name holds only the data fingerprint, and a server's name wins over the link's, so
 * the file is read here and saved from memory under the scenario's name. If that read fails,
 * the plain link is followed instead (the server's name, the same file).
 */
async function save(url, name) {
  try {
    const reply = await fetch(url);
    if (!reply.ok) throw new Error(String(reply.status));
    const href = URL.createObjectURL(await reply.blob());
    follow(href, name);
    setTimeout(() => URL.revokeObjectURL(href), 60000);
  } catch {
    follow(url, name);
  }
}

/** Download the engine's CSV of a scenario. */
/** The line shown while an export is being made (a package run takes longest). */
export function preparing(sc, what) {
  return (sc?.reforms || []).length > 1
    ? `Preparing ${what} for all the reforms together… this can take a minute.`
    : `Preparing ${what}…`;
}

export async function downloadCsv(sc) {
  const url = await api.exportUrl("csv", sc);
  if (!url) return showToast(why(sc), 3600);
  // A package's file is made on request and can take a while: say so until the save starts.
  showToast(preparing(sc, "the table"), 60000);
  await save(url, downloadName("csv", sc, BENCHMARK_IDS));
  showToast("Downloading the table");
}

/** Save the engine's brief of a scenario (a print-ready page). */
export async function openBrief(sc) {
  const url = await api.exportUrl("html", sc);
  if (!url) return showToast(why(sc), 3600);
  showToast(preparing(sc, "the full record"), 60000);
  await save(url, downloadName("html", sc, BENCHMARK_IDS));
  showToast("Full record saved: open it and print to PDF", 3200);
}

/** Open the two-page hearing brief of a scenario in a new tab, or say why it cannot open. */
export async function openHearing(sc) {
  const { url, reason } = await hearingBrief(sc);
  if (!url) return showToast(reason || why(sc), 4200);
  window.open(url, "_blank", "noopener");
  showToast("Hearing brief opened: print it to PDF", 3200);
}
