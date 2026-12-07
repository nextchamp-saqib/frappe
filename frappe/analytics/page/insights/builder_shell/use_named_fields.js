// A step's fields its saved items name and its fields do not list, asked of the server by name
// (named_fields.js says what each is).
import { shallowRef, watch } from "vue";
import { call } from "frappe-ui";

import { named_source, unlisted } from "./named_fields.js";
import { SEP } from "../explore/state.js";

// what each source's names were found to be (named_source's key), for the page's life: name ->
// field, null (no field), undefined (being asked)
const known_of = new Map();

/** A ref of the names `names()` gives, of the step's source `source()` (named_fields.js named_source), that
 * `fields()` does not list. */
export function use_named_fields(source, names, fields) {
	const named = shallowRef(null);
	watch(
		() => [named_source(source()), names(), fields()],
		async ([src, list, have]) => {
			if (!src) return (named.value = null);
			if (!known_of.has(src.key)) known_of.set(src.key, new Map());
			const known = known_of.get(src.key);
			const ask = unlisted(list || [], have, known);
			named.value = new Map(known);
			if (!ask.length) return;
			for (const n of ask) known.set(n, undefined);
			try {
				const found = await call("frappe.analytics.page.insights.api.get_field_labels", {
					...(src.dataset ? { dataset: src.dataset } : { doctype: src.doctype }),
					fieldnames: ask,
					...(src.parent_doctype ? { parent_doctype: src.parent_doctype } : {}),
				});
				for (const n of ask) known.set(n, null);
				// a linked record's field reads as the pickers write it: "Project › Copied From"
				for (const f of found || [])
					known.set(f.fieldname, {
						...f,
						label: f.fieldname.includes(".")
							? String(f.label).replace(/: /, SEP)
							: f.label,
					});
			} catch {
				// not known either way: asked again on the next change, never said gone
				for (const n of ask) known.delete(n);
			}
			if (named_source(source())?.key === src.key) named.value = new Map(known);
		},
		{ immediate: true }
	);
	return named;
}
