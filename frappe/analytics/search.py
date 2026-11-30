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
	"""The charts and metrics that open for the user whose name holds `txt`, each opening its own
	page of Insights. A name that is `txt` ranks first, above Desk's own rows; a name that starts
	with it under Desk's "Search for" row (100), one that holds it lower."""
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
		opens = [(name, title) for name, title in found if not refused(doctype, name)]
		out += [
			{
				"label": label.format(title),
				"value": label.format(title),
				"type": _(doctype),
				"index": rank(title, txt),
				"route": f"/desk/insights/{path}/{quote(name, safe='')}",
			}
			for name, title in opens[:LIMIT]
		]
	return out


def refused(doctype: str, name: str) -> str | None:
	"""Why the page of this chart or metric would refuse the user, in its words; the same call the
	page makes, so the search never offers what will not open (critic 5 #9)."""
	from frappe.analytics import api

	if doctype == "Chart":
		return api.get_chart(name).get("locked")
	return api.get_metric_lock(name)


def rank(title: str, txt: str) -> int:
	"""The hook's `index` is on Desk's own scale. Desk ranks its rows by `fuzzy_match.js`, whose
	score grows with the text: 100, 15 for the first letter, and at most 25 + 30 + 30 a letter.
	A name that is `txt` ranks above that ceiling, so Enter opens it."""
	title, txt = title.casefold(), txt.casefold()
	if title == txt:
		return 100 + 15 + 85 * len(txt) + 1
	return 90 if title.startswith(txt) else 70
