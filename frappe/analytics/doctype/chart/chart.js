// Copyright (c) 2026, Frappe Technologies and contributors
// License: MIT. See LICENSE

// The Chart form keeps a chart's record; Explore draws it and changes it.
frappe.ui.form.on("Chart", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Open in Explore"), () =>
			frappe.set_route(["insights", "charts", frm.doc.name])
		);
	},
});
