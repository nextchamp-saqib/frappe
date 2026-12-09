// The tenth round's rules (ticket 240): the DocTypes of a Frappe site as frappe-ui's Tree takes
// them, by module, and what a tick takes. Each design answers round nine's 45 to 47 one way:
//   children  "under": a DocType's child tables are its nodes, closed until opened; a module's
//             tick takes them (45 B, 47 B). "with": never listed, made with their parent (47 C).
//   linked    "along": the DocTypes a pick links to come along, each with × to leave it (46 C).
//             "offered": listed apart, each with its own tick, off until ticked (46 B).

const child_key = (parent, name) => `c:${parent}:${name}`;

/** The Tree's nodes: a module, its DocTypes A to Z, and (children "under") their child tables. A
 * search keeps the DocTypes whose name, or a child table's, holds it, with their module. */
export function tree_nodes(doctypes, { children = "under", search = "" } = {}) {
	const q = search.trim().toLowerCase();
	const holds = (name) => !q || name.toLowerCase().includes(q);
	const modules = new Map();
	for (const d of [...doctypes].sort((a, b) => a.name.localeCompare(b.name))) {
		const kids = children === "under" ? d.children : [];
		if (!holds(d.name) && !kids.some(([c]) => holds(c))) continue;
		if (!modules.has(d.module)) modules.set(d.module, []);
		modules.get(d.module).push({
			key: `d:${d.name}`,
			label: d.name,
			kind: "doctype",
			name: d.name,
			rows: d.rows,
			children: kids.map(([c, rows]) => ({
				key: child_key(d.name, c),
				label: c,
				kind: "child",
				name: c,
				parent: d.name,
				rows,
			})),
		});
	}
	return [...modules.keys()]
		.sort((a, b) => a.localeCompare(b))
		.map((m) => ({
			key: `m:${m}`,
			label: m,
			kind: "module",
			name: m,
			children: modules.get(m),
		}));
}

/** The keys a node's tick stands for: a module's DocTypes as shown (and their child tables, when
 * listed under them); a DocType alone; a child table alone. */
export function tick_keys(node) {
	if (node.kind === "module") return node.children.flatMap(tick_keys_of_doctype);
	return [node.key];
}
function tick_keys_of_doctype(d) {
	return [d.key, ...(d.children || []).map((c) => c.key)];
}

/** A node's tick: "all", "some" or "none" of what it stands for is picked or made. */
export function tick_state(node, picked) {
	const keys = tick_keys(node);
	const n = keys.filter((k) => picked.has(k)).length;
	return n === 0 ? "none" : n === keys.length ? "all" : "some";
}

/** Picked after a tick on `node`: all of it, or none when all was. A DocType ticked off takes its
 * child tables with it; a child table ticked on takes its parent. */
export function toggle(picked, node, locked = new Set()) {
	const out = new Set(picked);
	const keys = tick_keys(node).filter((k) => !locked.has(k));
	const on = tick_state(node, picked) !== "all";
	for (const k of keys) on ? out.add(k) : out.delete(k);
	if (node.kind === "doctype" && !on)
		for (const c of node.children || []) if (!locked.has(c.key)) out.delete(c.key);
	if (node.kind === "child" && on) out.add(`d:${node.parent}`);
	return out;
}

/** The DocTypes the picked ones link to that are neither picked nor made: what "along" brings and
 * "offered" lists. */
export function linked_of(doctypes, picked, made = new Set()) {
	const names = new Set(doctypes.map((d) => d.name));
	const have = (n) => picked.has(`d:${n}`) || made.has(n);
	const out = [];
	for (const d of doctypes)
		if (picked.has(`d:${d.name}`))
			for (const l of d.links || [])
				if (names.has(l) && !have(l) && !out.includes(l)) out.push(l);
	return out;
}

/** The Datasets "Make" makes: each picked DocType; its child tables as the design lists them (the
 * picked ones under it, or all of them with it); the linked ones that come along or were ticked. */
export function to_make(doctypes, picked, { children = "under", linked = [] } = {}) {
	const out = [];
	for (const d of doctypes) {
		if (!picked.has(`d:${d.name}`)) continue;
		out.push(d.name);
		for (const [c] of d.children)
			if (children === "with" || picked.has(child_key(d.name, c))) out.push(c);
	}
	for (const l of linked) if (!out.includes(l)) out.push(l);
	return out;
}

/** "Make 6 Datasets", "Make Dataset", or the plain words when none is picked. */
export function make_label(n, __ = (t, a) => t.replace("{0}", a?.[0])) {
	if (n === 1) return __("Make Dataset");
	return n ? __("Make {0} Datasets", [n]) : __("Make Datasets");
}
