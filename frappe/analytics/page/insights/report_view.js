// Open in Report View: Desk's Report View of the rows a result counts, with the same filters, or
// why it cannot show them. The engine says which rows each value counts (`drill[<metric key>]`,
// the time range already a plain date filter); a raw list says it with `list_view`.

const DESK_OPERATORS = { between: "Between", timespan: "Timespan" };

/**
 * The rows a result counts, as one DocType and Desk's list filters `[field, op, value]`, or
 * `{reason}` when Desk's list cannot show those rows:
 * - `condition`: a filter on a linked record's field or on a derived value;
 * - `several`: the values count different rows (each with its own filters);
 * - `child`: the rows are a child table's, which has no list of its own;
 * - `none`: the result is not read from one DocType's rows (a result of a result, or none yet).
 */
export function rows_counted({ rows = null, result = null } = {}) {
	let target;
	if (rows) {
		const lv = rows.list_view;
		if (!lv) return { reason: rows.doctype ? "condition" : "none" };
		target = { doctype: lv.doctype, filters: lv.filters.map(([, f, op, v]) => [f, op, v]) };
	} else {
		const drills = Object.values(result?.drill || {});
		if (!drills.length) return { reason: "none" };
		const key = (d) => JSON.stringify([d.doctype, d.filters, d.derived_filters || []]);
		if (drills.some((d) => key(d) !== key(drills[0]))) return { reason: "several" };
		const [d] = drills;
		if (d.derived_filters?.length) return { reason: "condition" };
		target = { doctype: d.doctype, filters: d.filters };
	}
	if (target.filters.some(([field]) => field === "parenttype")) return { reason: "child" };
	if (target.filters.some(([field]) => String(field).includes(".")))
		return { reason: "condition" };
	return target;
}

/** Desk's Report View of `doctype` with exactly `filters`: Desk's list reads them from the
 * address, `field=value` for "=", `field=["op", value]` for another operator, and
 * `field=[["op", value], …]` for several on one field. With none, the list's own last filters are
 * cleared, or it would show other rows. */
export function report_view_href(doctype, filters) {
	const by_field = new Map();
	for (const [field, op, value] of filters) {
		const condition = DESK_OPERATORS[String(op).toLowerCase()] || op;
		if (!by_field.has(field)) by_field.set(field, []);
		by_field.get(field).push([condition, value]);
	}
	const params = new URLSearchParams();
	for (const [field, conditions] of by_field) {
		if (conditions.length > 1) params.set(field, JSON.stringify(conditions));
		else {
			const [[condition, value]] = conditions;
			// a plain value that looks like a list would be read as one
			const plain = condition === "=" && !/^\[.*\]$/.test(String(value));
			params.set(field, plain ? String(value) : JSON.stringify([condition, value]));
		}
	}
	if (!by_field.size) params.set("reset_filters", "1");
	return `/desk/List/${encodeURIComponent(doctype)}/Report?${params.toString()}`;
}
