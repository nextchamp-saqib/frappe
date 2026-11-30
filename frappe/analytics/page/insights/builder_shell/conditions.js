// A filter of a step ([field, op, value], as the spec holds it) as the condition step edits it, and
// back; and what its item says (grammar I2). Kept apart from the components so it is tested.
//   a list    [values] | { not: true, values }   ↔  "=", "!=", "in", "not in", and on a tree that
//                                                   holds groups one value is it or under it, the
//                                                   framework's "descendants of (inclusive)"
//             { op: "like" | "not like", value }  ↔  "like", "not like" (a Link's)
//   a number  { op, value, to? }                  ↔  "=", "!=", ">", ">=", "<", "<=", "between"
//   a text    { op, value }                       ↔  "=", "!=", "like", "not like" (the words, no %)
//   a date    a period's words | { between }      ↔  "timespan" (Desk's), "between"
//             { before } | { after }              ↔  "<=", ">=" (the day itself is in)
//   any kind  { set: true | false }               ↔  "is", "set" | "not set": what empty is, is
//                                                   the engine's (IS_SET_EMPTY_VALUES)
import { OPERATORS, number_short } from "./item_summary.js";

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

export const UNDER = "descendants of (inclusive)";

const NUMERIC = new Set(["Int", "Float", "Currency", "Percent", "Duration"]);
const LISTED = new Set(["Select", "Check"]);

/** How a field is matched: "list", "number", "text" or "date". */
export function condition_kind(field) {
	if (!field) return "text";
	if (field.fieldname === "docstatus") return "list";
	if (field.is_date || ["Date", "Datetime"].includes(field.fieldtype)) return "date";
	if (NUMERIC.has(field.fieldtype)) return "number";
	if (LISTED.has(field.fieldtype)) return "list";
	// a Link lists its DocType's records; a Dynamic Link's DocType changes by row: typed
	if (field.fieldtype === "Link" && field.options) return "list";
	return "text";
}

/** Whether a list's step offers "contains": a Link's records are named by words; a Select's few
 * values are all in its checklist. */
export function has_contains(field) {
	return field?.fieldname !== "docstatus" && field?.fieldtype === "Link" && !!field.options;
}

/** Whether a field's step offers "is set": a Check is always set (0 is No), so is the status. */
export function has_set(field) {
	return field?.fieldname !== "docstatus" && field?.fieldtype !== "Check";
}

/** How a filter is matched: its field's kind, unless its operator needs another. A "contains" on
 * a Link or a Select is matched as words, an "any of" on a number as a list, so that opening it and
 * pressing Apply keeps it as it was. */
export function filter_kind(field, filter) {
	const kind = condition_kind(field);
	const op = filter?.[1];
	if (kind === "list" && (op === "like" || op === "not like") && !has_contains(field))
		return "text";
	if (kind === "number" && (op === "in" || op === "not in")) return "list";
	return kind;
}

// the periods a date filter takes: those Desk's timespan reads (a step's own period takes more)
export const DATE_FILTER_PERIODS = [
	"Today",
	"Yesterday",
	"This week",
	"Last week",
	"This month",
	"Last month",
	"Last 6 months",
	"This quarter",
	"Last quarter",
	"This year",
	"Last year",
];

// as the period's item says them ("From 22-08-2026"), so a date reads one way everywhere
const DATE_WORDS = {
	"=": "on {0}",
	"!=": "not on {0}",
	">": "after {0}",
	">=": "From {0}",
	"<": "before {0}",
	"<=": "Up to {0}",
};

/** The condition step's value for a filter; null for a new one. */
export function condition_value(filter, kind) {
	if (!filter) return null;
	const [, op, value] = filter;
	if (op === "is") return { set: String(value).toLowerCase() === "set" };
	if (kind === "list" && (op === "like" || op === "not like"))
		return { op, value: String(value ?? "").replace(/^%|%$/g, "") };
	if (kind === "list") {
		const values = Array.isArray(value) ? value.map(String) : [String(value)];
		return op === "!=" || op === "not in" ? { not: true, values } : values;
	}
	if (kind === "number") {
		if (op === "between" && Array.isArray(value))
			return { op, value: Number(value[0]), to: Number(value[1]) };
		return { op, value: Number(value) };
	}
	if (kind === "date") {
		if (op === "between" && Array.isArray(value)) return { between: [...value] };
		if (op === "<=") return { before: String(value) };
		if (op === ">=") return { after: String(value) };
		if (op === "timespan") {
			const v = String(value || "").toLowerCase();
			return DATE_FILTER_PERIODS.find((p) => p.toLowerCase() === v) || null;
		}
		return null;
	}
	return { op, value: String(value ?? "").replace(/^%|%$/g, "") };
}

/** The filter a condition step's value makes; null when it says nothing (an empty checklist,
 * Any time): the filter goes. `raw` turns a list's keys back into the field's values (a Check's
 * "1" is 1). `tree`: the field links to a tree that holds groups. */
export function filter_of(fieldname, kind, value, raw = (v) => v, { tree = false } = {}) {
	if (value == null) return null;
	if (typeof value.set === "boolean") return [fieldname, "is", value.set ? "set" : "not set"];
	if (kind === "list" && (value.op === "like" || value.op === "not like")) {
		if (!String(value.value ?? "").trim()) return null;
		return [fieldname, value.op, `%${String(value.value).trim()}%`];
	}
	if (kind === "list") {
		const not = !Array.isArray(value) && value.not;
		const values = (Array.isArray(value) ? value : value.values || []).map(raw);
		if (!values.length) return null;
		// a group of a tree holds the records under it
		if (values.length === 1 && tree && !not) return [fieldname, UNDER, values[0]];
		if (values.length === 1) return [fieldname, not ? "!=" : "=", values[0]];
		return [fieldname, not ? "not in" : "in", values];
	}
	if (kind === "number") {
		if (value.op === "between") return [fieldname, "between", [value.value, value.to]];
		return [fieldname, value.op, value.value];
	}
	if (kind === "date") {
		if (value.between) return [fieldname, "between", [...value.between]];
		if (value.before) return [fieldname, "<=", value.before];
		if (value.after) return [fieldname, ">=", value.after];
		if (typeof value === "string" && DATE_FILTER_PERIODS.includes(value))
			return [fieldname, "timespan", value.toLowerCase()];
		return null;
	}
	const op = value.op || "=";
	if (op === "like" || op === "not like") return [fieldname, op, `%${value.value}%`];
	return [fieldname, op, value.value];
}

/** What the item of a filter says: "Unpaid, Overdue" +1, "not Cancelled", "more than 3,00,000".
 * `label` names a list's value ("1" of a Check is "Yes"); `fmt` writes a number; `day` a date. */
export function condition_summary(
	filter,
	kind,
	{ label = String, fmt = String, day = String, __ = ID } = {}
) {
	const [, op, raw] = filter;
	if (op === "is")
		return {
			text: String(raw).toLowerCase() === "set" ? __("is set") : __("is not set"),
			more: 0,
		};
	// a date compared with a day, or a Desk timespan the period list does not hold
	if (kind === "date" && !["between", "timespan"].includes(op))
		return { text: __(DATE_WORDS[op] || `${op} {0}`, [day(raw)]), more: 0 };
	if (kind === "date" && op === "timespan" && condition_value(filter, kind) == null) {
		const words = String(raw || "");
		return { text: __(words.charAt(0).toUpperCase() + words.slice(1)), more: 0 };
	}
	const value = condition_value(filter, kind);
	if (value == null) return { text: "", more: 0 };
	if (kind === "list" && value.op)
		return {
			text: __(value.op === "like" ? "contains {0}" : "does not contain {0}", [value.value]),
			more: 0,
		};
	if (kind === "list") {
		const values = (Array.isArray(value) ? value : value.values).map(label);
		const names = values.slice(0, 2).join(", ");
		const more = Math.max(values.length - 2, 0);
		// several groups (a dashboard's card opened in Explore): each, and what is under them
		if (op === UNDER)
			return values.length === 1
				? { text: __("{0} or under it", [values[0]]), more: 0 }
				: { text: __("{0} or under them", [names]), more };
		return { text: value.not ? __("not {0}", [names]) : names, more };
	}
	if (kind === "number") {
		const short = number_short(
			value.op,
			fmt(value.value),
			value.op === "between" ? fmt(value.to) : null,
			__
		);
		if (value.op === "between")
			return { text: __("{0} to {1}", [fmt(value.value), fmt(value.to)]), more: 0, short };
		return {
			text: `${__(OPERATORS[value.op] || value.op)} ${fmt(value.value)}`,
			more: 0,
			short,
		};
	}
	if (kind === "date") {
		if (value.between)
			return {
				text: __("{0} to {1}", [day(value.between[0]), day(value.between[1])]),
				more: 0,
			};
		return { text: __(value), more: 0 };
	}
	const words = {
		"!=": "not {0}",
		like: "contains {0}",
		"not like": "does not contain {0}",
	};
	return { text: __(words[value.op] || "{0}", [value.value]).trim(), more: 0 };
}
