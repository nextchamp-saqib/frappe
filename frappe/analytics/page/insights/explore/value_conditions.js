// A condition on a value (choice 41 B): "Keep only the customers whose Revenue is above 1,00,000".
// The spec holds it as it did: a filter on the value's column in the step after the grouped one,
// which only filters its result (`filter_result`, `filter_step_spec`). The panel says it on the
// value ("> 1,00,000"), not in the Filters list. A step whose filters are joined by "or" keeps
// them all in its own Filters: a value's row cannot say how its condition joins the others.

import { filter_of } from "../builder_shell/conditions.js";
import { filter_result, reads_groups } from "./state.js";

const ID = (s, a = []) => String(s).replace(/\{(\d+)\}/g, (_, k) => a[k] ?? "");

// a condition's operator as the value's row says it, short: "> 1,00,000"
const SIGNS = { ">": ">", "<": "<", ">=": "≥", "<=": "≤", "=": "=", "!=": "≠" };

/** The conditions on step i's values, by value key: `[{ f, k }]`, `k` the filter's place in the
 * step after it. Empty when no step after it only filters its result, or that step joins by "or". */
export function value_conditions(steps, i, keys) {
	const out = new Map();
	const next = steps?.[i + 1];
	if (!next || !reads_groups(steps, i + 1)) return out;
	const joins = next.joins || [];
	if (next.filters.some((_, k) => k && joins[k] === "or")) return out;
	const own = new Set(keys);
	next.filters.forEach((f, k) => {
		if (!own.has(f[0])) return;
		if (!out.has(f[0])) out.set(f[0], []);
		out.get(f[0]).push({ f, k });
	});
	return out;
}

/** The places of step i's filters that its values before say (`value_conditions` of step i - 1):
 * its Filters list leaves them out. */
export function said_on_values(steps, i, keys_before) {
	if (i < 1) return new Set();
	const held = value_conditions(steps, i - 1, keys_before);
	return new Set([...held.values()].flat().map(({ k }) => k));
}

/** Whether step i is drawn as nothing of its own: the last step, which only filters the result
 * before it, by conditions its values say, and was given no other section. */
export function hidden_step(steps, i, keys_before) {
	const step = steps?.[i];
	if (!step || i !== steps.length - 1 || !reads_groups(steps, i)) return false;
	if ((step.shows || []).some((kind) => kind !== "filters")) return false;
	return (
		step.filters.length > 0 &&
		said_on_values(steps, i, keys_before).size === step.filters.length
	);
}

/** A condition as the value's row says it: "> 1,00,000", "> ₹ 75,000", "1,000 to 5,000". `fmt`
 * writes a number as the site does; `money` is the value's one currency mark, when it has one. */
export function condition_sign(f, { fmt = String, __ = ID, money = "" } = {}) {
	const [, op, value] = f;
	const amount = (v) => (money ? `${money} ${fmt(v)}` : fmt(v));
	if (op === "between" && Array.isArray(value))
		return __("{0} to {1}", [amount(value[0]), amount(value[1])]);
	if (op === "is")
		return String(value).toLowerCase() === "set" ? __("is set") : __("is not set");
	return `${SIGNS[op] || op} ${amount(value)}`;
}

/** The one currency of a value's column in a result (`{ columns, rows }`), or null. A column says
 * it (`currency`, one of `currencies`), or each row does (`currency_field`, `currency_by`): one
 * only when every row's is the same. A value in each currency, or of several, has none to mark. */
export function one_currency_of(result, key) {
	const columns = result?.columns || [];
	const c = columns.find((x) => x.name === key);
	if (!c) return null;
	if (c.currency) return c.currency;
	if (c.currencies) return c.currencies.length === 1 ? c.currencies[0] : null;
	const at = (name) => columns.findIndex((x) => x.name === name);
	const cell = (row, name) => (Array.isArray(row) ? row[at(name)] : row?.[name]);
	let of = null;
	if (c.currency_field) of = (row) => cell(row, c.currency_field);
	else if (c.currency_by)
		of = (row) => c.currency_by.currencies?.[cell(row, c.currency_by.field)];
	if (!of) return null;
	const found = new Set((result.rows || []).map(of).filter(Boolean));
	return found.size === 1 ? [...found][0] : null;
}

/** Whether the value's own editor (above or below, an amount) holds a condition as it is. */
export const plain_condition = (f) => [">", "<"].includes(f?.[1]) && typeof f[2] === "number";

/** The steps with step i's value `key` kept by `filter` (a step's `[key, op, value]`), in place of
 * the condition at `k` of the step after it, or added when `k` is -1; `filter` null takes it away.
 * Returns `{ steps, at }`: `at` is the step whose result shows, null when it stays as it was. */
export function keep_only(steps, i, k, filter) {
	const next = steps[i + 1];
	if (k >= 0 && next) {
		const filters = [...next.filters];
		const joins = [...(next.joins || [])];
		if (filter) filters[k] = filter;
		else {
			filters.splice(k, 1);
			joins.splice(k, 1);
			if (joins.length) joins[0] = "and";
		}
		// the step that held only this condition goes with it
		if (
			!filters.length &&
			!next.group.length &&
			!next.numbers.length &&
			i + 1 === steps.length - 1
		)
			return { steps: steps.slice(0, i + 1), at: i };
		Object.assign(next, { filters, joins });
		return { steps, at: null };
	}
	if (!filter) return { steps, at: null };
	return filter_result(steps, filter);
}

/** The filter the value's editor makes: `{ op: "above" | "below", value }` on the value `key`. */
export function amount_filter(key, { op, value }) {
	return filter_of(key, "number", { op: op === "below" ? "<" : ">", value });
}
