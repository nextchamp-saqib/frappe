// The fields a step's saved filters and groups name that its fields do not list (critic 6 #6): one
// Desk keeps out of reports (Stock Ledger Entry's Is Cancelled), or one the reader may not read (a
// field of a higher permission level, a DocType they may only select). They are asked of the
// server by name (`get_field_labels`), so the item says the field by its label and is never "Not
// a field of … any more" while it is one; one the reader may not read is shown, not changed. The
// page's ref of them: use_named_fields.js.

/** The names of `names` to ask for: those `fields` does not list, once the fields have loaded. */
export function unlisted(names, fields, known = new Map()) {
	if (!fields?.length) return [];
	// a linked record's field the step keeps from a pick is asked too: the pick may be one the
	// reader cannot read (critic 7 #2)
	const listed = new Set(fields.filter((f) => !f.kept).map((f) => f.fieldname));
	return [...new Set(names)].filter(
		(n) => n && n !== "docstatus" && !listed.has(n) && !known.has(n)
	);
}

/**
 * How a saved item reads its field: `{ field }` when it is listed or named (`refused` when the
 * reader may not use it so: read it, or with `filter`, filter by it, as the engine answers), `{
 * waiting }` while the fields load or it is being asked, `{ gone }` once it is known to be no
 * field. `named` is null where nothing is asked (a step's result).
 */
export function field_state(name, fields, named, { filter = false } = {}) {
	const listed = (fields || []).find((f) => f.fieldname === name);
	// a kept pick (`unlisted`) reads as the server answers it, once it has
	if (listed && !(listed.kept && named?.get(name)))
		return listed.filter_only && !filter
			? { field: listed, refused: true }
			: { field: listed };
	if (!named) return { gone: true };
	if (!fields?.length || !named.has(name) || named.get(name) === undefined)
		return { waiting: true };
	const field = named.get(name);
	if (!field) return { gone: true };
	return { field, refused: !(filter ? field.can_filter ?? field.can_read : field.can_read) };
}

/** What a step's names are asked of and cached by: a DocType, and a child table's through its
 * step's own parent (Sales Taxes and Charges read through Sales Invoice names its `parent` Sales
 * Invoice, not the table's first parent); a Dataset by its name. null for any other source. */
export function named_source(source) {
	// a Dataset's columns by their path through its Link columns (ticket 211)
	if (source?.type === "Dataset" && source.name)
		return { dataset: source.name, key: `Dataset\u0000${source.name}` };
	if (source?.type !== "DocType" || !source.name) return null;
	const parent_doctype = source.parent_doctype || null;
	return {
		doctype: source.name,
		parent_doctype,
		key: `${source.name}\u0000${parent_doctype || ""}`,
	};
}
