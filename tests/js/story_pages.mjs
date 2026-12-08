/**
 * Runs the slide deck's pure helpers (web/js/content/slides.js: `slideRefs`, `pageOf`) in Node,
 * for tests/test_story_pages.py.
 *
 * Input (stdin, JSON): [{"fn": name, "args": [...]}]. Output (stdout, JSON): the results in
 * order.
 */
import * as slides from "../../web/js/content/slides.js";

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const calls = JSON.parse(Buffer.concat(chunks).toString("utf8"));
process.stdout.write(JSON.stringify(calls.map(({ fn, args }) => slides[fn](...args))));
