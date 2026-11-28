import json
from pathlib import Path

import frappe
from frappe import _
from frappe.analytics import MODULE


def execute():
	"""Stop migrate when the site already has a DocType named as one the Analytics module adds.

	Syncing the module's DocType would replace the site's own, whose fields would then be lost."""
	names = analytics_doctypes()
	taken = frappe.get_all(
		"DocType",
		filters={"name": ("in", names)},
		or_filters={"module": ("!=", MODULE), "custom": 1},
		fields=["name", "module"],
		order_by="name asc",
	)
	if not taken:
		return

	rows = "\n".join(f"- {d.name} ({d.module})" for d in taken)
	frappe.throw(
		_(
			"This version of Frappe adds DocTypes with these names, and this site already has its own:\n{0}\nMigrating would replace them, and their fields would be lost. Rename each of yours, for example in the console with {1}, then migrate again."
		).format(rows, 'frappe.rename_doc("DocType", old_name, new_name)'),
		title=_("DocType Names Taken"),
	)


def analytics_doctypes() -> list[str]:
	folder = Path(frappe.get_module_path(MODULE), "doctype")
	return sorted(
		json.loads(path.read_text())["name"]
		for path in folder.glob("*/*.json")
		if path.stem == path.parent.name
	)
