// A filter of a step ([field, op, value], as the spec holds it) as the condition step edits it, and
// back; and what its item says (grammar I2). Kept apart from the components so it is tested.
//   a list    [values] | { not: true, values }   ↔  "=", "!=", "in", "not in", and on a tree that
//                                                   holds groups each value is it or under it, the
//                                                   framework's "descendants of (inclusive)"
//             { op: "like" | "not like", value }  ↔  "like", "not like" (a Link's)
//   a number  { op, value, to? }                  ↔  "=", "!=", ">", ">=", "<", "<=", "between"
//   a text    { op, value }                       ↔  "=", "!=", "like", "not like" (the words, no %)
//   a date    a period's words | { between }      ↔  "timespan" (Desk's), "between"
//             { before } | { after }              ↔  "<", ">" (the day itself is out, as Desk's
//                                                   Before and After leave it out)
//             { ago, unit }                       ↔  "<=" { ago, unit }: a day at least so long
//                                                   before today, whichever day it is
//   any kind  { set: true | false }               ↔  "is", "set" | "not set": what empty is, is
//                                                   the engine's (IS_SET_EMPTY_VALUES)
import { OPERATORS } from "./item_summary.js";
import { ago_words } from "./periods.js";
import { is_docstatus, value_words } from "../field_words.js";

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

export const UNDER = "descendants of (inclusive)";

// as the engine reads them (`terms.NUMERIC_TYPES`, less Check, which is listed as Yes or No)
const NUMERIC = new Set(["Int", "Long Int", "Float", "Currency", "Percent", "Rating", "Duration"]);
const LISTED = new Set(["Select", "Check"]);

/** Whether a filter's value is a day before today, `{ ago, unit }`. */
export const is_ago = (v) =>
	Boolean(v) && typeof v === "object" && !Array.isArray(v) && "ago" in v;

/** How a field is matched: "list", "number", "text" or "date". */
export function condition_kind(field) {
	if (!field) return "text";
	if (is_docstatus(field)) return "list";
	if (field.is_date || ["Date", "Datetime"].includes(field.fieldtype)) return "date";
	if (NUMERIC.has(field.fieldtype)) return "number";
	if (LISTED.has(field.fieldtype)) return "list";
	// a Link lists its DocType's records; a Dynamic Link's DocType changes by row: typed
	if (field.fieldtype === "Link" && field.options) return "list";
	// a Dataset's key column lists its keys, as a Link to the Dataset does; its text column the
	// values its rows hold (ticket 215)
	if (field.key_of || field.values_of) return "list";
	return "text";
}

/** Whether a list's step offers "contains": a Link's records are named by words; a Select's few
 * values are all in its checklist. */
export function has_contains(field) {
	return (
		!is_docstatus(field) &&
		((field?.fieldtype === "Link" && !!field.options) ||
			Boolean(field?.key_of) ||
			Boolean(field?.values_of))
	);
}

/** Whether a field's step offers "is set": a Check is always set (0 is No), so is the status. */
export function has_set(field) {
	return !is_docstatus(field) && field?.fieldtype !== "Check";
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

// as the period's item says them ("After 22-08-2026"), so a date reads one way everywhere
const DATE_WORDS = {
	"=": "on {0}",
	"!=": "not on {0}",
	">": "After {0}",
	">=": "From {0}",
	"<": "Before {0}",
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
		if (is_ago(value)) return op === "<=" ? { ago: value.ago, unit: value.unit } : null;
		if (op === "between" && Array.isArray(value)) return { between: [...value] };
		if (op === "<") return { before: String(value) };
		if (op === ">") return { after: String(value) };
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
		// a group of a tree holds the records under it; several groups, the records under any
		if (tree && !not) return [fieldname, UNDER, values.length === 1 ? values[0] : values];
		if (values.length === 1) return [fieldname, not ? "!=" : "=", values[0]];
		return [fieldname, not ? "not in" : "in", values];
	}
	if (kind === "number") {
		if (value.op === "between") return [fieldname, "between", [value.value, value.to]];
		return [fieldname, value.op, value.value];
	}
	if (kind === "date") {
		if (value.between) return [fieldname, "between", [...value.between]];
		if (value.before) return [fieldname, "<", value.before];
		if (value.ago) return [fieldname, "<=", { ago: value.ago, unit: value.unit }];
		if (value.after) return [fieldname, ">", value.after];
		if (typeof value === "string" && DATE_FILTER_PERIODS.includes(value))
			return [fieldname, "timespan", value.toLowerCase()];
		return null;
	}
	const op = value.op || "=";
	if (op === "like" || op === "not like") return [fieldname, op, `%${value.value}%`];
	return [fieldname, op, value.value];
}

/** What the item of a filter says: "Unpaid, Overdue" +1, "not Cancelled", "more than 3,00,000".
 * `label` names a list's value ("1" of a Check is "Yes"); `fmt` writes a number; `day` a date.
 * The item's words are `condition_words`' after the field's name and its "is": the same words,
 * cut, never others (critic 5 A-4). */
export function condition_summary(filter, kind, opts = {}) {
	const out = summary_of(filter, kind, opts);
	// an amount of several currencies compares each row in its own (critic 5 A-2): the result says
	// which (`in_each_currency`), and the condition says so wherever it is said
	if (opts.each_currency && out.text)
		return { ...out, text: (opts.__ || ID)("{0} in each currency", [out.text]) };
	return out;
}

function summary_of(
	filter,
	kind,
	{ label = String, fmt = String, day = String, __ = ID, all: every = false } = {}
) {
	const [, op, raw] = filter;
	// a text matched whole is said as a list of its values (`api.condition_words` does too)
	if (kind === "text" && ["=", "!=", "in", "not in"].includes(op)) kind = "list";
	// a number compared with nothing is what "is set" says
	if (kind === "number" && (raw == null || raw === "") && ["=", "!="].includes(op))
		return { text: op === "=" ? __("is not set") : __("is set"), more: 0 };
	if (op === "is")
		return {
			text: String(raw).toLowerCase() === "set" ? __("is set") : __("is not set"),
			more: 0,
		};
	if (kind === "date" && is_ago(raw)) {
		const words = ago_words(raw, __, op);
		return { text: words.charAt(0).toLowerCase() + words.slice(1), more: 0 };
	}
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
		const all = Array.isArray(value) ? value : value.values;
		// an empty value among others reads as a person says it: "Open, Replied or empty"
		const given = Array.isArray(raw) ? raw : [raw];
		const values = all.filter((v, k) => given[k] != null && given[k] !== "").map(label);
		// one empty value: what "is set" says, as Desk's filter says it
		if (!values.length && all.length === 1 && ["=", "!="].includes(op))
			return { text: value.not ? __("is set") : __("is not set"), more: 0 };
		if (values.length < all.length && op !== UNDER) {
			const shown = values.slice(0, every ? undefined : 2).join(", ");
			const more = every ? 0 : Math.max(values.length - 2, 0);
			const said = values.length
				? __("{0} or empty", [more ? `${shown} +${more}` : shown])
				: __("empty");
			return { text: value.not ? __("not {0}", [said]) : said, more: 0 };
		}
		const names = values.slice(0, every ? undefined : 2).join(", ");
		const more = every ? 0 : Math.max(values.length - 2, 0);
		// a group of a tree takes in what is under it ("descendants of (inclusive)"), as the bar's
		// value does: said by its name alone, as the bar and the card say it; the condition's step
		// says "and all under it" once, beside each group that has any (critic 7 #15)
		if (op === UNDER) return { text: names, more };
		return { text: value.not ? __("not {0}", [names]) : names, more };
	}
	if (kind === "number") {
		if (value.op === "between")
			return { text: __("{0} to {1}", [fmt(value.value), fmt(value.to)]), more: 0 };
		return { text: `${__(OPERATORS[value.op] || value.op)} ${fmt(value.value)}`, more: 0 };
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

// the operators whose condition reads "<field> is <value>": the item drops "is", as the editor
// holds it (I2); a number's and a date's words say their own verb ("more than", "From")
const SAID_WITH_IS = new Set(["=", "!=", "in", "not in", UNDER]);

/** A condition as the line over a result, a dashboard's card, a value's "Only where…" and a fixed
 * list's panel say it: the field's name, "is" where the item leaves it out, and the item's own
 * words (`condition_summary`), a list past two cut to "+N": "Status is Unpaid, Overdue +1", "Grand
 * Total more than 3,00,000", "Is Return is Yes", "Posting Date From 01-04-2026". The one way a
 * condition is said; a metric's description says it in the same words (`api.condition_in_words`,
 * the cases in `conditions.cases.json`). Critic 5 A-4. */
export function condition_said(name, filter, kind, opts = {}) {
	// the sentence names every value; the item's "+N" is its cut (critic 5 A-4)
	const { text, more } = condition_summary(filter, kind, { ...opts, all: true });
	if (!text) return name || "";
	const is =
		["list", "text"].includes(kind) && SAID_WITH_IS.has(filter[1]) && !/^is /.test(text);
	const value = more ? `${text} +${more}` : text;
	return [name, is ? (opts.__ || ID)("is") : "", value].filter(Boolean).join(" ");
}

const ISO_DAY = /^\d{4}-\d{2}-\d{2}/;
const NUMBER = /^-?\d+(\.\d+)?$/;
const COMPARED = new Set([">", ">=", "<", "<=", "between"]);

/** How a filter is matched, from its field when it is known, else from the filter itself: a day
 * is a date, a number compared is a number, words matched are text, anything else a list. */
export function kind_of_filter(f, field = null) {
	const [name, op, value] = f;
	if (field || is_docstatus({ fieldname: name }))
		return filter_kind(field || { fieldname: name, fieldtype: "Select" }, f);
	const one = Array.isArray(value) ? value[0] : value;
	if (op === "timespan" || is_ago(value) || (typeof one === "string" && ISO_DAY.test(one)))
		return "date";
	if (op === "like" || op === "not like") return "text";
	if (op === "is") return "list";
	if (typeof one === "number" || (COMPARED.has(op) && NUMBER.test(String(one))))
		return COMPARED.has(op) || !Array.isArray(value) ? "number" : "list";
	return "list";
}

/** One filter in `condition_said`'s words, its field's name from `label_of` and its meta from
 * `field_of` when the caller has it (a Check's 1 reads Yes, a document's status its word). */
export function filter_words(
	f,
	{
		label_of = (x) => x,
		field_of = () => null,
		fmt = String,
		day = String,
		__ = ID,
		// the fields a result compares in each row's own currency (`in_each_currency`)
		apart = [],
	} = {}
) {
	const field = field_of(f[0]) || null;
	const label = (v) => {
		// a document's status and a Check in words (field_words.js, critic 7 #9)
		const words = value_words(field || { fieldname: f[0] }, v, __);
		if (words !== null) return words;
		if (ISO_DAY.test(String(v))) return day(v);
		return __(String(v));
	};
	return condition_said(label_of(f[0]), f, kind_of_filter(f, field), {
		label,
		fmt,
		day,
		__,
		each_currency: apart.includes(f[0]),
	});
}
