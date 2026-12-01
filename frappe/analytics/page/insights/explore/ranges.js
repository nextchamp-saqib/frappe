// A number grouped in steps of a size, and a Check by Yes and No, both kept as the spec's group in
// ranges (`ranges_column`), and told apart again when a chart is reopened, so the item says what
// the person picked: "by 50,000", "Yes and No".

import { cell_text } from "../builder_shell/result_format.js";

const fill = (t, a = []) => String(t).replace(/\{(\d+)\}/g, (_, i) => a[i] ?? "");
// the spec takes at most 20 ranges: the steps and the one "and more" after them
export const MAX_STEPS = 19;
// with no end given, this many steps, then the rest
const STEPS_WITHOUT_END = 10;

const number = (v) => (v === "" || v === null || v === undefined ? null : Number(v));
const words = (n) => Number(n).toLocaleString();

/** A step's ends as the site writes numbers ("5,00,000" on an Indian site), whole numbers whole. */
export const site_number = (host) => (n) =>
	cell_text(
		Number(n),
		{ type: Number.isInteger(Number(n)) ? "count" : "number" },
		{},
		host?.locale,
		host?.number_formats
	);

/** How many steps of `size` from `from` reach `to` (ten when `to` is empty). */
export function step_count({ size, from = 0, to = "" }) {
	const s = number(size);
	const a = number(from) ?? 0;
	const b = number(to);
	if (!s || s <= 0) return 0;
	return b === null ? STEPS_WITHOUT_END : Math.ceil((b - a) / s);
}

/** Why steps cannot be made of these, in words; empty when they can. */
export function steps_problem({ size, from = 0, to = "" }, __ = fill) {
	const s = number(size);
	if (s === null || Number.isNaN(s) || s <= 0)
		return __("Type the size of a step: a number above 0");
	if (Number.isNaN(number(from) ?? 0)) return __("From: type a number");
	const b = number(to);
	if (b !== null && (Number.isNaN(b) || b <= (number(from) ?? 0)))
		return __("To: type a number above where the steps start");
	if (step_count({ size, from, to }) > MAX_STEPS)
		return __("That makes more than {0} steps: make each larger", [MAX_STEPS]);
	return "";
}

/** The ranges of steps of `size` from `from`, as `ranges_column` takes them: each "0–50,000",
 * both ends in it (a value on an end falls in the first), then "5,00,000 and more". */
export function steps_ranges({ size, from = 0, to = "" }, __ = fill, num = words) {
	const s = number(size);
	const a = number(from) ?? 0;
	const n = step_count({ size, from, to });
	const out = [];
	for (let k = 0; k < n; k++) {
		const lo = a + k * s;
		const hi = lo + s;
		out.push([lo, hi, `${num(lo)}–${num(hi)}`]);
	}
	const end = a + n * s;
	out.push([end, "", __("{0} and more", [num(end)])]);
	return out;
}

/** Three ranges over a field's own values, from its lowest and highest (critic 6 #20): from 0 in
 * a round step, the last open, with what is below 0 first when there is any. Null when the values
 * give no spread. */
export function proposed_ranges(lo, hi) {
	const a = number(lo);
	const b = number(hi);
	if (a === null || b === null || !(b > a) || b <= 0) return null;
	const from = Math.max(a, 0);
	// from a round number at or below the lowest value, so values far from 0 are not all in one
	const start = (s) => Number((Math.floor(from / s) * s).toPrecision(12));
	let s = round_up((b - from) / 3);
	// the open range holds the highest values: a step rounded up can start it above them
	if (start(s) + 2 * s >= b) s = round_down((b - from) / 3);
	const base = start(s);
	const out = a < 0 ? [["", 0]] : [];
	return [...out, [base, base + s], [base + s, base + 2 * s], [base + 2 * s, ""]];
}
// the round number at or above x: 1, 2, 2.5 or 5 times a power of ten; a whole number below ten
function round_up(x) {
	if (x >= 1 && x <= 10) return Math.ceil(x);
	const p = 10 ** Math.floor(Math.log10(x));
	const m = [1, 2, 2.5, 5, 10].find((c) => x / p <= c);
	return Number((m * p).toPrecision(12));
}
// the round number at or below x, as round_up's
function round_down(x) {
	if (x >= 1 && x <= 10) return Math.floor(x);
	const p = 10 ** Math.floor(Math.log10(x));
	const m = [10, 5, 2.5, 2, 1].find((c) => x / p >= c);
	return Number((m * p).toPrecision(12));
}

/** The first two of `ranges` ([from, to, …], an empty end open) that share more than an end, as
 * their places [i, j]; null when none do. A value in two ranges is counted in the first only
 * (`terms.range_case`), so the second's group would be short with no word; ranges that only touch,
 * as steps do ("0–50,000", "50,000–1,00,000"), give the shared end to the first. */
export function ranges_overlap(ranges) {
	const ends = ranges.map(([from, to]) => [number(from) ?? -Infinity, number(to) ?? Infinity]);
	for (let i = 0; i < ends.length; i++)
		for (let j = i + 1; j < ends.length; j++) {
			const [a, b] = ends[i];
			const [c, d] = ends[j];
			const lo = Math.max(a, c);
			const hi = Math.min(b, d);
			// both ends are in a range: a one-number range on another's end is in both too
			if (lo < hi || (lo === hi && (a === b || c === d))) return [i, j];
		}
	return null;
}

export const yes_no_ranges = (__ = fill) => [
	[0, 0, __("No")],
	[1, 1, __("Yes")],
];

/** What a group's ranges were made as: `{kind: "steps", size, from, to}`, `{kind: "yes_no"}`, or
 * `{kind: "ranges"}` (typed one by one, or changed since). */
export function ranges_kind(ranges, __ = fill, num = words) {
	const same = (a, b) =>
		a.length === b.length &&
		a.every((r, k) => r.every((v, i) => String(v ?? "") === String(b[k][i] ?? "")));
	if (same(ranges, yes_no_ranges(__))) return { kind: "yes_no" };
	const first = ranges[0];
	if (ranges.length >= 2 && number(first?.[0]) !== null && number(first?.[1]) !== null) {
		const size = number(first[1]) - number(first[0]);
		const last = ranges[ranges.length - 1];
		const n = ranges.length - 1;
		const steps = {
			size,
			from: number(first[0]),
			to: n === STEPS_WITHOUT_END ? "" : number(first[0]) + n * size,
		};
		if (size > 0 && number(last[1]) === null && same(ranges, steps_ranges(steps, __, num)))
			return { kind: "steps", ...steps };
	}
	return { kind: "ranges" };
}
