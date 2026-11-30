// The grey value an item shows at its right: what it does now, short (grammar I2). The verb
// ("is one of") lives in the editor. A list of more than two names reads its first two and
// "+N", the count kept apart so a cut name never hides it.

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

export const OPERATORS = {
	"=": "equals",
	"!=": "is not",
	">": "more than",
	">=": "at least",
	"<": "less than",
	"<=": "at most",
	between: "between",
};

// a number's value in fewer words, which the item shows where the whole words would cut its name
// (I2): the value gives way before the name does, and still says itself in words, never in signs
// (I1, critic 4 F-19)
const FEWER = { "=": "{0}", "!=": "not {0}", ">": "over {0}", "<": "under {0}" };
export function number_short(op, value, to, __ = ID) {
	if (op === "between") return `${value}–${to}`;
	return FEWER[op] ? __(FEWER[op], [value]) : null;
}

// a number as the person types it, separators and all: "3,00,000", "1 250.5", "₹ 42"
export function parse_number(text) {
	if (typeof text === "number") return Number.isFinite(text) ? text : null;
	const s = String(text ?? "")
		.trim()
		.replace(/[\s,_'\u00a0]/g, "")
		.replace(/^[^\d.+-]+/, "");
	if (!s || !/^[+-]?(\d+\.?\d*|\.\d+)$/.test(s)) return null;
	return Number(s);
}

// { text, more }: what the item's value says; `more` is the count past the names shown
export function filter_summary(value, { kind = "list", fmt = String, __ = ID } = {}) {
	if (value == null || value === "") return { text: "", more: 0 };
	if (kind === "date") return { text: __(String(value)), more: 0 };
	if (kind === "number") {
		const op = value.op || "=";
		const short = number_short(
			op,
			fmt(value.value),
			op === "between" ? fmt(value.to) : null,
			__
		);
		if (op === "between")
			return { text: __("{0} to {1}", [fmt(value.value), fmt(value.to)]), more: 0, short };
		return { text: `${__(OPERATORS[op] || op)} ${fmt(value.value)}`, more: 0, short };
	}
	const values = Array.isArray(value) ? value : value.values || [];
	if (!values.length) return { text: "", more: 0 };
	const names = values.slice(0, 2).join(", ");
	const more = Math.max(values.length - 2, 0);
	return { text: value.not ? `${__("not")} ${names}` : names, more };
}

// a group's value: its grain, else its order when the person chose one
export function group_summary({ grain, order } = {}, __ = ID) {
	if (grain) return { text: __(grain), more: 0 };
	if (order === "manual") return { text: __("my order"), more: 0 };
	return { text: "", more: 0 };
}

// a value's: its unit, when two fields of one name would otherwise read alike
export function value_summary({ unit } = {}, __ = ID) {
	return { text: unit ? __(unit) : "", more: 0 };
}

// the item read aloud: "Status: Unpaid, Overdue and 1 more"
export function spoken(label, { text, more }, __ = ID) {
	if (!text) return label;
	return more ? __("{0}: {1} and {2} more", [label, text, more]) : `${label}: ${text}`;
}
