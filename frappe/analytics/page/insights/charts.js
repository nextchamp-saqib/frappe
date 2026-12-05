// Writing Charts and putting them on Dashboards: through the standard document calls and
// `save_as_read`, whose validate checks a Chart's spec, and `Dashboard.add_chart`.
import { call } from "frappe-ui";

/**
 * Saves `values` over a Chart, Dashboard or Metric as the screen read it at `modified`: one changed
 * since is refused with a `TimestampMismatchError` (`errors.is_changed_since`), as a form's save is.
 * Resolves to the saved document, whose `modified` the next save sends.
 */
export function save_as_read(doctype, name, values, modified) {
	return call("frappe.analytics.page.insights.api.save_as_read", {
		doctype,
		name,
		values,
		modified,
	});
}

/** A Chart, new or (with `chart`, `{name, modified}` as read) changed: `{name, modified}`. */
export async function write_chart({ title, chart_type, spec, options = {} }, chart = null) {
	const fields = {
		chart_name: title,
		chart_type,
		spec: JSON.stringify(spec),
		options: JSON.stringify(options),
	};
	const doc = chart
		? await save_as_read("Chart", chart.name, fields, chart.modified)
		: await call("frappe.client.insert", { doc: { doctype: "Chart", ...fields } });
	return { name: doc.name, modified: doc.modified };
}

/** The chart at the end of the dashboard, unless it is there already: `{added}`. */
export function add_chart(dashboard, chart, width = "Half") {
	return call("run_doc_method", {
		dt: "Dashboard",
		dn: dashboard,
		method: "add_chart",
		args: JSON.stringify({ chart, width }),
	});
}

/** A new dashboard with the chart on it; returns its name. */
export async function new_dashboard_with(dashboard_name, chart, width = "Half") {
	const doc = await call("frappe.client.insert", {
		doc: {
			doctype: "Dashboard",
			dashboard_name,
			module: "Analytics", // opens in the Insights sidebar, not the user's last one
			items: [{ item_type: "Chart", chart, width }],
		},
	});
	return doc.name;
}
