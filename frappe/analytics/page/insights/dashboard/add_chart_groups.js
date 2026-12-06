// What Add Chart offers, in which order (grammar P4, standard 5: first what most people want).
// Browsed: the often explored DocTypes, the metrics (certified first), the saved charts, then every
// other DocType; searched: DocTypes, metrics, saved charts. A metric comes before a saved chart, so
// a typed metric's name picks the metric, not a person's chart that took its name (critic 6 #8,
// #27). Pure, so it is tested with `node --test`.

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

/** `doctypes`: `source_level`'s {groups, searched}; `often`: the label of its often explored group. */
export function add_chart_groups(saved, metrics, doctypes, often) {
	const groups = doctypes?.groups || [];
	const at = groups.findIndex((g) => g.label === often) + 1;
	return {
		groups: [...groups.slice(0, at), metrics, saved, ...groups.slice(at)].filter(
			(g) => g?.items?.length
		),
		searched: [...(doctypes?.searched || []), metrics, saved],
	};
}

/** A saved chart's hint: on this dashboard; whose it is, when another person made it (std 8: who
 * can change a card's chart is said where it is picked); else its type, with its ID for a twin. */
export function chart_hint(c, { here, hidden = new Set(), twins, user }, __ = ID) {
	const type = __(c.chart_type || "Chart");
	if (here.has(c.name)) return __("on this dashboard");
	// an app's card the site hid: picked, it comes back where the app puts it
	if (hidden.has(c.name)) return __("hidden here");
	if (c.owner && c.owner !== user && c.owner_name) return `${type} · ${c.owner_name}`;
	// two charts of one name and type: told apart by the ID, as Desk's Link search shows a title
	// with its name (P3)
	if (twins.has(`${c.chart_name || c.name}|${c.chart_type}`)) return `${type} · ${c.name}`;
	return type;
}
