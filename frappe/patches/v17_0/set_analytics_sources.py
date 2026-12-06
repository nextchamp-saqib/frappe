import frappe


def execute():
	"""Keep what each Chart and Metric reads beside its spec, as a save does, for their lists
	(`frappe.analytics.api.list_conditions`)."""
	for doctype in ("Metric", "Chart"):
		for name in frappe.get_all(doctype, pluck="name"):
			doc = frappe.get_doc(doctype, name)
			doc.run_method("before_validate")
			doc.update_child_table("sources")
