// The addresses of the Insights page's screens. Explore:
// /desk/insights/explore[/<DocType>] with query parameters `filters` (Desk's filter list),
// `metric`, `chart`, `spec` (a query spec), `chart_type` (how a `spec` is drawn; Flow's links
// send it) and `left_out` (what a dashboard's card ran that the spec cannot hold, in words),
// each JSON when it is not a plain name. Every door
// to a screen builds its link here, and goes there through the host (`useHost().navigate`).

export function explore_href({ doctype, dataset, filters, metric, chart, spec, left_out } = {}) {
	let path = "/desk/insights/explore";
	if (doctype) path += "/" + encodeURIComponent(doctype);
	const params = new URLSearchParams();
	// a Dataset by a parameter: the path's first part is a DocType's name, and "Dataset" is one
	if (dataset) params.set("dataset", dataset);
	if (filters?.length) params.set("filters", JSON.stringify(filters));
	if (metric) params.set("metric", metric);
	if (chart) params.set("chart", chart);
	if (spec) params.set("spec", JSON.stringify(spec));
	if (left_out?.length) params.set("left_out", JSON.stringify(left_out));
	const query = params.toString();
	return query ? `${path}?${query}` : path;
}

// Why Explore opens on a DocType, when a pick says so: the person picked it (`fresh`: it starts
// there, and work left unsaved on it stays offered, not laid over the new start), or asked for kept
// work (`kept`, its key). Opened by its address alone (a reload, Back, a link) the work there comes
// back (ticket 114).
let intent = null;
export function explore_intent(doctype, how) {
	intent = { doctype, ...how };
}
/** The pick that opened this DocType, taken once; null when the address alone opened it. */
export function take_explore_intent(doctype) {
	const i = intent;
	intent = null;
	return i?.doctype === doctype ? i : null;
}

// A saved chart opens in Explore, as it was left.
export const chart_href = (name) => `/desk/insights/charts/${encodeURIComponent(name)}`;

// A dashboard, as its reader sees it: a screen of this page.
export const dashboard_href = (name) => `/desk/insights/dashboards/${encodeURIComponent(name)}`;
// One of Desk's own dashboards (its charts and number cards, which Insights does not draw) opens at
// Desk's own address (critic 5 #11); a row that says `desk_view` is one.
export const desk_dashboard_href = (name) => `/desk/dashboard-view/${encodeURIComponent(name)}`;
export const dashboard_door = (d) => (d.desk_view ? desk_dashboard_href : dashboard_href)(d.name);

// A refusal's ways out, the same for a chart, a metric and a dashboard (grammar T6, critic 5 #20):
// Home, or Explore something the person can read. `__` is the screen's translate.
export const refused_ways = (__) => [
	{ key: "home", label: __("Home"), icon: "lucide-house" },
	{ key: "explore", label: __("Explore"), icon: "lucide-compass" },
];
export const refused_detail = (__) =>
	__("Ask your System Manager for access, or explore something you can read.");
/** What a refusal shows where its caller says nothing (result_state.vue): the one line of what to
 * do and the ways out, which go where they say (`own`). A caller's own words and buttons stand. */
export function refusal_parts({ detail = "", actions = null } = {}, __) {
	return {
		detail: detail || refused_detail(__),
		actions: actions || refused_ways(__),
		own: !actions,
	};
}
export const refused_go = (host, key) =>
	go(host, key === "home" ? "/desk/insights" : explore_href());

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

// A metric's page; a new one with the spec it starts from and the name offered for it (Explore's
// Save as Metric).
export const metric_href = (name) => `/desk/insights/metrics/${encodeURIComponent(name)}`;
// A Dataset's page, where its writer writes it and a reader reads its columns.
export const dataset_href = (name) => `/desk/insights/datasets/${encodeURIComponent(name)}`;
export function new_metric_href({ spec, name }) {
	const query = new URLSearchParams({ spec: JSON.stringify(spec) });
	if (name) query.set("name", name);
	return `/desk/insights/metrics/new?${query}`;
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

/** What the dashboard's run changed of a saved chart, so Explore's note names only that:
 * "filters", "period", "both", or null. */
export function run_over_words(chart_spec, shown_spec) {
	const differs = (k) => stable(k(shown_spec) ?? null) !== stable(k(chart_spec) ?? null);
	const filters = differs((s) => (s?.filters?.length ? s.filters : null));
	const period = differs((s) => s?.time?.range);
	return filters && period ? "both" : filters ? "filters" : period ? "period" : null;
}
