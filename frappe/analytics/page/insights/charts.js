// Writing Charts and putting them on Dashboards: through the standard document calls, whose
// validate checks a Chart's spec, and `Dashboard.add_chart`.
import { call } from "frappe-ui";

/** A Chart, new or (with `name`) changed; returns its name. */
export async function write_chart({ title, chart_type, spec, options = {} }, name = null) {
	const fields = {
		chart_name: title,
		chart_type,
		spec: JSON.stringify(spec),
		options: JSON.stringify(options),
	};
	const doc = name
		? await call("frappe.client.set_value", { doctype: "Chart", name, fieldname: fields })
		: await call("frappe.client.insert", { doc: { doctype: "Chart", ...fields } });
	return doc.name;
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
