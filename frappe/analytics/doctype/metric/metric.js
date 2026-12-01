// Copyright (c) 2026, Frappe Technologies and contributors
// License: MIT. See LICENSE

// The Metric form keeps a metric's record, its spec as JSON: its page in Insights draws it and
// changes it.

frappe.ui.form.on("Metric", {
	refresh(frm) {
		if (!frm.is_new())
			frm.add_custom_button(__("Open its page"), () =>
				frappe.set_route(["insights", "metrics", frm.doc.name])
			);
	},
});
