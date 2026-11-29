// A formula over a chart's values (spec part 10): tokens, how they read, and their value on a row.
// A token is { v: value key } | { op: "+" | "-" | "*" | "/" } | { p: "(" | ")" } | { n: "100" }.
import { translate as __ } from "@framework/ui/utils";

export const SIGN = { "+": "+", "-": "−", "*": "×", "/": "÷" };

export function text_of(tokens, names) {
	return tokens
		.map((t) => (t.v ? names[t.v] ?? "?" : t.op ? SIGN[t.op] : t.p || t.n))
		.join(" ")
		.replace(/\( /g, "(")
		.replace(/ \)/g, ")");
}

/** The tokens' value on a row of the values; null when it cannot be worked out (÷ 0, a gap). */
export function evaluate(tokens, row) {
	let k = 0;
	const peek = () => tokens[k];
	function atom() {
		const t = tokens[k++];
		if (!t) throw new Error("end");
		if (t.p === "(") {
			const x = expr();
			if (tokens[k++]?.p !== ")") throw new Error("bracket");
			return x;
		}
		if (t.op === "-") return -atom();
		if (t.v) return Number(row[t.v]);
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

/** Why the tokens are not a formula, in words; "" when they are. */
export function problem(tokens) {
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

/** Plain text to tokens, by the values' names (idea B); unknown words are reported. */
export function parse_text(text, names) {
	const by_name = Object.entries(names).sort((a, b) => b[1].length - a[1].length);
	const tokens = [];
	let s = text.trim();
	while (s) {
		s = s.replace(/^\s+/, "");
		if (!s) break;
		let m;
		if ((m = s.match(/^[+\-*/×÷−]/))) {
			tokens.push({ op: { "×": "*", "÷": "/", "−": "-" }[m[0]] || m[0] });
		} else if ((m = s.match(/^[()]/))) tokens.push({ p: m[0] });
		else if ((m = s.match(/^\d+(\.\d+)?/))) tokens.push({ n: m[0] });
		else {
			const hit = by_name.find(([, n]) => s.toLowerCase().startsWith(n.toLowerCase()));
			if (!hit) {
				const word = s.match(/^[^\s+\-*/()×÷−]+/)?.[0] || s[0];
				return { tokens, error: __('No value named "{0}"', [word]) };
			}
			tokens.push({ v: hit[0] });
			s = s.slice(hit[1].length);
			continue;
		}
		s = s.slice(m[0].length);
	}
	return { tokens, error: "" };
}
