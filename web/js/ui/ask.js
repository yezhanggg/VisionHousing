/**
 * "Ask about this run": the chat box in the bottom-left corner of the map.
 *
 * The box is the Ask assistant's chat (ui/ask-chat.js) and nothing else: no list of ready-made
 * questions and no second, rule-based form. The reader types a question; the assistant answers
 * from the tool's own results and documents (src/visionhousing/ask/), and every number and
 * source in an answer comes from one of its lookups. When the assistant is off or cannot be
 * reached, the box says so in one line and keeps the text box ready to try again.
 *
 * This file is the box's frame: the toggle (its "AI" badge never changes, so the status reply
 * moves nothing on the page), the open box's height for the left panel, focus and Escape, and
 * `contextOf`, the view on screen that goes with each question.
 *
 * Accessibility: the box opens with its toggle button (closed by default; whether it is open is
 * this browser's preference) and then puts focus in its text box; Escape inside the box closes
 * it and gives focus back to the toggle. With reduced motion nothing fades or slides.
 */
import { html, useEffect, useLayoutEffect, useRef } from "../lib/html.js";
import { prefs, route, scenario, setPref } from "../state/store.js";
import { viewScenario } from "./actions.js";
import { Icon } from "./icons.js";
import { ChatBody } from "./ask-chat.js";
import "../../css/ask.css";

/**
 * The view on screen, as the assistant reads it: the same scenario the exports use
 * (ui/actions.js `viewScenario`), so on Reform the assistant answers for the reform shown
 * (a benchmark, a state bill or an extra scenario) and on Compare for the five together.
 */
export function contextOf(county) {
  const r = route.value;
  const sc = viewScenario(scenario.value, r);
  return {
    state: sc.state,
    reforms: [...(sc.reforms || [])],
    overrides: { ...(sc.overrides || {}) },
    preset: sc.preset || "central",
    route: r.name || "state",
    param: r.param || "",
    county: String(county || "").slice(0, 5),
  };
}

export function AskBox({ county = "" }) {
  const open = prefs.value.chatOpen;
  const toggle = useRef(null);
  const input = useRef(null);
  // The open box's height, for the left panel to make room above it (css/ask.css).
  const root = useRef(null);
  useLayoutEffect(() => {
    const el = root.current;
    const hud = el?.closest(".hud");
    if (!el || !hud) return undefined;
    const put = () => hud.style.setProperty("--ask-h", `${Math.round(el.getBoundingClientRect().height)}px`);
    put();
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(put);
    ro?.observe(el);
    return () => ro?.disconnect();
  }, []);
  // Set when the toggle opens the box, so focus moves to the text box once it is shown.
  const opening = useRef(false);
  useEffect(() => {
    if (open && opening.current) input.current?.focus();
    opening.current = false;
  }, [open]);
  const onKey = (e) => {
    if (e.key !== "Escape" || !open) return;
    e.preventDefault();
    setPref({ chatOpen: false });
    toggle.current?.focus();
  };

  return html`<section class=${`chat ask ${open ? "is-open" : ""}`} data-zone="chat" aria-label="Ask about this run" onKeyDown=${onKey}
      ref=${root}>
    <button type="button" class="chat-toggle" aria-expanded=${open ? "true" : "false"} aria-controls="chat-body" ref=${toggle}
        onClick=${() => {
          opening.current = !open;
          setPref({ chatOpen: !open });
        }}>
      <${Icon} name="chat" size=${16} /><span class="chat-title">Ask<span class="chat-more"> about this run</span></span>
      <span class="ask-badge">AI</span>
      <${Icon} name=${open ? "chevronDown" : "chevronUp"} size=${14} />
    </button>
    <${ChatBody} open=${open} inputRef=${input} context=${() => contextOf(county)} />
  </section>`;
}
