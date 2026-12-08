// Copyright (c) 2026, Frappe Technologies and contributors
// License: MIT. See LICENSE

frappe.ui.form.on("Data Source", {
	async setup(frm) {
		// the kinds are a registry an app can add to (hook `analytics_source_kinds`): the list says
		// every kind this site knows, not only the built-in ones the DocType names
		const { message } = await frappe.call(
			"frappe.analytics.page.insights.api.get_source_kinds"
		);
		const names = (message || []).map((k) => k.name);
		if (names.length) frm.set_df_property("database_type", "options", names);
	},
	refresh(frm) {
		if (frm.doc.account_can_write) {
			frm.set_intro(
				__(
					"Its account can change data. Every read runs in a read-only transaction, but an account that can only read is safer."
				),
				"orange"
			);
		}
		if (frm.is_new()) return;
		frm.add_custom_button(__("Test Connection"), async () => {
			if (frm.is_dirty()) await frm.save();
			const { message } = await frm.call("test_connection");
			frappe.msgprint({
				title: message.ok ? __("Connected") : __("Not Connected"),
				message: message.message,
				indicator: message.ok ? "green" : "red",
			});
			frm.reload_doc();
		});
	},
});
