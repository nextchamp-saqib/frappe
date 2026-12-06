// A Metric stores the spec's metric (`spec.parse_stored_metric`); the metric page edits it as its
// fields, in Explore's words ("Sum", "Currency"), and this is the one place the two meet. A
// formula is typed with Metric names, `{Net Sales} / {Orders}`, and stored as a chart's formula
// is, with its parts: `{net_sales} / {orders}`, each part a saved Metric by its key.
import { key_of, SPEC_AGGREGATES } from "../explore/state.js";

const FORMULA_REF = /\{([^{}]+)\}/g;
const AGGREGATE_WORDS = Object.fromEntries(
	Object.entries(SPEC_AGGREGATES).map(([word, aggregate]) => [aggregate, word])
);
const capital = (t) => t.charAt(0).toUpperCase() + t.slice(1);

/** The page's fields of a stored spec. */
export function metric_fields(spec) {
	const s = spec || {};
	const out = {
		format: capital(s.format || "number"),
		decimals: s.precision === undefined || s.precision === null ? "" : String(s.precision),
		good_direction: s.good_direction ? capital(s.good_direction) : null,
	};
	if (s.formula !== undefined) {
		const names = Object.fromEntries((s.parts || []).map((p) => [p.key, p.metric]));
		return {
			...out,
			type: "Formula",
			formula: String(s.formula).replace(FORMULA_REF, (_, k) => `{${names[k] ?? k}}`),
		};
	}
	return {
		...out,
		type: "Aggregate",
		document_type: s.doctype || null,
		dataset: s.dataset || null,
		parent_doctype: s.parent_doctype || null,
		aggregate: AGGREGATE_WORDS[s.aggregate] || "Count",
		field: s.field || null,
		date_field: s.date_field || null,
		filters: (s.filters || []).map((f) => (Array.isArray(f) ? [...f] : f)),
		currency: s.currency || null,
		// a balance (`over_time: to_date`) is made by the API: the page keeps it, read only
		over_time: s.over_time || null,
	};
}

/** The spec a Metric stores of the page's fields. A formula's parts keep the keys they have in
 * `before` (the spec as stored), so a part renamed since keeps the key its answers carry. */
export function metric_spec(d, before = null) {
	// a Dataset's metric, or a balance, is a spec of the version that knows the key
	const out = { version: d.type !== "Formula" && (d.dataset || d.over_time) ? 2 : 1 };
	if (d.type === "Formula") {
		const kept = Object.fromEntries((before?.parts || []).map((p) => [p.metric, p.key]));
		const taken = new Set();
		const keys = {};
		const text = String(d.formula || "");
		for (const [, ref] of text.matchAll(FORMULA_REF)) {
			if (keys[ref]) continue;
			let key = kept[ref] && !taken.has(kept[ref]) ? kept[ref] : key_of(ref);
			for (let n = 2; taken.has(key); n++) key = `${key_of(ref).slice(0, 60)}_${n}`;
			taken.add(key);
			keys[ref] = key;
		}
		out.formula = text.replace(FORMULA_REF, (_, ref) => `{${keys[ref]}}`);
		out.parts = Object.entries(keys).map(([metric, key]) => ({ metric, key }));
	} else {
		const aggregate = SPEC_AGGREGATES[d.aggregate || "Count"] || "count";
		if (d.dataset) out.dataset = d.dataset;
		else out.doctype = d.document_type || null;
		if (d.parent_doctype) out.parent_doctype = d.parent_doctype;
		out.aggregate = aggregate;
		if (aggregate !== "count" && d.field) out.field = d.field;
		const filters = typeof d.filters === "string" ? JSON.parse(d.filters || "[]") : d.filters;
		if (filters?.length) out.filters = filters.map((f) => (Array.isArray(f) ? [...f] : f));
		if (d.date_field) out.date_field = d.date_field;
		if (d.over_time) out.over_time = d.over_time;
		if (d.currency) out.currency = d.currency;
	}
	const format = d.currency ? "currency" : String(d.format || "Number").toLowerCase();
	if (format !== "number") out.format = format;
	if (d.decimals !== undefined && d.decimals !== null && d.decimals !== "")
		out.precision = Number(d.decimals);
	if (d.good_direction) out.good_direction = String(d.good_direction).toLowerCase();
	return out;
}

/** The page's fields as a metric a spec holds inline (what Save would store, named `label`): an
 * aggregate, or a formula over the saved Metrics it names. */
export function metric_inline(d, label) {
	label = String(label || "").replace(/[{}]/g, "") || "Value";
	const metric = metric_spec(d);
	delete metric.version;
	return { key: key_of(label), label, ...metric };
}
