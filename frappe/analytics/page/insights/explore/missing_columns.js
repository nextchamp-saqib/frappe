// The columns a later step rests on that the result before it no longer gives: a column the engine
// added there (the currency of a sum over several currencies) goes when what made it goes, which
// the steps alone cannot foresee. Said in words rather than sent to the engine to fail.
import { orders_of } from "./state.js";

/** The names step uses (its groups, filters, values, columns and sort) that `fields` lacks.
 * `values` are the names (labels and keys) of the step's own values, which its sort may name. */
export function missing_columns(step, fields, values = []) {
	const have = new Set((fields || []).map((f) => f.fieldname));
	have.add("docstatus");
	const used = [
		...(step.group || []).map((g) => g.field),
		...(step.filters || []).map((f) => f[0]),
		...(step.numbers || []).flatMap((n) => [n.field, ...(n.parts || []).map((p) => p.field)]),
		...(step.columns || []),
		...orders_of(step.sort).map((o) => o.by),
	];
	const out = [];
	for (const name of used)
		if (name && !have.has(name) && !out.includes(name) && !is_own_value(step, name, values))
			out.push(name);
	return out;
}

// a sort on one of the step's own values names that value, not a column of its source
function is_own_value(step, name, values) {
	return orders_of(step.sort).some((o) => o.by === name) && values.includes(name);
}

/** A column's name in words when its label is gone with it: "company_default_currency" reads
 * "Company Default Currency". */
export function column_words(name) {
	return String(name)
		.split(".")
		.pop()
		.split("_")
		.filter(Boolean)
		.map((w) => w.charAt(0).toUpperCase() + w.slice(1))
		.join(" ");
}
