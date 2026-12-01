// What holds a chart or a metric from being deleted, as its Delete confirm says it before Delete
// is offered (critic 6 #28; grammar A4): each thing that uses it, as a link, and how many more the
// person may not read. A confirm that knows the delete will be refused offers no Delete; one for a
// thing nothing uses does not state the rule.
import { chart_href, dashboard_href, metric_href } from "./explore_link.js";

/** A metric's holders, from `where_used`: the charts and formulas that read it (a dashboard holds
 * it only through one of those charts). null while asked. */
export function metric_holders(used) {
	if (!used) return null;
	return {
		items: [
			...(used.charts || []).map((c) => ({
				key: `chart:${c.name}`,
				name: c.title || c.name,
				// a chart and a metric may share a name: the kind is said in words, which the
				// dialog translates (critic 7 #21)
				kind: "Chart",
				icon: "lucide-chart-column",
				href: chart_href(c.name),
			})),
			...(used.metrics || []).map((n) => ({
				key: `metric:${n}`,
				name: n,
				kind: "Metric",
				icon: "lucide-sigma",
				href: metric_href(n),
			})),
		],
		unread: used.unread || 0,
	};
}

/** A chart's holders: the dashboards it is a card on. null while asked. */
export function chart_holders(dashboards) {
	if (!dashboards) return null;
	return {
		items: dashboards.map((d) => ({
			key: `dashboard:${d.name}`,
			name: d.dashboard_name || d.name,
			icon: "lucide-layout-dashboard",
			href: dashboard_href(d.name),
		})),
		unread: 0,
	};
}

/** Whether the delete will be refused: something holds it. */
export const is_held = (holders) => Boolean(holders && (holders.items.length || holders.unread));
