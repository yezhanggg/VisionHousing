/**
 * Vite settings for the VisionHousing interface.
 *
 * - `npm run dev` serves web/ with instant reload and passes /api/... to the FastAPI back end
 *   on 127.0.0.1:8000 (start it with `make app-api` or `visionhousing serve`).
 * - `npm run build` writes the finished site to web/dist/. FastAPI serves that folder at `/`.
 * - `npm run build:static` writes the no-server version (VITE_DATA_MODE=static) for Vercel.
 * - Files in web/public/ are copied into dist/ as they are. The static-site data
 *   (web/public/data/, written by `visionhousing export-static`) arrives that way.
 *
 * - `VITE_BASEMAP=off` makes a build start with the optional map basemap switched off
 *   (the browser tests use it so they never reach the internet); readers can still turn it on.
 * - The assistant setting: `VISIONHOUSING_ASSISTANT=off`, or `assistant: "off"` in
 *   assumptions/static_site.yaml, builds the page with `VITE_ASSISTANT=off`: it never asks for
 *   the assistant and shows no model-backed extra (the Ask box only says the assistant is not
 *   available). The server reads the same two places (src/visionhousing/ask/switch.py).
 * - `VITE_TRACT_OUTLINES` lists the states whose census tract outlines are in
 *   web/public/data/tract-outlines/<ST>/ (scripts/gen_tract_outlines.py) when the site is
 *   built; the page asks for a county's outlines only in those states (lib/api.js).
 * - The hosted assistant: a static build (`--mode static`) with the assistant on and
 *   `hosted_ask: "on"` in assumptions/static_site.yaml (or `VISIONHOUSING_HOSTED_ASK=on`) sets
 *   `VITE_ASK_HOSTED=on`: the Ask box then asks the site's own `/api/ask` function
 *   (api/ask.py); when it is off or cannot be reached, the box says so in one line. Any other
 *   build sets it off. The model key never reaches the page: it is not a `VITE_` variable.
 *
 * - The submission documents: the slide deck (`deck/VisionHousing_deck.pdf`, built by
 *   scripts/build_deck.py) and the PDF copies of the Model and Assumptions Overview and the
 *   Policy Scenario Comparison (`docs/*.pdf`) are copied into dist/ under their own names
 *   (/VisionHousing_deck.pdf and so on), so the site and the app serve the same files the
 *   repository holds. The Methods & GitHub page links to them.
 *
 * One small plugin (that copy); the screens use htm templates in plain JavaScript, so
 * nothing needs compiling.
 */
import { copyFileSync, existsSync, readdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const SITE_FILE = new URL("../assumptions/static_site.yaml", import.meta.url);
const ON = ["on", "1", "yes", "true"];
const OFF = ["off", "0", "no", "false"];

/** "on" or "off": VISIONHOUSING_ASSISTANT first, then `assistant:` in static_site.yaml, else "on". */
export function assistantSetting(env = process.env, siteText = null) {
  const word = (raw, where) => {
    const w = String(raw).trim().toLowerCase();
    if (ON.includes(w)) return "on";
    if (OFF.includes(w)) return "off";
    throw new Error(`${where} must be on or off, not ${raw}`);
  };
  const raw = (env.VISIONHOUSING_ASSISTANT || "").trim();
  if (raw) return word(raw, "VISIONHOUSING_ASSISTANT");
  let text = siteText;
  if (text === null) {
    try {
      text = readFileSync(SITE_FILE, "utf8");
    } catch {
      return "on";
    }
  }
  const m = /^assistant:[ \t]*["']?([^"'\s#]+)["']?/m.exec(text);
  return m ? word(m[1], "static_site.yaml assistant") : "on";
}

/** "on" or "off": VISIONHOUSING_HOSTED_ASK first, then `hosted_ask:` in static_site.yaml, else "off". */
export function hostedAskSetting(env = process.env, siteText = null) {
  const raw = (env.VISIONHOUSING_HOSTED_ASK || "").trim().toLowerCase();
  if (raw) return ON.includes(raw) ? "on" : "off";
  let text = siteText;
  if (text === null) {
    try {
      text = readFileSync(SITE_FILE, "utf8");
    } catch {
      return "off";
    }
  }
  const m = /^hosted_ask:[ \t]*["']?([^"'\s#]+)["']?/m.exec(text);
  return m && ON.includes(m[1].toLowerCase()) ? "on" : "off";
}

/** The states with census tract outline files in `dir` ("PA,VT", sorted; "" for none). */
export function tractOutlineStates(dir = new URL("./public/data/tract-outlines/", import.meta.url)) {
  let names = [];
  try {
    names = readdirSync(dir);
  } catch {
    return "";
  }
  return names
    .filter((st) => /^[A-Z]{2}$/.test(st) && existsSync(new URL(`${st}/index.json`, dir)))
    .sort()
    .join(",");
}

const API_TARGET = process.env.VISIONHOUSING_API || "http://127.0.0.1:8000";

export default defineConfig(({ mode }) => {
  // `--mode static` (npm run build:static, used by vercel.json) builds the no-server site
  // that reads web/public/data/. It sets the switch here so no environment file is needed.
  if (mode === "static") process.env.VITE_DATA_MODE ||= "static";
  // The assistant setting, for every build: "off" leaves the chat and every model-backed
  // extra out of the page (lib/api.js ASSISTANT_OFF).
  process.env.VITE_ASSISTANT ||= assistantSetting();
  // The states whose tract outlines this build carries (a county's are read when it is picked).
  process.env.VITE_TRACT_OUTLINES ||= tractOutlineStates();
  // The hosted assistant (/api/ask beside the static site): only a static build with the
  // assistant on asks it; every other build leaves it out.
  const hosted = mode === "static" && process.env.VITE_ASSISTANT !== "off" && hostedAskSetting() === "on";
  process.env.VITE_ASK_HOSTED = hosted ? "on" : "off";
  return config;
});

/** The submission documents, copied beside the built pages (each skipped when it is not there). */
export const DECK_FILE = "VisionHousing_deck.pdf";
export const SITE_DOCS = [
  ["deck", DECK_FILE],
  ["docs", "VisionHousing_Model_and_Assumptions_Overview.pdf"],
  ["docs", "VisionHousing_Policy_Scenario_Comparison.pdf"],
];
function copyDocs() {
  let outDir = "";
  return {
    name: "visionhousing-docs",
    apply: "build",
    configResolved(c) {
      outDir = resolve(c.root, c.build.outDir);
    },
    closeBundle() {
      for (const [folder, name] of SITE_DOCS) {
        const from = fileURLToPath(new URL(`../${folder}/${name}`, import.meta.url));
        if (existsSync(from)) copyFileSync(from, resolve(outDir, name));
      }
    },
  };
}

const config = {
  root: ".",
  plugins: [copyDocs()],
  base: "/",
  publicDir: "public",
  build: {
    outDir: "dist",
    emptyOutDir: true,
    target: "es2022",
    sourcemap: false,
    // MapLibre is one large library loaded on demand by the map; do not warn about it.
    chunkSizeWarningLimit: 1200,
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: API_TARGET, changeOrigin: false },
    },
  },
  preview: {
    host: "127.0.0.1",
    port: 4173,
  },
};
