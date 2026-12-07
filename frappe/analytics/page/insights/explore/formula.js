// A Formula value (grammar U5, choice 13 pick A): one line of tokens over the chart's other
// values and its own parts, signs, brackets and numbers. A token is
//   { v: id }       another value of the step, by its id: a rename follows it
//   { part: k }     the formula's own k-th part, a value not shown on its own
//   { op: "+" | "-" | "*" | "/" | "^" } | { p: "(" | ")" } | { n: "100" }
// `^` raises to a power as the engine reads it (Python's `**`): -a^2 is −(a²), 2^3^2 is 2^9.
// The spec keeps it as text over keys, "({billed} - {owed}) / {billed} * 100" (spec part 10).

import { with_mark } from "../builder_shell/field_groups.js";

export const SIGN = { "+": "+", "-": "−", "*": "×", "/": "÷", "^": "^" };
const ID = (s, a = []) => String(s).replace(/\{(\d+)\}/g, (_, k) => a[k] ?? "");

/** The tokens as text: each value or part named by `name(token)`, signs as `sign` writes them. */
export function text_of(tokens, name, sign = (op) => SIGN[op]) {
	return tokens
		.map((t) => (t.v || t.part !== undefined ? name(t) : t.op ? sign(t.op) : t.p ?? t.n))
		.join(" ")
		.replace(/\( /g, "(")
		.replace(/ \)/g, ")");
}

/** The spec's text: `{key}` for each value and part, signs as the spec writes them. */
export function spec_text(tokens, key) {
	return text_of(
		tokens,
		(t) => `{${key(t)}}`,
		(op) => op
	);
}

/** The spec's text as tokens; `ref(key)` gives a key's token ({ v } or { part }), or null for a
 * key the formula cannot name. Null when the text is not one. */
export function parse_text(text, ref) {
	const tokens = [];
	const re = /\s*(\{([^{}]+)\}|\d+(?:\.\d+)?|[-+*/^()])/y;
	let at = 0;
	const s = String(text || "");
	while (!/^\s*$/.test(s.slice(at))) {
		re.lastIndex = at;
		const m = re.exec(s);
		if (!m) return null;
		at = re.lastIndex;
		if (m[2] !== undefined) {
			const t = ref(m[2]);
			if (!t) return null;
			tokens.push(t);
		} else if (/^\d/.test(m[1])) tokens.push({ n: m[1] });
		else if ("()".includes(m[1])) tokens.push({ p: m[1] });
		else tokens.push({ op: m[1] });
	}
	return problem(tokens) ? null : tokens;
}

/** Why the tokens are not a formula, in words; "" when they are. */
export function problem(tokens, __ = ID) {
	if (!tokens.length) return __("Add a value to start.");
	let depth = 0;
	let want = "operand";
	for (const t of tokens) {
		if (t.p === "(") {
			if (want !== "operand") return __("Put + − × or ÷ before a bracket.");
			depth++;
		} else if (t.p === ")") {
			if (want === "operand") return __("A bracket closes after a value.");
			if (--depth < 0) return __("A bracket closes that was not opened.");
		} else if (t.op) {
			if (want === "operand" && t.op !== "-")
				return __("{0} needs a value before it.", [SIGN[t.op]]);
			want = "operand";
		} else {
			if (want !== "operand") return __("Put + − × or ÷ between two values.");
			want = "operator";
		}
	}
	if (want === "operand") return __("The formula ends with a sign: add a value.");
	if (depth) return __("A bracket is not closed.");
	return "";
}

const SIGN_KEYS = {
	"+": "+",
	"-": "-",
	"*": "*",
	"/": "/",
	"^": "^",
	"×": "*",
	"÷": "/",
	"−": "-",
};
const BOUNDARY = /[\s+\-*/^×÷−()]/;

/** The first word of typed text a box cannot read as it stands: up to its first sign or closing
 * bracket, as a name never holds one. */
function first_word(text) {
	return String(text || "")
		.split(/[+*/^×÷−)]|\s-|-\s/)[0]
		.trim();
}

/** The names a box's choices are found by: each label, and a twin's "label (hint)". */
export function said_names(choices) {
	return choices.flatMap((c) => (c.hint ? [c.label, with_mark(c.label, c.hint)] : [c.label]));
}

/** What is typed or pasted in a formula box, read as its parts (critic 6 #8): names of `choices`
 * ({ label, hint?, token }; a twin by "label (hint)", a label two share by neither), numbers,
 * signs and brackets, left to right, case aside. Reading stops at a word it cannot read; that
 * and all after it stay typed (`rest`), and `word` is that word alone. While typing (`final`
 * false) the last name or number is not read yet: it may grow into a longer one. */
export function read_typed(text, choices, { final = true } = {}) {
	const s = String(text || "");
	const shared = new Map();
	for (const c of choices)
		shared.set(c.label.toLowerCase(), (shared.get(c.label.toLowerCase()) || 0) + 1);
	const names = [];
	for (const c of choices) {
		if (c.hint) names.push([with_mark(c.label, c.hint).toLowerCase(), c.token]);
		if (shared.get(c.label.toLowerCase()) === 1) names.push([c.label.toLowerCase(), c.token]);
	}
	names.sort((a, b) => b[0].length - a[0].length);
	// a name or a number ends at a sign, a bracket or a space; at the end only once typing ends
	const ends = (low, k) => (k === low.length ? final : BOUNDARY.test(low[k]));
	const tokens = [];
	let at = 0;
	while (at < s.length) {
		if (/\s/.test(s[at])) {
			at++;
			continue;
		}
		const low = s.slice(at).toLowerCase();
		const hit = names.find(([n]) => low.startsWith(n) && ends(low, n.length));
		// while typing, "Count of" may yet be "Count of Customers"
		if (
			!final &&
			names.some(([n]) => n.length > low.trimEnd().length && n.startsWith(low.trimEnd()))
		)
			break;
		const number = /^(\d+(\.\d+)?|\.\d+)/.exec(low);
		if (hit) {
			tokens.push({ ...hit[1] });
			at += hit[0].length;
		} else if (number && ends(low, number[0].length)) {
			tokens.push({ n: number[0] });
			at += number[0].length;
		} else if (SIGN_KEYS[low[0]]) {
			tokens.push({ op: SIGN_KEYS[low[0]] });
			at++;
		} else if ("()".includes(low[0])) {
			tokens.push({ p: low[0] });
			at++;
		} else break;
	}
	const rest = s.slice(at);
	return { tokens, rest, word: first_word(rest) };
}

/** Words typed in a formula box that it cannot read, said with what to do (critic 5 C-29, critic 6
 * #8): 'No value named "zzz": pick one, or take the words out.', or a name two share. Only the
 * first such word is named, not the signs after it. `labels` are the names the box finds by
 * typing (`said_names`); `noun` what they are ("value", "field"). */
export function unknown_name(typed, labels, noun, __ = ID) {
	const q = first_word(typed);
	if (!q || /^[\d.]+$/.test(q)) return "";
	const low = q.toLowerCase();
	if (labels.filter((l) => String(l).toLowerCase() === low).length > 1)
		return __('"{0}" names more than one {1}: pick one from the list.', [q, noun]);
	if (labels.some((l) => String(l).toLowerCase().includes(low))) return "";
	return __('No {0} named "{1}": pick one, or take the words out.', [noun, q]);
}

/** The tokens' value, each value or part read by `value_of(token)`; null when it cannot be worked
 * out (÷ 0, a value with no number). */
export function evaluate(tokens, value_of) {
	let k = 0;
	const peek = () => tokens[k];
	// a sign before a value takes all of its power: -a^2 is −(a²)
	function atom() {
		if (peek()?.op === "-") {
			k++;
			return -atom();
		}
		return power();
	}
	// right to left, as 2^3^2 is 2^(3^2); the power may have its own sign
	function power() {
		const x = primary();
		if (peek()?.op !== "^") return x;
		k++;
		return x ** atom();
	}
	function primary() {
		const t = tokens[k++];
		if (!t) throw new Error("end");
		if (t.p === "(") {
			const x = expr();
			if (tokens[k++]?.p !== ")") throw new Error("bracket");
			return x;
		}
		if (t.v || t.part !== undefined) {
			const x = value_of(t);
			if (x === null || x === undefined || x === "") throw new Error("gap");
			return Number(x);
		}
		if (t.n !== undefined) return Number(t.n);
		throw new Error("token");
	}
	function term() {
		let x = atom();
		while (peek()?.op === "*" || peek()?.op === "/") {
			const op = tokens[k++].op;
			const y = atom();
			x = op === "*" ? x * y : y ? x / y : NaN;
		}
		return x;
	}
	function expr() {
		let x = term();
		while (peek()?.op === "+" || peek()?.op === "-") {
			const op = tokens[k++].op;
			const y = term();
			x = op === "+" ? x + y : x - y;
		}
		return x;
	}
	try {
		const x = expr();
		if (k < tokens.length) return null;
		return Number.isFinite(x) ? x : null;
	} catch {
		return null;
	}
}

/** The unit a formula gives until the person picks one (U5), as the spec's format. An amount ÷ a
 * count, or × or ÷ a plain number, is an amount (an average, a share of it); an amount ÷ an amount,
 * or a count ÷ a count, is a number (Percent is the person's pick); + and − keep the
 * unit of their parts. `format_of(token)` is a value's or part's own ("currency", "number", …). */
export function unit_of(tokens, format_of) {
	let k = 0;
	// a typed number is "plain": it takes the unit of what it meets; a power of an amount is no
	// amount, a power of a ratio is a ratio (growth over three years)
	function atom() {
		let x = primary();
		while (tokens[k]?.op === "^") {
			k++;
			primary();
			if (x !== "plain" && x !== "ratio") x = "number";
		}
		return x;
	}
	function primary() {
		const t = tokens[k++];
		if (!t) return "plain";
		if (t.p === "(") {
			const u = expr();
			k++;
			return u;
		}
		if (t.op === "-") return atom();
		if (t.v || t.part !== undefined) {
			const f = format_of(t);
			return f === "currency" || f === "percent" ? f : "number";
		}
		return "plain";
	}
	function term() {
		let x = atom();
		while (tokens[k]?.op === "*" || tokens[k]?.op === "/") {
			const op = tokens[k++].op;
			const y = atom();
			if (y === "plain") continue;
			if (op === "*") {
				if (x === "plain") x = y;
				else x = (x === "currency") !== (y === "currency") ? "currency" : "number";
			} else if (x === "currency") x = y === "currency" ? "ratio" : "currency";
			else x = x === y || (x === "ratio" && y === "number") ? "ratio" : "number";
		}
		return x;
	}
	const plain = (u) => (u === "ratio" ? "number" : u);
	function expr() {
		let x = term();
		while (tokens[k]?.op === "+" || tokens[k]?.op === "-") {
			k++;
			const y = term();
			if (x === "plain" || x === y) x = y;
			else if (y !== "plain") x = plain(x) === plain(y) ? "number" : "mixed";
		}
		return x;
	}
	const u = expr();
	// a ratio is a number until the person picks Percent, which shows its fraction as a percent
	return u === "currency" || u === "percent" ? u : "number";
}

/** What a formula's value is multiplied by to be shown in its unit: a fraction shown as Percent
 * reads as a percent (0.2018 is 20.18%), as a spreadsheet and the engine show it; a formula of
 * values already in percent points keeps its points. `format_of` as `unit_of`'s. */
export function shown_times(tokens, unit, format_of) {
	if (unit !== "percent") return 1;
	const named = (tokens || []).filter((t) => t.v || t.part !== undefined);
	return named.some((t) => format_of(t) === "percent") ? 1 : 100;
}

/** The ids of the values a formula names. */
export function names_of(n) {
	// a value N periods before is its value's (`year_before.js` BEFORE)
	return new Set(
		(n?.tokens || []).filter((t) => t.v).map((t) => t.v.replace(/@before(:(\d+|year))?$/, ""))
	);
}

/** The formulas among `numbers` that rest on a value of `ids`, by naming it or a formula that
 * does: they go when it goes, and cannot be named by it (a loop). */
export function resting_on(numbers, ids) {
	const gone = new Set(ids);
	const out = [];
	for (let more = true; more; ) {
		more = false;
		for (const n of numbers) {
			if (out.includes(n) || ![...names_of(n)].some((id) => gone.has(id))) continue;
			out.push(n);
			if (n.id) gone.add(n.id);
			more = true;
		}
	}
	return out;
}
