"""Desk's search finds a chart and a metric by its name, through the `awesomebar_search` hook. A
dashboard is already found: boot lists the dashboards (`frappe.boot.dashboards`)."""

from urllib.parse import quote

import frappe
from frappe import _
from frappe.analytics import is_enabled
from frappe.analytics.terms import like_text

# what a search reads of each, and lists, best first
READ, LIMIT = 20, 5


def awesomebar_search(txt: str) -> list[dict]:
	"""The charts and metrics the user may read whose name holds `txt`, each opening its own page of
	Insights. A name that is `txt` ranks above Desk's "Search for" row (100), a name that starts with
	it under that row, one that holds it lower."""
	if not is_enabled():
		return []
	like = f"%{like_text(txt)}%"
	out = []
	for doctype, title_field, label, path in (
		("Chart", "chart_name", _("{0} Chart"), "charts"),
		("Metric", "metric_name", _("{0} Metric"), "metrics"),
	):
		if not frappe.has_permission(doctype, "read"):
			continue
		found = frappe.get_list(
			doctype,
			filters=[[title_field, "like", like]],
			fields=["name", title_field],
			order_by=f"{title_field} asc",
			limit=READ,
			as_list=True,
		)
		found = sorted(found, key=lambda row: -rank(row[1], txt))
		out += [
			{
				"label": label.format(title),
				"value": label.format(title),
				"type": _(doctype),
				"index": rank(title, txt),
				"route": f"/desk/insights/{path}/{quote(name, safe='')}",
			}
			for name, title in found[:LIMIT]
		]
	return out


def rank(title: str, txt: str) -> int:
	title, txt = title.casefold(), txt.casefold()
	if title == txt:
		return 110
	return 90 if title.startswith(txt) else 70
