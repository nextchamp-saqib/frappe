import frappe
from frappe.utils.global_search import rebuild_for_doctype


def execute():
	"""Desk's search finds a Chart or a Metric by its name, as it finds a Dashboard. A new site takes
	them from the hook's Default list; an existing one keeps its own list, so they are added to it,
	and their records indexed."""
	settings = frappe.get_single("Global Search Settings")
	listed = {row.document_type for row in settings.allowed_in_global_search}
	added = [d for d in ("Chart", "Metric") if d not in listed and frappe.db.exists("DocType", d)]
	for doctype in added:
		settings.append("allowed_in_global_search", {"document_type": doctype})
	if added:
		settings.save(ignore_permissions=True)
	for doctype in ("Chart", "Metric"):
		if frappe.db.exists("DocType", doctype):
			rebuild_for_doctype(doctype)
