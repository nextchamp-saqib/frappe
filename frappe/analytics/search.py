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
		kind_field = "chart_type" if doctype == "Chart" else "type"
		found = frappe.get_list(
			doctype,
			filters=[[title_field, "like", like]],
			fields=["name", title_field, kind_field],
			order_by=f"{title_field} asc",
			limit=READ,
			as_list=True,
		)
		found = sorted(found, key=lambda row: -rank(row[1], txt))
		opens = [row for row in found if not refused(doctype, row[0])][:LIMIT]
		titles = [title for _name, title, _kind in opens]
		out += [
			{
				"label": named(label, title, kind, doctype, titles),
				"value": named(label, title, kind, doctype, titles),
				"type": _(doctype),
				"index": rank(title, txt),
				"route": f"/desk/insights/{path}/{quote(name, safe='')}",
			}
			for name, title, kind in opens
		]
	return out


def named(label: str, title: str, kind: str | None, doctype: str, titles: list[str]) -> str:
	"""A row's label; two charts of one name are told apart by their type, as home's search shows
	them ("Net Sales · Bar"), so two rows never read alike (grammar N4, critic 6 #8)."""
	if doctype == "Chart" and kind and titles.count(title) > 1:
		return label.format(_("{0} · {1}").format(title, _(kind)))
	return label.format(title)


def refused(doctype: str, name: str) -> str | None:
	"""Why the page of this chart or metric would refuse the user, in its words; the same call the
	page makes, so the search never offers what will not open (critic 5 #9)."""
	from frappe.analytics.page.insights import api as page_api

	if doctype == "Chart":
		return page_api.get_chart(name).get("locked")
	return page_api.get_metric_lock(name)


def rank(title: str, txt: str) -> int:
	"""The hook's `index` is on Desk's own scale. Desk ranks its rows by `fuzzy_match.js`, whose
	score grows with the text: 100, 15 for the first letter, and at most 25 + 30 + 30 a letter.
	A name that is `txt` ranks above that ceiling, so Enter opens it."""
	title, txt = title.casefold(), txt.casefold()
	if title == txt:
		return 100 + 15 + 85 * len(txt) + 1
	return 90 if title.startswith(txt) else 70
