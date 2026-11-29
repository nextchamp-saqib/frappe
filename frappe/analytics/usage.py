# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""What names what: the one reader of which Charts and formula Metrics name a Metric.

About's "Used in", the refusal to delete a Metric in use and the rewrite after a rename all read it
here, as the database holds it, without the session user's permissions: the callers filter.
"""

import json

import frappe
from frappe.analytics.spec import FORMULA_REF, parse_stored, saved_metrics
from frappe.analytics.terms import like_text


def formulas_naming(metric: str) -> list[str]:
	"""The formula Metrics whose formula names `metric`."""
	rows = frappe.get_all(
		"Metric",
		filters={"type": "Formula", "formula": ["like", f"%{{{like_text(metric)}}}%"]},
		fields=["name", "formula"],
	)
	return [r.name for r in rows if metric in FORMULA_REF.findall(r.formula or "")]


def charts_naming(names: set[str]) -> list[dict]:
	"""The Charts whose spec (its steps included) reads one of the Metrics `names`."""
	if not names:
		return []
	# a spec holds a name as text or as JSON escapes it: a spec with neither cannot name it
	spelt = {s for n in names for s in (n, json.dumps(n)[1:-1])}
	out = []
	for c in frappe.get_all(
		"Chart",
		or_filters=[["spec", "like", f"%{like_text(s)}%"] for s in sorted(spelt)],
		fields=["name", "chart_name", "chart_type", "spec"],
	):
		try:
			used = saved_metrics(parse_stored(c.spec, c.chart_type))
		except frappe.ValidationError:
			# a spec this version cannot read names nothing it can rewrite
			frappe.clear_last_message()
			continue
		if used & names:
			out.append({"name": c.name, "title": c.chart_name, "chart_type": c.chart_type})
	return out


def metric_users(metric: str) -> dict:
	"""The formula Metrics that name `metric`, and the Charts that read it, directly or through
	one of those formulas."""
	formulas = formulas_naming(metric)
	return {"metrics": formulas, "charts": charts_naming({metric, *formulas})}
