// What uses a metric, by kind, as About and the change warning show it (frappe.analytics.api
// where_used): each kind with its icon, its count and where each of its rows opens.
import { translate as __ } from "@framework/ui/utils";

import { TYPE_ICONS } from "../builder_shell/chart_options.js";
import { chart_href, dashboard_href, metric_href } from "../explore_link.js";

/** The chart titles that more than one chart has: a row of one says whose it is (N4). */
export function twin_titles(charts = []) {
	const seen = {};
	for (const c of charts) {
		const title = c.title || c.name;
		seen[title] = (seen[title] || 0) + 1;
	}
	return new Set(Object.keys(seen).filter((t) => seen[t] > 1));
}

/** `used` with each twin chart's owner, read from the charts the person may read. */
export async function with_owners(used, call) {
	const twins = twin_titles(used?.charts);
	if (!twins.size) return used;
	const names = used.charts.filter((c) => twins.has(c.title || c.name)).map((c) => c.name);
	const rows = await call("frappe.client.get_list", {
		doctype: "Chart",
		filters: { name: ["in", names] },
		fields: ["name", "owner"],
		limit_page_length: names.length,
	}).catch(() => []);
	const owners = Object.fromEntries(rows.map((r) => [r.name, r.owner]));
	// a person is named by their full name where the person reading may see it
	const users = await call("frappe.client.get_list", {
		doctype: "User",
		filters: { name: ["in", [...new Set(Object.values(owners))]] },
		fields: ["name", "full_name"],
	}).catch(() => []);
	const names_of = Object.fromEntries(users.map((u) => [u.name, u.full_name]));
	// and the dashboards each is on, of those the person may read
	const items = await call("frappe.client.get_list", {
		doctype: "Dashboard Item",
		parent: "Dashboard",
		filters: { chart: ["in", names] },
		fields: ["parent", "chart"],
		limit_page_length: 0,
	}).catch(() => []);
	const boards = {};
	for (const i of items) (boards[i.chart] ||= []).push(i.parent);
	return {
		...used,
		charts: used.charts.map((c) => ({
			...c,
			owner: owners[c.name],
			owner_name: names_of[owners[c.name]],
			dashboards: boards[c.name] || [],
		})),
	};
}

/** Each kind with its rows; a chart's row has its type's icon, and a twin's says whose it is. */
export function used_in_kinds(used, full_name = (u) => u) {
	if (!used) return [];
	const twins = twin_titles(used.charts);
	return [
		{
			key: "charts",
			label: __("Charts"),
			icon: "lucide-chart-column",
			// a chart is shown by its title: its name is made for it
			items: (used.charts || []).map((c) => {
				const twin = twins.has(c.title || c.name);
				return {
					key: c.name,
					name: c.title || c.name,
					icon: TYPE_ICONS[c.chart_type] || "lucide-chart-column",
					hint: [
						__(c.chart_type || "Chart"),
						twin && c.dashboards
							? c.dashboards.length
								? __("on {0}", [c.dashboards.join(", ")])
								: __("on no dashboard")
							: "",
						twin && c.owner ? c.owner_name || full_name(c.owner) : "",
					]
						.filter(Boolean)
						.join(" · "),
					href: chart_href(c.name),
				};
			}),
		},
		{
			key: "dashboards",
			label: __("Dashboards"),
			icon: "lucide-layout-dashboard",
			items: (used.dashboards || []).map((d) => ({
				key: d.name,
				name: d.name,
				href: dashboard_href(d.name),
			})),
		},
		{
			key: "metrics",
			label: __("Metrics"),
			icon: "lucide-circle-check",
			items: (used.metrics || []).map((n) => ({ key: n, name: n, href: metric_href(n) })),
		},
	];
}

export const is_used = (used) =>
	Boolean(used && (used.charts?.length || used.dashboards?.length || used.metrics?.length));
