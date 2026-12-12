# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A figure opened by another column (R493): the values of a chart, narrowed to the point a reader
clicked (a row, a bar, a slice), grouped by a column of the figure's source or of a source it
links to: a region's countries, an item group's items. It runs as the chart runs, through the
engine: the chart's filters, a dashboard's filters and period, the reader's User Permissions, a
far source pushed down and its result kept. `columns` lists what a reader may open it by; any
other column is refused before anything is read."""

from dataclasses import replace

import frappe
from frappe import _
from frappe.analytics import engine
from frappe.analytics.api import describe
from frappe.analytics.spec import (
	AggregateMetric,
	FieldGroup,
	Filter,
	FormulaMetric,
	Order,
	RangeGroup,
	Source,
	Spec,
	parse,
)

# the rows a breakdown shows, the largest first; the rest are counted
MAX_ROWS = 100
# what a figure is opened by: a value that names a thing, not an amount or a day
KINDS = ("Link", "Select", "Data", "Check", "Dynamic Link")


def source_of(spec: Spec, metric: str | None = None) -> Source | None:
	"""The one source the figure's value reads, a formula's parts all of it; None when its parts
	read two sources (a column of one is not a column of the other) or it reads an earlier step."""
	q = engine.Query(spec)
	key = metric or q.requested[0].key
	m = q.metrics.get(key)
	if m is None:
		frappe.throw(_("{0} is not a value of this chart").format(frappe.bold(key)))
	leaves, todo = [], [m]
	while todo:
		m = todo.pop()
		if isinstance(m, FormulaMetric):
			todo += q.parts_of(m)
		elif isinstance(m, AggregateMetric):
			leaves.append(m)
	sources = {
		(leaf.dataset, None, None) if leaf.dataset else (None, leaf.doctype, leaf.parent_doctype)
		for leaf in leaves
	}
	if len(sources) != 1 or any(leaf.step and not leaf.dataset for leaf in leaves):
		return None
	dataset, doctype, parent = sources.pop()
	if dataset:
		return Source(dataset=dataset)
	return Source(doctype=doctype, parent_doctype=parent) if doctype else None


def columns(spec: Spec, metric: str | None = None) -> list[dict]:
	"""The columns a reader may open the figure by, as the pickers list a source's fields: its own,
	then through each Link the fields of what it reaches, one level. Only what the reader may read:
	a field above their level, or a DocType or a Dataset they may not read, is not listed. A column
	the chart groups by already is left out."""
	source = source_of(spec, metric)
	if source is None:
		return []
	grouped = {g.key for g in spec.group_by}
	out = []
	for f in describe(source, {})["fields"]:
		if f.get("locked") or f.get("is_date") or f.get("fieldtype") not in KINDS:
			continue
		if not f.get("can_group", True) or f["fieldname"] in grouped or f["fieldname"] == "name":
			continue
		out.append({k: f.get(k) for k in ("fieldname", "label", "fieldtype", "options", "via")})
	return out


def narrowed(spec: Spec, point: dict, by: str, metric: str | None = None, offered=None) -> Spec:
	"""The chart's spec narrowed to the point's groups (each a filter) and grouped by `by`, the
	figure's value first, largest first. Its time stays: the point's period is picked from its rows,
	so a change against the period before still has one."""
	if point.get("others"):
		frappe.throw(_("The rows behind Others are not listed. Pick one of the groups."))
	offered = columns(spec, metric) if offered is None else offered
	if by not in {c["fieldname"] for c in offered}:
		frappe.throw(
			_("{0} is not a column this figure can be opened by").format(frappe.bold(by)),
			frappe.PermissionError,
		)
	groups = {g.key: g for g in spec.group_by}
	filters = list(spec.filters)
	for key, value in (point.get("group") or {}).items():
		g = groups.get(key)
		if isinstance(g, FieldGroup):
			filters.append(
				Filter(g.field, "is", "not set") if value in (None, "") else Filter(g.field, "=", value)
			)
		elif isinstance(g, RangeGroup):
			r = next((r for r in g.ranges if r.label == value), None)
			if r is None:
				frappe.throw(_("{0} is not a range of {1}").format(frappe.bold(value), g.label or g.field))
			if r.start is not None:
				filters.append(Filter(g.field, ">=", r.start))
			if r.end is not None:
				filters.append(Filter(g.field, "<", r.end))
		elif g is None:
			frappe.throw(_("{0} is not a grouping of this chart").format(frappe.bold(key)))
		else:
			frappe.throw(_("A figure of each member of a list is not opened by another column"))
	key = metric or engine.Query(spec).requested[0].key
	return replace(
		spec,
		group_by=(FieldGroup(by),),
		filters=tuple(filters),
		order_by=(Order(key, "desc"),),
		limit=None,
		rank_by=None,
		other=False,
	)


def breakdown(spec, point: dict | None, by: str, metric: str | None = None, options=None) -> dict:
	"""The figure at `point` by `by`: the engine's result for that point, the time column left out,
	the first `MAX_ROWS` groups by the value, and `spec`, the narrowed spec a row of it opens
	from, a level deeper."""
	if not isinstance(spec, Spec):
		spec = parse(spec)
	point = frappe._dict(point or {})
	metric = metric or point.get("metric")
	offered = columns(spec, metric)
	inner = narrowed(spec, point, by, metric, offered)
	result = engine.run(inner, options)
	if result.get("refused") or result.get("not_permitted"):
		return {**result, "spec": inner}
	rows, columns_ = result["rows"], result["columns"]
	time = point.get("time")
	if inner.interval and columns_ and columns_[0].get("kind") == "time":
		if time is not None:
			rows = [r for r in rows if r[0] is not None and str(r[0])[:19] == str(time)[:19]]
		else:
			# a chart over time opened as a whole: its last period, as a Number reads it
			last = max((r[0] for r in rows if r[0] is not None), default=None)
			rows = [r for r in rows if r[0] == last]
			time = last
		rows = [r[1:] for r in rows]
		# the same days before are said of the running period only: a settled one is against the
		# whole period before
		columns_ = [
			c
			if not c.get("against_days") or str(c["against_days"]["period"])[:10] == str(time)[:10]
			else {k: v for k, v in c.items() if k != "against_days"}
			for c in columns_[1:]
		]
		result = {**result, "time": time}
	at = next((i for i, c in enumerate(columns_) if c["name"] == (metric or inner.order_by[0].by)), None)
	if at is not None:
		# the largest first, an empty value last, as the engine orders a period's rows
		rows = sorted(rows, key=lambda r: (r[at] is None, -(r[at] or 0) if _number(r[at]) else 0))
	return {
		**result,
		"columns": columns_,
		"rows": rows[:MAX_ROWS],
		"total_rows": len(rows),
		"by": next((c for c in offered if c["fieldname"] == by), {"fieldname": by}),
		"spec": inner,
	}


def _number(v) -> bool:
	return isinstance(v, int | float) and not isinstance(v, bool)
