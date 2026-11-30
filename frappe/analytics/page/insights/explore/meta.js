// A DocType's meta, for what describe_source does not say: its list view, standard filter and
// title fields, which order a picker and pick the first columns. @framework/ui's useDoctypeMeta
// fetches it once a session through frappe-ui; this waits for it, and keeps what it has for the
// callers that read it at once.
import { shallowReactive, watch } from "vue";
import { useDoctypeMeta } from "@framework/ui";

// reactive, so what reads it at once (the panel's default columns) follows when it arrives
const known = shallowReactive(new Map());

/** The meta of `doctype`, once it has loaded; null when it cannot be read. */
export async function load_meta(doctype) {
	if (!doctype) return null;
	if (known.has(doctype)) return known.get(doctype);
	const { meta, error } = useDoctypeMeta(doctype);
	// it has loaded when it has the meta or an error
	await new Promise((resolve) => {
		let stop = null;
		let done = false;
		stop = watch(
			() => [meta.value, error.value],
			([m, e]) => {
				if (!m && !e) return;
				done = true;
				stop?.();
				resolve();
			},
			{ immediate: true }
		);
		if (done) stop();
	});
	known.set(doctype, meta.value || null);
	return meta.value || null;
}

/** The meta of `doctype` if it has loaded, else null. */
export function meta_now(doctype) {
	return known.get(doctype) || null;
}
