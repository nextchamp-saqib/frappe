// What a DocType's fields and related records are, as describe_source gives them to this user,
// asked once per DocType and kept. The field picker reads a linked DocType's fields from here
// when the user follows a Link.
import { call } from "frappe-ui";

const cache = new Map();

export function describe(doctype, parent_doctype = null) {
	const key = `${doctype}\u0000${parent_doctype || ""}`;
	if (!cache.has(key)) {
		const source = { doctype };
		if (parent_doctype) source.parent_doctype = parent_doctype;
		const p = call("frappe.analytics.api.describe_source", { source }).then((out) => ({
			fields: out.fields || [],
			related: out.related || [],
		}));
		p.catch(() => cache.delete(key));
		cache.set(key, p);
	}
	return cache.get(key);
}

// a Link the picker can follow: not the record itself, not a user, not back to the same DocType
const NOT_FOLLOWED = new Set(["name", "owner", "modified_by", "amended_from"]);
export function followable(f, self = null) {
	return (
		f.fieldtype === "Link" &&
		Boolean(f.options) &&
		!f.via &&
		!f.calculated &&
		!NOT_FOLLOWED.has(f.fieldname) &&
		f.options !== self
	);
}
