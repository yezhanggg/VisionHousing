/**
 * Runs the Ask chat panel's pure helpers (web/js/lib/ask-links.js) in Node, for
 * tests/test_ask_chat_links.py.
 *
 * Input (stdin, JSON): [{"fn": name, "args": [...]}]. Output (stdout, JSON): the results in
 * order. A `known.name` argument cannot travel as JSON, so `screenLinks` gets a name function
 * that upper-cases the reform id.
 */
import * as links from "../../web/js/lib/ask-links.js";

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const calls = JSON.parse(Buffer.concat(chunks).toString("utf8"));
const out = calls.map(({ fn, args }) => {
  if (fn === "screenLinks") args[2] = { ...args[2], name: (id) => id.toUpperCase() };
  return links[fn](...args);
});
process.stdout.write(JSON.stringify(out));
