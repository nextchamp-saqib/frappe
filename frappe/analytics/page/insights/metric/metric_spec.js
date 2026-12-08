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
	if (narrows(s)) {
		// a variant of a Metric, or a share of one: kept as it was made in Explore, said in words
		// on the page (`metric_words`); its parts are the Metrics it names
		const names = Object.fromEntries((s.parts || []).map((p) => [p.key, p.metric]));
		return {
			...out,
			type: s.metric !== undefined ? "Variant" : "Formula",
			narrowed: JSON.parse(JSON.stringify(s)),
			formula:
				s.metric !== undefined
					? `{${s.metric}}`
					: String(s.formula).replace(FORMULA_REF, (_, k) => `{${names[k] ?? k}}`),
		};
	}
	const span = open_span(s);
	if (span) {
		// open at each period's end: the page shows the first balance, ended by the second's date
		const [start, end] = span;
		return {
			...metric_fields({ ...s, ...start, formula: undefined, parts: undefined }),
			end_date_field: end.date_field || null,
		};
	}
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
		// in one currency (tickets 210, 212): which, and where each row's rate comes from: a
		// Dataset by its name, a DocType (Currency Exchange) as `rates_value` says it
		convert_to: s.convert?.to || null,
		convert_rates: s.convert ? rates_value(s.convert.rates) : null,
		// how each period reads: absent, what happened in it; `to_date`, everything up to its end;
		// `snapshot`, the level of its last `grain` with rows (ticket 223)
		over_time: s.over_time || null,
		grain: s.grain || null,
		end_date_field: null,
	};
}

/** Whether a stored spec is kept as Explore made it and said in words: a variant (`metric` and
 * `filters`), a formula with filters of its own or on a part (a share), or one that reads a part
 * some periods before (ticket 220, C2), which the page's typed formula cannot say. */
export function narrows(s) {
	if (!s) return false;
	if (s.metric !== undefined) return true;
	return (
		s.formula !== undefined &&
		(Boolean(s.filters?.length) || (s.parts || []).some((p) => p.filters?.length || p.offset))
	);
}

/** What a kept spec (`narrows`) is: "variant", "share" (`{part} / {whole}` of one Metric whose part
 * alone is narrowed, as `api.share_of` reads it) or "formula". */
export function narrowed_kind(s) {
	if (!s) return null;
	if (s.metric !== undefined) return "variant";
	const [part, whole, ...rest] = s.parts || [];
	const share =
		part &&
		whole &&
		!rest.length &&
		part.metric &&
		part.metric === whole.metric &&
		part.filters?.length &&
		!whole.filters?.length &&
		!part.offset &&
		!whole.offset &&
		String(s.formula).replace(/ /g, "") === `{${part.key}}/{${whole.key}}`;
	return share ? "share" : "formula";
}

/** The two balances of a metric open at each period's end, `{started} - {ended}` of one source,
 * or null: the server's `api.open_span`. */
export function open_span(s) {
	const parts = s?.parts;
	if (s?.formula === undefined || !Array.isArray(parts) || parts.length !== 2) return null;
	if (!parts.every((p) => p && p.metric === undefined && p.over_time === "to_date")) return null;
	if (String(s.formula).replace(/ /g, "") !== `{${parts[0].key}}-{${parts[1].key}}`) return null;
	return parts;
}

/** The spec a Metric stores of the page's fields. A formula's parts keep the keys they have in
 * `before` (the spec as stored), so a part renamed since keeps the key its answers carry. */
export function metric_spec(d, before = null) {
	if (d.narrowed) {
		const kept = JSON.parse(JSON.stringify(d.narrowed));
		// a variant reads as its base does; a share says its own format
		if (kept.metric !== undefined) return { ...kept, version: 3 };
		for (const k of ["format", "precision", "good_direction"]) delete kept[k];
		const format = String(d.format || "Number").toLowerCase();
		if (format !== "number") kept.format = format;
		if (d.decimals !== undefined && d.decimals !== null && d.decimals !== "")
			kept.precision = Number(d.decimals);
		if (d.good_direction) kept.good_direction = String(d.good_direction).toLowerCase();
		return { ...kept, version: 3 };
	}
	// a Dataset's metric, or a balance, is a spec of the version that knows the key
	const out = { version: d.type !== "Formula" && (d.dataset || d.over_time) ? 2 : 1 };
	if (d.type !== "Formula" && d.end_date_field) {
		// open at each period's end: what started so far less what ended so far, each a balance of
		// the same rows by its own date
		const part = (key, date_field) => {
			const p = metric_spec({
				...d,
				end_date_field: null,
				date_field,
				over_time: "to_date",
			});
			for (const k of ["version", "format", "precision", "good_direction"]) delete p[k];
			return { key, label: key === "started" ? "Started" : "Ended", ...p };
		};
		out.formula = "{started} - {ended}";
		out.parts = [part("started", d.date_field), part("ended", d.end_date_field)];
	} else if (d.type === "Formula") {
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
		if (d.over_time === "snapshot") out.grain = d.grain || "month";
		if (d.currency) out.currency = d.currency;
		if (converts(d, aggregate)) {
			out.convert = { to: d.convert_to, rates: rates_of(d.convert_rates) };
			// a conversion is a key of version 2, on a DocType too (ticket 212)
			out.version = 2;
		}
	}
	const format = d.currency ? "currency" : String(d.format || "Number").toLowerCase();
	if (format !== "number") out.format = format;
	if (d.decimals !== undefined && d.decimals !== null && d.decimals !== "")
		out.precision = Number(d.decimals);
	if (d.good_direction) out.good_direction = String(d.good_direction).toLowerCase();
	// a level by its grain is a key of version 4
	if (out.over_time === "snapshot") out.version = 4;
	return out;
}

const DOCTYPE_RATES = "doctype:";
/** Where rates come from, as the page's one field holds it: a Dataset's name, or `doctype:` and
 * the DocType's (Currency Exchange). */
export function rates_value(rates) {
	if (!rates) return null;
	return rates.doctype ? `${DOCTYPE_RATES}${rates.doctype}` : rates.dataset || null;
}
export function rates_of(value) {
	return String(value).startsWith(DOCTYPE_RATES)
		? { doctype: String(value).slice(DOCTYPE_RATES.length) }
		: { dataset: value };
}

/** Whether the page's fields read an amount in one currency: a sum, an average, a lowest or a
 * highest of a DocType's or a Dataset's value with a date, a currency and its rates named. */
export function converts(d, aggregate = SPEC_AGGREGATES[d.aggregate || "Count"]) {
	return Boolean(
		(d.dataset || d.document_type) &&
			d.field &&
			d.date_field &&
			d.convert_to &&
			d.convert_rates &&
			["sum", "avg", "min", "max"].includes(aggregate)
	);
}

/** The page's fields as a metric a spec holds inline (what Save would store, named `label`): an
 * aggregate, or a formula over the saved Metrics it names. */
export function metric_inline(d, label) {
	label = String(label || "").replace(/[{}]/g, "") || "Value";
	const metric = metric_spec(d);
	delete metric.version;
	return { key: key_of(label), label, ...metric };
}

/** A Metric's row in the list (ticket 231), one rule for every kind: `how` it counts (its way, or
 * "Formula", "Share", "Variant"), and what it `reads`: its DocType, its Dataset, or the Metrics it
 * is made of. `ways`: the list's words for each aggregate; `doctype`: the row's document_type. */
export function list_words(
	spec,
	doctype,
	ways,
	__ = (t, a = []) => t.replace(/\{(\d+)\}/g, (_, i) => a[i])
) {
	const s = spec || {};
	const metrics = (names) => {
		const own = [...new Set(names.filter(Boolean))];
		return own.length === 1 ? __("Metric {0}", [own[0]]) : __("Metrics {0}", [own.join(", ")]);
	};
	if (s.metric !== undefined) return { how: __("Variant"), reads: metrics([s.metric]) };
	if (s.formula !== undefined && !open_span(s)) {
		const kind = narrowed_kind(s) === "share" ? __("Share") : __("Formula");
		return { how: kind, reads: metrics((s.parts || []).map((p) => p.metric)) };
	}
	const f = metric_fields(s);
	return {
		how: ways[f.aggregate] || "",
		reads: doctype ? __(doctype) : f.dataset ? __("Dataset {0}", [f.dataset]) : "",
	};
}
