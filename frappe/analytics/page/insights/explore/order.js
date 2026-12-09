// The Order section's words and rules (grammar U2, choice 16 C): how a grouped step's rows are
// ordered (its `sort`) and how many show (`limit`, with the rest as one row, `other`). Pure, so
// the panel, the column heads and the tests read the same words.
import {
	EACH_FIELDS,
	MAX_ORDERS,
	group_column,
	is_numeric,
	numbers_of,
	orders_of,
	other_fits,
	sort_of,
} from "./state.js";
import { order_said, stored_words } from "../field_words.js";

const fill = (t, a = []) => String(t).replace(/\{(\d+)\}/g, (_, i) => a[i] ?? "");

/** The groupings an order or a limit can be for: every grouping but a date by its grain, whose
 * axis keeps time's order. Each `{column, label, ranges, each, words}`. `field_of(fieldname)` is the
 * step's field, when the caller has it: a document's status and a Check are ordered as stored, in
 * their own order (Draft, Submitted, Cancelled), and said in its words (`words`, critic 7 #32). */
function yes_no_names(ranges) {
	const ends = ranges.map((r) => [Number(r[0]), Number(r[1])]);
	const yes_no = ends.length === 2 && ends[0].join() === "0,0" && ends[1].join() === "1,1";
	return yes_no ? ranges.map((r) => r[2]) : null;
}

// a field whose values are said in words of their own order: what its Order says for A to Z
const own_order = (field) => (stored_words(field) ? field : null);

export function orderable_groups(step, label_of, field_of = () => null) {
	return step.group
		.filter((g) => !g.interval)
		.map((g) => {
			const ranges = step.calculated.find((c) => c.fieldname === g.field && c.ui?.ranges);
			return {
				column: group_column(g),
				label: ranges ? ranges.label : label_of(g.field),
				ranges: Boolean(ranges),
				// a Check by Yes and No (named or not): its order is said in its names
				yes_no: ranges ? yes_no_names(ranges.ui.ranges) : null,
				each: Boolean(EACH_FIELDS[g.field]),
				words: ranges ? null : own_order(field_of(g.field) || { fieldname: g.field }),
			};
		});
}

/** What the step's sort is, in the section's terms: `{kind: "value", index, dir}` (largest or
 * smallest first by a value), `{kind: "group", column, dir}` (A to Z), `{kind: "mine", column}`,
 * or `{kind: "rest"}` when it has none. `names` are the values' labels and keys, by place. */
export function read_sort(step, groups, names) {
	const s = step.sort;
	if (!s?.by) return { kind: "rest" };
	const g = groups.find((x) => x.column === s.by);
	if (g && s.values?.length) return { kind: "mine", column: g.column };
	if (g) return { kind: "group", column: g.column, dir: s.order || "desc" };
	const index = names.findIndex((n) => n.includes(s.by));
	return index >= 0 ? { kind: "value", index, dir: s.order || "desc" } : { kind: "rest" };
}

/** A grouping's direction in words: "A to Z", or a status's own order, "Draft first" (critic 7
 * #32). */
export function group_dir_words(g, dir, __ = fill) {
	return (
		(g?.words && order_said(g.words, dir, __)) || (dir === "asc" ? __("A to Z") : __("Z to A"))
	);
}

/** The order in words (I2): "High to low", "A to Z", "My order"; a second value or a
 * second grouping is named ("Net Sales: high to low", "Customer: A to Z"), and the orders after
 * the first follow it: "Territory: A to Z, then Revenue: High to low". */
export function order_words(step, parts, __ = fill) {
	const first = first_order_words(step, parts, __);
	const then = orders_of(step.sort).slice(1);
	if (!then.length) return first;
	const columns = order_columns(parts);
	const said = then.map((o) => {
		const c = columns.find((x) => x.names.includes(o.by));
		const words = o.values?.length ? __("My order") : dir_words(c, o.order || "asc", __);
		return __("{0}: {1}", [c?.label || o.by, words]);
	});
	return [first, ...said].join(__(", then "));
}

function first_order_words(step, { groups, labels, names }, __) {
	const s = read_sort(step, groups, names);
	const many = step.group.length > 1;
	// "Customer: high to low", "Customer: A to Z"
	const lower = (w) => (/^[A-Z] to [A-Z]$/.test(w) ? w : w[0].toLowerCase() + w.slice(1));
	// a value's own word keeps its capital: "Document Status: Draft first"
	const named = (who, what, own = false) =>
		who ? __("{0}: {1}", [who, own ? what : lower(what)]) : what;
	// a value ranks a grouping beside a date's grain (the groups over the whole range); beside
	// another grouping it ranks the rows, which no one grouping names (critic 4 F-11)
	const ranked = many && groups.length === 1 ? groups[0].label : "";
	if (s.kind === "rest") {
		// what the engine does without one: a limit's rows show as they rank (the first value,
		// high to low, unless Show ranks them another way), else groups A to Z
		if (step.limit && step.rank?.by)
			return first_order_words({ ...step, sort: step.rank }, { groups, labels, names }, __);
		if (step.limit) return named(ranked, __("High to low"));
		if (groups.length === 1 && groups[0].yes_no) return __("{0}, then {1}", groups[0].yes_no);
		if (groups.length && groups.every((g) => g.ranges)) return __("In the ranges' order");
		return named(
			many && groups[0]?.label,
			group_dir_words(groups[0], "asc", __),
			Boolean(groups[0]?.words)
		);
	}
	if (s.kind === "value") {
		const what = s.dir === "asc" ? __("Low to high") : __("High to low");
		const who = labels.length > 1 ? labels[s.index] : ranked;
		return named(who, what);
	}
	const g = groups.find((x) => x.column === s.column);
	const who = many ? g?.label : "";
	if (s.kind === "mine") return named(who, __("My order"));
	return named(who, group_dir_words(g, s.dir, __), Boolean(g?.words));
}

/** The Show item's value: "All", "Top 10", "First 5, Other". The person's Other that the step
 * cannot hold now is said off, "Top 10, no Other", never dropped silently (`no_other`: a reason
 * from outside the step, such as a filter on its result); first N taken from the groups a filter
 * on the result keeps say so, "Top 10 after the filter" (`after`), as the result is made
 * (critic 5 A-1); and where groups keep currencies apart the engine takes the first N of each,
 * "Top 10 in each currency" (`each_currency`, critic 5 A-12). */
export function show_words(
	step,
	{ groups, names },
	__ = fill,
	{ no_other = false, after = false, each_currency = false } = {}
) {
	if (!step.limit) return __("All");
	let first = show_name(show_key(step, { groups, names }), __);
	if (each_currency) first = __("{0} in each currency", [first]);
	if (after) first = __("{0} after the filter", [first]);
	if (!step.other) return first;
	return other_fits(step) && !no_other
		? __("{0} + Other", [first])
		: __("{0}, no Other", [first]);
}

// -- Show as a list of the usual ones (pick 38 A, ticket 230)

/** The Show row's words: "All", "Top 10", "Top 10 + Other"; nothing of how the first N are taken
 * (`show_about` says that on hover). An Other the step cannot hold now is not said. */
export function show_label(step, parts, { no_other = false } = {}, __ = fill) {
	const first = show_name(show_key(step, parts), __);
	return step.limit && step.other && other_fits(step) && !no_other
		? __("{0} + Other", [first])
		: first;
}

/** How the first N are taken, for the Show row's hover: in each currency, after the condition
 * on the result, and why there is no Other the person asked for. Empty when there is nothing. */
export function show_about(
	step,
	{ after = false, each_currency = false, no_other = "" } = {},
	__ = fill
) {
	if (!step.limit) return "";
	const n = Number(step.limit).toLocaleString();
	const out = [];
	if (each_currency) out.push(__("The first {0} of each currency.", [n]));
	if (after) out.push(__("Taken from the rows the condition keeps.", [n]));
	if (step.other && no_other) out.push(__("No Other: {0}.", [no_other]));
	return out.join(" ");
}

/** The usual ones, as Show lists them: All, Top 5, 10 and 20, Bottom 5 and 10. */
export const SHOW_KEYS = ["all", "top:5", "top:10", "top:20", "bottom:5", "bottom:10"];

/** What Show holds now, as a key of its list: "all", "top:N" (ranked by a value high to low; a
 * limit with no rank ranks by the first value so), "bottom:N" (low to high), or "first:N" (the
 * first N by a grouping's order, as a chart saved before Show ranked kept them). Show reads the
 * step's `rank`, never its `sort`, which only arranges the rows kept (ticket 234). */
export function show_key(step, { groups, names }) {
	if (!step.limit) return "all";
	const s = read_sort({ ...step, sort: step.rank }, groups, names);
	const from =
		s.kind === "rest" || (s.kind === "value" && s.dir !== "asc")
			? "top"
			: s.kind === "value"
			? "bottom"
			: "first";
	return `${from}:${Number(step.limit)}`;
}

/** A Show key in words: "All", "Top 10", "Bottom 5", "First 5". */
export function show_name(key, __ = fill) {
	if (key === "all") return __("All");
	const [from, n] = key.split(":");
	const count = Number(n).toLocaleString();
	if (from === "top") return __("Top {0}", [count]);
	if (from === "bottom") return __("Bottom {0}", [count]);
	return __("First {0}", [count]);
}

/** The Show list's rows: the usual ones, and the one the step holds when it is another (Top 7),
 * where it would fall among them; then "Rest as Other", which a step that shows all, or whose
 * rest cannot be one row (`other_why`), cannot take. */
export function show_level(step, parts, { other_why = "" } = {}, __ = fill) {
	const now = show_key(step, parts);
	const keys = SHOW_KEYS.includes(now)
		? SHOW_KEYS
		: [...SHOW_KEYS, now].sort((a, b) => show_rank(a) - show_rank(b));
	const ICONS = {
		all: "lucide-list",
		top: "lucide-arrow-down-wide-narrow",
		bottom: "lucide-arrow-up-narrow-wide",
		first: "lucide-arrow-down-a-z",
	};
	const others = Boolean(step.limit && step.other && !other_why);
	return {
		title: __("Show"),
		placeholder: __("Search"),
		top_first: true,
		groups: [
			{
				label: "",
				items: keys.map((key) => ({
					key,
					label: show_name(key, __),
					icon: ICONS[key.split(":")[0]],
				})),
			},
			{
				label: "",
				items: [
					{
						key: "others",
						label: __("Rest as Other"),
						icon: others ? "lucide-square-check" : "lucide-square",
						disabled: !step.limit || Boolean(other_why),
						title: !step.limit ? __("All rows show: there is no rest") : other_why,
					},
				],
			},
		],
	};
}
// all first, then the tops, the firsts and the bottoms, each by its number
function show_rank(key) {
	if (key === "all") return 0;
	const [from, n] = key.split(":");
	return { top: 1, first: 2, bottom: 3 }[from] * 1e6 + Number(n);
}

/** What picking `key` in the Show list makes of the step: `{limit, other, rank}`. Top and Bottom
 * rank by a value: the rank's when it is one, else the first order's, else the first value. The
 * step's `sort` is left as it is: it arranges the rows kept (ticket 234). "others" turns the rest
 * as one row on or off. */
export function show_change(step, key, { names }) {
	const out = { limit: step.limit || null, other: Boolean(step.other), rank: step.rank || null };
	if (key === "others") return { ...out, other: !step.other };
	if (key === "all") return { ...out, limit: null, other: false, rank: null };
	const [from, n] = key.split(":");
	out.limit = Number(n);
	if (from === "first") return out;
	const dir = from === "top" ? "desc" : "asc";
	const is_value = (o) => names.some((x) => x.includes(o?.by));
	const by =
		[orders_of(step.rank)[0], orders_of(step.sort)[0]].find(is_value)?.by ??
		names[0]?.[1] ??
		names[0]?.[0];
	out.rank = by ? { by, order: dir } : null;
	return out;
}

// -- the Order section's rows (pick 37 A, ticket 230): a column, its direction, and + for the next

/** The columns a grouped step's rows can be ordered by, in the table's order: each grouping but
 * one in ranges (its ranges keep their order) and a date by its grain (time's order), then each
 * value. Each `{key, names, label, kind: "group" | "value", group?}`; `names` are what a sort may
 * call it by (a value's label or key). */
export function order_columns({ groups = [], labels = [], names = [] }) {
	return [
		...groups
			.filter((g) => !g.ranges)
			.map((g) => ({
				key: g.column,
				names: [g.column],
				label: g.label,
				kind: "group",
				group: g,
			})),
		...labels.map((l, k) => ({
			key: names[k]?.[1] ?? l,
			names: names[k] || [l],
			label: l,
			kind: "value",
		})),
	];
}

/** The columns a list's rows can be ordered by: its fields, `{key, names, label, kind: "field",
 * field}`. */
export function list_order_columns(fields) {
	return fields.map((f) => ({
		key: f.fieldname,
		names: [f.fieldname],
		label: f.label || f.fieldname,
		kind: "field",
		field: f,
	}));
}

const is_date = (c) => c?.kind === "field" && ["Date", "Datetime"].includes(c.field?.fieldtype);
const is_number = (c) =>
	c?.kind === "value" || (c?.kind === "field" && is_numeric(c.field?.fieldtype));

/** The direction a new order on a column starts with: a number high to low, a date newest
 * first, a word A to Z. */
export const first_dir = (column) => (is_number(column) || is_date(column) ? "desc" : "asc");

/** A direction in the column's own words: "High to low", "Newest first", "A to Z", a status's
 * "Draft first". */
export function dir_words(column, dir, __ = fill) {
	if (is_number(column)) return dir === "asc" ? __("Low to high") : __("High to low");
	if (is_date(column)) return dir === "asc" ? __("Oldest first") : __("Newest first");
	if (column?.kind === "group") return group_dir_words(column.group, dir, __);
	const own = column?.field && order_said(column.field, dir, __);
	return own || (dir === "asc" ? __("A to Z") : __("Z to A"));
}

/** The step's orders as the section's rows: each `{order, column}`; `column` is null for a
 * column the step no longer offers (its name then says it). */
export function order_rows(step, columns) {
	return orders_of(step.sort).map((order) => ({
		order,
		column: columns.find((c) => c.names.includes(order.by)) || null,
	}));
}

/** The columns not ordered by yet, which + offers. */
export function unused_columns(step, columns) {
	const used = orders_of(step.sort).map((o) => o.by);
	return columns.filter((c) => !c.names.some((n) => used.includes(n)));
}

/** The step's sort with an order on `column` added last, as + adds it. */
export function with_order(step, column) {
	const orders = orders_of(step.sort);
	if (orders.length >= MAX_ORDERS) return step.sort;
	return sort_of([...orders, { by: column.key, order: first_dir(column) }]);
}

/** The step's sort with order `i` now on `column`; on its own column again, a hand-set order
 * (My order) goes back to its direction. */
export function with_column(step, i, column) {
	const orders = orders_of(step.sort);
	const o = orders[i];
	if (!o) return step.sort;
	if (column.names.includes(o.by)) orders[i] = { by: o.by, order: o.order || "asc" };
	else orders[i] = { by: column.key, order: first_dir(column) };
	return sort_of(orders);
}

/** The step's sort with order `i` flipped. */
export function flipped(step, i) {
	const orders = orders_of(step.sort);
	if (!orders[i]) return step.sort;
	orders[i] = { ...orders[i], order: orders[i].order === "desc" ? "asc" : "desc" };
	return sort_of(orders);
}

/** The step's sort without order `i`: the next comes first. */
export function without_order(step, i) {
	return sort_of(orders_of(step.sort).filter((_, k) => k !== i));
}

/** The step's sort with order `from` moved to place `to` (a drag, Alt+↑ or Alt+↓). */
export function moved_order(step, from, to) {
	const orders = orders_of(step.sort);
	if (!orders[from] || to < 0 || to >= orders.length) return step.sort;
	const [o] = orders.splice(from, 1);
	orders.splice(to, 0, o);
	return sort_of(orders);
}

/** The step's sort with a column's head picked (choice 18 C): that column comes first in that
 * direction, and the orders there were stay after it, breaking its ties, as a click on a sorted
 * table's head keeps its earlier order within the new one. `names` are what the column may be
 * called by. */
export function head_sorted(step, by, order, names = [by]) {
	const rest = orders_of(step.sort).filter((o) => !names.includes(o.by));
	return sort_of([{ by, order }, ...rest]);
}

/** My order on order `i`: the grouping's values in the person's order, the others after them. */
export function with_values(step, i, values) {
	const orders = orders_of(step.sort);
	if (!orders[i]) return step.sort;
	orders[i] = { by: orders[i].by, order: "asc", values: [...values] };
	return sort_of(orders);
}

/** Why the rest cannot be one row "Other" for this step, in words (N3); empty when it can. */
export function other_refusal(step, { groups, labels, added = [] }, __ = fill) {
	if (groups.length !== 1) {
		// the groupings named, so the person sees which one is too many (critic 4 F-16); one a
		// currency way added says so
		// one short plain reason, no grouping the product added named (ticket 230 review)
		if (groups.some((g) => added.includes(g.column)))
			return __("Not with amounts in several currencies");
		return __("Only with one grouping besides a date");
	}
	if (groups[0].ranges) return __("{0} is in ranges: each range shows", [groups[0].label]);
	if (groups[0].each)
		return __("A record can be in several {0}: the rest is not one row", [groups[0].label]);
	const k = numbers_of(step).findIndex((n) => n.show_as);
	if (k >= 0) return __("{0} is a share or a change: the rest's is not one number", [labels[k]]);
	return "";
}

/** The values of a grouping in the result as shown, for My order: the person's list first, then
 * the result's in their order now. `null` is the empty group. The result's last row is the rest
 * when it says `other`: not a value of the grouping. */
export function values_to_order(step, column, result) {
	const at = (result?.columns || []).findIndex((c) => c.name === column);
	const rows = at < 0 ? [] : result.other ? result.rows.slice(0, -1) : result.rows;
	const seen = rows.map((r) => (Array.isArray(r) ? r[at] : r[column]));
	const out = [];
	const own = orders_of(step.sort).find((o) => o.by === column);
	for (const v of [...(own?.values || []), ...seen]) if (!out.includes(v)) out.push(v);
	return out;
}
