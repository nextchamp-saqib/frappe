// Where the focus goes when a picker closes (grammar A3): back to what opened it. A pick can
// redraw the opener (an item that changed, a section that got its first item), so an opener
// that left the page is found again by its `data-focus-key`; failing that, `fallback` (the
// section's add, say).
export function focus_back(opener, { root = opener?.getRootNode?.(), fallback = null } = {}) {
	if (!opener) return null;
	let to = opener.isConnected ? opener : null;
	const key = opener.dataset?.focusKey;
	if (!to && key && root) to = root.querySelector(`[data-focus-key="${css_escape(key)}"]`);
	if (!to && fallback?.isConnected) to = fallback;
	quiet_focus(to);
	return to;
}

// After a confirming dialog closes, its own focus return goes to the × of an item that is gone and
// leaves the focus on the page: the control `find()` gives takes it, and keeps it until it has
// held for a few frames, while the dialog's close animation ends and the panel is drawn again
// (critic 5 C-21). `find` is asked each frame, as the panel may draw the control anew.
export function hold_focus(find, tries = 180, held = 0) {
	const el = find();
	if (el && el.getRootNode().activeElement !== el) {
		quiet_focus(el);
		held = 0;
	} else if (el) held += 1;
	if (held < 15 && tries > 0) requestAnimationFrame(() => hold_focus(find, tries - 1, held));
}

// A focus given back is not the person arriving at the control: its tooltip ("Add a filter")
// stays shut, as it does after a press. frappe-ui's Tooltip (reka's) opens on a focus unless a
// pointer is down on its trigger, so the focus is given inside a press that only the trigger
// hears (not bubbling: no open layer takes it for a click outside), then the press ends.
function quiet_focus(el) {
	if (!el?.focus) return;
	const Press = globalThis.PointerEvent || globalThis.MouseEvent;
	if (!Press || !el.dispatchEvent) return el.focus({ preventScroll: true });
	el.dispatchEvent(new Press("pointerdown", { bubbles: false }));
	el.focus({ preventScroll: true });
	el.ownerDocument?.dispatchEvent(new Press("pointerup", { bubbles: false }));
}

function css_escape(s) {
	return globalThis.CSS?.escape ? CSS.escape(s) : String(s).replace(/["\\]/g, "\\$&");
}
