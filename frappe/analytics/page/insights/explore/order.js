// The Order section's words and rules (grammar U2, choice 16 C): how a grouped step's rows are
// ordered (its `sort`) and how many show (`limit`, with the rest as one row, `other`). Pure, so
// the panel, the column heads and the tests read the same words.
import { EACH_FIELDS, group_column, numbers_of, other_fits } from "./state.js";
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

/** The Order item's value (I2): "Largest first", "A to Z", "My order"; a second value or a
 * second grouping is named ("Net Sales: largest first", "Customer: A to Z"). */
export function order_words(step, { groups, labels, names }, __ = fill) {
	const s = read_sort(step, groups, names);
	const many = step.group.length > 1;
	// "Customer: largest first", "Customer: A to Z"
	const lower = (w) => (/^[A-Z] to [A-Z]$/.test(w) ? w : w[0].toLowerCase() + w.slice(1));
	// a value's own word keeps its capital: "Document Status: Draft first"
	const named = (who, what, own = false) =>
		who ? __("{0}: {1}", [who, own ? what : lower(what)]) : what;
	// a value ranks a grouping beside a date's grain (the groups over the whole range); beside
	// another grouping it ranks the rows, which no one grouping names (critic 4 F-11)
	const ranked = many && groups.length === 1 ? groups[0].label : "";
	if (s.kind === "rest") {
		// what the engine does without one: a limit ranks by the first value, else groups A to Z
		if (step.limit) return named(ranked, __("Largest first"));
		if (groups.length === 1 && groups[0].yes_no) return __("{0}, then {1}", groups[0].yes_no);
		if (groups.length && groups.every((g) => g.ranges)) return __("In the ranges' order");
		return named(
			many && groups[0]?.label,
			group_dir_words(groups[0], "asc", __),
			Boolean(groups[0]?.words)
		);
	}
	if (s.kind === "value") {
		const what = s.dir === "asc" ? __("Smallest first") : __("Largest first");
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
	const s = read_sort(step, groups, names);
	const top = s.kind === "rest" || (s.kind === "value" && s.dir !== "asc");
	const n = Number(step.limit).toLocaleString();
	let first = top ? __("Top {0}", [n]) : __("First {0}", [n]);
	if (each_currency) first = __("{0} in each currency", [first]);
	if (after) first = __("{0} after the filter", [first]);
	if (!step.other) return first;
	return other_fits(step) && !no_other
		? __("{0}, Other", [first])
		: __("{0}, no Other", [first]);
}

/** Why the rest cannot be one row "Other" for this step, in words (N3); empty when it can. */
export function other_refusal(step, { groups, labels, added = [] }, __ = fill) {
	if (groups.length !== 1) {
		// the groupings named, so the person sees which one is too many (critic 4 F-16); one a
		// currency way added says so
		const kept = groups.filter((g) => added.includes(g.column)).map((g) => g.label);
		if (kept.length)
			return __(
				"The rest as Other takes one grouping besides a date: {0} was added to keep each currency apart",
				[kept.join(", ")]
			);
		return __("The rest as Other takes one grouping besides a date: this step groups by {0}", [
			groups.map((g) => g.label).join(", "),
		]);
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
	for (const v of [...(step.sort?.by === column ? step.sort.values || [] : []), ...seen])
		if (!out.includes(v)) out.push(v);
	return out;
}
