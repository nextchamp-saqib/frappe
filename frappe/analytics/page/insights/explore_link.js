// The addresses of the Insights page's screens. Explore:
// /desk/insights/explore[/<DocType>] with query parameters `filters` (Desk's filter list),
// `metric`, `chart` and `spec` (a query spec), each JSON when it is not a plain name. Every door
// to a screen builds its link here, and goes there through the host (`useHost().navigate`).

export function explore_href({ doctype, filters, metric, chart, spec } = {}) {
	let path = "/desk/insights/explore";
	if (doctype) path += "/" + encodeURIComponent(doctype);
	const params = new URLSearchParams();
	if (filters?.length) params.set("filters", JSON.stringify(filters));
	if (metric) params.set("metric", metric);
	if (chart) params.set("chart", chart);
	if (spec) params.set("spec", JSON.stringify(spec));
	const query = params.toString();
	return query ? `${path}?${query}` : path;
}

// A saved chart opens in Explore, as it was left.
export const chart_href = (name) => `/desk/insights/charts/${encodeURIComponent(name)}`;

// A dashboard, as its reader sees it: a screen of this page.
export const dashboard_href = (name) => `/desk/insights/dashboards/${encodeURIComponent(name)}`;

// Goes to a screen through the host; a caller with no host loads the page. `replace` takes the
// place of the address on screen, for a forward Back should skip.
export function go(host, href, { replace = false } = {}) {
	if (host?.navigate) host.navigate(href, { replace });
	else if (replace) window.location.replace(href);
	else window.location.href = href;
}

// Where a metric opens: its DocType, with the number shown.
export function metric_target(metric) {
	return { doctype: metric.document_type || undefined, metric: metric.name };
}

// A metric's page; a new one with the fields it starts from (Explore's Save as Metric).
export const metric_href = (name) => `/desk/insights/metrics/${encodeURIComponent(name)}`;
export function new_metric_href(doc) {
	return `/desk/insights/metrics/new?doc=${encodeURIComponent(JSON.stringify(doc))}`;
}

// A value as JSON with its keys in order, so two specs that say the same compare equal.
function stable(value) {
	if (Array.isArray(value)) return `[${value.map(stable).join(",")}]`;
	if (value && typeof value === "object")
		return `{${Object.keys(value)
			.sort()
			.map((k) => `${JSON.stringify(k)}:${stable(value[k])}`)
			.join(",")}}`;
	return JSON.stringify(value);
}

/** What a dashboard's run adds to a saved chart, as Explore opens it from a card: the spec the card
 * showed, or null when it is the chart's own (no filter or period of the dashboard's). */
export function run_over_chart(chart_spec, shown_spec) {
	if (!shown_spec || !chart_spec) return shown_spec || null;
	return stable(shown_spec) === stable(chart_spec) ? null : shown_spec;
}
