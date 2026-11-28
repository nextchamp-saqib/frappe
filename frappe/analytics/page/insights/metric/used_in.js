// What uses a metric, by kind, as About and the change warning show it (frappe.analytics.api
// where_used): each kind with its icon, its count and where each of its rows opens.
import { translate as __ } from "@framework/ui/utils";

import { chart_href, dashboard_href, metric_href } from "../explore_link.js";

export function used_in_kinds(used) {
	if (!used) return [];
	return [
		{
			key: "charts",
			label: __("Charts"),
			icon: "lucide-chart-column",
			// a chart is shown by its title: its name is made for it
			items: (used.charts || []).map((c) => ({
				name: c.title || c.name,
				href: chart_href(c.name),
			})),
		},
		{
			key: "dashboards",
			label: __("Dashboards"),
			icon: "lucide-layout-dashboard",
			items: (used.dashboards || []).map((d) => ({
				name: d.name,
				href: dashboard_href(d.name),
			})),
		},
		{
			key: "metrics",
			label: __("Metrics"),
			icon: "lucide-circle-check",
			items: (used.metrics || []).map((n) => ({ name: n, href: metric_href(n) })),
		},
	];
}

export const is_used = (used) =>
	Boolean(used && (used.charts?.length || used.dashboards?.length || used.metrics?.length));
