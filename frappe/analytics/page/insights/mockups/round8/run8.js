// What the eighth round's mockups compute (ticket 229), kept apart from Vue so the node tests can
// read it: rows ordered by one column or two, the first or last few with the rest as one row
// "Others", rows kept by a condition on a value, and a growth over a few months compounded.

/** Rows ordered by each of `orders` in turn ([{ key, desc }]): a tie on the first goes to the next. */
export function order_rows(rows, orders) {
	const cmp = (a, b) => {
		for (const { key, desc } of orders) {
			const x = a[key];
			const y = b[key];
			if (x === y) continue;
			const d =
				typeof x === "number" && typeof y === "number"
					? x - y
					: String(x).localeCompare(String(y));
			return desc ? -d : d;
		}
		return 0;
	};
	return [...rows].sort(cmp);
}

/**
 * The first `n` rows by `key`, largest first (`from: "top"`) or smallest first ("bottom"), and the
 * rest added up as one row, Others, when `others` is set and something is left. `n` null: all rows,
 * in that order.
 */
export function top_rows(
	rows,
	{ key, n = null, from = "top", others = false, label_key, sums = [] }
) {
	const sorted = order_rows(rows, [{ key, desc: from === "top" }]);
	if (!n || n >= sorted.length) return sorted;
	const kept = sorted.slice(0, n);
	if (!others) return kept;
	const rest = sorted.slice(n);
	const row = { [label_key]: `Others (${rest.length})`, others: true };
	for (const k of [key, ...sums]) row[k] = rest.reduce((s, r) => s + (r[k] || 0), 0);
	return [...kept, row];
}

const TESTS = {
	above: (v, x) => v > x,
	below: (v, x) => v < x,
	at_least: (v, x) => v >= x,
};
/** The rows whose `key` passes the condition: { key, op: "above" | "below" | "at_least", value }. */
export function keep_rows(rows, condition) {
	if (!condition) return rows;
	const t = TESTS[condition.op];
	return rows.filter((r) => t(r[condition.key], condition.value));
}

/**
 * The growth from the first to the last of `values`, compounded per step: the rate that, applied
 * each month, turns the first into the last. In percent to one decimal; none when the first is 0
 * or missing.
 */
export function compounded(values) {
	const first = values[0];
	const last = values[values.length - 1];
	const steps = values.length - 1;
	if (!first || first <= 0 || last == null || steps < 1) return null;
	return Math.round((Math.pow(last / first, 1 / steps) - 1) * 1000) / 10;
}

/** A whole number as the mockups write it: "4,82,300" in India's grouping, "482,300" elsewhere. */
export const fmt = (v, locale = "en-US") =>
	v == null ? "—" : Number(v).toLocaleString(locale, { maximumFractionDigits: 1 });
