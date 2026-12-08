// What a person may do to a saved chart, in one list for the chart page's ⋯ and the charts list's
// row menu: Rename, Duplicate, Add to Dashboard, Ship with an app (developer mode), then the page's
// own (Export, Copy Link, Report View), then Delete, in red. Each shows only to whoever may do it.
import { call } from "frappe-ui";

/** `{read, write, delete, create, make_standard}` of a chart for the session user, as the server
 * allows them: an app's chart is neither changed nor deleted outside developer mode. */
export async function chart_permissions(name) {
	const p = await call("frappe.analytics.page.insights.api.get_permissions", {
		doctype: "Chart",
		name,
	});
	return {
		read: Boolean(p?.read),
		write: Boolean(p?.write),
		delete: Boolean(p?.delete),
		create: Boolean(p?.create),
		make_standard: Boolean(p?.make_standard),
	};
}

/**
 * The menu's rows, as `{label, icon, group, theme?, onClick}`, in its order. `may` is
 * chart_permissions' answer (null while it is asked: the rows that need none show); `on` holds a
 * handler for each row a caller offers (rename, duplicate, add, ship, export, copy_link,
 * report_view, remove); a row with no handler is not offered.
 */
export function chart_menu({ may = null, on = {} }, __) {
	const chart = __("Chart");
	const share = __("Share");
	const rows = [
		{ key: "rename", label: __("Rename"), icon: "pencil", group: chart, needs: "write" },
		{ key: "duplicate", label: __("Duplicate"), icon: "copy", group: chart, needs: "create" },
		{ key: "add", label: __("Add to Dashboard"), icon: "layout-dashboard", group: chart },
		{ key: "save_dataset", label: __("Save as Dataset"), icon: "database", group: chart },
		{
			key: "ship",
			label: __("Ship with an app"),
			icon: "package",
			group: chart,
			needs: "make_standard",
		},
		{ key: "export", label: __("Export"), icon: "download", group: share },
		{ key: "copy_link", label: __("Copy Link"), icon: "link", group: share },
		{ key: "report_view", label: __("Open in Report View"), icon: "table", group: share },
		{ key: "remove", label: __("Delete"), icon: "trash-2", theme: "red", needs: "delete" },
	];
	return rows
		.filter((r) => on[r.key] && (!r.needs || may?.[r.needs]))
		.map(({ key, needs, ...row }) => ({ ...row, onClick: on[key] }));
}

/** The menu's rows as frappe-ui's Dropdown takes them: groups, lucide icons, Delete apart. */
export function dropdown_groups(rows) {
	const groups = [];
	for (const r of rows) {
		const name = r.group || "";
		let g = groups.find((x) => x.group === name);
		if (!g) groups.push((g = { group: name, hideLabel: !name, options: [] }));
		g.options.push({
			label: r.label,
			icon: `lucide-${r.icon}`,
			theme: r.theme,
			onClick: r.onClick,
		});
	}
	return groups;
}

/** The dashboards that hold the chart, as `{name, dashboard_name}`, A to Z. Only those the user
 * may read: one they may not is not named. */
export function dashboards_holding(chart) {
	return call("frappe.client.get_list", {
		doctype: "Dashboard",
		fields: ["name", "dashboard_name"],
		filters: [["Dashboard Item", "chart", "=", chart]],
		order_by: "dashboard_name asc",
		limit_page_length: 0,
	});
}

/** A copy of a saved chart, as saved, named "<title> (copy)"; resolves to its name. */
export async function duplicate_chart(name, __) {
	const c = await call("frappe.analytics.page.insights.api.get_chart", { name });
	const doc = await call("frappe.client.insert", {
		doc: {
			doctype: "Chart",
			chart_name: __("{0} (copy)", [c.title || c.name]).slice(0, 140),
			chart_type: c.chart_type,
			description: c.description || undefined,
			spec: JSON.stringify(c.spec),
			options: JSON.stringify(c.options || {}),
		},
	});
	return doc.name;
}
