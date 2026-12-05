// Copyright (c) 2026, Frappe Technologies and contributors
// License: MIT. See LICENSE

frappe.ui.form.on("Data Source", {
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
