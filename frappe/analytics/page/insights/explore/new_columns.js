// New columns (grammar S7 and U7, choice 17 pick B): each is one function over fields and other
// new columns, kept as exactly one of the engine's kinds (spec part 1, `frappe/analytics/spec.py`
// `Calculated`). A step keeps one as `{ fieldname: key, label, fieldtype, column }` among its
// `calculated`, where `column` is the spec's own shape, so it is written and read back unchanged.
// Pure, so it is tested with `node --test`.
import { problem, spec_text } from "./formula.js";
import { keep_filters, orders_of, sort_of, value_label } from "./state.js";

const ID = (s, a = []) => String(s).replace(/\{(\d+)\}/g, (_, k) => a[k] ?? "");

// the kinds a person makes, in the order the editor offers them; `period` is a list's date column
// by its grain, made from the column's own item, not here. `words` is the row's hint in a picker
// as wide as the panel's items: short enough to show whole beside the kind's name
export const KINDS = [
	{ value: "arithmetic", label: "Arithmetic", words: "+ − × ÷ of numbers" },
	{ value: "if", label: "If", words: "a value by conditions" },
	{ value: "days_between", label: "Days between", words: "two dates" },
	{ value: "first_set", label: "First set", words: "the first field set" },
	{ value: "text", label: "Text", words: "a word, or a case" },
];

const ALL_KINDS = [...KINDS.map((k) => k.value), "period"];
// a date column of a list by its grain: the spec's period units and the screen's words
export const PERIOD_UNITS = {
	day: "Day",
	week: "Week",
	month: "Month",
	quarter: "Quarter",
	year: "Year",
};
const REF = /\{([^{}]+)\}/g;

/** The kind of a kept column: "if", "days_between", "first_set", "arithmetic", "text", "period". */
export function kind_of(column) {
	return ALL_KINDS.find((k) => column && column[k] !== undefined) || null;
}

/** The step's new columns, in the order they were made. */
export function new_columns(step) {
	return (step?.calculated || []).filter((c) => c.column);
}

/** The step's new columns as the spec's `calculated`. */
export function spec_columns(step) {
	return new_columns(step).map((c) => ({ ...c.column }));
}

function filter_names(f) {
	if (Array.isArray(f)) return [f[0]];
	if (f?.any) return f.any.flatMap(filter_names);
	if (f?.all) return f.all.flatMap(filter_names);
	return [];
}

/** The fields and new columns a column reads, each once. */
export function names_of(column) {
	const out = [];
	switch (kind_of(column)) {
		case "if":
			for (const b of column.if) for (const f of b.when) out.push(...filter_names(f));
			break;
		case "days_between":
			out.push(...column.days_between.filter((d) => typeof d === "string"));
			break;
		case "first_set":
			out.push(...column.first_set);
			break;
		case "arithmetic":
			for (const m of String(column.arithmetic).matchAll(REF)) out.push(m[1]);
			break;
		case "text":
			out.push(column.text);
			break;
		case "period":
			out.push(column.period);
			break;
	}
	return [...new Set(out)];
}

/** Whether a column reads only values of its rows' document (`parent.grand_total`, an earlier
 * column of them), the same on each of the document's rows: the engine refuses adding it up over
 * them (`Links.of_parent`). `field_of(name)` gives a field or an earlier new column. */
export function of_parent(column, field_of = () => null) {
	const names = names_of(column);
	return (
		names.length > 0 &&
		names.every((n) => {
			if (n === "parent" || n.startsWith("parent.")) return true;
			const earlier = field_of(n)?.column;
			return Boolean(earlier) && of_parent(earlier, field_of);
		})
	);
}

/** What a value of a field is, as the engine reads it for a new column: number, text, date, time. */
export function field_kind(f) {
	if (!f) return null;
	if (f.kind) return f.kind;
	if (f.is_date || ["Date", "Datetime"].includes(f.fieldtype)) return "date";
	if (
		["Int", "Float", "Currency", "Percent", "Duration", "Check", "Rating"].includes(
			f.fieldtype
		)
	)
		return "number";
	if (f.fieldtype === "Time") return "time";
	return "text";
}

/** The fieldtype a column's values have, so pickers, Values and Filters treat it as a field of
 * that type. `field_of(name)` gives a field or an earlier new column. */
export function column_fieldtype(column, field_of = () => null) {
	switch (kind_of(column)) {
		case "if": {
			const out = [...column.if.map((b) => b.then), column.else].filter(
				(v) => v !== undefined && v !== null
			);
			if (!out.length) return "Data";
			// its words are all it can give: a Select of them, so a filter lists them
			return out.every((v) => typeof v === "number") ? "Float" : "Select";
		}
		case "days_between":
			return "Int";
		case "first_set": {
			const types = new Set(column.first_set.map((p) => field_of(p)?.fieldtype || "Data"));
			if (types.size === 1) return [...types][0];
			const kind = field_kind(field_of(column.first_set[0]));
			return { number: "Float", date: "Datetime", time: "Time" }[kind] || "Data";
		}
		case "arithmetic":
			return { currency: "Currency", percent: "Percent" }[column.format] || "Float";
		case "period":
			return "Date";
	}
	return "Data";
}

/** A kept column as the step holds it: a field of the source from then on (grammar S7). */
export function as_field(column, field_of = () => null) {
	const fieldtype = column_fieldtype(column, field_of);
	return {
		fieldname: column.key,
		label: column.label || column.key,
		fieldtype,
		...(fieldtype === "Select" ? { options: if_words(column).join("\n") } : {}),
		column: { ...column },
	};
}

// the words an If gives, each once, in the order its cases give them
function if_words(column) {
	const out = [...column.if.map((b) => b.then), column.else];
	return [...new Set(out.filter((v) => v !== undefined && v !== null && v !== "").map(String))];
}

/** The fields of a step that a new column reads as its own: the new columns made before `key`
 * (a column reads only earlier ones, so no loop is made). */
export function earlier_columns(step, key = null) {
	const all = new_columns(step);
	const at = key ? all.findIndex((c) => c.fieldname === key) : -1;
	return at < 0 ? all : all.slice(0, at);
}

// -- in words

/** What a column gives, short, as its item's grey value (grammar I2): "Sales Partner, else
 * Direct", "Date to Delivery Date", "Domestic or Export". */
export function summary(column, label_of = (n) => n, __ = ID) {
	const lab = (p) => String(label_of(p)).split(" › ").pop();
	switch (kind_of(column)) {
		case "days_between":
			return __(
				"{0} to {1}",
				column.days_between.map((d) => (d?.today ? __("today") : lab(d)))
			);
		case "first_set":
			return (
				column.first_set.map(lab).join(__(", else ")) +
				(column.else !== undefined && column.else !== null
					? __(", else {0}", [column.else])
					: "")
			);
		case "text":
			return [
				column.take === "first_word"
					? __("first word of {0}", [lab(column.text)])
					: lab(column.text),
				column.case ? __(column.case === "lower" ? "lower case" : "upper case") : "",
			]
				.filter(Boolean)
				.join(", ");
		case "if":
			return [...column.if.map((b) => b.then), column.else]
				.filter((x) => x !== undefined && x !== null)
				.join(__(" or "));
		case "arithmetic":
			return String(column.arithmetic)
				.replace(REF, (_, p) => lab(p))
				.replace(/ - /g, " − ")
				.replace(/ \* /g, " × ")
				.replace(/ \/ /g, " ÷ ");
		case "period":
			return __(PERIOD_UNITS[column.interval] || column.interval);
	}
	return "";
}

// -- the arithmetic's line of chips (choice 13's box over a row's fields)

/** The arithmetic's text as the box's tokens: a field or a new column is a `{ v: path }`. */
export function arithmetic_tokens(text) {
	const out = [];
	for (const m of String(text || "").matchAll(/\{([^{}]+)\}|(\d+(?:\.\d+)?)|([-+*/()])/g)) {
		if (m[1] !== undefined) out.push({ v: m[1] });
		else if (m[2] !== undefined) out.push({ n: m[2] });
		else if ("()".includes(m[3])) out.push({ p: m[3] });
		else out.push({ op: m[3] });
	}
	return out;
}

/** The box's tokens as the arithmetic's text. */
export function arithmetic_text(tokens) {
	return spec_text(tokens, (t) => t.v);
}

// -- making one: why it cannot be kept yet, in words

/** Why a column cannot be kept as it stands, in words; "" when it can. `field_of(name)` gives a
 * field of the source or an earlier new column. The server checks it again and says what this
 * cannot know (two currencies, a field the person may not read). */
// the words of the engine's functions a person may type inside another's box
const FUNCTION_WORDS = [
	[/^if\b/, "if"],
	[/^days?\s+between\b/, "days_between"],
	[/^today\b/, "days_between"],
	[/^first\s+set\b/, "first_set"],
	[/^(first\s+word|lower|upper)\b/, "text"],
];

/** Words typed in a formula box that name a function: a column is one function (choice 17 B),
 * so the inner one is a column of its own. "" when they name none. */
export function inner_function(typed, __ = ID) {
	const words = String(typed || "")
		.trim()
		.toLowerCase();
	const hit = words && FUNCTION_WORDS.find(([re]) => re.test(words));
	if (!hit) return "";
	const kind = KINDS.find((k) => k.value === hit[1]);
	return __(
		'A column does one thing: make {0} its own column, then pick it here with "Field…".',
		[__(kind.label)]
	);
}

export function why_not(column, field_of = () => null, __ = ID) {
	if (!String(column.label || "").trim()) return __("Give the column a name.");
	const label = (p) => field_of(p)?.label || p;
	const kind = (p) => field_kind(field_of(p));
	switch (kind_of(column)) {
		case "arithmetic": {
			const tokens = arithmetic_tokens(column.arithmetic);
			const said = tokens.length ? problem(tokens, __) : __("Add a field to start.");
			if (said) return said.replace(/value/g, __("field"));
			const refs = names_of(column);
			if (!refs.length) return __("A formula needs a field: it is the same on every row.");
			const bad = refs.find((p) => kind(p) !== "number");
			if (bad) return __("{0} is not a number.", [label(bad)]);
			return "";
		}
		case "days_between": {
			const [from, to] = column.days_between;
			if (!from || !to) return __("Pick the date it counts from and the date it counts to.");
			if (from.today && to.today) return __("From and to are both today.");
			const bad = [from, to].find((d) => typeof d === "string" && kind(d) !== "date");
			if (bad) return __("Days between: {0} is not a date.", [label(bad)]);
			return "";
		}
		case "first_set": {
			const paths = column.first_set;
			if (!paths.length) return __("Pick a field.");
			const first = kind(paths[0]);
			const other = paths.find((p) => kind(p) !== first);
			if (other)
				return __("First set: {0} holds {1} and {2} {3}.", [
					label(paths[0]),
					__(KIND_WORDS[first]),
					label(other),
					__(KIND_WORDS[kind(other)]),
				]);
			const otherwise = column.else;
			if (otherwise !== undefined && otherwise !== null && otherwise !== "") {
				const ok =
					first === "number"
						? typeof otherwise === "number"
						: first === "date"
						? /^\d{4}-\d\d-\d\d$/.test(otherwise)
						: typeof otherwise === "string";
				if (!ok)
					return __("First set: else is {0} and the fields hold {1}.", [
						__(typeof otherwise === "number" ? "a number" : "text"),
						__(KIND_WORDS[first]),
					]);
			}
			return "";
		}
		case "text":
			if (!column.text) return __("Pick a text field.");
			if (kind(column.text) !== "text") return __("{0} is not text.", [label(column.text)]);
			return "";
		case "if": {
			if (!column.if.length) return __("Add a condition.");
			for (const b of column.if) {
				if (!b.when.length) return __("Each case needs a condition.");
				if (b.then === "" || b.then === undefined || b.then === null)
					return __("Say what each case gives.");
			}
			const out = [...column.if.map((b) => b.then), column.else].filter(
				(v) => v !== undefined && v !== null && v !== ""
			);
			if (new Set(out.map((v) => typeof v)).size > 1)
				return __("If: the cases give text and a number.");
			return "";
		}
		case "period":
			if (kind(column.period) !== "date")
				return __("{0} is not a date.", [label(column.period)]);
			return "";
	}
	return __("Pick what the column does.");
}
const KIND_WORDS = { number: "numbers", text: "text", date: "dates", time: "times" };

/** A value a person typed as a number when it reads as one, else the text: "14" → 14. */
export function typed_value(text) {
	const s = String(text ?? "").trim();
	return /^-?\d+(\.\d+)?$/.test(s) ? Number(s) : s;
}

// -- what rests on a column (grammar A4)

/** What of the step uses the column `key`, in words, for the question asked before it goes:
 * its groups, values, filters, sort, date and the other new columns that read it, each by its
 * kind and its name, as later_gone says what a change takes (critic 7 #31). */
export function users_of(step, key, label_of = (n) => n, __ = ID) {
	const out = [];
	// a grouping in steps or ranges reads the column through its ranges column
	const over = (name) =>
		name === key || step.calculated.some((c) => c.fieldname === name && c.ui?.of === key);
	if (step.group.some((g) => over(g.field))) out.push(__("the grouping by it"));
	for (const n of step.numbers || []) {
		const parts = [n, ...(n.parts || [])];
		if (
			parts.some(
				(p) =>
					p.field === key || (p.where || []).some((f) => filter_names(f).includes(key))
			)
		)
			out.push(__("the value {0}", [value_label(n, label_of, __)]));
	}
	if (step.filters.some((f) => filter_names(f).some(over))) out.push(__("the filter on it"));
	if (orders_of(step.sort).some((o) => over(o.by))) out.push(__("the order by it"));
	if (step.date_field === key) out.push(__("the period read on it"));
	for (const c of new_columns(step))
		if (c.fieldname !== key && names_of(c.column).includes(key))
			out.push(__("the column {0}", [c.label]));
	return out;
}

/** The step without the column `key` and everything that rests on it (asked first, A4). */
export function without_column(step, key) {
	const gone = new Set([key]);
	for (const c of step.calculated) if (c.ui?.of === key) gone.add(c.fieldname);
	// a column reading a gone one goes too, and what reads it, in the order they were made
	for (const c of new_columns(step))
		if (names_of(c.column).some((n) => gone.has(n))) gone.add(c.fieldname);
	const uses = (f) => filter_names(f).some((n) => gone.has(n));
	const kept = keep_filters(step.filters, step.joins, (f) => (uses(f) ? null : f));
	const number_uses = (n) =>
		[n, ...(n.parts || [])].some(
			(p) => gone.has(p.field) || (p.where || []).some((f) => uses(f))
		);
	return {
		...step,
		calculated: step.calculated.filter((c) => !gone.has(c.fieldname)),
		group: step.group.filter((g) => !gone.has(g.field)),
		numbers: (step.numbers || []).filter((n) => !number_uses(n)),
		filters: kept.filters,
		joins: kept.joins,
		columns: step.columns ? step.columns.filter((c) => !gone.has(c)) : step.columns,
		sort: sort_of(orders_of(step.sort).filter((o) => !gone.has(o.by))),
		date_field: gone.has(step.date_field) ? null : step.date_field,
	};
}

/** A key for a new column of `label` that no field, column or value of the step holds. */
export function column_key(label, taken) {
	const base =
		String(label || "column")
			.toLowerCase()
			.replace(/[^a-z0-9]+/g, "_")
			.replace(/^_+|_+$/g, "")
			.replace(/^(\d)/, "c_$1")
			.slice(0, 60) || "column";
	let key = base;
	for (let n = 2; taken.has(key); n++) key = `${base}_${n}`;
	return key;
}
