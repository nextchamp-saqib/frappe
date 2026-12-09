// What the ninth round's DocType list shows and picks under each idea's rule (ticket 238). A
// DocType's key is its name; a child table's is "Parent/Child".

/** The list's rows: groups (a module, or a topic) each followed by their DocTypes, or the
 * DocTypes alone A to Z. Child tables follow their parent: once it is picked (`always`, today's), once its "+ n" is opened
 * (`demand`), or never (`never`: made with the parent). A search keeps what matches, and a
 * matching child keeps its parent. */
export function rows_of(
	doctypes,
	{
		by = "module",
		topics = [],
		search = "",
		children = "always",
		opened = new Set(),
		picked = new Set(),
	} = {}
) {
	const q = search.trim().toLowerCase();
	const hit = (name) => !q || name.toLowerCase().includes(q);
	const kids = (d) => {
		if (children === "never") return [];
		const all = d.children.map(([name, rows]) => ({
			key: `${d.name}/${name}`,
			kind: "child",
			name,
			rows,
			parent: d.name,
		}));
		if (children === "demand" && !opened.has(d.name)) return [];
		// today's: under a picked parent only
		if (children === "always" && !picked.has(d.name)) return [];
		return q ? all.filter((c) => hit(c.name) || hit(d.name)) : all;
	};
	const doc_rows = (list, group = "") =>
		list
			.filter((d) => hit(d.name) || d.children.some(([c]) => children !== "never" && hit(c)))
			.flatMap((d) => [
				{
					key: group ? `${group}:${d.name}` : d.name,
					id: d.name,
					kind: "doctype",
					name: d.name,
					rows: d.rows,
					group,
					// "+ 2" for a parent whose child tables wait to be opened
					more: children === "demand" && !opened.has(d.name) ? d.children.length : 0,
					// what `never` makes with it
					with: children === "never" ? d.children.map(([c]) => c) : [],
				},
				...kids(d).map((c) => ({ ...c, group })),
			]);
	if (by === "doctype")
		return doc_rows([...doctypes].sort((a, b) => a.name.localeCompare(b.name)));
	const groups =
		by === "topic"
			? topics.map((t) => ({
					name: t.name,
					icon: t.icon,
					list: t.doctypes
						.map((n) => doctypes.find((d) => d.name === n))
						.filter(Boolean),
			  }))
			: [...new Set(doctypes.map((d) => d.module))].map((m) => ({
					name: m,
					app: doctypes.find((d) => d.module === m).app,
					list: doctypes.filter((d) => d.module === m),
			  }));
	return groups.flatMap((g) => {
		const inner = doc_rows(g.list, g.name);
		if (!inner.length) return [];
		return [
			{
				key: `group:${g.name}`,
				kind: "group",
				name: g.name,
				app: g.app || "",
				icon: g.icon || "",
				count: g.list.length,
			},
			...inner,
		];
	});
}

/** A group's tick: its DocTypes, and with `items` their child tables too. */
export function tick_group(rows, group, picked, on, { items = false, doctypes = [] } = {}) {
	const next = new Set(picked);
	for (const r of rows.filter((r) => r.group === group && r.kind === "doctype")) {
		on ? next.add(r.id) : next.delete(r.id);
		if (!items) continue;
		const d = doctypes.find((x) => x.name === r.id);
		for (const [c] of d?.children || [])
			on ? next.add(`${r.id}/${c}`) : next.delete(`${r.id}/${c}`);
	}
	return next;
}

/** "all", "some" or "none" of a group's DocTypes picked. */
export function group_state(rows, group, picked) {
	const ids = rows.filter((r) => r.group === group && r.kind === "doctype").map((r) => r.id);
	const n = ids.filter((id) => picked.has(id)).length;
	return n === 0 ? "none" : n === ids.length ? "all" : "some";
}

/** The Datasets a pick makes, by name: each picked DocType and child table; with `never`, a picked
 * DocType's child tables come with it. */
export function datasets_of(doctypes, picked, { children = "always", source = "ERP" } = {}) {
	const out = [];
	for (const d of doctypes) {
		if (!picked.has(d.name)) continue;
		out.push(`${d.name} (${source})`);
		for (const [c] of d.children)
			if (children === "never" || picked.has(`${d.name}/${c}`)) out.push(`${c} (${source})`);
	}
	return out;
}

/** The DocTypes the picked ones link to that are not picked: what a chart grouping by a linked
 * record's field (Customer › Customer Group) needs too. */
export function linked_of(doctypes, picked) {
	const out = new Set();
	for (const d of doctypes)
		if (picked.has(d.name)) for (const l of d.links) if (!picked.has(l)) out.add(l);
	return [...out].sort();
}

/** With `auto`, a pick takes the records it links to along, one level deep. */
export function with_linked(doctypes, picked) {
	const next = new Set(picked);
	for (const l of linked_of(doctypes, picked)) next.add(l);
	return next;
}

/** How many of one site's keys are keys of the other's: "362 of 380". */
export function match_words(m) {
	return `${m.met} of ${m.of}`;
}
