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
		const p = call("frappe.analytics.page.insights.api.describe_source", { source }).then(
			(out) => ({
				fields: out.fields || [],
				related: out.related || [],
			})
		);
		p.catch(() => cache.delete(key));
		cache.set(key, p);
	}
	return cache.get(key);
}

/** The columns of a Dataset and of the Datasets its Links reach, one level, as describe_source
 * gives them, with the Datasets whose rows point at it (`related`). */
export function describe_dataset(name) {
	const key = `dataset\u0000${name}`;
	if (!cache.has(key)) {
		const p = call("frappe.analytics.page.insights.api.describe_source", {
			source: { dataset: name },
		}).then((out) => ({ fields: out.fields || [], related: out.related || [] }));
		p.catch(() => cache.delete(key));
		cache.set(key, p);
	}
	return cache.get(key);
}

/** A related list's own fields: a DocType's, or a Dataset's columns. */
export function describe_related(entry) {
	return entry.dataset ? describe_dataset(entry.dataset) : describe(entry.doctype);
}

/** The fields of a linked record a picker offers, as the engine lets this user use them
 * (`api.describe_link`): of the DocType the Link `path` of `doctype` leads to, or of `doctype`
 * itself, reached from a step's result. Select on it is enough: a person who may pick a Project
 * sees its title and filters by it, without reading Projects (critic 7 #2). */
export function describe_link(doctype, path = null, parent_doctype = null, link_to = null) {
	// a Dataset's row: its columns, whatever the path to it
	if (link_to === "Dataset") return describe_dataset(doctype);
	const key = `link\u0000${doctype}\u0000${path || ""}\u0000${parent_doctype || ""}`;
	if (!cache.has(key)) {
		const args = { doctype };
		if (path) args.path = path;
		if (parent_doctype) args.parent_doctype = parent_doctype;
		const p = call("frappe.analytics.page.insights.api.describe_link", args).then((out) => ({
			fields: out.fields || [],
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
		!f.locked &&
		!f.via &&
		!f.calculated &&
		!NOT_FOLLOWED.has(f.fieldname) &&
		f.options !== self
	);
}
