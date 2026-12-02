/**
 * "Score a bill": the four calls to the live server (src/visionhousing/ask/bill/routes.py).
 *
 *   billStatus()            GET  /bill/status    AI on or off, sources, levers, limits, footer
 *   billFetch(url)          POST /bill/fetch     one bill page from an official legislature site
 *   billPropose(body)       POST /bill/propose   the AI proposes levers; the server checks quotes
 *   billScenario(body)      POST /bill/scenario  confirmed levers -> the engine's reforms and overrides
 *
 * The static site has no server: `billStatus` answers `{live: false}` without asking, and the
 * panel says "Live app only". Every call resolves to `{ok: true, body}` or `{ok: false, status,
 * error, message, retryAfter}`; a network failure is `{ok: false, status: 0, error: "network"}`.
 */
import { API_BASE, ASSISTANT_OFF, IS_STATIC } from "./api.js";

async function send(method, path, payload) {
  let reply;
  try {
    reply = await fetch(`${API_BASE}${path}`, {
      method,
      headers: { accept: "application/json", ...(payload ? { "content-type": "application/json" } : {}) },
      body: payload ? JSON.stringify(payload) : undefined,
    });
  } catch {
    return { ok: false, status: 0, error: "network", message: "", retryAfter: 0 };
  }
  const json = await reply.json().catch(() => null);
  if (reply.ok && json && typeof json === "object") return { ok: true, body: json };
  const seconds = Number.parseFloat(reply.headers.get("retry-after") ?? "");
  return {
    ok: false,
    status: reply.status,
    error: String(json?.error || "failed"),
    message: typeof json?.message === "string" ? json.message : "",
    retryAfter: Number.isFinite(seconds) && seconds > 0 ? seconds : 0,
  };
}

/** Whether this build has a server, and what it offers. */
export async function billStatus() {
  if (ASSISTANT_OFF) return { ok: true, body: { live: false, off: true } };
  if (IS_STATIC) return { ok: true, body: { live: false } };
  const r = await send("GET", "/bill/status");
  return r.ok ? { ok: true, body: { ...r.body, live: true } } : r;
}

export const billFetch = (url) => send("POST", "/bill/fetch", { url });
export const billPropose = (body) => send("POST", "/bill/propose", body);
export const billScenario = (body) => send("POST", "/bill/scenario", body);
