// A Number that needs a period to work out (choice 42 A): one figure, such as growth over the last
// three months compounded, read from each month's value and the one some months before. The spec
// holds it as it did: the step groups by its date's grain, and a formula names a value N periods
// before (`year_before` "beside", `year_back` N). The panel says the span on the formula ("over 3
// months") and its list changes it; the date's grain is no Group By item, and "3 months before,
// beside it" is no Filters item: the value says it.

import { SPEC_UNITS } from "./state.js";
import { token_before } from "./year_before.js";

const ID = (s, a = []) => String(s).replace(/\{(\d+)\}/g, (_, k) => a[k] ?? "");

// the spans a value's list offers, by grain; the one it holds now is added when it is none of them
export const SPANS = {
	hour: [6, 12, 24],
	day: [7, 30, 90],
	week: [4, 13, 26],
	month: [3, 6, 12],
	quarter: [2, 4, 8],
	year: [2, 3, 5],
};

const OVER = {
	hour: "over {0} hours",
	day: "over {0} days",
	week: "over {0} weeks",
	month: "over {0} months",
	quarter: "over {0} quarters",
	year: "over {0} years",
};
const OVER_ONE = {
	hour: "over an hour",
	day: "over a day",
	week: "over a week",
	month: "over a month",
	quarter: "over a quarter",
	year: "over a year",
};

/** How far back a formula reads, in the step's periods: N, null for a year, undefined when it
 * reads nothing before; false when its tokens read more than one span. */
function back_of(n, year_back) {
	let back;
	for (const t of n.tokens || []) {
		const b = token_before(t.v);
		if (!b) continue;
		const own = b.back === undefined ? year_back || null : b.back;
		if (back !== undefined && back !== own) return false;
		back = own;
	}
	return back;
}

/** The span of a Number that needs a period: `{ n, grain, ids }`, `n` the periods (null for a
 * year), `ids` the formulas that read it; null for any other step. Only a Number whose one
 * grouping is its date by a grain, beside the same values N periods before. */
export function number_span(step, chart_type) {
	if (chart_type !== "Number" || !step || step.year_before !== "beside") return null;
	if (step.group.length !== 1 || !step.group[0].interval) return null;
	const grain = SPEC_UNITS[step.group[0].interval];
	if (!grain) return null;
	let n;
	const ids = [];
	for (const x of step.numbers) {
		if (x.kind !== "formula" || x.show_as) continue;
		const back = back_of(x, step.year_back);
		if (back === undefined) continue;
		if (back === false || (ids.length && back !== n)) return null;
		n = back;
		ids.push(x.id);
	}
	return ids.length ? { n, grain, ids } : null;
}

/** "over 3 months", "over a year". */
export function span_words({ n, grain }, __ = ID) {
	if (!n) return __("over a year");
	if (n === 1) return __(OVER_ONE[grain]);
	return __(OVER[grain], [n]);
}

/** The spans a value's list offers: its grain's, and the one it holds. */
export function spans_of({ n, grain }) {
	const all = [...(SPANS[grain] || [])];
	if (n && !all.includes(n)) all.push(n);
	return all.sort((a, b) => a - b);
}

/** The periods a step's own period holds, when it is the last N of the step's grain ("Last 12
 * months"): a span reads a value as far before its last, so it must be fewer. Null when the period
 * says no count of the grain. */
export function span_most(step, grain) {
	const r = step?.range;
	return r?.last && r.unit === grain ? r.last : null;
}

/** The step's numbers and its `year_back` read over `to` periods: each formula's tokens N periods
 * before read `to`, and a compounding's root ("^ (1 / N)") follows, so "growth over 3 months,
 * compounded" becomes the same growth over `to`. Changes `step` in place. */
export function set_span(step, to) {
	const from = number_span(step, "Number");
	if (!from || !to || to === from.n) return;
	const old = from.n;
	step.year_back = to;
	step.numbers = step.numbers.map((x) => {
		if (!from.ids.includes(x.id)) return x;
		const tokens = (x.tokens || []).map((t) => {
			const b = token_before(t.v);
			// a token with no N follows the step's
			if (!b || b.back === undefined) return t;
			return { ...t, v: `${b.id}@before:${to}` };
		});
		// ^ ( 1 / N ): the N-th root, N the span it was read over
		for (let k = 0; k + 5 < tokens.length; k++) {
			const [pow, open, one, div, n, close] = tokens.slice(k, k + 6);
			if (
				pow.op === "^" &&
				open.p === "(" &&
				one.n === "1" &&
				div.op === "/" &&
				Number(n.n) === old &&
				close.p === ")"
			)
				tokens[k + 4] = { ...n, n: String(to) };
		}
		return {
			...x,
			tokens,
			...(x.label ? { label: span_named(x.label, old, to, from.grain) } : {}),
		};
	});
}

/** A value's name that says its span ("3-Month Growth", "growth over 3 months") says the new one;
 * a name that does not is the person's as it is. */
export function span_named(label, from, to, grain) {
	if (!from || !to) return label;
	const said = new RegExp(`\\b${from}(-| )(${grain}s?)\\b`, "gi");
	return label.replace(said, (_, sep, word) => {
		if (sep === "-") return `${to}-${word}`;
		const one = word.replace(/s$/i, "");
		return `${to} ${to === 1 ? one : `${one}s`}`;
	});
}
