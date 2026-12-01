// The fields a step's saved filters and groups name that its fields do not list (critic 6 #6): one
// Desk keeps out of reports (Stock Ledger Entry's Is Cancelled), or one the reader may not read (a
// field of a higher permission level, a DocType they may only select). They are asked of the
// server by name (`get_field_labels`), so the item says the field by its label and is never "Not
// a field of … any more" while it is one; one the reader may not read is shown, not changed. The
// page's ref of them: use_named_fields.js.

/** The names of `names` to ask for: those `fields` does not list, once the fields have loaded. */
export function unlisted(names, fields, known = new Map()) {
	if (!fields?.length) return [];
	const listed = new Set(fields.map((f) => f.fieldname));
	return [...new Set(names)].filter(
		(n) => n && n !== "docstatus" && !listed.has(n) && !known.has(n)
	);
}

/**
 * How a saved item reads its field: `{ field }` when it is listed or named (`refused` when the
 * reader may not read it), `{ waiting }` while the fields load or it is being asked, `{ gone }`
 * once it is known to be no field. `named` is null where nothing is asked (a step's result).
 */
export function field_state(name, fields, named) {
	const listed = (fields || []).find((f) => f.fieldname === name);
	if (listed) return { field: listed };
	if (!named) return { gone: true };
	if (!fields?.length || !named.has(name) || named.get(name) === undefined)
		return { waiting: true };
	const field = named.get(name);
	return field ? { field, refused: !field.can_read } : { gone: true };
}
