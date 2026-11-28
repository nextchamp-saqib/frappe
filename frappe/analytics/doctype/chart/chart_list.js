// Copyright (c) 2026, Frappe Technologies and contributors
// License: MIT. See LICENSE

// A chart opens in Explore, the one screen that draws and changes it; a new one starts there too.
frappe.listview_settings["Chart"] = {
	primary_action: () => frappe.set_route("/desk/insights/explore"),
	get_form_link: (doc) => `/desk/insights/charts/${encodeURIComponent(doc.name)}`,
};
