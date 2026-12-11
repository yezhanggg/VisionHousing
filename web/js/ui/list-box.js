/**
 * A list box drawn in the panel's own look: a button that names the choice in force, and a list
 * of rows that opens under it (over it when the panel has no room below). The left panel's
 * "Colour by" (ui/map-shows.js) and the Over time reform pickers (ui/projection.js) both use it.
 *
 * Each row: a small swatch (the legend's own fill tokens for what that choice draws), the
 * choice's name and one plain line under it; the choice in force has a check. A row that cannot
 * be picked here is greyed, and its line gives the reason instead (`why`).
 *
 * Keys, as a native list box: on the button, Enter, Space or an arrow opens the list; in the
 * list, the arrows, Home, End, Page Up and Page Down move (greyed rows are skipped), Enter or
 * Space picks, Escape closes and gives focus back to the button, Tab closes and moves on, and a
 * letter jumps to the next row whose name starts with it. A press anywhere else closes it.
 * To a screen reader: the button has `aria-haspopup="listbox"`, `aria-expanded` and
 * `aria-controls`; the list is `role="listbox"` with `aria-activedescendant`; each row is
 * `role="option"` with `aria-selected` (and `aria-disabled` when greyed).
 *
 * Props:
 *   `value`    the id the button names (its row has the check)
 *   `current`  the id in force (picking it again changes nothing); default `value`
 *   `options`  [{id, name, note, why, swatch, testid}]: `why` "" when it can be picked; `swatch`
 *              a list of colour tokens ("--seq-2", ...); `testid` the row's own test id
 *   `onPick`   called with the id picked
 *   `labelId`  the id of the visible label (the button's name is that label and the choice);
 *              or `label`, words for a label kept for screen readers only
 *   `testid`, `listTestid`  the button's and the list's test ids
 *   `describedBy`  an element that describes the button (optional)
 *
 * No number is made here: these are choices.
 */
import "../../css/list-box.css";
import { html, useEffect, useId, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { Icon } from "./icons.js";

/** A small tile of colour tokens side by side, as the legend draws them. */
export function Swatch({ fills = [] }) {
  return html`<span class="mc-swatch" aria-hidden="true">${fills.map((f, i) => html`<span key=${`${f}-${i}`} style=${`background: var(${f})`}></span>`)}</span>`;
}

export function ListBox({ value, current = value, options, onPick, labelId = "", label = "", testid, listTestid, describedBy }) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(value);
  const [place, setPlace] = useState({ up: false, max: 0 });
  const wrap = useRef(null);
  const btn = useRef(null);
  const list = useRef(null);
  const uid = useId();
  const ids = { label: labelId || `${uid}-label`, list: `${uid}-list`, now: `${uid}-now`, opt: (id) => `${uid}-opt-${id}` };
  const byId = Object.fromEntries(options.map((o) => [o.id, o]));
  const can = options.filter((o) => !o.why).map((o) => o.id);
  const shown = byId[value] || options[0] || { name: "", swatch: [] };
  const close = (refocus) => {
    setOpen(false);
    if (refocus) btn.current?.focus();
  };
  const show = (at) => {
    setActive(at || (can.includes(value) ? value : can[0] || value));
    setOpen(true);
  };
  const pick = (id) => {
    if (!byId[id] || byId[id].why) return;
    close(true);
    if (id !== current) onPick(id);
  };
  // Placed where it fits: under the button, or over it when the panel (or the screen) has no
  // room below; never past the panel's visible edge (it scrolls inside itself instead).
  useLayoutEffect(() => {
    if (!open || !wrap.current || !list.current) return;
    let top = 0;
    let bottom = window.visualViewport?.height || window.innerHeight;
    let scroller = null;
    for (let el = wrap.current.parentElement; el && el !== document.body; el = el.parentElement) {
      const flow = getComputedStyle(el).overflowY;
      if (/(auto|scroll|hidden|clip)/.test(flow)) {
        const r = el.getBoundingClientRect();
        top = Math.max(top, r.top);
        bottom = Math.min(bottom, r.bottom);
        if (!scroller && /(auto|scroll)/.test(flow)) scroller = el;
      }
    }
    const need = list.current.scrollHeight;
    let b = btn.current.getBoundingClientRect();
    // No room on either side (a short sheet on a phone): the panel scrolls the button up first.
    if (scroller && bottom - b.bottom - 10 < need && b.top - top - 10 < need) {
      scroller.scrollTop += b.top - top - 8;
      b = btn.current.getBoundingClientRect();
    }
    const below = bottom - b.bottom - 10;
    const above = b.top - top - 10;
    const up = below < need && above > below;
    setPlace({ up, max: Math.max(96, Math.floor(up ? above : below)) });
    list.current.focus({ preventScroll: true });
  }, [open]);
  // The active row stays in view as the keys move it.
  useEffect(() => {
    if (open) document.getElementById(ids.opt(active))?.scrollIntoView?.({ block: "nearest" });
  }, [open, active, place]);
  // A press anywhere else closes the list (focus stays where the press put it).
  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => {
      if (!wrap.current?.contains(e.target)) close(false);
    };
    document.addEventListener("pointerdown", away, true);
    return () => document.removeEventListener("pointerdown", away, true);
  }, [open]);
  const step = (by) => {
    if (!can.length) return;
    const k = can.indexOf(active);
    setActive(can[k < 0 ? 0 : Math.min(can.length - 1, Math.max(0, k + by))]);
  };
  const onListKey = (e) => {
    const k = e.key;
    if (k === "ArrowDown" || k === "ArrowUp") step(k === "ArrowDown" ? 1 : -1);
    else if (k === "Home" || k === "PageUp") setActive(can[0] || active);
    else if (k === "End" || k === "PageDown") setActive(can[can.length - 1] || active);
    else if (k === "Enter" || k === " ") pick(active);
    else if (k === "Escape") close(true);
    else if (k === "Tab") {
      // Tab leaves from the button, so focus goes on to what follows it.
      close(true);
      return;
    } else if (k.length === 1 && /\S/.test(k)) {
      const from = can.indexOf(active);
      const order = [...can.slice(from + 1), ...can.slice(0, from + 1)];
      const hit = order.find((id) => String(byId[id].name).toLowerCase().startsWith(k.toLowerCase()));
      if (hit) setActive(hit);
    } else return;
    e.preventDefault();
    e.stopPropagation();
  };
  const onButtonKey = (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      show(e.key === "ArrowUp" && !can.includes(value) ? can[can.length - 1] : null);
    }
  };
  return html`<div class="mc-wrap" ref=${wrap}
      onFocusOut=${(e) => {
        if (open && e.relatedTarget && !wrap.current?.contains(e.relatedTarget)) close(false);
      }}>
    ${!labelId && html`<span class="visually-hidden" id=${ids.label}>${label}</span>`}
    <button type="button" ref=${btn} class="mc-button" data-testid=${testid} data-value=${value}
        aria-haspopup="listbox" aria-expanded=${open ? "true" : "false"} aria-controls=${ids.list}
        aria-labelledby=${`${ids.label} ${ids.now}`} aria-describedby=${describedBy || undefined}
        onClick=${() => (open ? close(true) : show())} onKeyDown=${onButtonKey}>
      <${Swatch} fills=${shown.swatch} />
      <span class="mc-button-name" id=${ids.now}>${shown.name}</span>
      <${Icon} name="chevronDown" size=${14} />
    </button>
    <div class=${`mc-list ${place.up ? "is-up" : ""}`} role="listbox" id=${ids.list} ref=${list} tabindex="-1"
        data-testid=${listTestid} aria-labelledby=${ids.label} aria-activedescendant=${open ? ids.opt(active) : undefined}
        hidden=${!open} style=${place.max ? `max-height: ${place.max}px` : ""} onKeyDown=${onListKey}>
      ${options.map((o) => {
        const off = Boolean(o.why);
        return html`<div key=${o.id} id=${ids.opt(o.id)} role="option" data-value=${o.id} data-testid=${o.testid || undefined}
            class=${`mc-option ${off ? "is-off" : ""} ${active === o.id ? "is-active" : ""}`}
            aria-selected=${value === o.id ? "true" : "false"} aria-disabled=${off ? "true" : undefined}
            onPointerMove=${() => !off && active !== o.id && setActive(o.id)}
            onClick=${() => pick(o.id)}>
          <${Swatch} fills=${o.swatch} />
          <span class="ms-option-text">
            <span class="ms-option-name">${o.name}</span>
            ${(o.why || o.note) && html`<span class="ms-why mc-why">${o.why || o.note}</span>`}
          </span>
          <span class="mc-check" aria-hidden="true">${value === o.id && html`<${Icon} name="check" size=${16} />`}</span>
        </div>`;
      })}
    </div>
  </div>`;
}
