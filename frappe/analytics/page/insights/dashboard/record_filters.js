// A dashboard filter on a record (spec-next part 9b): "Customer" reaches each card by the field its
// DocType links a Customer by, Sales Invoice's Customer, Payment Entry's Party when Party Type is
// Customer. The server resolves the map when the dashboard is saved (`resolve_record_filters`);
// the editor shows it first, offers the fields where two link or the link is dynamic, and stores
// the pick. Pure, so it is tested with `node --test`; a DocType's meta is passed in.

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

/** Whether a dashboard filter is on a record, not on a fieldname. */
export const is_record = (f) => f?.match === "record";

/** The DocTypes a filter on a record reaches in a chart, as `api.record_doctypes` reads them: its
 * metrics', a saved metric's (`metric_doctypes`, name -> DocType), or a list's own source. A metric
 * on a step reads the step's rows, which it skips. */
export function card_doctypes(spec, metric_doctypes = {}) {
	if (!spec) return [];
	if (spec.source) return spec.source.doctype ? [spec.source.doctype] : [];
	const out = new Set();
	for (const m of spec.metrics || [])
		for (const part of [m, ...(m.parts || [])]) {
			if (part.metric && metric_doctypes[part.metric]) out.add(metric_doctypes[part.metric]);
			else if (part.doctype && !part.step) out.add(part.doctype);
		}
	return [...out];
}

/** The fields of a DocType that can hold a record of `target`: itself (`name`), its Links to
 * `target`, and its Dynamic Links, each with what it is said as. */
export function candidates(doctype, meta, target, __ = ID) {
	const out = [];
	if (doctype === target)
		out.push({ key: "name", field: "name", label: __("The record itself") });
	const by_name = Object.fromEntries((meta?.fields || []).map((df) => [df.fieldname, df]));
	for (const df of meta?.fields || []) {
		if (df.fieldtype === "Link" && df.options === target)
			out.push({
				key: df.fieldname,
				field: df.fieldname,
				label: __(df.label || df.fieldname),
			});
		else if (df.fieldtype === "Dynamic Link" && by_name[df.options]) {
			const type = by_name[df.options];
			out.push({
				key: `${df.fieldname}:${df.options}`,
				field: { field: df.fieldname, type_field: df.options },
				label: __("{0}, when {1} is {2}", [
					__(df.label || df.fieldname),
					__(type.label || type.fieldname),
					__(target),
				]),
				dynamic: true,
			});
		}
	}
	return out;
}

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const scrub = (s) => String(s).toLowerCase().replace(/ /g, "_");

/**
 * How a filter on `target` reaches `doctype`: `{field, how, candidates}`, `field` as the map stores
 * it or null. `how` is `stored` (the person's pick, kept while it still links), `own` (the DocType
 * itself), `one` (its only Link), `named` (of two Links, the one named as the DocType is, which
 * the editor stores so the person sees it), `pick` (only a Dynamic Link or none named so: the
 * person picks) or `none` (nothing links). The first three are the server's rule.
 */
export function resolve(doctype, meta, target, stored, __ = ID) {
	const all = candidates(doctype, meta, target, __);
	if (stored !== undefined && stored !== null) {
		const hit = all.find((c) => same(c.field, stored));
		if (hit) return { field: hit.field, how: "stored", candidates: all };
	}
	if (doctype === target) return { field: "name", how: "own", candidates: all };
	const links = all.filter((c) => !c.dynamic);
	if (links.length === 1) return { field: links[0].field, how: "one", candidates: all };
	const named = links.find((c) => c.field === scrub(target));
	if (named) return { field: named.field, how: "named", candidates: all };
	return { field: null, how: all.length ? "pick" : "none", candidates: all };
}

/** The `fields` map a filter on `target` stores for `doctypes`: the person's picks and the named
 * Link of a tie; the server adds what it resolves alone. */
export function fields_to_store(doctypes, metas, target, stored = {}) {
	const out = {};
	for (const dt of [...new Set(doctypes)].sort()) {
		const r = resolve(dt, metas[dt], target, stored?.[dt]);
		if (r.field !== null && (r.how === "stored" || r.how === "named")) out[dt] = r.field;
	}
	return out;
}

/** The field of a map entry in words: "Customer", "Party, when Party Type is Customer". */
export function field_said(r, __ = ID) {
	if (!r.field) return "";
	return r.candidates.find((c) => same(c.field, r.field))?.label || "";
}

/** The filters a record's value puts on a DocType's rows through a map entry, as the engine's
 * `RecordFilter.filters_for` does: what Edit's preview sends, before Save resolves the map. */
export function filters_for(field, target, value) {
	if (!field) return null;
	if (typeof field === "string") return [[field, "=", value]];
	return [
		[field.field, "=", value],
		[field.type_field, "=", target],
	];
}
