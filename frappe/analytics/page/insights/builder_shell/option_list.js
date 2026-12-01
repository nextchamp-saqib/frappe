// What the list inside a picker shows for a search, and what a key does in it (grammar P3 to P5).
// A level is { groups: [{ label, items }], search_only?: items, search_only_label? }; an item is
// { key, label, hint?, disabled?, next?, into?, group? }. Kept apart from the component so it is tested.

import { RECORD_DATES } from "../field_words.js";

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
// Items, under the heading "Rows of Sales Invoice"), and a field's fieldname in words is one
// ("posting" finds the Delivery Note field labelled "Date", posting_date); a hint that only places
// it (a DocType's module) is not searched: "cust" is not the module Custom. Its `aliases` are
// other whole names it is known by (a DocType's reports: "General Ledger" for GL Entry; a field's
// fieldname, and a record's own date by each name ERPNext gives one, so "posting date" finds Sales
// Order's Date, transaction_date): typed whole, an alias ranks as the name typed; a part of one
// finds nothing ("payment" is not Sales Invoice for its report Sales Payment Summary).
export function rank_item(it, q, stem = true) {
	let r = rank_once(it, q);
	// "orders" finds Sales Order: a plural typed is tried as its singular, and, where the list
	// allows it (`stem_ok`), "quote" without its last "e", so it finds Quotation (Std 5); a
	// fieldname typed as it is written, "posting_date", as its words
	const spaced = q.replaceAll("_", " ");
	for (const other of [spaced, ...singulars(spaced), ...(stem ? stems(spaced) : [])])
		if (r < 0 && other !== q) r = rank_once(it, other);
	// a word's short or long form finds it as well as the word: "quantity" is Qty (critic 7 #12)
	// only where the other form is a whole word of the name or its fieldname: "number" is not
	// "Notes" for being "no" (ticket 164 review)
	const own = [it.label, it.field?.fieldname ? words_of(it.field.fieldname) : ""].join(" ");
	for (const [other, swapped] of other_forms(spaced)) {
		if (!swapped.every((w) => whole_word(own, w))) continue;
		// a step behind the words as typed, so a tie goes to them
		const o = rank_once(it, other);
		if (o >= 0 && (r < 0 || o + 1 < r)) r = o + 1;
	}
	return r;
}

// one word, written short or long, as field labels write it either way: "Qty" and "Quantity"
const FORMS = [
	["qty", "quantity"],
	["amt", "amount"],
	["no", "number"],
];

// the typed words with each word written in its other form, and the words swapped: "total
// quantity" is "total qty", ["qty"]
export function other_forms(q) {
	const words = q.split(/\s+/);
	const swapped = [];
	const out = words.map((w) => {
		const pair = FORMS.find((p) => p.includes(w));
		if (!pair) return w;
		const other = pair[0] === w ? pair[1] : pair[0];
		swapped.push(other);
		return other;
	});
	return swapped.length ? [[out.join(" "), swapped]] : [];
}

// whether a list finds the words by their stem: only when no row's name holds them as typed, so
// "state" lists Statement, not Status, and "quote" finds Quotation (critic 6 #43). The server's
// search does the same (terms.py search_likes).
export function stem_ok(items, q) {
	return !items.some((it) => {
		const r = rank_item(it, q, false);
		return r >= 0 && r < NAME_RANKS;
	});
}

function rank_once(it, q) {
	const hint = it.hint_searched === false ? "" : it.hint;
	const fieldname = it.field?.fieldname ? words_of(it.field.fieldname) : "";
	const r = rank(it.label, q, [hint, it.terms, fieldname].filter(Boolean).join(" · "));
	// the name as typed comes before a name that only holds it ("Commission Rate" before
	// "Commission Rate (%)"); within a rank, a whole word typed comes before a prefix of a longer
	// word (grammar P4)
	if (r === 0) return exact(String(it.label).toLowerCase(), q) ? 0 : 1;
	if (aliases_of(it).includes(q)) return 1;
	if (r < 0) return r;
	return 2 * r + (whole_word(it.label, q) ? 0 : 1);
}

function aliases_of(it) {
	const out = (it.aliases || []).map((a) => String(a).toLowerCase());
	const fieldname = it.field?.fieldname;
	if (fieldname) {
		out.push(words_of(fieldname));
		// a child table's rows carry their record's date as parent.posting_date
		if (RECORD_DATES.includes(String(fieldname).split(".").pop()))
			out.push(...RECORD_DATES.map(words_of));
	}
	return out;
}

// a fieldname as the words it is written with: "customer.posting_date" is "posting date"
function words_of(fieldname) {
	return String(fieldname).split(".").pop().replaceAll("_", " ");
}

// what a plural typed may be the plural of, most likely first: "orders" order, "addresses"
// address, "entries" entry. English only, as the DocTypes' own names are.
export function singulars(q) {
	const words = q.split(/\s+/);
	const last = words.pop() || "";
	if (last.length < 4 || !last.endsWith("s") || last.endsWith("ss")) return [];
	const out = [last.slice(0, -1)];
	if (last.endsWith("es")) out.push(last.slice(0, -2));
	if (last.endsWith("ies")) out.push(last.slice(0, -3) + "y");
	return out.map((w) => [...words, w].join(" "));
}

// a word typed as another form of one in a name: "quote" for Quotation, "invoice" for Invoicing.
// English only, last word only, of five letters or more, so a short field word ("rate", "date")
// does not find what only starts as it does ("Ratio").
export function stems(q) {
	const words = q.split(/\s+/);
	const last = words.pop() || "";
	if (last.length < 5 || !last.endsWith("e") || last.endsWith("ee")) return [];
	return [[...words, last.slice(0, -1)].join(" ")];
}

// how close a match rank_item's rank is: the name as typed (or another name of it), a name that
// holds the words, words only of its terms or description
export const tier = (r) => (r <= 1 ? 0 : r < NAME_RANKS ? 1 : 2);

// home's order for what a search finds (critic 5 B-4, critic 6 #13), one rule for every list of
// DocTypes: by tier; in each, what the person works with first (a row's `used`, its place among
// them), then as close as the words are, then by name. `a` and `b` are { it, r }.
export function by_use(a, b) {
	return (
		tier(a.r) - tier(b.r) ||
		(a.it.used ?? Infinity) - (b.it.used ?? Infinity) ||
		a.r - b.r ||
		String(a.it.label).localeCompare(String(b.it.label))
	);
}

// where a list's highlight lands on a search, wherever its group sits (a level whose groups keep
// their order, `fixed`): on the name as typed (or one of its other names), else on the first row
// whose name holds the words, else on the first row; `skip` says a row that cannot be picked
export function typed_at(items, query, skip = (it) => it.disabled) {
	const q = String(query || "")
		.trim()
		.toLowerCase();
	const stem = stem_ok(items, q);
	const ranks = items.map((it) => (skip(it) ? -1 : q ? rank_item(it, q, stem) : 5));
	for (const best of [(r) => r >= 0 && r <= 1, (r) => r >= 0 && r < NAME_RANKS, (r) => r >= 0]) {
		const at = ranks.findIndex(best);
		if (at >= 0) return at;
	}
	return -1;
}

// rank_item's ranks below this are a match in the row's own name; from it, in its hint or terms
export const NAME_RANKS = 8;

// the groups a search leaves, headings kept, each group's rows by rank and then in their order (a
// group `ranked` already keeps its own); rows only a search reaches (fields of linked records) come
// last under their own heading. A list of things to pick from by what they are, not by how close
// the words are (the DocTypes and metrics, `fixed`), keeps its groups in one order among groups
// as close as each other (`tier`), so a reader learns where each kind sits; a group holding the
// name as typed, then one holding a name with the words, leads. A level may list other groups once a search is typed
// (`searched`): the DocTypes as one list in home's order (a group `by_use`), so a table of rows
// or a module's heading never puts a name that only holds the words above Sales Invoice.
export function search_groups(level, query, further_label = "Fields of linked records") {
	const q = String(query || "")
		.trim()
		.toLowerCase();
	const order = (g) => (a, b) =>
		!q ? a.k - b.k : g.by_use ? by_use(a, b) : (g.ranked ? 0 : a.r - b.r) || a.k - b.k;
	const listed = (q && level.searched) || level.groups || [];
	const stem = stem_ok(
		[...listed.flatMap((g) => g.items || []), ...(level.search_only || [])],
		q
	);
	const keep = (items, g = {}) =>
		items
			.map((it, k) => ({ it, k, r: rank_item(it, q, stem) }))
			.filter((x) => x.r >= 0)
			.sort(order(g))
			.map((x) => x.it);
	const best = (items) => Math.min(...items.map((it) => rank_item(it, q, stem)));
	const groups = listed
		.map((g) => ({ ...g, items: keep(g.items || [], g) }))
		.filter((g) => g.items.length);
	// searched, the group holding the closest match comes first ("item code": Item Code, not
	// an earlier group's Customer's Item Code)
	if (q && !level.fixed) groups.sort((a, b) => best(a.items) - best(b.items));
	// a fixed list keeps its order among groups as close as each other, but the name as typed, then
	// a name that holds the words, leads it: "Outstanding Amount" finds the metric and the chart of
	// that name before a DocType that only mentions it (critic 7 dashboards #18, over critic 5 B-4)
	else if (q) groups.sort((a, b) => tier(best(a.items)) - tier(best(b.items)));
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

/** A linked record's field, "Customer › Territory", as { record: "Customer", field: "Territory" }:
 * the row keeps the field whole and cuts the record, since the field is what tells rows apart
 * ("Inter Company Invoice Reference › Posting Date", "… › Due Date"). Null for a plain name. */
export function path_parts(label) {
	const s = String(label ?? "");
	const at = s.lastIndexOf(" › "); // explore/state.js SEP
	if (at <= 0) return null;
	return { record: s.slice(0, at), field: s.slice(at + 3) };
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

// a row the keys stop on: one that can be picked, or one that says why it cannot (its `title`),
// which the picker's foot then says whole (N3, critic 6 #26)
const stops = (it) => it && (!it.disabled || Boolean(it.title));

// the first row that can be picked, where a list opens its highlight; -1 when none can
export function first_pick(items) {
	return items.findIndex((it) => it && !it.disabled);
}

// the next row the highlight moves to, past disabled rows, wrapping; -1 when none can take it
export function step(items, from, delta) {
	const n = items.length;
	if (!n) return -1;
	for (let k = 1; k <= n; k++) {
		const at = (((from + delta * k) % n) + n) % n;
		if (stops(items[at])) return at;
	}
	return -1;
}

// PageDown and PageUp: a page of rows (ten, about what the 320px list shows), stopping at the
// ends instead of wrapping, on the nearest row that can be picked
export function page(items, from, delta, size = 10) {
	const n = items.length;
	if (!n) return -1;
	let at = Math.min(Math.max(from + delta * size, 0), n - 1);
	for (; at >= 0 && at < n; at += delta) if (stops(items[at])) return at;
	for (at = from + delta; at >= 0 && at < n; at -= delta) if (stops(items[at])) return at;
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
