/**
 * Runs the "How sure" card's words (web/js/lib/how-sure.js) in Node, for tests/test_how_sure.py.
 *
 * Input (stdin, JSON): {"reliability": a validation reply's `reliability` (or null),
 * "file": how-sure.json (or null)}. Output (stdout, JSON): {"rows": howSureRows(...),
 * "note": r2Note(...)}.
 */
import { howSureRows, r2Note } from "../../web/js/lib/how-sure.js";

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const { reliability, file } = JSON.parse(Buffer.concat(chunks).toString("utf8"));
process.stdout.write(JSON.stringify({ rows: howSureRows(reliability, file), note: r2Note(file) }));
