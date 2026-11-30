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
