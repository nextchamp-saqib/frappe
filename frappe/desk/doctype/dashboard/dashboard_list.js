frappe.listview_settings["Dashboard"] = {
	button: {
		show(doc) {
			return doc.name;
		},
		get_label() {
			return frappe.utils.icon("layout-dashboard", "sm");
		},
		get_description(doc) {
			return __("View {0}", [`${doc.name}`]);
		},
		action(doc) {
			frappe.set_route("dashboard-view", doc.name);
		},
	},
};

if (frappe.defaults.is_enabled("enable_analytics")) {
	// a row opens the dashboard itself; its menu has "Open as form"
	frappe.listview_settings["Dashboard"].get_form_link = (doc) =>
		`/desk/insights/dashboards/${encodeURIComponent(doc.name)}`;
}
