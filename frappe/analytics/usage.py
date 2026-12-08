# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""What names what: the one reader of which Charts and formula Metrics name a Metric, and of which
Charts and Metrics read a Dataset.

About's "Used in", the refusal to delete a Metric or a Dataset in use and the rewrite after a rename
all read it here, as the database holds it, without the session user's permissions: the callers
filter.
"""

import json

import frappe
from frappe.analytics.spec import datasets_read, parse_stored, parse_stored_metric, saved_metrics
from frappe.analytics.terms import like_text


def formulas_naming(metric: str) -> list[str]:
	"""The formula and variant Metrics one of whose parts is `metric`."""
	out = []
	for m in frappe.get_all(
		"Metric",
		# a variant is the formula of its one part
		filters={"type": ["in", ["Formula", "Variant"]]},
		or_filters=[["spec", "like", f"%{like_text(s)}%"] for s in sorted(_spelt({metric}))],
		fields=["name", "spec"],
	):
		try:
			parts = parse_stored_metric(m.spec, m.name).parts
		except frappe.ValidationError:
			# a spec this version cannot read names nothing it can rewrite
			frappe.clear_last_message()
			continue
		if any(getattr(p, "metric", None) == metric for p in parts):
			out.append(m.name)
	return out


def _spelt(names: set[str]) -> set[str]:
	"""Each name as text and as JSON escapes it: a spec with neither cannot name it."""
	return {s for n in names for s in (n, json.dumps(n)[1:-1])}


def charts_naming(names: set[str]) -> list[dict]:
	"""The Charts whose spec (its steps included) reads one of the Metrics `names`."""
	if not names:
		return []
	spelt = _spelt(names)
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
	"""The formula Metrics that name `metric`, the Charts that read it, directly or through one of
	those formulas, and the Datasets whose steps read it."""
	formulas = formulas_naming(metric)
	return {
		"metrics": formulas,
		"charts": charts_naming({metric, *formulas}),
		"datasets": datasets_reading("Metric", metric),
	}


def datasets_reading(source_type: str, name: str) -> list[str]:
	"""The Datasets defined in steps whose steps read the Metric or saved column `name`, as their
	sources say (`api.set_sources`)."""
	return frappe.get_all(
		"Analytics Source",
		filters={
			"parenttype": "Dataset",
			"parentfield": "sources",
			"source_type": source_type,
			"source": name,
		},
		pluck="parent",
		order_by="parent asc",
		distinct=True,
	)


def dataset_users(dataset: str) -> dict:
	"""The Metrics and the Charts whose spec reads the Dataset `dataset`, its steps and formulas'
	parts included. A Chart that reads it only through a saved Metric is that Metric's."""
	like = [["spec", "like", f"%{like_text(s)}%"] for s in sorted(_spelt({dataset}))]
	metrics, charts = [], []
	for m in frappe.get_all("Metric", or_filters=like, fields=["name", "spec"]):
		try:
			if dataset in datasets_read(parse_stored_metric(m.spec, m.name)):
				metrics.append(m.name)
		except frappe.ValidationError:
			frappe.clear_last_message()
	for c in frappe.get_all("Chart", or_filters=like, fields=["name", "chart_name", "chart_type", "spec"]):
		try:
			if dataset in datasets_read(parse_stored(c.spec, c.chart_type)):
				charts.append({"name": c.name, "title": c.chart_name, "chart_type": c.chart_type})
		except frappe.ValidationError:
			frappe.clear_last_message()
	return {"metrics": metrics, "charts": charts}
