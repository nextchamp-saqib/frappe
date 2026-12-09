// A Frappe site Data Source's page (design A of choice 51, ticket 241): which of its states the
// page is in, its DocTypes as frappe-ui's Tree takes them (a module, its DocTypes, their child
// tables), what a tick takes, the linked DocTypes that come along, and what the last sync changed
// in words. Plain functions, so node tests read them. `doctypes` is `api.get_site_doctypes`'s list:
// `{name, module, app, rows, dataset, links, children: [{name, rows, dataset}]}`.

const same = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, i) => args[i] ?? "");

/** The state the page draws: "new"; "failed" (its last test failed); for a Frappe site "pick"
 * (connected, nothing made), "made", or "changed" (the last sync changed a Dataset or broke a
 * chart); "saved" for any other kind of source. `editing`: the connection form asked from the
 * menu, which draws as a failed one does. */
export function page_state(source, { is_new = false, editing = false } = {}) {
	if (is_new || !source) return "new";
	if (editing || source.last_error) return "failed";
	if (!source.frappe_site) return "saved";
	if (!source.datasets?.length) return "pick";
	const changed = Object.keys(source.sync_changes || {}).length || source.broken?.length;
	return changed ? "changed" : "made";
}

const doctype_key = (name) => `d:${name}`;
const child_key = (parent, name) => `c:${parent}:${name}`;

/** The Tree's nodes: each module A to Z, its DocTypes A to Z, and their child tables. A search
 * keeps a DocType whose name or a child table's has it, and a module whose name has it whole. A
 * module's name that two apps share says its app. */
export function tree_nodes(doctypes, { search = "" } = {}) {
	const q = String(search || "")
		.trim()
		.toLowerCase();
	const holds = (text) =>
		!q ||
		String(text || "")
			.toLowerCase()
			.includes(q);
	const apps_of = new Map();
	for (const d of doctypes || []) {
		if (!apps_of.has(d.module)) apps_of.set(d.module, new Set());
		apps_of.get(d.module).add(d.app || "");
	}
	const modules = new Map();
	for (const d of doctypes || []) {
		const kids = d.children || [];
		if (!holds(d.module) && !holds(d.name) && !kids.some((c) => holds(c.name))) continue;
		const key = `m:${d.app || ""}:${d.module || ""}`;
		if (!modules.has(key))
			modules.set(key, {
				key,
				label: d.module || "",
				app: apps_of.get(d.module)?.size > 1 ? d.app || "" : "",
				kind: "module",
				name: d.module,
				children: [],
			});
		modules.get(key).children.push({
			key: doctype_key(d.name),
			label: d.name,
			kind: "doctype",
			name: d.name,
			rows: d.rows ?? null,
			dataset: d.dataset || null,
			children: kids.map((c) => ({
				key: child_key(d.name, c.name),
				label: c.name,
				kind: "child",
				name: c.name,
				parent: d.name,
				rows: c.rows ?? null,
				dataset: c.dataset || null,
			})),
		});
	}
	const by_name = (a, b) => a.label.localeCompare(b.label) || a.app.localeCompare(b.app);
	const out = [...modules.values()].sort(by_name);
	for (const m of out) m.children.sort((a, b) => a.label.localeCompare(b.label));
	return out;
}

/** The DocTypes a search opens: those whose child table, not their own name, holds it. */
export function opened_by(nodes, search = "") {
	const q = String(search || "")
		.trim()
		.toLowerCase();
	if (!q) return [];
	const out = [];
	for (const m of nodes)
		for (const d of m.children)
			if (
				!d.label.toLowerCase().includes(q) &&
				d.children.some((c) => c.label.toLowerCase().includes(q))
			)
				out.push(d.key);
	return out;
}

/** The keys of the DocTypes and child tables already made into Datasets: ticked and fixed. */
export function made_keys(doctypes) {
	const out = new Set();
	for (const d of doctypes || []) {
		if (d.dataset) out.add(doctype_key(d.name));
		for (const c of d.children || []) if (c.dataset) out.add(child_key(d.name, c.name));
	}
	return out;
}

/** The keys a node's tick stands for: a module's DocTypes as shown and their child tables; a
 * DocType alone; a child table alone. */
export function tick_keys(node) {
	if (node.kind === "module")
		return node.children.flatMap((d) => [d.key, ...(d.children || []).map((c) => c.key)]);
	return [node.key];
}

/** A node's tick: "all", "some" or "none" of what it stands for is picked or made. */
export function tick_state(node, ticked) {
	const keys = tick_keys(node);
	const n = keys.filter((k) => ticked.has(k)).length;
	return n === 0 ? "none" : n === keys.length ? "all" : "some";
}

/** Picked after a tick on `node`: all it stands for, or none when all was. A DocType ticked off
 * takes its child tables with it; a child table ticked on takes its parent. What is made stays. */
export function toggle(picked, node, made = new Set()) {
	const out = new Set(picked);
	const ticked = new Set([...picked, ...made]);
	const on = tick_state(node, ticked) !== "all";
	for (const k of tick_keys(node)) if (!made.has(k)) on ? out.add(k) : out.delete(k);
	if (node.kind === "doctype" && !on)
		for (const c of node.children || []) if (!made.has(c.key)) out.delete(c.key);
	if (node.kind === "child" && on && !made.has(doctype_key(node.parent)))
		out.add(doctype_key(node.parent));
	return out;
}

// The framework's own DocTypes a Link reaches (User, Role, DocType…) are setup, not records to
// chart; its Contacts and Geo modules (Address, Contact, Country, Currency) are.
const FRAMEWORK_RECORDS = new Set(["Contacts", "Geo"]);

/** The DocTypes the picked ones link to through the fields their own list filters by (Customer,
 * Company, Territory…), neither picked nor made: they come along with Make, each with × to leave
 * it out. A–Z. Every Link would be dozens for an invoice. */
export function along_of(doctypes, picked) {
	const by_name = new Map((doctypes || []).map((d) => [d.name, d]));
	const out = new Set();
	for (const d of doctypes || []) {
		if (!picked.has(doctype_key(d.name))) continue;
		for (const target of d.filter_links ?? d.links ?? []) {
			const t = by_name.get(target);
			if (!t || t.dataset || picked.has(doctype_key(t.name))) continue;
			if (t.app === "frappe" && !FRAMEWORK_RECORDS.has(t.module)) continue;
			out.add(t.name);
		}
	}
	return [...out].sort((a, b) => a.localeCompare(b));
}

/** What Make sends (`api.make_site_datasets`): each picked DocType, each picked child table under
 * its parent, and the linked DocTypes that come along. */
export function picks_of(doctypes, picked, along = []) {
	const out = [];
	for (const d of doctypes || []) {
		if (!d.dataset && picked.has(doctype_key(d.name))) out.push({ doctype: d.name });
		for (const c of d.children || [])
			if (!c.dataset && picked.has(child_key(d.name, c.name)))
				out.push({ doctype: c.name, parent: d.name });
	}
	for (const name of along)
		if (!out.some((p) => !p.parent && p.doctype === name)) out.push({ doctype: name });
	return out;
}

/** "Make 6 Datasets", "Make Dataset", or the plain words when none is picked. */
export function make_label(n, __ = same) {
	if (n === 1) return __("Make Dataset");
	return n ? __("Make {0} Datasets", [n]) : __("Make Datasets");
}

/** A Dataset's rows as the far site counts them, by the Dataset's name; absent when not known. */
export function rows_by_dataset(doctypes) {
	const out = new Map();
	for (const d of doctypes || []) {
		if (d.dataset) out.set(d.dataset, d.rows ?? null);
		for (const c of d.children || []) if (c.dataset) out.set(c.dataset, c.rows ?? null);
	}
	return out;
}

/** What the last sync changed of a Dataset, in one line: "Customer Type gone · Tier new ·
 * Posting Date → Invoice Date". */
export function change_words(c, __ = same) {
	if (!c) return "";
	const parts = [];
	if (c.gone?.length) parts.push(__("{0} gone", [c.gone.join(", ")]));
	if (c.added?.length) parts.push(__("{0} new", [c.added.join(", ")]));
	if (c.renamed?.length) parts.push(c.renamed.map(([a, b]) => `${a} → ${b}`).join(", "));
	return parts.join(" · ");
}

/** The warning when a gone far field broke a chart: "Customer Type is gone; Customers by Type
 * reads it.", or "… and 2 more read it." `broken`: `[{chart, title, field}]`, one per chart. */
export function broken_words(broken, __ = same) {
	if (!broken?.length) return "";
	const [first, ...rest] = broken;
	return rest.length
		? __("{0} is gone; {1} and {2} more read it.", [first.field, first.title, rest.length])
		: __("{0} is gone; {1} reads it.", [first.field, first.title]);
}

/** The failed connection's warning: "Since 15:42 the site refuses the password" when the
 * failure names the password (`field`, `api.get_data_source`'s `error_field`), else the reason's
 * own words ("Since 15:42 nothing answers at db, port 3306"); the database's words apart, for a
 * hover. `at` is the last test's time as the server writes it ("2026-12-09 15:42:10"); `today`
 * the site's date ("2026-12-09"). */
export function cannot_connect_words(at, error, today, __ = same, field = null) {
	const text = String(error || "");
	const cut = text.indexOf(" (");
	const short =
		field === "password"
			? __("the site refuses the password")
			: (cut > 0 ? text.slice(0, cut) : text).replace(/[.:\s]+$/, "");
	const detail = cut > 0 ? text.slice(cut + 2).replace(/\)$/, "") : "";
	const [day, time] = String(at || "").split(" ");
	const hhmm = (time || "").slice(0, 5);
	const since = !at ? "" : day === today ? hhmm : `${day} ${hhmm}`;
	return {
		title: since ? __("Since {0} {1}", [since, short]) : short,
		detail,
	};
}
