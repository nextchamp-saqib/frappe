// What a pick in a dashboard filter's picker does (filter_control.vue). Pure, so it is tested with
// `node --test`: a pick that threw once stayed unseen for a day (ticket 111, fault 1).
import { filter_summary } from "../builder_shell/item_summary.js";
import { BETWEEN, between_key } from "./periods.js";

export const ANY = "__any";
export const NOT = "__not";

/** A filter's value as a list: null is none, one value is one, several are a list. */
export function values_of(value) {
	if (value === null || value === undefined || value === "") return [];
	return Array.isArray(value) ? value : [value];
}

/** The list a checklist ends with, as a filter holds it: none is null, one is the value itself
 * (as it always was, in the address and a saved default), several a list. */
export function value_of(list) {
	const kept = [
		...new Set((list || []).filter((v) => v !== null && v !== undefined && v !== "")),
	];
	return kept.length > 1 ? kept : kept[0] ?? null;
}

/** The filters' values a dashboard opens on: the address's, else each filter's saved default. A
 * filter of several values is named once for each (`?territory=North+India&territory=West+India`);
 * named empty, the reader cleared its default. */
export function address_values(params, filters) {
	const out = {};
	for (const f of filters) {
		const v = params.has(f.fieldname) ? value_of(params.getAll(f.fieldname)) : f.default;
		if (values_of(v).length) out[f.fieldname] = v;
	}
	return out;
}

/** Whether the address on screen is the dashboard `name`'s own: its filters are written there
 * only. A change that comes as the person leaves (Back, then Discard) finds the next page's. */
export function is_own_address(pathname, name) {
	let path = String(pathname || "").replace(/\/+$/, "");
	try {
		path = decodeURIComponent(path);
	} catch {
		return false;
	}
	return Boolean(name) && path === `/desk/insights/dashboards/${name}`;
}

/** And back into the address: what `address_values` reads the same. */
export function set_address_values(params, filters, values) {
	for (const f of filters) {
		const list = values_of(values[f.fieldname]);
		for (const v of list) params.append(f.fieldname, v);
		// a default the reader cleared
		if (!list.length && values_of(f.default).length) params.set(f.fieldname, "");
	}
	return params;
}

/** Whether two values are the same: one value or the same values in the same order. */
export const same_value = (a, b) => JSON.stringify(values_of(a)) === JSON.stringify(values_of(b));

/** Whether filter `f` reaches the card `key` (a chart's name; a card not saved yet, `fresh`, is
 * named by its own key until Save). A card added after the filter named its cards joins them, as
 * Save adds it; one that was on screen when they were named (`_seen`, Edit's own) stays out. */
export function filter_reaches(f, key, fresh = false) {
	if (!Array.isArray(f.applies_to) || f.applies_to.includes(key)) return true;
	return fresh && !(f._seen || []).includes(key);
}

/** The charts filter `f` names after Save: the ones it named, by their new names (`renamed`), or
 * the charts a card became (`parts_of`); and each card added in this Edit (`fresh`: a new card's
 * key, or a saved chart's name) it reaches, unless its box was unticked. Only charts the dashboard
 * holds (`charts`, a Set). */
export function applies_after_save(f, { fresh = [], parts_of = {}, renamed = {}, charts }) {
	const now = (k) => parts_of[k] || [renamed[k] || k];
	return [
		...new Set([
			...f.applies_to.flatMap(now),
			...fresh.filter((k) => filter_reaches(f, k, true)).flatMap(now),
		]),
	].filter((c) => charts.has(c));
}

/** Several values in words, as an item says a list (grammar I2): "North India, West India +1". */
export function value_words(value, __ = (s) => s) {
	const { text, more } = filter_summary(values_of(value).map((v) => __(v)));
	return more ? `${text} +${more}` : text;
}

/** `{value}` for the bar (null is Any; several values are a list), `{where, on, field}` for a card in Where it applies
 * (`field` is `[doctype, field]` when the row names one), or null when the pick sets nothing. */
export function picked({ item, value, path } = {}) {
	if (path?.[0]?.key === "where" && item && path.length === 3) {
		const where = path[1].key;
		if (item.key === NOT) return { where, on: false, field: null };
		return {
			where,
			on: true,
			field: item.doctype ? [item.doctype, item.field ?? null] : null,
		};
	}
	// a checklist's Apply: what is ticked
	if (Array.isArray(value)) return { value: value_of(value) };
	if (value?.between) return { value: between_key(value.between[0], value.between[1]) };
	if (!item || item.key === BETWEEN) return null;
	return { value: item.key === ANY ? null : item.key };
}

/** A tree's records as the bar's checklist shows them: each group above its children, children
 * indented by `depth`, siblings A to Z; a group says that picking it takes in what is under it.
 * `nodes` are `{name, parent, is_group}`; a node whose parent is not among them is a root. */
export function tree_rows(nodes, __ = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k])) {
	const names = new Set(nodes.map((n) => n.name));
	const children = {};
	for (const n of nodes) {
		const up = n.parent && names.has(n.parent) ? n.parent : "";
		(children[up] ||= []).push(n);
	}
	const out = [];
	const walk = (up, depth) => {
		for (const n of (children[up] || []).sort((a, b) => a.name.localeCompare(b.name))) {
			const under = (children[n.name] || []).length;
			out.push({
				key: n.name,
				label: n.name,
				depth,
				...(n.is_group && under
					? { hint: __("and all under it"), hint_always: true }
					: {}),
			});
			walk(n.name, depth + 1);
		}
	};
	walk("", 0);
	return out;
}

/** + Filter's records after its "Often used" (critic 5 #16): the ones most cards take first, then
 * A to Z, under "Records on every card" and "Records on some cards" when both kinds are there.
 * Desk's setup records (Letter Head, Language: `setup`, every field to it marked by the server) go
 * to a search only. `records` are `{doctype, charts, setup}`; `row` makes a list row of one.
 * `options` (the Select fields not often used) follow under "Options", a Dataset's columns under
 * "Columns of <Dataset>", and those the server marks
 * `setup` (Series, Is Opening Entry: in no list view, standard filter or card) go to a search
 * only too, under "Other fields" (critic 6 #26). */
export function record_groups(records, total, row, __ = (s) => s, options = [], option_row = row) {
	const sorted = [...records].sort(
		(a, b) => b.charts - a.charts || __(a.doctype).localeCompare(__(b.doctype))
	);
	const shown = sorted.filter((r) => !r.setup);
	const every = shown.filter((r) => r.charts === total);
	const some = shown.filter((r) => r.charts !== total);
	const groups =
		every.length && some.length
			? [
					{ label: __("Records on every card"), items: every.map(row) },
					{ label: __("Records on some cards"), items: some.map(row) },
			  ]
			: [{ label: __("Records"), items: shown.map(row) }];
	// a Dataset's columns under its name, as every picker lists them: "Columns of Workspaces"
	const kept = options.filter((f) => !f.setup);
	const of = (f) => (f.datasets || []).map((d) => __(d)).join(", ");
	for (const datasets of [...new Set(kept.map(of).filter(Boolean))])
		groups.push({
			label: __("Columns of {0}", [datasets]),
			items: kept.filter((f) => of(f) === datasets).map(option_row),
		});
	groups.push({ label: __("Options"), items: kept.filter((f) => !of(f)).map(option_row) });
	return {
		groups: groups.filter((g) => g.items.length),
		search_only: [
			...sorted.filter((r) => r.setup).map(row),
			...options
				.filter((f) => f.setup)
				.map((f) => ({ ...option_row(f), group: __("Other fields") })),
		],
	};
}

/** Why + Filter finds no field by the words `query` (critic 7 #20): a record the cards' DocTypes
 * link only from their rows (Item, on Sales Invoice's items) cannot be a dashboard filter, which
 * reaches a card by a field of its own record; the search says so, and on what to filter a card
 * instead, rather than that no field has the name. `rows` are `{record, table, parent}`: a Link to
 * `record` on the child DocType `table` of the card's DocType `parent`. null when none matches. */
export function rows_only_words(
	query,
	rows,
	__ = (s, a) => s.replace(/\{(\d)\}/g, (_, k) => a[k])
) {
	const q = String(query || "")
		.trim()
		.toLowerCase();
	if (!q) return null;
	const named = (r) => String(__(r.record)).toLowerCase();
	const hit =
		rows.find((r) => named(r) === q) ||
		rows.find((r) => named(r).startsWith(q)) ||
		rows.find((r) =>
			named(r)
				.split(/\s+/)
				.some((w) => w.startsWith(q))
		);
	if (!hit) return null;
	return __("{0} is on the rows of {1}: filter a card on {2}", [
		__(hit.record),
		__(hit.parent),
		__(hit.table),
	]);
}
