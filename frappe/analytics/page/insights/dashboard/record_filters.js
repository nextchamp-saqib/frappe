// A dashboard filter on a record (spec-next part 9b): "Customer" reaches each card by the field its
// DocType links a Customer by, Sales Invoice's Customer, Payment Entry's Party when Party Type is
// Customer. The server resolves the map when the dashboard is saved (`resolve_record_filters`);
// the editor shows it first, offers the fields where two link or the link is dynamic, and stores
// the pick. Pure, so it is tested with `node --test`; a DocType's meta is passed in.

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

/** Whether a dashboard filter is on a record, not on a fieldname. */
export const is_record = (f) => f?.match === "record";

/** A chart's spec and its steps' specs: each holds metrics a filter on a record reaches (a list's
 * rows hold none of their own). */
export const card_specs = (spec) =>
	spec ? [...(spec.source ? [] : [spec]), ...Object.values(spec.steps || {})] : [];

/** The DocTypes a filter on a record reaches in a chart, as `engine.spec_doctypes` reads them: its
 * metrics', a saved metric's (`metric_doctypes`, name -> its DocTypes), a list's own source, and
 * those of its steps, whose rows a metric on a step reads. */
export function card_doctypes(spec, metric_doctypes = {}) {
	if (!spec) return [];
	const out = new Set(spec.source?.doctype ? [spec.source.doctype] : []);
	for (const s of card_specs(spec))
		for (const m of s.metrics || [])
			for (const part of [m, ...(m.parts || [])]) {
				if (part.metric) for (const dt of metric_doctypes[part.metric] || []) out.add(dt);
				else if (part.doctype) out.add(part.doctype);
			}
	return [...out];
}

/** The Datasets a chart's metrics, its steps' and a list's own source read (a saved Metric's are
 * not known here). */
export function card_datasets(spec) {
	if (!spec) return [];
	const out = new Set(spec.source?.dataset ? [spec.source.dataset] : []);
	for (const s of card_specs(spec))
		for (const m of s.metrics || [])
			for (const part of [m, ...(m.parts || [])]) if (part.dataset) out.add(part.dataset);
	return [...out];
}

/** Whether a dashboard filter reaches a Dataset with these columns: by its own column (`columns`
 * names it, server-side), a path through one of its Links (`account.country`), or its fieldname. */
export function dataset_has(f, dataset, columns = []) {
	const own = (f.columns?.[dataset] || f.fieldname).split(".")[0];
	return columns.some((c) => c.fieldname === own);
}

/** The fields of a DocType that can hold a record of `target`: itself (`name`), its Links to
 * `target`, and its Dynamic Links, each with what it is said as. */
export function candidates(doctype, meta, target, __ = ID) {
	const out = [];
	if (doctype === target)
		out.push({
			key: "name",
			field: "name",
			label: __("The record itself"),
			short: __("The record itself"),
		});
	const by_name = Object.fromEntries((meta?.fields || []).map((df) => [df.fieldname, df]));
	for (const df of meta?.fields || []) {
		if (df.fieldtype === "Link" && df.options === target)
			out.push({
				key: df.fieldname,
				field: df.fieldname,
				label: __(df.label || df.fieldname),
				short: __(df.label || df.fieldname),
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
				// a list of cards names the field alone: its step says the type
				short: __(df.label || df.fieldname),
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
 * person picks) or `none` (nothing links). All but `pick` and `none` are the server's rule too
 * (`engine.linking_field`), so a card added without the editor is reached alike.
 */
export function resolve(doctype, meta, target, stored, __ = ID) {
	const all = candidates(doctype, meta, target, __);
	if (stored !== undefined && stored !== null) {
		const hit = all.find((c) => same(c.field, stored));
		if (hit) return { field: hit.field, how: "stored", candidates: all };
	}
	return { ...default_of(doctype, target, all), candidates: all };
}

/** What `resolve` takes with no pick: `{field, how}`, from a DocType's `candidates`. Where it
 * takes a field, the editor offers no "None": a pick of none would not hold. */
export function default_of(doctype, target, all) {
	if (doctype === target) return { field: "name", how: "own" };
	const links = all.filter((c) => !c.dynamic);
	if (links.length === 1) return { field: links[0].field, how: "one" };
	const named = links.find((c) => c.field === scrub(target));
	if (named) return { field: named.field, how: "named" };
	return { field: null, how: all.length ? "pick" : "none" };
}

/** The `fields` map a filter on `target` stores for `doctypes`: the person's picks and the named
 * Link of a tie; the server adds what it resolves alone. A pick on a DocType whose meta is not read
 * is kept as it is: the server checks it. */
export function fields_to_store(doctypes, metas, target, stored = {}) {
	const out = {};
	for (const dt of [...new Set(doctypes)].sort()) {
		if (!metas[dt]) {
			if (stored?.[dt] != null) out[dt] = stored[dt];
			continue;
		}
		const r = resolve(dt, metas[dt], target, stored?.[dt]);
		if (r.field !== null && (r.how === "stored" || r.how === "named")) out[dt] = r.field;
	}
	return out;
}

/** The field of a map entry in words: "Customer", "Party, when Party Type is Customer"; with
 * `short`, the field alone ("Party"). */
export function field_said(r, __ = ID, { short = false } = {}) {
	if (!r.field) return "";
	const c = r.candidates.find((x) => same(x.field, r.field));
	return (short ? c?.short : c?.label) || "";
}
