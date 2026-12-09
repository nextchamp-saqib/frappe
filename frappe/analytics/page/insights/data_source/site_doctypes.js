// A Frappe site Data Source's DocTypes (ticket 236): the rows its list shows, by app and module, and
// what a tick picks. Plain functions, so node tests read them.

const key_of = (doctype, parent = null) => (parent ? `${parent}\u0000${doctype}` : doctype);

/** The list's rows: a module's heading, then its DocTypes; under a DocType that is ticked or made,
 * its child tables. A search keeps the DocTypes whose name has it, and a module whose name has it
 * whole. `picked`: a Set of keys (`key_of`). */
export function list_rows(doctypes, { search = "", picked = new Set() } = {}) {
	const q = String(search || "")
		.trim()
		.toLowerCase();
	const out = [];
	let module = null;
	for (const d of doctypes || []) {
		const in_module =
			q &&
			String(d.module || "")
				.toLowerCase()
				.includes(q);
		if (q && !in_module && !d.name.toLowerCase().includes(q)) continue;
		const group = `${d.app || ""}\u0000${d.module || ""}`;
		if (group !== module) {
			module = group;
			out.push({ key: `module:${group}`, kind: "module", module: d.module, app: d.app });
		}
		const key = key_of(d.name);
		out.push({
			key,
			kind: "doctype",
			name: d.name,
			rows: d.rows,
			dataset: d.dataset,
			module: d.module,
			app: d.app,
		});
		if (!d.dataset && !picked.has(key)) continue;
		for (const c of d.children || []) {
			out.push({
				key: key_of(c.name, d.name),
				kind: "child",
				name: c.name,
				parent: d.name,
				label: c.label,
				rows: c.rows,
				dataset: c.dataset,
			});
		}
	}
	return out;
}

/** The keys a module's tick picks: its DocTypes that have no Dataset yet. */
export function module_keys(doctypes, module, app) {
	return (doctypes || [])
		.filter((d) => d.module === module && (d.app || "") === (app || "") && !d.dataset)
		.map((d) => key_of(d.name));
}

/** A module's tick: all, some or none of its DocTypes without a Dataset are picked. */
export function module_state(doctypes, module, app, picked) {
	const keys = module_keys(doctypes, module, app);
	const n = keys.filter((k) => picked.has(k)).length;
	if (!keys.length) return "made";
	return n === 0 ? "none" : n === keys.length ? "all" : "some";
}

/** What is sent to make the picked Datasets: `[{doctype, parent?}]`, a child only under a parent
 * that is picked or made. */
export function picks_of(doctypes, picked) {
	const out = [];
	for (const d of doctypes || []) {
		const own = picked.has(key_of(d.name));
		if (own) out.push({ doctype: d.name });
		if (!own && !d.dataset) continue;
		for (const c of d.children || [])
			if (!c.dataset && picked.has(key_of(c.name, d.name)))
				out.push({ doctype: c.name, parent: d.name });
	}
	return out;
}

/** The DocTypes the picked ones link to that have no Dataset and are not picked: offered, so a
 * Link is followed once made. */
export function offered_links(doctypes, picked) {
	const by_name = new Map((doctypes || []).map((d) => [d.name, d]));
	const out = new Set();
	for (const d of doctypes || []) {
		if (!picked.has(key_of(d.name))) continue;
		for (const target of d.links || []) {
			const t = by_name.get(target);
			if (t && !t.dataset && !picked.has(key_of(t.name)) && t.name !== d.name)
				out.add(t.name);
		}
	}
	return [...out].sort();
}

export { key_of };
