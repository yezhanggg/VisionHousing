#!/usr/bin/env node
/**
 * The word check: one vocabulary on screen (PRODUCT_SPINE.md §2 rule 5).
 *
 * The words are: likely range, middle, homes added, baseline, current law, evidence grade.
 * The glossary (web/js/content/glossary.js, `RETIRED`) lists the old synonyms it retires,
 * each with its replacement. This script reads every file under web/js (the .js files and
 * the content .json files, not the county shapes) and fails when a retired word is back,
 * printing file:line, the word and what to write instead. Placeholders count too: "Soon" and
 * "coming soon" are never shown (§5: no placeholders).
 *
 * Run: `node web/scripts/word-check.mjs` (exit 0 = clean, 1 = a hit). `make docs` and
 * tests/test_word_check.py run it. No network, no build; Node 18+.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const JS = join(here, "..", "js");
// answers.json is generated from assumptions/answers.yaml (the Ask box's question words, which
// must still recognise a reader's own words such as "current rules"); its shown answers are
// checked where that file is written, not here.
const SKIP = new Set(["us-counties.json", "answers.json"]);
const GLOSSARY = join(JS, "content", "glossary.js");

const { RETIRED } = await import(new URL(`file://${GLOSSARY}`).href);
const PLACEHOLDERS = { "coming soon": "hide it, or the one local-app line (lib/api.js LOCAL_LINE)" };

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) return files(p);
    return /\.(js|json)$/.test(name) && !SKIP.has(name) ? [p] : [];
  });
}

const words = { ...RETIRED, ...PLACEHOLDERS };
const hits = [];
for (const file of files(JS)) {
  if (file === GLOSSARY) continue; // the list itself
  const lines = readFileSync(file, "utf8").split("\n");
  lines.forEach((line, i) => {
    const low = line.toLowerCase();
    for (const [old, use] of Object.entries(words)) {
      if (low.includes(old)) hits.push(`${relative(join(JS, ".."), file)}:${i + 1}: "${old}" -> ${use}`);
    }
    // "Soon" as a shown word (a quoted string or a label), never the variable name `soon`.
    if (/["'`>]\s*soon\b/i.test(line)) hits.push(`${relative(join(JS, ".."), file)}:${i + 1}: "Soon" -> hide it, or LOCAL_LINE`);
  });
}

if (hits.length) {
  console.error(`word check: ${hits.length} retired word(s) on screen`);
  for (const h of hits) console.error(`  ${h}`);
  process.exit(1);
}
console.log(`word check: clean (${Object.keys(RETIRED).length} retired words, ${files(JS).length - 1} files)`);
