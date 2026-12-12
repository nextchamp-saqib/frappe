// "Open by": what a figure of a chart opens as, its rows or the same values by another column
// (R493), as the server lists the columns the reader may read (`get_breakdown_columns`). One level
// for the step picker, the drawer's and the Chart tab's alike: the source's own columns, and a
// Link's own columns a step into it, as Explore's pickers list them.
import { field_icon } from "./use_field_picker.js";

const ID = (text, args) => (args ? text.replace(/\{(\d+)\}/g, (_, i) => args[i]) : text);
export const ROWS = "__rows";

/** The step picker's level: "Rows" first, then each column. `null` columns: still loading. */
export function open_by_level(columns, { error = "", __ = ID } = {}) {
	const head = { title: __("Open by"), placeholder: __("Search"), top_first: true };
	if (error) return { ...head, error, groups: [] };
	if (!columns) return { ...head, loading: true, groups: [] };
	const item = (f, label = f.label) => ({
		key: f.fieldname,
		label,
		icon: field_icon(f),
	});
	const reached = new Map();
	for (const f of columns.filter((c) => c.via)) {
		if (!reached.has(f.via)) reached.set(f.via, []);
		reached.get(f.via).push(f);
	}
	const own = columns
		.filter((f) => !f.via)
		.map((f) => {
			const row = item(f);
			const into = reached.get(f.fieldname);
			if (into?.length)
				row.into = () => ({
					title: f.label,
					placeholder: __("Search"),
					groups: [{ label: "", items: into.map((x) => item(x, own_label(x))) }],
				});
			return row;
		});
	return {
		...head,
		groups: [
			{ label: "", items: [{ key: ROWS, label: __("Rows"), icon: "lucide-list" }, ...own] },
		],
	};
}

// a column through a Link is listed as "Customer: Territory"; inside the Link it is "Territory"
const own_label = (f) => String(f.label).split(": ").slice(1).join(": ") || f.label;

/** A column's name, a Link's column with the Link's: "Customer: Territory"; "Rows" for none. */
export function open_by_label(columns, key, __ = ID) {
	if (!key) return __("Rows");
	const f = (columns || []).find((c) => c.fieldname === key);
	if (!f) return key;
	if (!f.via) return f.label;
	const link = (columns || []).find((c) => c.fieldname === f.via);
	return link && !String(f.label).includes(": ") ? `${link.label}: ${f.label}` : f.label;
}
