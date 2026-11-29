"""Who may change a dashboard, a metric or a chart, for the screen to say to one who may only read it."""

import frappe
from frappe import _
from frappe.analytics import check_enabled
from frappe.utils import get_fullname

DOCTYPES = ("Dashboard", "Metric", "Chart")


@frappe.whitelist()
@frappe.read_only()
def who_can_change(doctype: str, name: str) -> dict:
	"""The roles that may write `name` and, when a role may write only what its user made, the name
	of its owner. Only for one who may read it."""
	check_enabled()
	if doctype not in DOCTYPES:
		frappe.throw(_("Not a DocType of Insights: {0}").format(doctype), frappe.PermissionError)
	doc = frappe.read_doc(doctype, name)
	roles, owner = [], None
	for p in frappe.get_meta(doctype).permissions:
		if not p.write or p.permlevel:
			continue
		if p.if_owner:
			if p.role in frappe.get_roles(doc.owner):
				owner = get_fullname(doc.owner)
		elif p.role not in roles:
			roles.append(p.role)
	return {"roles": [_(r) for r in roles], "owner": owner}
