// What the list inside a picker shows for a search, and what a key does in it (grammar P3 to P5).
// A level is { groups: [{ label, items }], search_only?: items, search_only_label? }; an item is
// { key, label, hint?, disabled?, next?, into? }. Kept apart from the component so it is tested.

const WORD = /[^\p{L}\p{N}]+/u;

// how well a label meets a search: the whole label, its start, a word's start, anywhere; -1 none
export function rank(label, q) {
	const l = String(label).toLowerCase();
	if (!q) return 3;
	if (l === q) return 0;
	if (l.startsWith(q)) return 1;
	if (l.split(WORD).some((w) => w.startsWith(q))) return 2;
	return l.includes(q) ? 3 : -1;
}

// the groups a search leaves, headings kept, each group's rows by rank and then in their order;
// rows only a search reaches (fields of linked records) come last under their own heading
export function search_groups(level, query, further_label = "Fields of linked records") {
	const q = String(query || "")
		.trim()
		.toLowerCase();
	const keep = (items) =>
		items
			.map((it, k) => ({ it, k, r: rank(it.label, q) }))
			.filter((x) => x.r >= 0)
			.sort((a, b) => (q ? a.r - b.r : 0) || a.k - b.k)
			.map((x) => x.it);
	const best = (items) => Math.min(...items.map((it) => rank(it.label, q)));
	const groups = (level.groups || [])
		.map((g) => ({ ...g, items: keep(g.items || []) }))
		.filter((g) => g.items.length);
	// searched, the group holding the closest match comes first ("item code": Item Code, not
	// an earlier group's Customer's Item Code)
	if (q) groups.sort((a, b) => best(a.items) - best(b.items));
	if (q && level.search_only?.length) {
		const extra = keep(level.search_only);
		if (extra.length)
			groups.push({ label: level.search_only_label || further_label, items: extra });
	}
	return groups;
}

// keys of the rows whose label another row of the level also carries: they show their hint
export function confusable(level) {
	const all = [
		...(level.groups || []).flatMap((g) => g.items || []),
		...(level.search_only || []),
	];
	const seen = new Map();
	for (const it of all) {
		const l = String(it.label).trim().toLowerCase();
		seen.set(l, (seen.get(l) || 0) + 1);
	}
	return new Set(
		all.filter((it) => seen.get(String(it.label).trim().toLowerCase()) > 1).map((it) => it.key)
	);
}

// one line per heading and per row, for a list drawn a window at a time
export function flatten(groups) {
	const rows = [];
	let index = 0;
	groups.forEach((g, gk) => {
		if (g.label) rows.push({ kind: "group", label: g.label, group: gk });
		for (const it of g.items) rows.push({ kind: "item", item: it, index: index++, group: gk });
	});
	return rows;
}

// the next row the highlight moves to, past disabled rows, wrapping; -1 when none can take it
export function step(items, from, delta) {
	const n = items.length;
	if (!n) return -1;
	for (let k = 1; k <= n; k++) {
		const at = (((from + delta * k) % n) + n) % n;
		if (!items[at]?.disabled) return at;
	}
	return -1;
}

// PageDown and PageUp: a page of rows (ten, about what the 320px list shows), stopping at the
// ends instead of wrapping, on the nearest row that can be picked
export function page(items, from, delta, size = 10) {
	const n = items.length;
	if (!n) return -1;
	let at = Math.min(Math.max(from + delta * size, 0), n - 1);
	for (; at >= 0 && at < n; at += delta) if (!items[at]?.disabled) return at;
	for (at = from + delta; at >= 0 && at < n; at -= delta) if (!items[at]?.disabled) return at;
	return from;
}

// what a key does in a list: move, pick, open a row's deeper list, go back a step, or nothing
export function key_action(e, { query = "", depth = 0, item = null, at_end = false } = {}) {
	if (e.altKey || e.ctrlKey || e.metaKey) return null;
	switch (e.key) {
		case "ArrowDown":
			return "down";
		case "ArrowUp":
			return "up";
		case "Home":
			return query ? null : "first";
		case "End":
			return query ? null : "last";
		case "PageDown":
			return "page_down";
		case "PageUp":
			return "page_up";
		case "Enter":
			return "pick";
		case "ArrowRight":
			// typed "customer", → at the end of the words goes into its fields; inside them it moves the caret
			return item?.into && (!query || at_end) ? "into" : null;
		case "ArrowLeft":
		case "Backspace":
			return !query && depth > 0 ? "back" : null;
		default:
			return null;
	}
}

// the words a search with no match says, by what the step lists
export function no_match(level, query, __ = (s, a) => s.replace(/\{(\d)\}/g, (_, k) => a[k])) {
	const q = String(query || "").trim();
	if (!q) return level.empty || __("Nothing to pick here", []);
	if (level.no_match) return level.no_match(q);
	return __('No {0} named "{1}"', [level.noun || "option", q]);
}
