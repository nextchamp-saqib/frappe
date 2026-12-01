// A step's fields its saved items name and its fields do not list, asked of the server by name
// (named_fields.js says what each is).
import { shallowRef, watch } from "vue";
import { call } from "frappe-ui";

import { unlisted } from "./named_fields.js";

// what each DocType's names were found to be, for the page's life: name -> field, null (no
// field), undefined (being asked)
const known_of = new Map();

/** A ref of the names `names()` gives, of the DocType `doctype()`, that `fields()` does not list. */
export function use_named_fields(doctype, names, fields) {
	const named = shallowRef(null);
	watch(
		() => [doctype(), names(), fields()],
		async ([dt, list, have]) => {
			if (!dt) return (named.value = null);
			if (!known_of.has(dt)) known_of.set(dt, new Map());
			const known = known_of.get(dt);
			const ask = unlisted(list || [], have, known);
			named.value = new Map(known);
			if (!ask.length) return;
			for (const n of ask) known.set(n, undefined);
			try {
				const found = await call("frappe.analytics.api.get_field_labels", {
					doctype: dt,
					fieldnames: ask,
				});
				for (const n of ask) known.set(n, null);
				for (const f of found || []) known.set(f.fieldname, f);
			} catch {
				// not known either way: asked again on the next change, never said gone
				for (const n of ask) known.delete(n);
			}
			if (doctype() === dt) named.value = new Map(known);
		},
		{ immediate: true }
	);
	return named;
}
