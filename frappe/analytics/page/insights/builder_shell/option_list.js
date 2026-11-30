// What the list inside a picker shows for a search, and what a key does in it (grammar P3 to P5).
// A level is { groups: [{ label, items }], search_only?: items, search_only_label? }; an item is
// { key, label, hint?, disabled?, next?, into?, group? }. Kept apart from the component so it is tested.

const WORD = /[^\p{L}\p{N}]+/u;

// how well a row meets a search (grammar P4): its whole name (or the last part of a path, "Sales
// Invoice › Company", or a yes-or-no field's word, "Is Return (Credit Note)" for "return"), then a name that starts with it ("Outstanding Amount" for "outstanding"),
// then a word of its name that starts with it ("Update Outstanding for Self"), then each typed word
// starting a word of its name ("customer terr" for "Customer › Territory": the link's name typed),
// then a word of its hint ("Sales Invoice Item" under "Items of Sales Invoice"); -1 none. A match
// inside a word ("upDATE") is none.
export function rank(label, q, hint = "") {
	const l = String(label).toLowerCase();
	if (!q) return 5;
	const last = l.split(" › ").pop();
	const flat = l.replaceAll(" › ", " ");
	if (exact(l, q) || core(last) === q) return 0;
	if (last.startsWith(q) || flat.startsWith(q)) return 1;
	if (word_start(l, q)) return 2;
	const words = q.split(/\s+/);
	if (words.length > 1 && words_start(flat, words)) return 3;
	if (hint && word_start(String(hint).toLowerCase(), q)) return 4;
	return -1;
}

// the name typed as it is: the whole label, its last part of a path, or the path's words
function exact(l, q) {
	return l === q || l.split(" › ").pop() === q || l.replaceAll(" › ", " ") === q;
}

// a yes-or-no field's name without its "Is" or "Has", and a name without its trailing note in
// brackets: "Is Return (Credit Note)" is the field Return
function core(name) {
	return name.replace(/^(is|has) /, "").replace(/ \([^)]*\)$/, "");
}

// whether the typed words end where a word of the label ends: "last 3" is whole in "Last 3 months",
// a prefix in "Last 30 days"
export function whole_word(label, q) {
	if (!q) return false;
	const l = String(label).toLowerCase();
	for (let i = l.indexOf(q); i >= 0; i = l.indexOf(q, i + 1)) {
		const starts = i === 0 || WORD.test(l[i - 1]);
		const ends = i + q.length === l.length || WORD.test(l[i + q.length]);
		if (starts && ends) return true;
	}
	return false;
}

// each typed word starts a word of its own in the text ("company company" is not "Company")
function words_start(text, words) {
	const left = text.split(WORD).filter(Boolean);
	return words.every((w) => {
		const k = left.findIndex((part) => part.startsWith(w));
		if (k < 0) return false;
		left.splice(k, 1);
		return true;
	});
}

function word_start(text, q) {
	for (let i = text.indexOf(q); i >= 0; i = text.indexOf(q, i + 1))
		if (i === 0 || WORD.test(text[i - 1])) return true;
	return false;
}

// a row's `terms` are words a search finds it by that it does not show ("Sales Invoice" for its
// Items, under the heading "Rows of Sales Invoice"); a hint that only places it (a DocType's
// module) is not searched: "cust" is not the module Custom
function rank_item(it, q) {
	const hint = it.hint_searched === false ? "" : it.hint;
	const r = rank(it.label, q, [hint, it.terms].filter(Boolean).join(" · "));
	if (r < 0) return r;
	// the name as typed comes before a name that only holds it ("Commission Rate" before
	// "Commission Rate (%)"); within a rank, a whole word typed comes before a prefix of a longer
	// word (grammar P4)
	if (r === 0) return exact(String(it.label).toLowerCase(), q) ? 0 : 1;
	return 2 * r + (whole_word(it.label, q) ? 0 : 1);
}

// the groups a search leaves, headings kept, each group's rows by rank and then in their order;
// rows only a search reaches (fields of linked records) come last under their own heading. A level
// names the group most people want (`first_stays`: "Often explored") keeps it first.
export function search_groups(level, query, further_label = "Fields of linked records") {
	const q = String(query || "")
		.trim()
		.toLowerCase();
	const keep = (items) =>
		items
			.map((it, k) => ({ it, k, r: rank_item(it, q) }))
			.filter((x) => x.r >= 0)
			.sort((a, b) => (q ? a.r - b.r : 0) || a.k - b.k)
			.map((x) => x.it);
	const best = (items) => Math.min(...items.map((it) => rank_item(it, q)));
	const groups = (level.groups || [])
		.map((g) => ({ ...g, items: keep(g.items || []) }))
		.filter((g) => g.items.length);
	// searched, the group holding the closest match comes first ("item code": Item Code, not
	// an earlier group's Customer's Item Code)
	if (q) {
		const at = level.first_stays ? groups.findIndex((g) => g.label === level.first_stays) : -1;
		const first = at >= 0 ? groups.splice(at, 1) : [];
		groups.sort((a, b) => best(a.items) - best(b.items));
		// the named group stays first, unless only another holds the name as typed: Enter picks
		// Quotation for "quotation", not an often explored Supplier Quotation
		if (
			first.length &&
			!(best(first[0].items) > 0 && groups.length && best(groups[0].items) === 0)
		)
			groups.unshift(...first);
		else groups.splice(1, 0, ...first);
	}
	// a row only a search reaches may name its own heading (`group`: a saved metric among fields);
	// the heading of the closest match comes first
	if (q && level.search_only?.length) {
		const extra = new Map();
		for (const it of keep(level.search_only)) {
			const label = it.group ?? (level.search_only_label || further_label);
			if (!extra.has(label)) extra.set(label, []);
			extra.get(label).push(it);
		}
		for (const [label, items] of extra) groups.push({ label, items });
	}
	// a level that makes what was typed (a new dashboard) offers it last, unless a row has the name;
	// marked, so a list where it is all that is left says first that nothing matched
	const named = (it) => String(it.label).trim().toLowerCase() === q;
	if (q && level.create && !groups.some((g) => g.items.some(named)))
		groups.push({ label: "", items: [level.create(String(query).trim())], create: true });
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

// whether a row of `flatten` shows its hint: always where the level says so, else only beside a row
// of the same label (`hinted`, from `confusable`); never when it repeats the heading over it
// ("Accounts" under "Accounts")
export function shows_hint(row, level, hinted) {
	const it = row.item;
	if (!it.hint || it.hint === row.heading) return false;
	return level.hints === "always" || it.hint_always || hinted.has(it.key);
}

// one line per heading and per row, for a list drawn a window at a time
export function flatten(groups) {
	const rows = [];
	let index = 0;
	groups.forEach((g, gk) => {
		if (g.label) rows.push({ kind: "group", label: g.label, group: gk });
		for (const it of g.items)
			rows.push({ kind: "item", item: it, index: index++, group: gk, heading: g.label });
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

// what a key does in a checklist (grammar P5, A2): Enter or Space ticks the highlighted row (Space
// only while the search is empty: it is a letter of the words), Ctrl or ⌘ Enter applies, and Enter
// on a list with no row applies; the rest move as in any list
export function checklist_key_action(e, { query = "", depth = 0, has_row = false } = {}) {
	if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) return "apply";
	if (e.key === "Enter") return has_row ? "pick" : "apply";
	if (e.key === " " && !query && has_row) return "pick";
	return key_action(e, { query, depth });
}

// the words a search with no match says, by what the step lists
export function no_match(level, query, __ = (s, a) => s.replace(/\{(\d)\}/g, (_, k) => a[k])) {
	const q = String(query || "").trim();
	if (!q) return level.empty || __("Nothing to pick here", []);
	if (level.no_match) return level.no_match(q);
	return __('No {0} named "{1}"', [level.noun || "option", q]);
}
