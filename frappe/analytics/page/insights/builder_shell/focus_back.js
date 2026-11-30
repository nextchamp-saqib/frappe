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
