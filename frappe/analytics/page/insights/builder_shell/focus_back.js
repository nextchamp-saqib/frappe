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
	to?.focus?.({ preventScroll: true });
	return to;
}

function css_escape(s) {
	return globalThis.CSS?.escape ? CSS.escape(s) : String(s).replace(/["\\]/g, "\\$&");
}
