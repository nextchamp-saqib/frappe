// Copyright (c) 2026, Frappe Technologies and contributors
// License: MIT. See LICENSE

// A metric opens on its page in Insights, which draws and changes it; a new one starts there too.
frappe.listview_settings["Metric"] = {
	primary_action: () => frappe.set_route("/desk/insights/metrics/new"),
	get_form_link: (doc) => `/desk/insights/metrics/${encodeURIComponent(doc.name)}`,
};
