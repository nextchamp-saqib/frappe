/**
 * Explore's state, and what it asks the server for. Pure, so it is tested with `node --test`.
 *
 * Explore is a list of steps. The first reads a DocType; each later step reads the result of the
 * one before it. A step holds what the bar above the table holds, in Report View's terms:
 * filters, a group by, the numbers to show, the columns, a sort.
 *
 * - No group and no number: the step shows rows, as Report View does.
 * - Numbers and no group: one big number each.
 * - A group: one row per group, with Count unless other numbers are picked.
 *
 * Under it is the engine's spec, version 1 (`frappe/analytics/spec.py`): `to_spec` writes it and
 * `steps_from_spec` reads it back. An earlier step's result is a step of the spec, named by its
 * trail. The screen keeps its own words (Count, Sum, Monthly); only these two speak the spec's.
 */
import {
	against_of,
	back_words,
	before_token,
	token_before,
	with_year_before,
	year_before_of,
	year_key,
} from "./year_before.js";
import { add_months } from "../dates.js";
import { parse_text, resting_on, spec_text, unit_of } from "./formula.js";
import { as_field, kind_of, spec_columns } from "./new_columns.js";
import { filter_words } from "../builder_shell/conditions.js";

export const INTERVALS = [
	// an hour only of a Datetime: a Date holds days
	{ value: "Hourly", label: "Hour", datetime: true },
	{ value: "Daily", label: "Day" },
	{ value: "Weekly", label: "Week" },
	{ value: "Monthly", label: "Month" },
	{ value: "Quarterly", label: "Quarter" },
	{ value: "Yearly", label: "Year" },
];

// Report View's group-by words; Count Distinct is the engine's, said as people say it
export const AGGREGATES = [
	{ value: "Count", label: "Count", of: "Count" },
	{ value: "Sum", label: "Sum", of: "Sum of {0}" },
	{ value: "Average", label: "Average", of: "Average of {0}" },
	{ value: "Min", label: "Minimum", of: "Minimum of {0}" },
	{ value: "Max", label: "Maximum", of: "Maximum of {0}" },
	{ value: "Count Distinct", label: "Unique Count", of: "Unique count of {0}" },
];

// the screen's words and the spec's
export const SPEC_VERSION = 1;
export const SPEC_AGGREGATES = {
	Count: "count",
	"Count Distinct": "count_distinct",
	Sum: "sum",
	Average: "avg",
	Min: "min",
	Max: "max",
};
export const SPEC_UNITS = {
	Hourly: "hour",
	Daily: "day",
	Weekly: "week",
	Monthly: "month",
	Quarterly: "quarter",
	Yearly: "year",
};
const invert = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [v, k]));
const SCREEN_AGGREGATES = invert(SPEC_AGGREGATES);
const SCREEN_INTERVALS = invert(SPEC_UNITS);
// the column of an earlier step's result that holds its period
export const PERIOD = "period";
// the framework's list columns a group reads each member of (`spec.EACH_FIELDS`), with the key the
// spec writes for them and the label the builder shows
export const EACH_FIELDS = {
	_assign: { key: "assigned_to", label: "Assigned To" },
	_user_tags: { key: "tags", label: "Tags" },
};
/** A group's column in its step's result: a list column's is its key, a field's its path. */
export function group_column(g) {
	return EACH_FIELDS[g.field] ? g.key || EACH_FIELDS[g.field].key : g.field;
}
// a step's name in the spec, at most this long
const MAX_STEP_NAME = 140;

export const CHART_TYPES = ["Number", "Line", "Bar", "Row", "Donut", "Table"];

const PREFERRED_DATE_FIELDS = ["posting_date", "transaction_date", "date", "creation"];
const NUMERIC = ["Int", "Float", "Currency", "Percent", "Duration"];

export function new_step(source) {
	return {
		source, // {type: "DocType", name, parent_doctype?} | {type: "Dataset", name} | {type: "Result"}
		filters: [], // [fieldname, operator, value]
		// how each filter joins the one before it, by its place: "or", else "and" (choice 11, C)
		joins: [],
		columns: null, // rows mode: fieldnames; null is the source's default columns
		// new columns: a value of related records {fieldname, label, fieldtype, related, ui}, a
		// number of a result in ranges {fieldname, label, fieldtype, ui: {ranges, of}}, or one of
		// the engine's kinds {fieldname, label, fieldtype, column} (new_columns.js)
		calculated: [],
		linked: [], // fields of linked records the picker reached: {fieldname: path, label, fieldtype, ...}
		group: [], // {field, interval?}: a date field carries an interval
		// {kind: "saved", name} | {kind: "field", aggregate, field, where, show_as, label} |
		// {kind: "formula", tokens, parts, label, format}: formula.js says its tokens. Each has an
		// `id` a formula names it by
		numbers: [],
		compare: null, // no group: an interval to compare the last period with the one before
		// over time: "beside" each value its value a year before, or "change" on it (31 B)
		year_before: null,
		year_back: null,
		date_field: null, // the date a number or a comparison reads, when no group names one
		// false for a spec whose numbers named no date: none is added for them
		picks_date_field: true,
		range: null, // the period the numbers cover, as the spec's `time.range`
		// {by, order, values?, then?}: `by` is a result column's name; `values`, a group's values
		// in the person's order (My order), the others after them by `order`; `then`, the orders
		// that rank rows the first leaves tied, each {by, order, values?} (`orders_of`, ticket 230)
		sort: null,
		limit: null, // a group: only the first N by `rank`
		// with a limit: which rows it keeps, as `sort` holds orders (Top 10 by a value, high to low;
		// Bottom 10, low to high); null ranks by the first value, high to low. The rows kept show
		// in `sort`, so a change of the order never changes which rows show (ticket 234)
		rank: null,
		other: false, // with a limit: the rest as one row, "Other"
		chart_type: null, // null follows the result
	};
}

/** As many orders as the spec takes (spec.py MAX_ORDERS). */
export const MAX_ORDERS = 5;

/** A step's orders as a list, the first first: its `sort` and the orders `then` holds. */
export function orders_of(sort) {
	if (!sort?.by) return [];
	const { then, ...first } = sort;
	return [first, ...(then || []).filter((o) => o?.by)];
}

/** The step's `sort` for a list of orders (`orders_of`'s inverse); null for none. */
export function sort_of(orders) {
	const list = (orders || []).filter((o) => o?.by).slice(0, MAX_ORDERS);
	if (!list.length) return null;
	const [first, ...then] = list.map(({ then: _, ...o }) => o);
	return then.length ? { ...first, then } : first;
}

export function mode(step) {
	if (step.group.length) return "grouped";
	if (step.numbers.length) return "number";
	return "rows";
}

/** The numbers a step computes: Count when it groups and the user picked none, as Report View. */
/** Whether the rest can be one row "Other" (the engine's rule): one grouping besides a date, not
 * in ranges nor of a list's members, and no number a share or a change. A step changed since Show
 * was set keeps the person's switch but no longer asks for it. `order.js` `other_refusal` says why. */
export function other_fits(step) {
	const groups = step.group.filter((g) => !g.interval);
	if (groups.length !== 1) return false;
	const g = groups[0];
	if (EACH_FIELDS[g.field]) return false;
	if (step.calculated.some((c) => c.fieldname === g.field && c.ui?.ranges)) return false;
	return !numbers_of(step).some((n) => n.show_as);
}

export function numbers_of(step) {
	if (step.numbers.length) return step.numbers;
	// its id is its own: a formula can name it before it is the person's
	return step.group.length ? [{ kind: "field", aggregate: "Count", id: "count" }] : [];
}

/** Whether step i shows the product's Count: it groups and the person picked no value. Its item
 * says "default"; it becomes theirs once they open it, rename it, filter it or pick it again, and
 * a reopened chart's Count is always theirs (grammar U8). */
export function shows_default_count(step) {
	return Boolean(step && !step.numbers.length && step.group.length);
}

/** A saved chart's steps as it opens again: the Count each grouped step showed was saved, so it
 * is the person's. */
export function reopened_steps(steps) {
	return steps.map((s) => (shows_default_count(s) ? { ...s, numbers: [...numbers_of(s)] } : s));
}

/** Step i's numbers with `n` added. The Count a grouped step shows while none is picked is the
 * product's, so the first value takes its place; it stays where a formula being added names it, or
 * a later step reads it. */
export function numbers_with(steps, i, n, ctx = {}) {
	const step = steps[i];
	const now = numbers_of(step);
	if (step.numbers.length || !now.length) return [...now, n];
	// a value of another source does not take the step's Count's place: without it the chart
	// reads nothing of its own source (choice 50 B)
	if (reads_other(n)) return [...now, n];
	if (resting_on([n], [now[0].id]).length) return [...now, n];
	// a sort on it, or a later step that reads it, keeps it
	const after = steps.map((s, j) => (j === i ? { ...s, numbers: [n] } : s));
	if (reconcile(steps, after, ctx).gone.length) return [...now, n];
	return [n];
}

/** A later step's numbers once its last group goes: the Count it showed while grouped stays, so
 * it counts the result's rows and the step is not left empty. Null where nothing changes. */
export function numbers_without_group(step) {
	if (step.source.type !== "Result" || step.numbers.length || step.group.length !== 1)
		return null;
	return [...numbers_of(step)];
}

export function aggregate_word(aggregate) {
	return AGGREGATES.find((a) => a.value === aggregate) || AGGREGATES[0];
}

/** "Count", "Sum of Grand Total", "Count where Status is Paid", "Paid ÷ Count". The engine adds
 * what Show as does to the column's label; the screen says it in its own words (`shown_label`). */
export function number_label(n, label_of = (f) => f, __ = (t, a) => fill(t, a)) {
	if (n.kind === "saved") {
		if (n.label) return n.label;
		// a saved Metric narrowed here says so: a number never wears a name it no longer is
		// (`mvp/defined-once-design.md` decision 3 A)
		// read as another value of its rows, it says which: "Recurring Revenue: Sum of Net Amount"
		const name = n.aggregate
			? value_label({ ...n, label: undefined, show_as: undefined }, label_of, __)
			: n.name;
		const base = n.where?.length
			? __("{0} · {1}", [name, where_said(n.where, label_of, __)])
			: name;
		return n.show_as ? `${base}: ${show_as_short(n.show_as, __)}` : base;
	}
	if (n.label) return n.label;
	const base = value_label(n, label_of, __);
	// an added column says what it shows: "Count: % change"
	return n.show_as ? `${base}: ${show_as_short(n.show_as, __)}` : base;
}

/** A number without its Show as: what the panel's row names it. */
export function value_label(n, label_of = (f) => f, __ = (t, a) => fill(t, a)) {
	if (n.kind === "formula" && !n.label) return __("Formula");
	if (n.label && !n.show_as) return n.label;
	// an added column beside a named value: "Average invoice: Running total" → "Average invoice"
	const suffix = `: ${show_as_short(n.show_as, __)}`;
	if (n.label && n.label.endsWith(suffix)) return n.label.slice(0, -suffix.length);
	// the same rows of a saved Metric, another value: "Recurring Revenue: Sum of Net Amount"
	if (n.kind === "saved" && n.aggregate)
		return `${n.name}: ${plain_number_label(
			{ aggregate: n.aggregate, field: n.field },
			label_of,
			__
		)}`;
	if (n.kind === "saved") return n.name;
	return plain_number_label(n, label_of, __);
}

/** The name the person gave a value, or "" when it has the product's. A reopened chart's value
 * holds the name the product wrote as its label, with " (2)" on a second of the same: that is
 * not theirs. */
export function own_value_name(n, label_of = (f) => f, __ = (t, a) => fill(t, a)) {
	if (!n?.label || n.show_as || n.kind === "formula") return "";
	const product = value_label({ ...n, label: undefined }, label_of, __);
	return [n.label, n.label.replace(/ \(\d+\)$/, "")].includes(product) ? "" : n.label;
}

/** A step's numbers with value k named `text`, or the product's name when empty. It keeps its key,
 * so what reads it by key (a series' axis, a later step) follows; a formula names it by id. The
 * columns added beside it, which follow it, are named after it: "Net Sales: % change". */
export function renamed(step, k, text, label_of = (f) => f, __ = (t, a) => fill(t, a)) {
	const numbers = [...numbers_of(step)];
	const keys = number_keys(step, label_of, __);
	const n = numbers[k];
	const product = value_label({ ...n, label: undefined }, label_of, __);
	const name = String(text || "").trim();
	numbers[k] = with_label(n, name && name !== product ? name : null, keys[k]);
	const now = value_label(numbers[k], label_of, __);
	// a column added beside a value is a copy of it, right after it
	const plain = ({ id, key, label, show_as, ...x }) => JSON.stringify(x);
	for (let j = k + 1; j < numbers.length && numbers[j].show_as; j++) {
		const x = numbers[j];
		if (plain(x) !== plain(n)) break;
		const shows = `${now}: ${show_as_short(x.show_as, __)}`;
		numbers[j] = with_label(x, now !== product ? shows : null, keys[j]);
	}
	// a key the new names give anyway is not kept, so a rename undone is no change
	const pinned = number_keys({ ...step, numbers }, label_of, __);
	numbers.forEach((x, j) => {
		if (!x.key) return;
		const { key, ...free } = x;
		const all = numbers.map((y, i) => (i === j ? free : y));
		if (number_keys({ ...step, numbers: all }, label_of, __)[j] === pinned[j])
			numbers[j] = free;
	});
	return numbers;
}

/** A number with its label (none when null) and key, its other fields in the order they were. */
function with_label(n, label, key) {
	const out = {};
	for (const [f, v] of Object.entries(n)) if (f !== "label" && f !== "key") out[f] = v;
	if (label) out.label = label;
	out.key = key;
	return out;
}

/** A number of the step, as the panel makes one: with an id a formula can name it by. */
let ids = 0;
export function with_id(n) {
	return n.id ? n : { ...n, id: `v${Date.now().toString(36)}${(ids++).toString(36)}` };
}

/** A value made by the builder before formulas were chips: two parts and an operator, `divide_by`
 * the second, `percent` a ratio shown as a percent. Kept in a person's draft; read as a formula. */
export function as_formula(n) {
	if (!n?.divide_by) return n;
	const { divide_by, op, percent, format, ...top } = n;
	const tokens = [{ part: 0 }, { op: op || "/" }, { part: 1 }];
	const part = ({ label, show_as, precision, id, ...p }) => ({ kind: "field", ...p });
	return {
		kind: "formula",
		id: n.id,
		tokens,
		parts: [part(top), part(divide_by)],
		...(n.label ? { label: n.label } : {}),
		...((format || (percent ? "Percent" : "Number")) !== "Number"
			? { format: String(format || "Percent").toLowerCase() }
			: {}),
		...(n.show_as ? { show_as: n.show_as } : {}),
		...(n.precision !== undefined && n.precision !== null ? { precision: n.precision } : {}),
	};
}

// Add Column's kinds, as the panel names them
const SHOW_AS_SHORT = {
	share_of_total: "% of total",
	percent_change: "% change",
	running_total: "Running total",
	change: "Change",
};
export function show_as_short(show_as, __ = (t, a) => fill(t, a)) {
	return SHOW_AS_SHORT[show_as] ? __(SHOW_AS_SHORT[show_as]) : "";
}

/** A number as the screen names it: "Sum of Grand Total: % change from the month before". */
export function shown_label(name, show_as, interval = null, __ = (t, a) => fill(t, a)) {
	const as = show_as_words(show_as, interval, __);
	return as ? `${name}: ${as}` : name;
}

// "Show as" on a number: what the engine calls it, and what the screen says
export const SHOW_AS = [
	{ value: "", label: "Value" },
	{ value: "change", label: "Change from previous period", needs_date: true },
	{ value: "percent_change", label: "% change from previous period", needs_date: true },
	{ value: "running_total", label: "Running total" },
	{ value: "share_of_total", label: "Share of total" },
];

/** "change from the month before", "running total"; empty for the value itself. */
export function show_as_words(show_as, interval = null, __ = (t, a) => fill(t, a)) {
	if (!show_as) return "";
	const period = SPEC_UNITS[interval] || "period";
	if (show_as === "change") return __("change from the {0} before", [period]);
	if (show_as === "percent_change") return __("% change from the {0} before", [period]);
	if (show_as === "running_total") return __("running total");
	if (show_as === "share_of_total") return __("share of total");
	return "";
}

/** Whether a Show as fits the step: a change needs a time axis. */
export function show_as_fits(show_as, step) {
	const option = SHOW_AS.find((o) => o.value === (show_as || ""));
	return !option?.needs_date || step.group.some((g) => g.interval);
}

function plain_number_label(n, label_of, __) {
	const word = aggregate_word(n.aggregate || "Count");
	let text =
		n.aggregate === "Count" || !n.aggregate ? __("Count") : __(word.of, [label_of(n.field)]);
	if (n.where?.length) {
		text +=
			" " +
			__("where {0}", [
				n.where.map((f) => condition_words(f, label_of)).join(` ${__("and")} `),
			]);
	}
	return text;
}

/** Conditions joined by "and", each in the one way a condition is said. */
export function where_said(where, label_of = (x) => x, __ = (t, a) => fill(t, a)) {
	return where.map((f) => condition_words(f, label_of)).join(` ${__("and")} `);
}

/** The value a formula's token names: a value's id, or the id of the value it reads N periods
 * before (`before_token`). */
export function before_of(id) {
	return token_before(id)?.id ?? id;
}

/** The lowest version that reads these metrics: filters on a saved Metric or on a formula are of
 * version 3, a value of another period of version 2. */
export function metrics_version(metrics, version = SPEC_VERSION) {
	const narrows = (m) =>
		(m.filters?.length && (m.metric || m.formula)) ||
		(m.parts || []).some((p) => p.metric && p.filters?.length);
	if (metrics.some(narrows)) return 3;
	if (metrics.some((m) => m.offset || m.compare)) return Math.max(version, 2);
	return version;
}

export function condition_words(f, label_of = (x) => x) {
	// the one way a condition is said (critic 5 A-4)
	return filter_words(f, { label_of });
}

/** The labels of a step's numbers, made unique (two columns of one label read as one). */
export function number_labels(step, label_of, __) {
	const seen = new Map();
	return numbers_of(step).map((n) => {
		// two numbers that differ only in Show as are two columns
		let label = number_label(n, label_of, __);
		const count = (seen.get(label) || 0) + 1;
		seen.set(label, count);
		if (count > 1) label = `${label} (${count})`;
		return label.replace(/[{}]/g, "");
	});
}

/** The values a chart's name says, each once: a column that shows a value another way ("% of
 * total", "Running total") beside that value adds nothing to the name ("Invoices by Territory",
 * not "Invoices and Invoices: % of total by Territory"). */
export function title_values(step, label_of, __) {
	const labels = number_labels(step, label_of, __);
	const numbers = numbers_of(step);
	const plain = new Set(
		numbers.filter((n) => !n.show_as).map((n) => value_label(n, label_of, __))
	);
	const out = [];
	numbers.forEach((n, k) => {
		const label = n.show_as && plain.has(value_label(n, label_of, __)) ? null : labels[k];
		if (label && !out.includes(label)) out.push(label);
	});
	return out;
}

/** A key made from a label or a name, as the spec makes it (`spec.key_of`): "Net Sales" is
 * `net_sales`. */
export function key_of(text) {
	const key = String(text || "")
		.toLowerCase()
		.replace(/[^a-z0-9]+/g, "_")
		.replace(/^_+|_+$/g, "")
		.slice(0, 64);
	if (!key) return "value";
	return /^[a-z_]/.test(key) ? key : `v_${key}`.slice(0, 64);
}

/** The grain of the period a later step reads (its "period" column): the one the step before
 * grouped by, as the spec says it ("month"); null when it grouped by no period. */
export function period_grain(steps, i) {
	const before = i > 0 && steps[i].source?.type === "Result" ? steps[i - 1] : null;
	const dated = before?.group.find((g) => g.interval);
	return (dated && SPEC_UNITS[dated.interval]) || null;
}

/** The keys of a step's numbers, in order: each label's key, made unique. */
export function number_keys(step, label_of, __) {
	// a grouping by an earlier result's number ("count") holds its key: the number takes another
	const taken = new Set((step.group || []).map((g) => g.field));
	// a renamed value keeps the key it had, so what names it by key (a series' axis, a later
	// step) follows the rename
	const shown = numbers_of(step);
	const pinned = shown.map((n) => (n.key ? unique_key(n.key, taken) : null));
	return number_labels(step, label_of, __).map(
		(label, k) => pinned[k] || unique_key(key_of(label), taken)
	);
}

function unique_key(key, taken) {
	let out = key;
	for (let n = 2; taken.has(out); n++) out = `${key.slice(0, 60)}_${n}`;
	taken.add(out);
	return out;
}

export function date_field_of(step, fields = []) {
	const dated = step.group.find((g) => g.interval);
	if (dated) return dated.field;
	if (step.date_field) return step.date_field;
	return step.picks_date_field === false ? null : pick_date_field(fields, step);
}

/** The date field the panel offers for the step's period: its own, else the source's usual one. */
export function offered_date_field(step, fields = []) {
	return date_field_of(step, fields) || pick_date_field(fields, step);
}

export function pick_date_field(fields, step = null) {
	// a child table's rows are dated by their document: an invoice's items by its posting date, a
	// DocType's or a Dataset's whose `parent` links to its document's rows (another site's items)
	const child =
		step?.source?.parent_doctype ||
		fields.some((x) => x.fieldname === "parent" && x.fieldtype === "Link");
	if (child) {
		for (const name of PREFERRED_DATE_FIELDS.filter((n) => n !== "creation")) {
			const f = fields.find((x) => x.fieldname === `parent.${name}`);
			if (f?.is_date) return f.fieldname;
		}
	}
	const dates = fields.filter((f) => f.is_date && !f.fieldname.includes(".") && !f.calculated);
	for (const name of PREFERRED_DATE_FIELDS) {
		if (dates.some((f) => f.fieldname === name)) return name;
	}
	return dates[0]?.fieldname || null;
}

/** A value of another source than the step's (choice 50 B): Count of its rows, or `aggregate` of
 * its `field`, read by its own date. It names itself as the product would ("Sum of Grand Total"),
 * and a count by what it counts ("Count of Tickets (Desk)", "Count of Sales Invoices"), not a second "Count" beside the
 * step's. `fields` are the source's own; `name` is how a Dataset is called. */
export function other_source_value(
	source,
	{ aggregate = "Count", field = null, fields = [], name = "" },
	__ = (t, a) => fill(t, a)
) {
	const date_field = pick_date_field(fields);
	const count = !field || aggregate === "Count";
	const counted = source.type === "Dataset" ? name || source.name : plural(__(source.name));
	return {
		kind: "field",
		...(source.type === "Dataset" ? { dataset: source.name } : { doctype: source.name }),
		aggregate: count ? "Count" : aggregate,
		...(count ? {} : { field: field.fieldname }),
		...(date_field ? { date_field } : {}),
		label: count
			? __("Count of {0}", [counted])
			: __(AGGREGATES.find((a) => a.value === aggregate).of, [field.label]),
	};
}

/** Whether a step reads rows of its own (a DocType's, a Dataset's), not an earlier step's. */
export const reads_own_rows = (source) => source?.type === "DocType" || source?.type === "Dataset";

/** What a step reads, as the spec names a source: `{doctype, parent_doctype?}`, `{dataset}` or
 * `{step}`. */
export function source_of(steps, i, ctx = {}) {
	const s = steps[i].source;
	if (s.type === "Result") return { step: result_name(steps, i - 1, ctx) };
	if (s.type === "Dataset") return { dataset: s.name };
	const out = { doctype: s.name };
	if (s.parent_doctype) out.parent_doctype = s.parent_doctype;
	return out;
}

/** The name step i's result goes by in the spec: its trail, "Sales Invoice › by Customer". */
export function result_name(steps, i, ctx = {}) {
	// only the steps up to i: a later step's label needs its fields, which need this name
	const name = trail(steps.slice(0, i + 1), ctx.label_of_step).join(" › ");
	if (name.length <= MAX_STEP_NAME) return name;
	// a long trail keeps its end, which tells it from the others, and its place
	const tail = ` (${i + 1})`;
	return "…" + name.slice(-(MAX_STEP_NAME - 1 - tail.length)) + tail;
}

/** The trail of steps, as words: Sales Invoice › by Customer › … */
export function trail(steps, label_of_step = default_step_label) {
	const out = [];
	steps.forEach((step, i) => {
		if (i === 0) out.push(step.source.label || step.source.name);
		if (step.group.length) out.push(label_of_step(step, i));
	});
	return out;
}

function default_step_label(step) {
	return "by " + step.group.map((g) => g.field).join(", ");
}

/** A later step that only filters the result before it (the panel foot's Filters after counting).
 * A step that does not exist is none: the Order section asks it of the step after its own. */
export function is_filter_step(step) {
	return step?.source.type === "Result" && !step.group.length && !step.numbers.length;
}

/** The unit of a value, "currency" or "number", by one rule whatever it is (U5): a value that
 * names its currency is an amount; a saved metric is in its Format (`metric_units`); a count is a
 * number; an aggregate of a Currency field (`field_type`) is an amount; a formula is in the unit
 * the person picked, else in the one its parts give (`unit_of`), each part by this same rule, a
 * formula over another formula too (critic 6 #7). `values` are the step's values, which a
 * formula's chips name. */
export function value_unit(n, { field_type = () => null, metric_units = {}, values = [] } = {}) {
	const unit = (x, seen) => {
		if (!x) return "number";
		if (x.kind === "saved") return metric_units[x.name] || "number";
		if (x.kind === "formula") {
			if (x.format) return x.format;
			if (seen.has(x)) return "number";
			const inner = new Set(seen).add(x);
			const of = (t) =>
				unit(t.v ? values.find((v) => v.id === before_of(t.v)) : x.parts?.[t.part], inner);
			const found = unit_of(x.tokens || [], of);
			return ["currency", "percent"].includes(found) ? found : "number";
		}
		if (x.currency) return "currency";
		if (!x.field || ["Count", "Count Distinct"].includes(x.aggregate || "Count"))
			return "number";
		return field_type(x.field, x) === "Currency" ? "currency" : "number";
	};
	return unit(n, new Set());
}

/** A saved Metric's unit, as its spec's format says (`search_metrics`' row): "currency",
 * "percent" or "number". */
export function metric_unit(m) {
	const f = m?.spec?.format;
	return f === "currency" || f === "percent" ? f : "number";
}

/** The spec for step i (grouped or number mode; a later step that only filters too). `ctx.fields[i]`
 * is what describe_source gave for that step's source; `ctx.label_of(i, fieldname)` a field's
 * label; `ctx.metric_units[name]` a saved Metric's unit ("currency", "number", "percent");
 * `ctx.metric_before[name]` whether it reads periods before (a growth). */
export function to_spec(steps, i, ctx = {}) {
	const spec = { version: SPEC_VERSION, ...step_spec(steps, i, ctx) };
	// a year before, or a saved Metric narrowed, is a key of the version that reads it
	spec.version = metrics_version(spec.metrics);
	const earlier = steps_for(steps, i, ctx);
	for (const s of Object.values(earlier))
		spec.version = Math.max(spec.version, metrics_version(s.metrics || []));
	if (Object.keys(earlier).length) spec.steps = earlier;
	return spec;
}

/** The spec of step i without its version and its steps: what a step of a spec holds. */
function step_spec(steps, i, ctx) {
	const step = steps[i];
	if (is_filter_step(step) && i > 0) return filter_step_spec(steps, i, ctx);
	const fields = ctx.fields?.[i] || [];
	const label_of = (f) => (ctx.label_of ? ctx.label_of(i, f) : f);
	const __ = ctx.__ || ((t, a) => fill(t, a));
	const on = source_of(steps, i, ctx);
	const date_field = date_field_of(step, fields);
	const field_type = (name) => fields.find((f) => f.fieldname === name)?.fieldtype;
	const labels = number_labels(step, label_of, __);
	const keys = number_keys(step, label_of, __);
	const taken = new Set(keys);

	const aggregate_def = (n, label, key) => {
		// a value of another DocType or Dataset reads it by its own date (choice 6)
		const def = {
			key,
			label,
			...(n.doctype ? { doctype: n.doctype } : n.dataset ? { dataset: n.dataset } : on),
			aggregate: SPEC_AGGREGATES[n.aggregate || "Count"] || "count",
		};
		if (def.aggregate !== "count" && n.field) def.field = n.field;
		if (n.where?.length) def.filters = n.where.map((f) => [...f]);
		const own_date = reads_other(n) ? n.date_field : date_field;
		if (own_date) def.date_field = own_date;
		if (
			def.field &&
			!reads_other(n) &&
			field_type(n.field) === "Currency" &&
			!["count", "count_distinct"].includes(def.aggregate)
		)
			def.format = "currency";
		// a value that says its currency is an amount, as the engine reads it
		if (n.currency) Object.assign(def, { format: "currency", currency: n.currency });
		if (n.precision !== undefined && n.precision !== null) def.precision = n.precision;
		return def;
	};

	const show_as = (n) =>
		n.show_as && show_as_fits(n.show_as, step) ? { show_as: n.show_as } : {};
	const shown = numbers_of(step);
	const metrics = [];
	// a saved metric is in its own Format: a formula over an amount is an amount (U5, critic 5 C-3)
	const unit_of_value = (n) =>
		value_unit(n, {
			field_type: (f, x) => (reads_other(x) ? null : field_type(f)),
			metric_units: ctx.metric_units || {},
			metric_before: ctx.metric_before || {},
			values: shown,
		});
	const formula_def = (n, k) => {
		const key = keys[k];
		const label = labels[k];
		const parts = (n.parts || []).map((p, j) =>
			p.kind === "saved"
				? {
						metric: p.name,
						key: unique_key(`${key.slice(0, 56)}_${j + 1}`, taken),
						...(p.where?.length ? { filters: p.where.map((f) => [...f]) } : {}),
				  }
				: aggregate_def(
						p,
						`${label}: ${value_label(p, label_of, __)}`,
						unique_key(`${key.slice(0, 56)}_${j + 1}`, taken)
				  )
		);
		const at = (t) => shown.findIndex((x) => x.id === before_of(t.v));
		const own_before = new Map();
		// a value N periods before (compound growth): the column beside its value when the step
		// adds it at that N (`with_year_before`), else a part of the formula's own read that far
		// before, so its N stays when the step's changes or "beside it" goes
		const before_key = (t) => {
			const { back: said } = token_before(t.v);
			const back = said === undefined ? step.year_back || null : said;
			const base = shown[at(t)];
			if (
				step.year_before === "beside" &&
				(step.year_back || null) === back &&
				base?.kind !== "formula" &&
				!base?.show_as
			)
				return year_key(keys[at(t)], back);
			if (!own_before.has(t.v) && base) {
				const k = unique_key(`${key.slice(0, 48)}_${back || "year"}_before`, taken);
				const def =
					base.kind === "saved"
						? {
								metric: base.name,
								key: k,
								...(base.where?.length
									? { filters: base.where.map((f) => [...f]) }
									: {}),
						  }
						: aggregate_def(
								base,
								`${label}: ${value_label(base, label_of, __)}, ${back_words(
									back,
									SPEC_UNITS[step.group.find((g) => g.interval)?.interval],
									__
								).toLowerCase()}`,
								k
						  );
				parts.push({ ...def, offset: against_of(back) });
				own_before.set(t.v, k);
			}
			return own_before.get(t.v);
		};
		const key_of_token = (t) =>
			t.v ? (token_before(t.v) ? before_key(t) : keys[at(t)]) : parts[t.part]?.key;
		// each part in its unit by the one rule, a formula over a formula too (critic 6 #7)
		const format_of = (t) =>
			t.part !== undefined
				? parts[t.part]?.format || unit_of_value(n.parts?.[t.part])
				: unit_of_value(shown[at(t)]);
		const out = {
			...show_as(n),
			key,
			label,
			formula: spec_text(n.tokens, key_of_token),
			format: n.format || unit_of(n.tokens, format_of),
			precision: n.precision ?? 2,
		};
		if (parts.length) out.parts = parts;
		// "Only where…" on a share: it narrows every part, so both sides count the same rows
		if (n.where?.length) out.filters = n.where.map((f) => [...f]);
		return out;
	};
	shown.forEach((n, k) => {
		const key = keys[k];
		if (n.kind === "saved") {
			const out = { metric: n.name, ...show_as(n) };
			// its rows and filters, another value (ticket 220, C4)
			if (n.aggregate) {
				out.aggregate = SPEC_AGGREGATES[n.aggregate] || "count";
				if (out.aggregate !== "count" && n.field) out.field = n.field;
			}
			// a column beside a saved metric says what it shows: "Sales Invoices: % change"
			if (labels[k] !== n.name) out.label = labels[k];
			// narrowed here: a variant of it, in this chart
			if (n.where?.length) out.filters = n.where.map((f) => [...f]);
			// the engine keys it by its label, else its name: a named one says its key
			if (out.label || key !== key_of(n.name)) out.key = key;
			metrics[k] = out;
		} else if (n.kind !== "formula")
			metrics[k] = { ...aggregate_def(n, labels[k], key), ...show_as(n) };
	});
	shown.forEach((n, k) => {
		if (n.kind === "formula") metrics[k] = formula_def(n, k);
	});

	const spec = { metrics };
	const time = {};
	const dated = step.group.find((g) => g.interval);
	if (dated) time.interval = SPEC_UNITS[dated.interval];
	else if (!step.group.length && step.compare && date_field)
		time.interval = SPEC_UNITS[step.compare];
	// a year before matches each period with the same one a year before: over time only
	if (step.year_before && dated)
		spec.metrics = with_year_before(metrics, step.year_before, __, {
			back: step.year_back || null,
			grain: SPEC_UNITS[dated.interval],
			reads_before: (name) => Boolean(ctx.metric_before?.[name]),
		});
	if (step.range && date_field) time.range = { ...step.range };
	if (Object.keys(time).length) spec.time = time;
	const groups = step.group.filter((g) => !g.interval).map((g) => group_of(step, g));
	if (groups.length) spec.group_by = groups;
	if (step.filters.length) spec.filters = spec_filters(step.filters, step.joins);
	// a date by its grain is a list's column (spec part 8): grouped, Group By takes the grain
	const calculated = spec_columns(step).filter((c) => kind_of(c) !== "period");
	if (calculated.length) spec.calculated = calculated;
	const related = related_of(step);
	if (related.length) spec.related = related;
	const by = (name) => keys[labels.indexOf(name)] || name;
	const spec_order = (sort) =>
		orders_of(sort).map((o) => {
			const order = { by: by(o.by), order: o.order || "desc" };
			if (o.values?.length) {
				order.values = [...o.values];
				// in My order the values not listed follow A to Z, the spec's own default
				if (!o.order || o.order === "asc") delete order.order;
			}
			return order;
		});
	if (step.group.length && step.sort?.by) spec.order_by = spec_order(step.sort);
	if (step.group.length && step.limit) {
		spec.limit = step.limit;
		const rank = step.rank?.by
			? spec_order(step.rank)
			: keys.length
			? [{ by: keys[0], order: "desc" }]
			: null;
		if (rank) spec.rank_by = rank;
		// with no order of their own, the rows kept show as they rank
		if (!spec.order_by && rank) spec.order_by = rank.map((o) => ({ ...o }));
		if (step.other && other_fits(step)) spec.other = true;
	}
	return spec;
}

/** The filters as the spec holds them: rows joined by "or" make one `any`, and the rest hold
 * together ("and"), so "A or B and C" reads (A or B) and C, as the panel draws it. */
export function spec_filters(filters, joins = []) {
	const out = [];
	filters.forEach((f, k) => {
		const leaf = [...f];
		if (!k || joins?.[k] !== "or") return out.push(leaf);
		const last = out[out.length - 1];
		if (Array.isArray(last)) out[out.length - 1] = { any: [last, leaf] };
		else last.any.push(leaf);
	});
	return out;
}

/** The filters `keep(filter, k)` keeps (it gives the filter, or null), with their joins. A filter
 * that goes takes its "or" group's start with it: the next of the group joins by "and", so
 * A and (B or C) without B is A and C, not A or C. */
export function keep_filters(filters, joins = [], keep) {
	const out = { filters: [], joins: [] };
	let started = false;
	filters.forEach((f, k) => {
		const join = k && joins?.[k] === "or" ? "or" : "and";
		const kept = keep(f, k);
		if (!kept) {
			if (join === "and") started = true;
			return;
		}
		out.joins.push(out.filters.length && join === "or" && !started ? "or" : "and");
		out.filters.push(kept);
		started = false;
	});
	return out;
}

/** The filter a fresh exploration of a DocType that can be submitted starts with: without the
 * cancelled documents, as Desk's charts count them (grammar U1). The person sees it and may
 * remove it. */
export const NOT_CANCELLED = ["docstatus", "!=", 2];

/** The same for the rows of a child table: a row is as cancelled as its document, read from the
 * document (`api.describe` offers it as "Stock Entry › Document Status", critic 7 #3). */
export const PARENT_NOT_CANCELLED = ["parent.docstatus", "!=", 2];

/** The filters a fresh exploration of a DocType starts with, by its meta; a child table's by its
 * document's, `parent_meta`. */
export function starting_filters(meta, parent_meta = null) {
	if (meta?.istable || parent_meta)
		return parent_meta?.is_submittable ? [[...PARENT_NOT_CANCELLED]] : [];
	return meta?.is_submittable ? [[...NOT_CANCELLED]] : [];
}

/** A document's status compared as a number, as Desk's charts write it ("docstatus < 2"), as the
 * statuses it holds, so it reads "not Cancelled", never a number (critic 6 #40). */
export function docstatus_as_list(f) {
	const [name, op, value] = f;
	const n = Number(value);
	const status = name === "docstatus" || name === PARENT_NOT_CANCELLED[0];
	if (!status || !["<", "<=", ">", ">="].includes(op) || !Number.isInteger(n)) return f;
	const holds = {
		"<": (s) => s < n,
		"<=": (s) => s <= n,
		">": (s) => s > n,
		">=": (s) => s >= n,
	};
	const held = [0, 1, 2].filter(holds[op]);
	const left = [0, 1, 2].filter((s) => !held.includes(s));
	if (left.length === 1) return [name, "!=", left[0]];
	if (held.length === 1) return [name, "=", held[0]];
	return held.length ? [name, "in", held] : f;
}

/** The spec's filters as the panel's rows and the joins between them; null for one the panel
 * cannot draw (an `all` inside an `any`). */
export function filters_from_spec(list = []) {
	const filters = [];
	const joins = [];
	for (const item of list || []) {
		const leaves = Array.isArray(item) ? [item] : item?.any;
		if (!Array.isArray(leaves) || !leaves.every(Array.isArray)) return null;
		leaves.forEach((leaf, k) => {
			joins.push(k ? "or" : "and");
			filters.push(docstatus_as_list([...leaf]));
		});
	}
	return { filters, joins };
}

/** The columns of the result step i works on that hold one value a row: what the step before
 * grouped by, when it grouped by one thing. Grouping by it again gives a group a row. */
export function one_per_row(steps, i) {
	for (let j = i - 1; j >= 0; j--) {
		if (is_filter_step(steps[j]) && j > 0) continue;
		const group = steps[j].group || [];
		return new Set(
			group.length === 1 && !group[0].interval ? [step_column(group_column(group[0]))] : []
		);
	}
	return new Set();
}

/** Call 6: a later step that only filters reads each row of the result before it again, grouped by
 * that result's groups, each number as the max of its one row, with the filters. What comes out is
 * the earlier rows the filters keep, and the chart draws them as the step before drew its own. */
/** A column of an earlier step's result, as `frappe.analytics.steps.column_names` names it: a
 * group's path `customer.territory` is the column `customer_territory`. */
export function step_column(name) {
	return String(name)
		.replace(/\./g, "_")
		.trim()
		.toLowerCase()
		.replace(/[\s-]+/g, "_");
}

/** The columns a filter-only step groups by: the earlier step's groups, its period first. */
function groups_read_again(before) {
	const groups = (before.group_by || []).map((g) =>
		step_column(typeof g === "string" ? g : g.key)
	);
	if (before.time?.interval) groups.unshift(PERIOD);
	return groups;
}

function filter_step_spec(steps, i, ctx) {
	const before = step_spec(steps, i - 1, ctx);
	const name = result_name(steps, i - 1, ctx);
	const group_by = groups_read_again(before);
	// Order and Show apply to the groups the filters keep (critic 4 F-1): the first N are taken
	// here, and the rest is the kept groups' own numbers added up, where that is the rest's number
	const moves = moves_show(before);
	const other = moves && before.other && rest_adds_up(before);
	const metrics = before.metrics.map((m) => {
		const key = m.key || key_of(m.metric);
		const aggregate = other ? REST_OF_GROUPS[m.aggregate] : "max";
		const out = { key, label: m.label || m.metric, aggregate, step: name, field: key };
		if (m.format && m.format !== "number") out.format = m.format;
		return out;
	});
	const spec = { metrics };
	if (group_by.length) spec.group_by = group_by;
	if (steps[i].filters.length) spec.filters = spec_filters(steps[i].filters, steps[i].joins);
	if (before.order_by)
		spec.order_by = before.order_by.map((o) => ({ ...o, by: step_column(o.by) }));
	if (moves) spec.limit = before.limit;
	if (moves && before.rank_by)
		spec.rank_by = before.rank_by.map((o) => ({ ...o, by: step_column(o.by) }));
	if (other) spec.other = true;
	return spec;
}

// A group's number read again as the one row it is, by an aggregate that over the rest's groups
// gives the rest's own number: counts and sums add up, the least and the most stay so. An average
// or a unique count of the rest needs its records, which a result no longer holds.
const REST_OF_GROUPS = { count: "sum", sum: "sum", min: "min", max: "max" };

/** Whether a grouped step's Show (its first N) moves to the step that filters its result: it has
 * one, and no date by its grain, whose limit is on the groups over the whole range. */
function moves_show(spec) {
	return Boolean(spec.limit) && !spec.time?.interval;
}

/** Whether the rest of a grouped step's groups, after a filter on its result, is one number for
 * each value: the groups' numbers added up (`REST_OF_GROUPS`). */
function rest_adds_up(spec) {
	return spec.metrics.every((m) => REST_OF_GROUPS[m.aggregate] && !m.show_as && !m.formula);
}

/** Why the rest of step i cannot be one row "Other" because of a step after it, in words (N3);
 * empty when it can. A step that groups the result again reads each group, and "Other" is none of
 * them; after a step that only filters the result, the first N and the rest are taken from the
 * groups the filters keep (`takes_show`), and the rest's number is their numbers added up (F-1).
 * `labels` are the step's values' labels, by place. */
export function other_after(steps, i, labels = [], __ = (t, a) => fill(t, a)) {
	const next = steps[i + 1];
	if (!next || !steps[i]?.limit) return "";
	if (!is_filter_step(next))
		return __(
			"A step after this one groups its result again: the rest as Other shows on the last step"
		);
	if (!takes_show(steps, i + 1))
		return __("A date by its grain with a filter on its result: the rest is not one row");
	const adds_up = (n) =>
		n.kind === "field" &&
		REST_OF_GROUPS[SPEC_AGGREGATES[n.aggregate || "Count"]] &&
		!n.show_as;
	const k = numbers_of(steps[i]).findIndex((n) => !adds_up(n));
	if (k >= 0)
		return __(
			"With a filter on the result, the rest of {0} is not one number: the rest is read from the groups kept, and an average or a count of different values needs its records",
			[labels[k] || __("this value")]
		);
	return "";
}

/** A group as the spec takes it: a field's path, each member of a list column, or a number of a
 * result in ranges. */
function group_of(step, g) {
	const field = g.field;
	if (EACH_FIELDS[field])
		return {
			field,
			each: true,
			key: g.key || EACH_FIELDS[field].key,
			// no label of its own: the server names it in the reader's language
			...(g.label ? { label: g.label } : {}),
		};
	const c = step.calculated.find((x) => x.fieldname === field && x.ui?.ranges);
	if (!c) return field;
	return {
		field: c.ui.of,
		key: c.fieldname,
		label: c.label,
		ranges: c.ui.ranges.map(([from, to, label]) => {
			const r = { label: label || range_words([from, to]) };
			if (has_number(from)) r.from = Number(from);
			if (has_number(to)) r.to = Number(to);
			return r;
		}),
	};
}

const has_number = (v) => v !== null && v !== undefined && v !== "" && !Number.isNaN(Number(v));

/** The values of related records a step's new columns bring, as the spec's `related`. */
export function related_of(step) {
	return step.calculated
		.filter((c) => c.related)
		.map((c) => {
			const out = { key: c.fieldname, label: c.label, ...c.related };
			if (out.aggregate === "count") delete out.field;
			return out;
		});
}

/** The earlier steps step i reads, each by its name, as the spec's `steps`. */
export function steps_for(steps, i, ctx = {}) {
	const out = {};
	for (let j = i; j > 0 && steps[j].source.type === "Result"; j--) {
		out[result_name(steps, j - 1, ctx)] = as_read(step_spec(steps, j - 1, ctx), steps[j]);
	}
	return out;
}

/** Whether step i only filters the result before it while that step shows its first N: then the
 * first N and the rest are taken from the groups the filters keep, in that step's Order (F-1), so
 * the screen reads the query the chart is saved as, not the result's rows. */
export function takes_show(steps, i) {
	const before = steps[i - 1];
	return (
		i > 0 &&
		is_filter_step(steps[i]) &&
		Boolean(before?.limit) &&
		mode(before) === "grouped" &&
		!before.group.some((g) => g.interval)
	);
}

/** An engine result as the rows a later step shows (`get_rows`' shape): a row an object by column. */
export function rows_of_result(out) {
	const names = out.columns.map((c) => c.name);
	return {
		columns: out.columns.map(({ kind, ...c }) => c),
		rows: out.rows.map((r) => Object.fromEntries(names.map((n, k) => [n, r[k]]))),
		total: out.rows.length,
		other: Boolean(out.other),
		...(out.limited_by ? { limited_by: out.limited_by } : {}),
		// the conditions compared in each currency, said by the filters over these rows (critic 6 #5)
		...(out.in_each_currency ? { in_each_currency: out.in_each_currency } : {}),
		...(out.dataset_reads ? { dataset_reads: out.dataset_reads } : {}),
	};
}

/** The foot's word on a Dataset's rows (choice 25 A): read from its query (or table) now, in so
 * long. */
export function read_from_query(
	reads,
	__ = (t, a = []) => t.replace(/\{(\d+)\}/g, (_, i) => a[i])
) {
	if (!reads?.length) return "";
	const s = reads.reduce((n, r) => n + (r.seconds || 0), 0);
	const said = s < 0.1 ? "0.1" : s < 10 ? s.toFixed(1) : String(Math.round(s));
	if (reads.length > 1) return __("read from {0} queries now, in {1} s", [reads.length, said]);
	// a One table Dataset has no query of its own (choice 28 A), nor has a File Dataset
	if (reads[0].file) return __("read from its file now, in {0} s", [said]);
	return reads[0].table
		? __("read from its table now, in {0} s", [said])
		: __("read from its query now, in {0} s", [said]);
}

/** A step's spec as the step after it reads it: never with the rest as "Other", which is no group
 * of its (the engine refuses it); before a step that only filters it, without the first N, which
 * that step takes from the groups its filters keep (`filter_step_spec`). */
function as_read(spec, reader) {
	const out = { ...spec };
	delete out.other;
	if (is_filter_step(reader) && moves_show(spec)) {
		delete out.limit;
		delete out.rank_by;
	}
	return out;
}

/** The rows a step shows when it neither groups nor counts, as `get_rows` takes them. */
export function rows_args(steps, i, default_columns, ctx = {}) {
	const step = steps[i];
	const rows = {
		version: SPEC_VERSION,
		source: source_of(steps, i, ctx),
		columns: step.columns || default_columns || [],
	};
	if (step.filters.length) rows.filters = spec_filters(step.filters, step.joins);
	const date_field = reads_own_rows(step.source) ? date_field_of(step, ctx.fields?.[i]) : null;
	const period = range_as_filter(step.range, date_field, ctx.today);
	if (period) rows.filters = [...(rows.filters || []), period];
	const calculated = spec_columns(step);
	if (calculated.length) rows.calculated = calculated;
	const related = related_of(step);
	if (related.length) rows.related = related;
	const order = reads_groups(steps, i) ? groups_order(steps, i, ctx) : own_order(step);
	if (order) rows.order_by = order;
	const earlier = steps_for(steps, i, ctx);
	if (Object.keys(earlier).length) rows.steps = earlier;
	return rows;
}

const own_order = (step) =>
	step.sort?.by
		? orders_of(step.sort).map((o) => ({ by: o.by, order: o.order || "desc" }))
		: null;

/** Whether step i only filters a grouped step's result: its rows are that step's groups, in the
 * order its Order item says, never one of their own (critic 5 C-13), as its saved query reads
 * them (`filter_step_spec`). A sort of its column heads writes that step's Order. */
export function reads_groups(steps, i) {
	return i > 0 && is_filter_step(steps[i]) && mode(steps[i - 1]) === "grouped";
}

/** The grouped step's order as the filtered rows take it: none when it has none, as the groups
 * then run A to Z, which the rows' first column gives. */
function groups_order(steps, i, ctx) {
	const order = step_spec(steps, i - 1, ctx).order_by;
	return order?.length
		? order.map((o) => ({ by: step_column(o.by), order: o.order || "asc" }))
		: null;
}

/** Whether the filtered rows of step i are the engine's query of them, as the saved chart's,
 * not a page of rows: the first N are taken from the groups it keeps (`takes_show`), or the
 * grouped step's order is one a page of rows cannot take (My order, ranges in their order). */
export function in_engine(steps, i) {
	if (takes_show(steps, i)) return true;
	if (!reads_groups(steps, i)) return false;
	const before = steps[i - 1];
	return (
		orders_of(before.sort).some((o) => o.values?.length) ||
		before.group.some((g) =>
			before.calculated.some((c) => c.fieldname === g.field && c.ui?.ranges)
		)
	);
}

/** The rows of step i saved as a List chart (spec part 8): its columns, new columns, filters and
 * sort, its date (`date_field`), and its period as its own `time.range`, which a dashboard's period
 * replaces. */
export function list_spec(steps, i, default_columns, ctx = {}) {
	const step = steps[i];
	const rows = {
		version: SPEC_VERSION,
		source: source_of(steps, i, ctx),
		columns: step.columns || default_columns || [],
	};
	const calculated = spec_columns(step);
	if (calculated.length) rows.calculated = calculated;
	if (step.filters.length) rows.filters = spec_filters(step.filters, step.joins);
	const related = related_of(step);
	if (related.length) rows.related = related;
	if (step.sort?.by) rows.order_by = own_order(step);
	// its date even with no period of its own: a dashboard's period reads it
	const date_field = reads_own_rows(step.source) ? date_field_of(step, ctx.fields?.[i]) : null;
	if (date_field) rows.date_field = date_field;
	if (date_field && step.range) rows.time = { range: { ...step.range } };
	if (step.limit) rows.limit = step.limit;
	const earlier = steps_for(steps, i, ctx);
	if (Object.keys(earlier).length) rows.steps = earlier;
	return rows;
}

/** A List chart's rows as Explore's one step, or null when the panel cannot draw it (a list over
 * an earlier result, a filter it cannot show). */
export function steps_from_rows(rows) {
	const source = rows?.source;
	if (!(source?.doctype || source?.dataset) || rows.steps) return null;
	const shown = filters_from_spec(rows.filters);
	if (!shown) return null;
	const step = new_step(
		source.dataset
			? { type: "Dataset", name: source.dataset }
			: {
					type: "DocType",
					name: source.doctype,
					...(source.parent_doctype ? { parent_doctype: source.parent_doctype } : {}),
			  }
	);
	step.columns = [...(rows.columns || [])];
	step.filters = shown.filters;
	step.joins = shown.joins;
	for (const r of rows.related || []) step.calculated.push(related_from_spec(r));
	add_new_columns(step, rows.calculated);
	if (rows.order_by?.length)
		step.sort = sort_of(rows.order_by.map((o) => ({ by: o.by, order: o.order || "asc" })));
	if (rows.date_field) step.date_field = rows.date_field;
	if (rows.time?.range && rows.date_field) step.range = { ...rows.time.range };
	if (rows.limit) step.limit = rows.limit;
	return [step];
}

/** A spec's new columns of the engine's kinds, kept in the step as fields (new_columns.js). */
function add_new_columns(step, columns = []) {
	for (const c of columns || []) {
		const of = (name) => step.calculated.find((x) => x.fieldname === name) || null;
		step.calculated.push(as_field(c, of));
	}
}

/** The chart a result reads best as, when the user has not picked one. `unit_of(n)`, a value's unit
 * (`value_unit`): a Row has one axis, so one unit, and values of two units read as a Bar, each on
 * an axis of its own; a Row would draw the first and leave the other out (critic 8 O1). */
export function auto_chart_type(step, unit_of = null, is_level = null) {
	if (!step.group.length) return "Number";
	// periods and ranges as Bar, names as Row (many read along its axis); levels by month as a
	// Line, as their Metric page draws them (choice 30 C). `is_level(n)`: a value read at each
	// period's end
	if (!by_category(step)) {
		const values = numbers_of(step);
		const levels =
			is_level &&
			values.length &&
			values.every(is_level) &&
			step.group.some((g) => g.interval);
		return levels ? "Line" : "Bar";
	}
	const units = new Set(numbers_of(step).map((n) => (unit_of ? unit_of(n) : "number")));
	return units.size > 1 ? "Bar" : "Row";
}

/** Whether a step groups only by fields' values: no period, no ranges. */
function by_category(step) {
	return (
		step.group.length > 0 &&
		step.group.every(
			(g) =>
				!g.interval &&
				!(step.calculated || []).some((c) => c.fieldname === g.field && c.ui?.ranges)
		)
	);
}

export function chart_type_of(step, unit_of = null, is_level = null) {
	return step.chart_type || auto_chart_type(step, unit_of, is_level);
}

/** Step i's chart type. A step that only filters the result before it draws as that step does, its
 * groups along the axis, until the person picks one of its own: never a Number of a result over
 * time (ticket 166's finding 1). `unit_in(i)` gives step i's `unit_of`. */
export function chart_type_at(steps, i, unit_in = () => null, is_level = null) {
	const step = steps[i];
	if (!step.chart_type && i > 0 && is_filter_step(step))
		return chart_type_at(steps, i - 1, unit_in, is_level);
	return chart_type_of(step, unit_in(i), is_level);
}

/** A field's kind of column for New column, from its fieldtype. */
export function is_numeric(fieldtype) {
	return NUMERIC.includes(fieldtype);
}

// ---------------------------------------------------------------------------
// What rests on what: a later step reads the columns of the result before it, and a step's sort
// names one of its own columns. `reconcile` is the one place that decides what a change takes
// with it.

/** The columns step i's result gives the step after it, as a Map of each column's name to what it
 * is, so a column keeps its meaning when its name changes ("count_2" becomes "count" when the
 * first Count goes) and a name that comes to mean something else is told apart. Null when the
 * step gives nothing to read: it shows rows. */
export function result_columns(steps, i, ctx = {}) {
	const step = steps[i];
	if (!step) return null;
	if (i > 0 && is_filter_step(step)) return result_columns(steps, i - 1, ctx);
	if (mode(step) === "rows") return null;
	const before =
		i > 0 && step.source.type === "Result" ? result_columns(steps, i - 1, ctx) : null;
	if (i > 0 && step.source.type === "Result" && !before) return null;
	const of = (name) => (before ? before.get(name) ?? `gone:${name}` : `field:${name}`);
	const columns = new Map();
	if (step.group.some((g) => g.interval) || (!step.group.length && step.compare))
		columns.set(PERIOD, "period");
	for (const g of step.group) {
		if (g.interval) continue;
		const c = step.calculated.find((x) => x.fieldname === g.field && x.ui?.ranges);
		const what = c
			? `ranges:${of(c.ui.of)}:${JSON.stringify(c.ui.ranges)}`
			: `group:${of(g.field)}`;
		columns.set(step_column(group_column(g)), what);
	}
	const label_of = (f) => (ctx.label_of ? ctx.label_of(i, f) : f);
	const keys = number_keys(step, label_of, ctx.__);
	numbers_of(step).forEach((n, k) => columns.set(keys[k], number_identity(n, of)));
	return columns;
}

/** The labels of the columns step i's result gives the step after it, by name. */
function column_labels(steps, i, ctx) {
	const step = steps[i];
	if (i > 0 && is_filter_step(step)) return column_labels(steps, i - 1, ctx);
	const label_of = (f) => (ctx.label_of ? ctx.label_of(i, f) : f);
	const out = new Map();
	for (const g of step.group)
		if (!g.interval) out.set(step_column(group_column(g)), label_of(g.field));
	const keys = number_keys(step, label_of, ctx.__);
	number_labels(step, label_of, ctx.__).forEach((l, k) => out.set(keys[k], l));
	return out;
}

function number_identity(n, of) {
	const where_of = (x) => (x.where || []).map(([f, op, v]) => [of(f), op, v]);
	if (n.kind === "saved")
		return `metric:${n.name}:${n.show_as || ""}${
			n.where?.length ? `:${JSON.stringify(where_of(n))}` : ""
		}`;
	const plain = (x) => ({
		doctype: x.doctype || null,
		dataset: x.dataset || null,
		aggregate: x.aggregate || "Count",
		field: x.field ? of(x.field) : null,
		where: (x.where || []).map(([f, op, v]) => [of(f), op, v]),
	});
	if (n.kind === "formula")
		return JSON.stringify({
			tokens: n.tokens,
			parts: (n.parts || []).map((p) =>
				p.kind === "saved" ? (p.where?.length ? [p.name, where_of(p)] : p.name) : plain(p)
			),
			show_as: n.show_as || null,
			...(n.where?.length ? { where: where_of(n) } : {}),
		});
	return JSON.stringify({ ...plain(n), show_as: n.show_as || null });
}

/** What `after` (the steps as one change left them) still rests on, made whole against `before`
 * (the steps as they were): a later step's filter, group, value, column or sort on a column of
 * the result before it follows the column when only its name changed, and goes when the column
 * went; a sort on a column the step no longer has goes; the steps after a step that gives no
 * result go. Returns the steps and, in words, what went with the change. */
/** Whether a step's period can be compared with a year before: a date range, read by a grain. */
export function compares_a_year(step) {
	const by = (step.group || []).find((g) => g.interval);
	if (!by) return false;
	if (step.range) return true;
	const fields = [by.field, step.date_field].filter(Boolean);
	return (step.filters || []).some(
		(f) =>
			fields.includes(f[0]) &&
			["timespan", "between"].includes(f[1]) &&
			range_of_condition(f)
	);
}

export function reconcile(before, after, ctx = {}) {
	const __ = ctx.__ || ((t, a) => fill(t, a));
	const steps = JSON.parse(JSON.stringify(after));
	const gone = [];
	for (let j = 0; j < steps.length; j++) {
		if (j > 0 && steps[j].source.type === "Result") {
			// a later step reads the groups of the step before (offers_next); one with no grouping
			// is one row, whatever its values, so the steps after go and are named (critic 6 #9)
			const now =
				mode(read_step(steps, j - 1)) === "grouped"
					? result_columns(steps, j - 1, ctx)
					: null;
			if (!now) {
				// no result to work on: the steps after go, each of their parts named (critic 4 F-2)
				const named = before?.[j - 1] ? column_labels(before, j - 1, ctx) : new Map();
				steps.slice(j).forEach((s, k) => {
					const label = (name) =>
						(!k && named.get(name)) ||
						(ctx.label_of ? ctx.label_of(j + k, name) : name);
					gone.push(...follow_columns(s, () => null, label, __));
				});
				steps.splice(j);
				break;
			}
			const was = before?.[j - 1] ? result_columns(before, j - 1, ctx) : null;
			const follow = (name) => {
				const what = was?.get(name);
				// a name the result before did not have either is not this change's doing
				if (what === undefined) return name;
				for (const [k, v] of now) if (v === what) return k;
				return null;
			};
			// a column is named as the step before named it
			const named = before?.[j - 1] ? column_labels(before, j - 1, ctx) : new Map();
			const label = (name) =>
				named.get(name) || (ctx.label_of ? ctx.label_of(j, name) : name);
			gone.push(...follow_columns(steps[j], follow, label, __));
		}
		gone.push(...drop_dangling_sort(steps[j], before?.[j], j, ctx, __));
		// a year before needs a period by a grain: a change to Any time takes it, and says so (31 B)
		if (steps[j].year_before && !compares_a_year(steps[j])) {
			steps[j].year_before = null;
			gone.push(
				steps[j].year_back
					? __("{0} periods before", [steps[j].year_back])
					: __("A year before")
			);
			steps[j].year_back = null;
		}
	}
	return { steps, gone };
}

/** The step whose result step i gives on: itself, or the one a filter step reads. */
function read_step(steps, i) {
	let k = i;
	while (k > 0 && is_filter_step(steps[k])) k--;
	return steps[k];
}

/** What a change to step i takes from the steps after it, in words, so a removal asks first (A4,
 * critic 4 F-2): `change(step)` makes a copy of step i as the change leaves it. Step i's own order
 * is the change's to keep, not a later step's. */
export function later_gone(steps, i, change, ctx = {}) {
	if (i >= steps.length - 1) return [];
	const before = JSON.parse(JSON.stringify(steps));
	const after = JSON.parse(JSON.stringify(steps));
	change(after[i]);
	before[i].sort = after[i].sort = null;
	return reconcile(before, after, ctx).gone;
}

/** What removing step i takes from the steps after it, which read its result, in words (A4,
 * critic 6 #9): their filters, groupings and values, each named as a change that leaves them no
 * result names them. */
export function steps_after_gone(steps, i, ctx = {}) {
	const __ = ctx.__ || ((t, a) => fill(t, a));
	// a column of step i's result is named as step i names it
	const named = steps[i + 1] ? column_labels(steps, i, ctx) : new Map();
	return JSON.parse(JSON.stringify(steps.slice(i + 1))).flatMap((s, k) => {
		const label = (name) =>
			(!k && named.get(name)) || (ctx.label_of ? ctx.label_of(i + 1 + k, name) : name);
		const gone = follow_columns(s, () => null, label, __);
		// a value that reads no column (Count of the result's rows, a saved metric) goes too
		return [
			...gone,
			...s.numbers.map((n) => __("the value {0}", [value_label(n, label, __)])),
		];
	});
}

/** A later step's references to the result before it, each renamed by `follow`, or removed with
 * what holds it when `follow` gives null. Returns what was removed, in words. */
function follow_columns(step, follow, label, __) {
	const gone = [];
	Object.assign(
		step,
		keep_filters(step.filters, step.joins, (f) => {
			const name = follow(f[0]);
			if (!name) gone.push(__("the filter on {0}", [label(f[0])]));
			return name ? [name, f[1], f[2]] : null;
		})
	);

	const group = [];
	for (const g of step.group) {
		const c = step.calculated.find((x) => x.fieldname === g.field && x.ui?.ranges);
		const name = follow(c ? c.ui.of : g.field);
		if (!name) {
			// ranges and steps alike: "the ranges of" misnamed a grouping by steps (critic 5 A-15)
			gone.push(__("the group by {0}", [label(c ? c.ui.of : g.field)]));
			if (c) step.calculated = step.calculated.filter((x) => x !== c);
			continue;
		}
		if (c) c.ui = { ...c.ui, of: name };
		group.push(c ? g : { ...g, field: name });
	}
	step.group = group;

	const numbers = [];
	const dropped = [];
	for (const n of step.numbers) {
		const moved = follow_number(n, follow);
		if (moved) numbers.push(moved);
		else {
			dropped.push(n.id);
			gone.push(__("the value {0}", [value_label(n, label, __)]));
		}
	}
	// a formula that names a value that went goes with it
	const resting = resting_on(numbers, dropped.filter(Boolean));
	for (const n of resting) gone.push(__("the value {0}", [value_label(n, label, __)]));
	step.numbers = numbers.filter((n) => !resting.includes(n));

	if (step.columns) step.columns = step.columns.map(follow).filter(Boolean);
	if (step.date_field) step.date_field = follow(step.date_field);
	if (step.sort?.by && mode(step) === "rows")
		step.sort = sort_of(
			orders_of(step.sort).map((o) => {
				const name = follow(o.by);
				return name ? { ...o, by: name } : null;
			})
		);
	return gone;
}

function follow_number(n, follow) {
	const where_of = (x) => {
		const where = [];
		for (const [f, op, v] of x.where || []) {
			const name = follow(f);
			if (!name) return null;
			where.push([name, op, v]);
		}
		return where;
	};
	// a saved Metric narrowed here, or a formula's "only where", follows its fields too
	const own = (x) => {
		if (!x.where?.length) return x;
		const where = where_of(x);
		return where && { ...x, where };
	};
	const part = (x) => {
		const field = x.field ? follow(x.field) : null;
		if (x.field && !field) return null;
		const where = where_of(x);
		if (!where) return null;
		return { ...x, field: x.field ? field : x.field, where };
	};
	if (n.kind === "saved") return own(n);
	if (n.kind !== "formula") return part(n);
	const parts = (n.parts || []).map((p) => (p.kind === "saved" ? own(p) : part(p)));
	const self = own(n);
	return self && parts.every(Boolean) ? { ...self, parts } : null;
}

/** A grouped step's sort names one of its columns: a value (by its label or its key), a group or
 * the period. A sort on a column the step had before the change and has no longer goes. */
function drop_dangling_sort(step, was, i, ctx, __) {
	if (!(step.sort?.by || step.rank?.by) || mode(step) === "rows" || !was || mode(was) === "rows")
		return [];
	const had = sort_names(was, i, ctx, __);
	const has = sort_names(step, i, ctx, __);
	const lost = (o) => had.has(o.by) && !has.has(o.by);
	// a rank on a column gone ranks by the first value again
	if (orders_of(step.rank).some(lost)) step.rank = null;
	const orders = orders_of(step.sort);
	const gone = orders.filter(lost);
	if (!gone.length) return [];
	step.sort = sort_of(orders.filter((o) => !gone.includes(o)));
	return gone.map((o) => __("the sort by {0}", [o.by]));
}

function sort_names(step, i, ctx, __) {
	const label_of = (f) => (ctx.label_of ? ctx.label_of(i, f) : f);
	const names = new Set([
		...number_labels(step, label_of, __),
		...number_keys(step, label_of, __),
		...step.group.filter((g) => !g.interval).map(group_column),
	]);
	if (step.group.some((g) => g.interval)) names.add(PERIOD);
	return names;
}

/** Why a step's result cannot be saved as a chart, in the panel's words; empty when it can. */
export function cannot_save(steps, i, __ = (t, a) => fill(t, a)) {
	const step = steps[i];
	if (!step) return "";
	// a later step that filters the result is saved as those rows read again (call 6); the first
	// step's rows are saved as a list (grammar L1)
	if (i === 0 || step.source.type !== "Result") return "";
	if (mode(step) === "rows" && !(is_filter_step(step) && step.filters.length))
		return __("A list of a result's rows is not saved yet: add a Group By or a Value");
	return "";
}

// ---------------------------------------------------------------------------
// After the values: Filters on the result, or Group By again

/** The steps with room for `kind` ("filters" | "group") after the values: the last step when it
 * is a later step that only filters (its rows are filtered, then grouped), else a new step on the
 * result. A step lists the sections it was given in `shows`. Returns the steps and the step's
 * index. Group By again counts the earlier step's one field, unique. */
export function add_after(steps, kind) {
	const last = steps[steps.length - 1];
	if (steps.length > 1 && !last.group.length && !last.numbers.length) {
		last.shows = [...new Set([...(last.shows || []), kind])];
		return { steps, at: steps.length - 1 };
	}
	const next = new_step({ type: "Result" });
	next.shows = [kind];
	return { steps: [...steps, next], at: steps.length };
}

/** Whether step i's pickers end with the way to a second step (grammar S5, choice 18 A): it
 * groups, so it has a result to work on, and no step after it groups or counts (a step that only
 * filters its result is where the way leads). */
export function offers_next(steps, i) {
	const step = steps[i];
	if (!step || mode(step) !== "grouped") return false;
	const after = steps.slice(i + 1);
	return !after.length || (after.length === 1 && is_filter_step(after[0]));
}

/** The steps with `filter` on a column of the last grouped result (Filters' "The result's
 * values"), in the step that filters it (`add_after`). */
export function filter_result(steps, filter) {
	const out = add_after(steps, "filters");
	const step = out.steps[out.at];
	step.filters = [...step.filters, filter];
	return out;
}

/** The steps with the last grouped result's rows counted, without a group (Values' "Count of the
 * result's rows"): Count in the step after it. */
export function count_result(steps) {
	const out = add_after(steps, "group");
	out.steps[out.at].numbers = [with_id({ kind: "field", aggregate: "Count" })];
	return out;
}

/** A step moved to another source (a saved chart's Source changed): it keeps what
 * the new source can hold, a field of the same name and kind (`fields` before and after), and its
 * period on the new source's date. Returns the step and, in words, what it could not keep. */
export function keep_for_source(step, source, before, after, __ = (t, a) => fill(t, a)) {
	const type = (fields, name) => fields.find((f) => f.fieldname === name)?.fieldtype;
	const holds = (name) =>
		name === "docstatus" || (type(after, name) && type(after, name) === type(before, name));
	const label = (name) => before.find((f) => f.fieldname === name)?.label || name;
	const dropped = [];
	const out = {
		...new_step(source),
		chart_type: step.chart_type,
		compare: step.compare,
		picks_date_field: step.picks_date_field !== false,
	};
	if (step.options) out.options = step.options;
	// a related record's value is read through this source's links: the new source has its own.
	// What uses one is said by that use, once
	const used = new Set([
		...step.filters.map((f) => f[0]),
		...step.group.map((g) => g.field),
		...step.numbers.map((n) => n.field),
	]);
	for (const c of step.calculated || [])
		if (!used.has(c.fieldname)) dropped.push(c.label || c.fieldname);
	if (step.range) {
		const own = step.date_field && holds(step.date_field) ? step.date_field : null;
		const date = own || pick_date_field(after, out);
		if (date) Object.assign(out, { range: step.range, date_field: own });
		else dropped.push(__("the period"));
	}
	const kept = keep_filters(step.filters, step.joins, (f) => {
		if (holds(f[0])) return f;
		dropped.push(__("the filter {0}", [label(f[0])]));
		return null;
	});
	Object.assign(out, kept);
	// a date by its grain is the period's: it moves to the new source's date as the period does
	const date = pick_date_field(after, out);
	out.group = step.group.flatMap((g) => {
		if (holds(g.field)) return [g];
		if (g.interval && date) return [{ ...g, field: date }];
		dropped.push(__("Group By {0}", [label(g.field)]));
		return [];
	});
	const part_holds = (n) =>
		n.kind === "saved" ||
		reads_other(n) ||
		((!n.field || holds(n.field)) && (n.where || []).every(([f]) => holds(f)));
	out.numbers = step.numbers.filter((n) => {
		if (n.kind === "formula" ? (n.parts || []).every(part_holds) : part_holds(n)) return true;
		dropped.push(n.label || number_label(n, label, __));
		return false;
	});
	if (step.columns) {
		const columns = step.columns.filter((c) => {
			if (holds(c)) return true;
			dropped.push(__("the column {0}", [label(c)]));
			return false;
		});
		// none left: the new source's own columns
		out.columns = columns.length ? columns : null;
	}
	if (out.group.length === step.group.length) {
		// a list's rows are sorted by a field of the source: it must be one the new source holds
		const orders = orders_of(step.sort);
		if (mode(step) === "rows") {
			for (const o of orders)
				if (!holds(o.by)) dropped.push(__("the sort by {0}", [label(o.by)]));
			out.sort = sort_of(orders.filter((o) => holds(o.by)));
		} else out.sort = step.sort;
		out.limit = step.limit;
		out.rank = step.rank;
		out.other = step.other;
	}
	// every value gone: the chart counts the new source's rows now, which a person must be told
	const counts = step.numbers.length > 0 && !out.numbers.length && out.group.length > 0;
	return { step: out, dropped, counts };
}

/** A later step with nothing left in it: no filter, no group, no value. */
export function is_empty_step(step) {
	return (
		step.source.type === "Result" &&
		!step.filters.length &&
		!step.group.length &&
		!step.numbers.length
	);
}

/** The steps after step `i`'s `kind` picker ("filters" | "group") closed. Grammar A2: Escape or a
 * click outside before anything was picked leaves the chart as it was, so the last step goes when
 * it holds nothing, and a filtering step given Group By for it loses that section again. A step
 * that holds a pick of the person's stays as it is. */
export function after_close(steps, i, kind) {
	const step = steps[i];
	if (i < 1 || i !== steps.length - 1) return steps;
	// a step made and closed before a pick stays, empty, with its line and its ×: Escape from a
	// level of its first pick no longer takes the whole step (ticket 220, E3; it went before)
	if (is_empty_step(step)) return steps;
	if (kind === "group" && !step.group.length && !step.numbers.length && step.shows?.length > 1)
		step.shows = step.shows.filter((k) => k !== "group");
	return steps;
}

/** A range's words: "1–5", "More than 20", "Up to 5". */
export function range_words([from, to], __ = (t, a) => fill(t, a)) {
	const has = (v) => v !== null && v !== undefined && v !== "";
	if (has(from) && has(to)) return `${from}–${to}`;
	if (has(from)) {
		const n = Number(from);
		return Number.isInteger(n) && n > 0
			? __("More than {0}", [n - 1])
			: __("{0} and more", [from]);
	}
	if (has(to)) return __("Up to {0}", [to]);
	return "";
}

/** Group By in ranges: a new column whose value is the range a row's `field` falls in, as the
 * person typed them ("1 to 5", "6 to 20"). Both ends of a range are in it, and a value takes the
 * first range it falls in; a value in none says where it is ("Below 0", "In no range": the engine's
 * `outside_ranges`). The spec holds it as a group in ranges. */
export function ranges_column(field, label, ranges, __ = (t, a) => fill(t, a)) {
	const kept = ranges.filter(([from, to]) => has_number(from) || has_number(to));
	return {
		fieldname: `${key_of(field)}_range`,
		label,
		fieldtype: "Data",
		ui: {
			ranges: kept.map(([from, to, words]) => [
				from,
				to,
				words || range_words([from, to], __),
			]),
			of: field,
		},
	};
}

export function scrub(label) {
	return String(label || "")
		.toLowerCase()
		.replace(/[^a-z0-9]+/g, "_")
		.replace(/^_+|_+$/g, "")
		.replace(/^(\d)/, "c_$1");
}

// ---------------------------------------------------------------------------
// a saved chart back into steps

/** Steps for a spec, or null when Explore cannot show it (numbers from several DocTypes, a
 * formula it cannot split). `metric_info(name)` gives a saved Metric's `{doctype, date_field}`, or
 * null. `chart_type` tells a Number card's comparison from a line over time: the spec holds an
 * interval for both, and the card compares when it runs. */
/** Whether a value reads another DocType or Dataset than its step's source (grammar U3). */
export function reads_other(n) {
	return Boolean(n?.doctype || n?.dataset);
}

export function steps_from_spec(spec, metric_info = () => null, { chart_type = null } = {}) {
	return from_spec(spec, spec?.steps || {}, metric_info, chart_type, 0);
}

/** Whether a spec reads a balance (`over_time`), a value of another period (`offset`) or a change
 * against one (`compare`): keys Explore has no control for yet. */
export function reads_across_time(spec) {
	return (spec?.metrics || [])
		.flatMap((m) => [m, ...(m.parts || [])])
		.some((m) => m.over_time || m.offset || m.compare);
}

function from_spec(spec, all_steps, metric_info, chart_type, depth) {
	if (!spec?.metrics?.length || depth > 3) return null;
	// a year before on the period (31 B) opens as the period's; any other shape of it, and a balance
	// held in the chart, have no control here: Explore shows them, read only
	const year = year_before_of(spec.metrics, (name) => Boolean(metric_info(name)?.reads_before));
	if (!year) return null;
	spec = { ...spec, metrics: year.metrics };
	// a formula's own part read some periods before one of its values is a token (`before_part_of`)
	const is_token = before_part_of(spec.metrics, spec.metrics.map(String));
	const plain_parts = (m) =>
		m.parts ? { ...m, parts: m.parts.filter((p) => !(p.offset && is_token(p))) } : m;
	if (reads_across_time({ metrics: spec.metrics.map(plain_parts) })) return null;
	// an "any of these" filter on a value opens only in the screens made for it
	if (!plain_filters(spec)) return null;
	const shown = filters_from_spec(spec.filters);
	if (!shown) return null;
	const numbers = [];
	// what each number reads ("doctype\0Sales Invoice\0") and by which date
	const reads = [];
	// each number's id, by its key, so a formula names the others it reads
	const ids = spec.metrics.map((m) => with_id({}).id);
	const by_key = new Map(
		spec.metrics.map((m, k) => [m.key || key_of(m.label || m.metric), ids[k]])
	);
	// a formula over a value N periods before, beside it (compound growth)
	if (year.mode === "beside")
		spec.metrics.forEach((m, k) => {
			if (!m.show_as && m.formula === undefined)
				by_key.set(
					year_key(m.key || m.metric, year.back || null),
					before_token(ids[k], year.back || null)
				);
		});
	const before_part = before_part_of(spec.metrics, ids);
	for (const [k, m] of spec.metrics.entries()) {
		if (m.metric) {
			const s = metric_info(m.metric);
			if (!s) return null;
			// a saved formula over several DocTypes reads by its parts' own dates
			reads.push({
				saved: true,
				// one on a Dataset reads it as one on a DocType reads that (ticket 221)
				...(s.doctype || s.dataset ? { key: source_key(s) } : {}),
				date_field: s.date_field || null,
			});
			const saved = { kind: "saved", name: m.metric, id: ids[k] };
			if (m.aggregate) {
				saved.aggregate =
					Object.keys(SPEC_AGGREGATES).find((w) => SPEC_AGGREGATES[w] === m.aggregate) ||
					"Count";
				if (m.field) saved.field = m.field;
			}
			if (m.show_as) saved.show_as = m.show_as;
			if (m.filters?.length) saved.where = m.filters.map((f) => [...f]);
			if (m.label && m.label !== number_label(saved)) saved.label = m.label;
			numbers.push(saved);
			continue;
		}
		const parsed = number_from_metric(
			m,
			(key) => (by_key.has(key) ? by_key.get(key) : null),
			before_part
		);
		if (!parsed) return null;
		reads.push(...parsed.reads);
		numbers.push({ ...parsed.number, id: ids[k] });
	}
	// a formula's unit is the person's only where it is not the one the formula gives (U5)
	spec.metrics.forEach((m, k) => {
		const n = numbers[k];
		if (n.kind !== "formula") return;
		const format_of = (t) => {
			const from = t.v ? spec.metrics[ids.indexOf(before_of(t.v))] : m.parts[t.part];
			return from?.format || "number";
		};
		if ((n.format || "number") === unit_of(n.tokens, format_of)) delete n.format;
	});
	// a key that is not its label's was kept through a rename: it stays
	spec.metrics.forEach((m, k) => {
		if (m.key && m.key !== key_of(m.label || m.metric)) numbers[k].key = m.key;
	});
	// the step reads its first value's DocType; a value of another DocType says its own and its
	// own date (U3, choice 6): the chart's period and grain apply to each by its own date
	const home = (reads.find((r) => r.key && !r.saved) || reads.find((r) => r.key))?.key;
	if (!home) return null;
	const keys = new Set(reads.filter((r) => r.key).map((r) => r.key));
	// a step's result beside another source is the engine's to read, not Explore's; a Dataset's
	// value beside another Dataset's or a DocType's reads as a DocType's beside another (ticket 238)
	if (keys.size > 1 && [...keys].some((x) => x.startsWith("step\u0000"))) return null;
	const date_field = reads.find((r) => r.key === home && r.date_field)?.date_field || null;
	const own = (d) => {
		if (!d || d.kind !== "field" || !(d.doctype || d.dataset)) return;
		if (source_key(d) === home) {
			delete d.doctype;
			delete d.dataset;
			delete d.date_field;
			delete d.parent_doctype;
		} else if (d.parent_doctype) {
			// a value read beside the step's own source is a DocType's or a Dataset's: a child's is not
			throw new Error("child");
		} else if (!d.date_field) delete d.date_field;
	};
	try {
		for (const n of numbers) [n, ...(n.parts || [])].forEach(own);
	} catch {
		return null;
	}
	const [kind, name, parent_doctype] = home.split("\u0000");

	let steps;
	if (kind === "step") {
		// the Columns section makes new columns of a DocType's rows only (grammar S7)
		if (spec.calculated?.length) return null;
		if (!all_steps[name]) return null;
		steps = from_spec(all_steps[name], all_steps, metric_info, null, depth + 1);
		if (!steps) return null;
		const next = new_step({ type: "Result" });
		steps.push(next);
		if (reads_rows_again(spec, all_steps[name])) {
			next.filters = shown.filters;
			next.joins = shown.joins;
			next.shows = ["filters"];
			// the first N it takes are the grouped step's Show (F-1)
			const grouped = steps[steps.length - 2];
			if (spec.limit) grouped.limit = spec.limit;
			if (spec.limit) {
				// the filter step's rank names the grouped step's columns as a step's result does
				const own = [
					...all_steps[name].metrics.map((m) => m.key || key_of(m.metric)),
					...(all_steps[name].group_by || []).map((g) =>
						typeof g === "string" ? g : g.key
					),
				];
				const unmap = (by) => own.find((c) => step_column(c) === by) ?? by;
				grouped.rank = spec.rank_by
					? rank_of(spec.rank_by.map((o) => ({ ...o, by: unmap(o.by) })))
					: grouped.sort;
			}
			if (spec.limit && spec.other) grouped.other = true;
			return steps;
		}
	} else if (kind === "dataset") {
		steps = [new_step({ type: "Dataset", name })];
	} else {
		const source = { type: "DocType", name };
		if (parent_doctype) source.parent_doctype = parent_doctype;
		steps = [new_step(source)];
	}
	const step = steps[steps.length - 1];
	// a reopened chart's Count is the person's: they saved it (ticket 117)
	step.numbers = numbers;
	step.group = [];
	for (const g of spec.group_by || []) {
		if (typeof g === "string") {
			step.group.push({ field: g });
			continue;
		}
		if (g.each) {
			const own = EACH_FIELDS[g.field];
			const group = { field: g.field };
			// a key or label of the spec's own, kept as it was written
			if (g.key && g.key !== own?.key) group.key = g.key;
			if (g.label) group.label = g.label;
			step.group.push(group);
			continue;
		}
		step.group.push({ field: g.key });
		step.calculated.push({
			fieldname: g.key,
			label: g.label || g.key,
			fieldtype: "Data",
			ui: { ranges: g.ranges.map((r) => [r.from ?? "", r.to ?? "", r.label]), of: g.field },
		});
	}
	// the date the spec's numbers read, as it names it, none included
	step.date_field = date_field;
	step.picks_date_field = false;
	const interval = spec.time?.interval ? SCREEN_INTERVALS[spec.time.interval] : null;
	if (interval) {
		if (!step.group.length && chart_type === "Number") {
			step.compare = interval;
		} else if (date_field) {
			step.group.unshift({ field: date_field, interval });
		} else return null;
	}
	step.filters = shown.filters;
	step.joins = shown.joins;
	if (year.mode) {
		if (!step.group.some((g) => g.interval)) return null;
		step.year_before = year.mode;
		step.year_back = year.back || null;
	}
	if (spec.time?.range) step.range = { ...spec.time.range };
	for (const r of spec.related || []) step.calculated.push(related_from_spec(r));
	add_new_columns(step, spec.calculated);
	// fields of linked records the spec names, so their labels and types are known
	step.linked = [];
	if (spec.order_by?.length) step.sort = rank_of(spec.order_by);
	if (spec.limit) {
		step.limit = spec.limit;
		step.rank = spec.rank_by ? rank_of(spec.rank_by) : rank_before(spec);
	}
	if (spec.limit && spec.other) step.other = true;
	return steps;
}

/** A spec's orders as a step's `sort` or `rank` holds them. */
function rank_of(orders) {
	return sort_of(
		orders.map((o) =>
			o.values
				? { by: o.by, order: o.order || "asc", values: [...o.values] }
				: { by: o.by, order: o.order || "asc" }
		)
	);
}

/** The rank of a spec saved before `rank_by` (ticket 234): its limit kept the first N of its
 * order, so that order is its rank, and a later change of the order keeps its rows. With no
 * order, the engine took the groups over time by the first value, high to low (a null rank),
 * else the first N A to Z. */
function rank_before(spec) {
	if (spec.order_by?.length) return rank_of(spec.order_by);
	if (spec.time?.interval) return null;
	const groups = (spec.group_by || []).filter((g) => typeof g === "string" || !g.ranges);
	return sort_of(groups.map((g) => ({ by: typeof g === "string" ? g : g.key, order: "asc" })));
}

/** A step kept before it had a `rank` (a draft): its order was its rank. */
export function with_rank(step) {
	if (!("rank" in step)) step.rank = step.limit ? step.sort || null : null;
	return step;
}

/** Whether every filter of each of a spec's numbers is one condition. */
function plain_filters(spec) {
	const plain = (filters) => (filters || []).every(Array.isArray);
	return spec.metrics.every(
		(m) => plain(m.filters) && (m.parts || []).every((p) => plain(p.filters))
	);
}

function source_key(s) {
	if (s.step) return `step\u0000${s.step}\u0000`;
	if (s.dataset) return `dataset\u0000${s.dataset}\u0000`;
	return `doctype\u0000${s.doctype}\u0000${s.parent_doctype || ""}`;
}

/** Whether a spec on a step reads that step's rows again as they are: each number the max of the
 * step's column of its key, grouped by the step's groups (call 6's Filters after counting). */
function reads_rows_again(spec, before) {
	// with the rest as Other, each number is read by what adds the rest's groups up
	const reads = spec.metrics.every(
		(m) =>
			(spec.other ? Object.values(REST_OF_GROUPS) : ["max"]).includes(m.aggregate) &&
			m.field === m.key &&
			!m.filters?.length &&
			!m.show_as
	);
	if (!reads || spec.time || spec.related?.length) return false;
	if (spec.limit && (before.limit || !moves_show({ ...before, limit: spec.limit })))
		return false;
	const groups = groups_read_again(before);
	const mine = (spec.group_by || []).filter((g) => typeof g === "string");
	return (
		mine.length === (spec.group_by || []).length &&
		mine.join("\u0000") === groups.join("\u0000")
	);
}

/** A time range of the spec as the date filter's condition: a calendar period as a timespan, two
 * days as Between, the last n units as the menu's preset for it; null for one the menu has no
 * preset for ("the last 12 months"). */
export function condition_of_range(range, date_field) {
	if (!date_field || !range) return null;
	if (range.last) {
		if (range.periods === "complete") return null;
		const to_date = range.periods === "to_date" ? " to date" : "";
		const preset = `last ${range.last} ${range.unit}s${to_date}`;
		return ROLLING_PRESETS.includes(preset) ? [date_field, "timespan", preset] : null;
	}
	if (range.calendar) {
		if (range.unit === "fiscal_year")
			return [
				date_field,
				"timespan",
				`${range.calendar === "current" ? "this" : "last"} fiscal year`,
			];
		const unit = range.unit === "day" ? null : range.unit;
		if (!unit)
			return [date_field, "timespan", range.calendar === "current" ? "today" : "yesterday"];
		return [
			date_field,
			"timespan",
			`${range.calendar === "current" ? "this" : "last"} ${unit}`,
		];
	}
	if (range.from && range.to) return [date_field, "between", [range.from, range.to]];
	if (range.from) return [date_field, ">=", range.from];
	if (range.to) return [date_field, "<=", range.to];
	return null;
}

/** The period as a filter on rows, which have no time range: a span up to today as the two days it
 * runs between. */
export function range_as_filter(range, date_field, today) {
	if (!range || !date_field || server_bounds(range)) return null;
	if (!range.last) return condition_of_range(range, date_field);
	if (!today) return null;
	const months = { month: 1, quarter: 3, year: 12 }[range.unit];
	let from;
	if (months) from = add_months(today, -range.last * months);
	else {
		const d = new Date(`${today}T00:00:00`);
		d.setDate(d.getDate() - range.last * (range.unit === "week" ? 7 : 1));
		from = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
			d.getDate()
		).padStart(2, "0")}`;
	}
	return [date_field, "between", [from, today]];
}

/** Whether a range's start is the server's to say: an app's fiscal year, hours from now, and a
 * period's start (weeks start on the site's first day). */
function server_bounds(range) {
	return (
		range.unit === "fiscal_year" ||
		range.unit === "hour" ||
		range.periods === "to_date" ||
		range.periods === "complete"
	);
}

/** The time range a list of rows is read over on the server (`get_rows`'s own), when it cannot be
 * said as a filter here; else null. */
export function rows_time(steps, i, ctx = {}) {
	const step = steps[i];
	if (!step?.range || step.source.type !== "DocType" || !server_bounds(step.range)) return null;
	const date_field = date_field_of(step, ctx.fields?.[i]);
	return date_field ? { time_range: { ...step.range }, date_field } : null;
}

// the date filter's presets that are a span up to today, not a calendar period
const ROLLING_PRESETS = ["last 6 months", "last 6 months to date", "last 24 hours"];

/** The date filter's condition as a time range of the spec; null for one it cannot say. */
export function range_of_condition([, op, value]) {
	if (op === "between" && Array.isArray(value) && value[0] && value[1])
		return { from: value[0], to: value[1] };
	if (op === ">=" && value) return { from: value };
	if (op === "<=" && value) return { to: value };
	if (op !== "timespan") return null;
	const v = String(value || "").toLowerCase();
	if (v === "today") return { calendar: "current", unit: "day" };
	if (v === "yesterday") return { calendar: "previous", unit: "day" };
	const fiscal = /^(this|last) fiscal year$/.exec(v);
	if (fiscal)
		return { calendar: fiscal[1] === "this" ? "current" : "previous", unit: "fiscal_year" };
	const to_date = /^last (\d+) (month|quarter|year)s? to date$/.exec(v);
	if (to_date) return { last: Number(to_date[1]), unit: to_date[2], periods: "to_date" };
	const hours = /^last (\d+) hours?$/.exec(v);
	if (hours) return { last: Number(hours[1]), unit: "hour" };
	const calendar = /^(this|last) (week|month|quarter|year)$/.exec(v);
	if (calendar)
		return { calendar: calendar[1] === "this" ? "current" : "previous", unit: calendar[2] };
	const rolling = /^last (\d+) (day|week|month|quarter|year)s?$/.exec(v);
	if (rolling) return { last: Number(rolling[1]), unit: rolling[2] };
	return null;
}

function related_from_spec(r) {
	const { key, label, ...related } = r;
	const how =
		{
			count: "Count",
			sum: "Sum",
			avg: "Average",
			min: "Smallest",
			max: "Largest",
			first: "First of",
			last: "Last of",
			count_distinct: "Count",
		}[r.aggregate] || "Count";
	return {
		fieldname: key,
		label: label || key,
		fieldtype: r.aggregate === "count" ? "Int" : "Float",
		related,
		ui: { how, name: r.doctype || r.dataset, named: Boolean(label) },
	};
}

/** The token of a formula's part read some periods before (`offset`) that reads what one of the
 * spec's values reads (`before_token`), null when none does: the formula is then read only. */
function before_part_of(metrics, ids) {
	const what = (d) =>
		JSON.stringify(
			[
				"metric",
				"doctype",
				"dataset",
				"parent_doctype",
				"step",
				"aggregate",
				"field",
				"date_field",
			]
				.map((f) => d[f] ?? null)
				.concat([d.filters || [], d.currency ?? null])
		);
	return (p) => {
		const back = Number.isInteger(p.offset?.periods)
			? p.offset.periods
			: p.offset === "year"
			? null
			: 0;
		if (back === 0) return null;
		const k = metrics.findIndex(
			(m) => !m.formula && !m.show_as && !m.offset && !m.compare && what(m) === what(p)
		);
		return k < 0 ? null : before_token(ids[k], back);
	};
}

function number_from_metric(m, id_of = () => null, before_part = () => null) {
	// its DocType and date stay on it until the step's source is known (`from_spec`)
	const plain = (d) => ({
		kind: "field",
		aggregate: SCREEN_AGGREGATES[d.aggregate] || "Count",
		field: d.aggregate === "count" ? null : d.field || null,
		where: (d.filters || []).map((f) => [...f]),
		...(d.doctype ? { doctype: d.doctype, date_field: d.date_field || null } : {}),
		...(d.dataset ? { dataset: d.dataset, date_field: d.date_field || null } : {}),
		...(d.parent_doctype ? { parent_doctype: d.parent_doctype } : {}),
		// where an amount's currency is read when its field does not say it
		...(d.currency ? { currency: d.currency } : {}),
	});
	const read = (d) =>
		d.metric
			? { saved: true, date_field: null }
			: { key: source_key(d), date_field: d.date_field || null };
	const precision = Number.isInteger(m.precision) ? { precision: m.precision } : {};
	if (m.formula) {
		const all = m.parts || [];
		if (all.some((p) => p.formula || p.step)) return null;
		// a part read some periods before is a token of the value it reads (`before_token`)
		const before = all.map((p) => (p.offset ? before_part(p) : undefined));
		if (before.includes(null)) return null;
		const parts = all.filter((p, k) => !before[k]);
		const tokens = parse_text(m.formula, (key) => {
			const k = all.findIndex((p) => p.key === key);
			if (k >= 0) return before[k] ? { v: before[k] } : { part: parts.indexOf(all[k]) };
			const id = id_of(key);
			return id ? { v: id } : null;
		});
		if (!tokens) return null;
		const shown = parts.map((p) =>
			p.metric
				? {
						kind: "saved",
						name: p.metric,
						...(p.filters?.length ? { where: p.filters.map((f) => [...f]) } : {}),
				  }
				: plain(p)
		);
		return {
			reads: parts.map(read),
			number: {
				kind: "formula",
				tokens,
				parts: shown,
				label: m.label,
				...(m.filters?.length ? { where: m.filters.map((f) => [...f]) } : {}),
				...(m.format ? { format: m.format } : {}),
				...(m.show_as ? { show_as: m.show_as } : {}),
				...precision,
			},
		};
	}
	const number = { ...plain(m), ...(m.show_as ? { show_as: m.show_as } : {}), ...precision };
	const generated = number_label(number) === m.label;
	return {
		reads: [read(m)],
		number: { ...number, ...(generated ? {} : { label: m.label }) },
	};
}

function fill(text, args = []) {
	return String(text).replace(/\{(\d+)\}/g, (_, k) => args[k] ?? "");
}

// ---------------------------------------------------------------------------
// Links: a field of a linked record by its path, related records as a value, rows of related
// records as the source

export const SEP = " › ";

/** "Customer › Territory" from the labels along the path. */
export function path_label(labels) {
	return labels.filter(Boolean).join(SEP);
}

/** A path label short enough for a table heading: the last Link and the field. */
export function short_label(label) {
	const parts = String(label || "").split(SEP);
	return parts.length > 2 ? parts.slice(-2).join(SEP) : String(label || "");
}

/** A field reached through Links, as the step keeps it. */
export function linked_field(prefix, prefix_labels, f) {
	return {
		fieldname: prefix ? `${prefix}.${f.fieldname}` : f.fieldname,
		label: path_label([...prefix_labels, f.label]),
		fieldtype: f.fieldtype,
		options: f.options || undefined,
		can_group: f.can_group !== false,
		can_aggregate: Boolean(f.can_aggregate),
		is_date: Boolean(f.is_date),
		via: prefix || undefined,
		// one the reader may only filter by (api.linked_fields)
		...(f.filter_only ? { filter_only: true } : {}),
		// a Link to a tree of groups: "Customer › Territory is India" holds what is under India, as
		// "Territory is India" does, one meaning for one sentence (ticket 166's finding 2)
		...(f.tree ? { tree: true } : {}),
		// a Link to a Dataset is followed into its columns; one the reader may not read is not
		...(f.link_to ? { link_to: f.link_to } : {}),
		...(f.locked ? { locked: true } : {}),
	};
}

/** Two fields with one label are told apart: an amount in the company's currency says so, the
 * others keep their label and the rest get their own name in words. */
export function distinct_labels(fields) {
	const groups = new Map();
	for (const f of fields) {
		const key = String(f.label || "").toLowerCase();
		if (!groups.has(key)) groups.set(key, []);
		groups.get(key).push(f);
	}
	const renamed = new Map();
	for (const group of groups.values()) {
		if (group.length < 2) continue;
		const plain = group.filter((f) => !f.fieldname.split(".").pop().startsWith("base_"));
		for (const f of group) {
			const last = f.fieldname.split(".").pop();
			if (last.startsWith("base_")) renamed.set(f, `${f.label} (Company Currency)`);
			else if (plain.length > 1 && f !== plain[0])
				renamed.set(f, `${f.label} (${last.replace(/_/g, " ")})`);
		}
	}
	return fields.map((f) => (renamed.has(f) ? { ...f, label: renamed.get(f) } : f));
}

/** "Payment Entries", "Sales Invoices", "Addresses": a DocType's label as a list. */
export function plural(label) {
	const text = String(label || "");
	if (!text) return text;
	if (/(ss|x|ch|sh)$/i.test(text)) return text + "es";
	if (/s$/i.test(text)) return text;
	if (/[^aeiou]y$/i.test(text)) return text.slice(0, -1) + "ies";
	return text + "s";
}

/** What a list of related records is called in the picker: a child table by its field's label,
 * others by their DocType as a list, with the Link when two lists share a DocType. */
export function related_names(related = []) {
	const count = new Map();
	const of = (r) => r.doctype || r.dataset;
	for (const r of related) count.set(of(r), (count.get(of(r)) || 0) + 1);
	return related.map((r) => {
		// a list is named by its DocType, or its Dataset: "Sales Invoice"
		const name = r.kind === "child" ? r.label || plural(r.doctype) : r.label || of(r);
		const shared = count.get(of(r)) > 1 && r.kind !== "child";
		return { ...r, name: shared ? `${name} (${r.link_label || r.link_field})` : name };
	});
}

/** Where the rest of the related lists begins: describe_source lists child tables, then the
 * form's Connections, then every other list by name. The rest is the longest tail in name order. */
export function related_cut(related = []) {
	let k = related.length;
	while (
		k > 1 &&
		related[k - 2].kind !== "child" &&
		String(related[k - 2].doctype || related[k - 2].dataset).toLowerCase() <=
			String(related[k - 1].doctype || related[k - 1].dataset).toLowerCase()
	)
		k--;
	// a tail of one or two is no "rest"
	return related.length - k < 3 ? related.length : k - 1;
}

// what to bring from related records: the spec's aggregate, and what field it needs
export const RELATED_AGGREGATES = [
	{ value: "Count", label: "Count", engine: "count", needs: null },
	{ value: "Sum", label: "Sum", engine: "sum", needs: "number" },
	{ value: "Average", label: "Average", engine: "avg", needs: "number" },
	{ value: "Smallest", label: "Minimum", engine: "min", needs: "number" },
	{ value: "Largest", label: "Maximum", engine: "max", needs: "number" },
	{ value: "First", label: "Minimum", engine: "min", needs: "date" },
	{ value: "Latest", label: "Maximum", engine: "max", needs: "date" },
	{ value: "First of", label: "First", engine: "first", needs: "any" },
	{ value: "Last of", label: "Last", engine: "last", needs: "any" },
];

/** "Payment Entry: Count", "Sales Invoice: Minimum of Posting Date", "Customer › Sales Invoice:
 * Sum of Grand Total", in the value picker's words; of some of them, their conditions after a
 * comma: "Bills: Count, Status is Paid". */
export function related_label({
	name,
	how,
	field_label,
	via_label,
	where = "",
	order_label = "",
}) {
	const word = RELATED_AGGREGATES.find((a) => a.value === how) || RELATED_AGGREGATES[0];
	const what =
		word.value === "Count"
			? "Count"
			: word.needs === "any"
			? `${word.label} ${field_label}${
					order_label && order_label !== field_label ? ` by ${order_label}` : ""
			  }`
			: `${word.label} of ${field_label}`;
	return path_label([via_label, `${name}: ${what}${where ? `, ${where}` : ""}`]);
}

/** A new column that brings one value from related records, as the engine's contract has it. */
export function related_column({
	entry, // describe_source's related entry, with its name
	via = null, // a linked-field path from the row to the record the others link to
	via_label = null,
	how = "Count",
	field = null,
	field_label = null,
	field_type = null,
	filters = [],
	label = null,
	fieldname = null,
	where_words = "",
	order_by = null, // first and last: the date field earliest means
	order_label = null,
}) {
	const word = RELATED_AGGREGATES.find((a) => a.value === how) || RELATED_AGGREGATES[0];
	const shown =
		label ||
		related_label({
			name: entry.name,
			how,
			field_label,
			via_label,
			where: where_words,
			order_label: word.needs === "any" ? order_label : "",
		});
	// a Dataset's rows that point here, or a DocType's records
	const related = entry.dataset
		? { dataset: entry.dataset, link_field: entry.link_field, aggregate: word.engine }
		: { doctype: entry.doctype, link_field: entry.link_field, aggregate: word.engine };
	if (via) related.via = via;
	if (word.needs && field) related.field = field;
	if (word.needs === "any" && order_by) related.order_by = order_by;
	if (filters?.length) related.filters = filters.map((f) => [...f]);
	let fieldtype = "Int";
	if (word.value === "Average") fieldtype = field_type === "Currency" ? "Currency" : "Float";
	else if (word.needs === "any") fieldtype = field_type || "Data";
	else if (word.needs) fieldtype = field_type || (word.needs === "date" ? "Date" : "Float");
	return {
		fieldname: fieldname || scrub(shown),
		label: shown,
		fieldtype,
		related,
		ui: {
			how,
			name: entry.name,
			kind: entry.kind,
			field_label,
			via_label,
			named: Boolean(label),
			// its name before its conditions: a condition changed names it again
			base: label
				? null
				: related_label({
						name: entry.name,
						how,
						field_label,
						via_label,
						order_label: word.needs === "any" ? order_label : "",
				  }),
		},
	};
}

/** The column with a key no other column of `calculated` has, unless that one reads the same
 * related records the same way (then it is that column): a value whose conditions changed keeps
 * its first key, which a new pick of the same summary would make again. */
export function free_related_key(column, calculated = []) {
	const same = (c) => JSON.stringify(c.related) === JSON.stringify(column.related);
	const taken = new Map(calculated.map((c) => [c.fieldname, c]));
	let key = column.fieldname;
	for (let n = 2; taken.has(key) && !same(taken.get(key)); n++) key = `${column.fieldname}_${n}`;
	return key === column.fieldname ? column : { ...column, fieldname: key };
}

/** A related value with other conditions on the records it reads ("Which of them?"): its key
 * stays, so a group, an order or a later step on it stay; its name says the conditions, unless
 * the person named it. */
export function related_where(column, filters, where_words = "") {
	const related = { ...column.related };
	if (filters.length) related.filters = filters.map((f) => [...f]);
	else delete related.filters;
	const ui = column.ui || {};
	// a value read from a saved chart knows its name only: its conditions follow its first comma
	const old = column.related?.filters?.length;
	const base =
		ui.base ||
		(old && column.label.includes(", ")
			? column.label.slice(0, column.label.indexOf(", "))
			: column.label);
	// named by the person here (a saved chart's value says its name only, and is renamed)
	const own = ui.named && ui.base === null;
	const label = own ? column.label : where_words ? `${base}, ${where_words}` : base;
	return { ...column, label, related, ui: { ...ui, base: own ? null : base } };
}

/** A list view's filters as a step's: `[doctype, field, op, value]` on the list's own DocType
 * loses its DocType; one on a child table is left out, since a step filters by its source's own
 * fields. */
export function list_filters(doctype, filters = []) {
	const kept = [];
	let dropped = 0;
	for (const f of filters) {
		if (f.length !== 4) kept.push(f);
		else if (f[0] === doctype) kept.push(f.slice(1));
		else dropped += 1;
	}
	return { filters: kept, dropped };
}

/** The rows of related records as a new source: "Items of Sales Invoice". The filters of the
 * record the rows belong to move onto it, through the Link; a Dynamic Link cannot carry them. */
export function rows_of_related(source, entry, filters = []) {
	const of_label = source.label || source.name;
	const label =
		entry.kind === "child"
			? `${entry.label || plural(entry.doctype)} of ${of_label}`
			: `${plural(entry.label || entry.doctype)} of ${of_label}`;
	const next = {
		type: "DocType",
		name: entry.doctype,
		label,
		of: { doctype: source.name, kind: entry.kind, link_field: entry.link_field },
	};
	if (entry.kind === "child") next.parent_doctype = source.name;
	let carried = [];
	let dropped = 0;
	const via = entry.kind === "child" ? "parent" : entry.link_field;
	if (entry.kind === "dynamic") dropped = filters.length;
	else {
		carried = filters.map(([field, op, value]) => [
			field === "name" ? via : `${via}.${field}`,
			op,
			value,
		]);
		if (entry.kind === "link") carried.push([via, "is", "set"]);
	}
	return { source: next, filters: carried, dropped };
}

/** What a row is, in words: "Sales Invoice", "Items of Sales Invoice". */
export function row_noun(source) {
	return source?.label || source?.name || "";
}

/** Whether a kept draft holds no work of the person's against the steps a screen opens with. The
 * sort a list takes when it first shows is the screen's, not theirs. */
export function same_work(draft, fresh) {
	const unsorted = (list) =>
		list.map((s, i) => (fresh[i] && !fresh[i].sort ? { ...s, sort: undefined } : s));
	return same_steps(unsorted(draft), unsorted(fresh));
}

/** Whether two lists of steps say the same: the ids their values are named by aside, which a
 * spec read again makes anew. With `ctx` (to_spec's), a value's label that is the product's own
 * name is aside too: a reopened chart's value holds it, and the spec is the same without it. */
export function same_steps(a, b, ctx = null) {
	const plain = (steps) =>
		steps.map((s, i) => {
			// the product's Count and the same Count made the person's are one spec
			const shown = s.group ? numbers_of(s) : s.numbers || [];
			const place = new Map(shown.map((n, k) => [n.id, k]));
			const label_of = (f) => (ctx?.label_of ? ctx.label_of(i, f) : f);
			const own = (n) => !ctx || n.kind === "saved" || own_value_name(n, label_of, ctx.__);
			// a value's fields in one order: a rename writes its label and key after the rest
			const numbers = shown.map(({ id, ...n }) =>
				Object.fromEntries(
					Object.entries(
						n.tokens
							? {
									...n,
									tokens: n.tokens.map((t) =>
										t.v
											? {
													v: place.get(before_of(t.v)) ?? -1,
													before: token_before(t.v)?.back,
											  }
											: t
									),
							  }
							: n
					)
						.filter(
							([f]) => f !== "label" || n.show_as || n.kind === "formula" || own(n)
						)
						// a field left empty reads as one not there: a Count read back from a
						// spec says `field: null, where: []`
						.filter(([, v]) => v !== null && !(Array.isArray(v) && !v.length))
						.sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
				)
			);
			// a join not yet set is "and"; a draft kept before joins has none
			const joins = (s.filters || []).map((_, k) =>
				k && s.joins?.[k] === "or" ? "or" : "and"
			);
			return { ...s, numbers, joins };
		});
	return JSON.stringify(plain(a)) === JSON.stringify(plain(b));
}

// -- a dashboard's run over a saved chart (Open in Explore from a card)

/** What a dashboard's run added to a chart's spec (card_filters.js `spec_as_run`): the filters
 * after the chart's own, and the period and grain it took the place of, each as `{own, shown}`.
 * Null when the run differs in something else, which the screen cannot hold apart. */
export function over_parts(chart_spec, shown_spec) {
	if (!chart_spec || !shown_spec) return null;
	const json = (v) => JSON.stringify(v ?? null);
	const { filters: own_filters = [], time: own_time, ...own_rest } = chart_spec;
	const { filters: shown_filters = [], time: shown_time, ...shown_rest } = shown_spec;
	if (json(own_rest) !== json(shown_rest)) return null;
	const left = (own_filters || []).map(json);
	const filters = [];
	for (const f of shown_filters || []) {
		const k = left.indexOf(json(f));
		if (k >= 0) left.splice(k, 1);
		else if (Array.isArray(f)) filters.push([...f]);
		else return null;
	}
	if (left.length) return null;
	const part = (key, read = (v) => v) => {
		const own = own_time?.[key] ?? null;
		const shown = shown_time?.[key] ?? null;
		return json(own) === json(shown) ? null : { own: read(own), shown: read(shown) };
	};
	const parts = {
		filters,
		range: part("range"),
		interval: part("interval", (v) => (v ? SCREEN_INTERVALS[v] || null : null)),
	};
	return parts.filters.length || parts.range || parts.interval ? parts : null;
}

// a step's date grain, from one interval to another: its date group's, else its comparison's
function swap_interval(step, from, to) {
	if (!from || !to) return;
	const dated = step.group.find((g) => g.interval);
	if (dated?.interval === from) dated.interval = to;
	else if (!dated && step.compare === from) step.compare = to;
}

/** Whether a step's filters hold `filter` already, joined by "and": adding it again would say
 * the same twice ("Status is Paid and Status is Paid"; ticket 220, E4). */
export function holds_filter(filters, joins, filter) {
	const json = JSON.stringify(filter);
	return filters.some(
		(f, i) =>
			JSON.stringify(f) === json &&
			joins?.[i] !== "or" &&
			!(i + 1 < filters.length && joins?.[i + 1] === "or")
	);
}

/** The steps as the card showed them: the dashboard's parts over step `i` (`over_parts`). */
export function with_over(steps, i, parts) {
	const out = JSON.parse(JSON.stringify(steps));
	const step = out[i];
	if (!step || !parts) return out;
	step.joins = step.filters.map((_, k) => (k && step.joins?.[k] === "or" ? "or" : "and"));
	for (const f of parts.filters) {
		if (holds_filter(step.filters, step.joins, f)) continue;
		step.joins.push("and");
		step.filters.push([...f]);
	}
	if (parts.range) step.range = parts.range.shown ? { ...parts.range.shown } : null;
	if (parts.interval) swap_interval(step, parts.interval.own, parts.interval.shown);
	return out;
}

/** The chart's own steps under the dashboard's parts: what Save keeps and what counts as a change.
 * A part of the dashboard's still as it came is left out; one the person changed is theirs now. */
export function without_over(steps, i, parts) {
	const out = JSON.parse(JSON.stringify(steps));
	const step = out[i];
	if (!step || !parts) return out;
	const json = (v) => JSON.stringify(v ?? null);
	const gone = parts.filters.map(json);
	const kept = keep_filters(step.filters, step.joins, (f) => {
		const k = gone.indexOf(json(f));
		if (k < 0) return f;
		gone.splice(k, 1);
		return null;
	});
	step.filters = kept.filters;
	step.joins = kept.joins;
	if (parts.range && json(step.range) === json(parts.range.shown))
		step.range = parts.range.own ? { ...parts.range.own } : null;
	if (parts.interval) swap_interval(step, parts.interval.shown, parts.interval.own);
	return out;
}
