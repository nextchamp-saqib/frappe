// What a dashboard's filters reach. Pure, so it is tested with `node --test`.

import { ANY_TIME } from "./periods.js";

/** A spec with what a run added to it (a dashboard's filter values, time range and interval), as a
 * spec of its own: what the rows behind a point and Open in Explore read. A filter the run skipped
 * for some metric is left out, as the run left it out; an interval reaches a chart that has one. */
export function spec_as_run(
	spec,
	{ filters = [], time_range = null, interval = null } = {},
	skipped = []
) {
	const out = JSON.parse(JSON.stringify(spec));
	const left_out = new Set(skipped.map((s) => JSON.stringify(s.filter)));
	const kept = filters.filter((f) => !left_out.has(JSON.stringify(f)));
	if (kept.length) out.filters = [...(out.filters || []), ...kept];
	if (
		time_range === ANY_TIME ||
		(time_range && left_out.has(JSON.stringify(["(date)", "range"])))
	) {
		if (time_range === ANY_TIME && out.time) delete out.time.range;
	} else if (time_range) out.time = { ...(out.time || {}), range: time_range };
	if (interval && out.time?.interval && !skipped.some((s) => s.interval))
		out.time.interval = interval;
	if (out.time && !Object.keys(out.time).length) delete out.time;
	return out;
}

// a filter as a dashboard keeps it, as `frappe.analytics.api.FILTER_KEYS` does; anything else is
// the editor's own state. `match` and `fields` make a filter on a record (spec-next part 9b).
const FILTER_KEYS = [
	"label",
	"fieldname",
	"fieldtype",
	"options",
	"default",
	"note",
	"applies_to",
	"match",
	"fields",
];
export function clean_filter(f) {
	return Object.fromEntries(
		FILTER_KEYS.filter((k) => f[k] !== undefined && f[k] !== null && f[k] !== "").map((k) => [
			k,
			f[k],
		])
	);
}

/**
 * The filters after the last card of `chart` leaves `items` (the items left): a filter no longer
 * names it, and a filter that reached only cards that are gone goes too. Returns the filters
 * kept and the labels of those that went.
 */
export function filters_after_removal(filters, items, chart) {
	if (!chart || items.some((i) => i.chart === chart)) return { filters, gone: [] };
	const charts_left = items.some((i) => i.item_type === "Chart" && i.chart);
	const kept = [];
	const gone = [];
	for (const f of filters) {
		const named = Array.isArray(f.applies_to) ? f.applies_to.filter((c) => c !== chart) : null;
		// a filter that named this chart and no other goes with it; one that named none stays
		const served_only_this = named && !named.length && f.applies_to.includes(chart);
		if (served_only_this || (!named && !charts_left)) gone.push(f.label || f.fieldname);
		else kept.push(named ? { ...f, applies_to: named } : f);
	}
	return { filters: kept, gone };
}

const OPS = {
	"=": "is",
	"!=": "is not",
	in: "is",
	"not in": "is not",
	">": "more than",
	">=": "at least",
	"<": "less than",
	"<=": "at most",
	like: "contains",
	"not like": "does not contain",
	is: "is",
	between: "between",
	timespan: "",
};

/** A chart's own filters as a card's subtitle says them: "Territory is South India",
 * "Creation last month". `label_of` names a field. */
export function describe_filters(
	filters,
	{ __ = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]), label_of = (f) => f } = {}
) {
	const out = [];
	for (const f of filters || []) {
		// any of several conditions: each said, joined by "or"
		if (f && !Array.isArray(f) && Array.isArray(f.any)) {
			const parts = describe_filters(f.any, { __, label_of });
			if (parts.length) out.push(parts.join(` ${__("or")} `));
			continue;
		}
		if (!Array.isArray(f) || f.length < 3) continue;
		const [field, op, value] = f;
		const label = label_of(field);
		const words = OPS[op] ?? op;
		let v = value;
		// a document's status in words, as Desk's list says it
		const DOCSTATUS = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };
		if (field === "docstatus") {
			const words_of = (x) => __(DOCSTATUS[x] ?? String(x));
			v = Array.isArray(value) ? value.map(words_of).join(", ") : words_of(value);
		} else if (op === "between" && Array.isArray(value)) v = __("{0} to {1}", value);
		else if (Array.isArray(value))
			v = value.slice(0, 2).join(", ") + (value.length > 2 ? ` +${value.length - 2}` : "");
		else if (op === "is") v = value === "set" ? __("set") : __("not set");
		else if (op === "timespan") v = __(String(value).replace(/^./, (c) => c.toUpperCase()));
		out.push([label, words && __(words), v].filter(Boolean).join(" "));
	}
	return out;
}
