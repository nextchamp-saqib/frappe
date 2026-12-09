# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The rows behind a point of a chart: the documents a DocType metric counted, the rows of an
earlier step a metric on it read, or a formula's parts. `rows(spec, point, metric)` takes the spec
of the chart and the point as the chart emits it (`{metric, time, group: {key: value}}`), where
`metric` is a metric's key."""

import datetime
import json
from dataclasses import replace

from pypika import Order

import frappe
from frappe import _
from frappe.analytics import engine
from frappe.analytics.currency import currency_columns
from frappe.analytics.frappe_sites import no_column_words
from frappe.analytics.links import Links, derived_group_column, fields_by_label, need_read
from frappe.analytics.periods import end_before, moment_before, period_last, period_span, period_start
from frappe.analytics.spec import (
	FORMULA_REF,
	AggregateMetric,
	DateRange,
	DocTypeStep,
	FormulaMetric,
	Spec,
	Time,
	dump,
	parse,
)
from frappe.analytics.steps import StepQuery
from frappe.analytics.terms import as_json_value, column_of, like_text
from frappe.utils import getdate

MAX_LIMIT = 500


def rows(spec: Spec, point=None, metric=None, start=0, limit=50, options=None) -> dict:
	if not isinstance(spec, Spec):
		spec = parse(spec)
	point = frappe._dict(point or {})
	if point.get("others"):
		frappe.throw(_("The rows behind Others are not listed. Pick one of the groups."))
	group = point.get("group") or {}
	if not isinstance(group, dict):
		frappe.throw(_("A point's group must be an object of group values"))
	start = max(0, int(start or 0))
	limit = max(1, min(int(limit or 50), MAX_LIMIT))

	q = engine.Query(spec, options=options)
	key = metric or point.get("metric") or q.requested[0].key
	m = q.metrics.get(key)
	if m is None:
		frappe.throw(_("{0} is not a metric of this query").format(frappe.bold(key)))

	if isinstance(m, FormulaMetric):
		return formula_parts(q, m, point)
	step = q.steps.get(m.step)
	if isinstance(step, DocTypeStep) and step.summed:
		# a point's own records, each beside its amount in one currency, not the sums the value read
		q.steps[m.step] = replace(
			step, fields=("name", *(f for f in step.fields if f != "name")), summed=None
		)
	if m.step and point.get("time") is not None and not q.interval:
		# a step's period grouped again is drawn as time (`StepQuery.column_meta`): its point is that group
		step = q.load_step(m.step)
		for g in q.group_keys:
			if g not in group and (step.columns.get(g) or {}).get("interval"):
				group = {**group, g: point["time"]}
	behind = Behind(q, m, point, group)
	if m.step:
		out = behind.step_rows(start, limit)
	else:
		out = behind.doctype_rows(start, limit)
	out.update(
		{
			"metric": m.key,
			"start": start,
			"limit": limit,
			"skipped_filters": q.skipped_filters,
		}
	)
	return out


def formula_parts(q, m, point) -> dict:
	if refused := q.run().get("refused"):
		return {"metric": m.key, "kind": "formula", "refused": refused}
	q.compute(m)
	key = point_key(q, point)
	parts = []
	for part_id in q.refs[m.key].values():
		part = q.metrics[part_id]
		aggregate = isinstance(part, AggregateMetric)
		parts.append(
			{
				"metric": part_id,
				"label": part.label,
				"type": "Aggregate" if aggregate else "Formula",
				"source": (part.dataset or part.step or part.doctype) if aggregate else None,
				"step": bool(aggregate and part.step and not part.dataset),
				"value": q.value_of(part, key),
				# how its value prints: format, precision and currency
				"column": engine.metric_column(part, q),
				# a part on a Dataset: its source names the Dataset
				**({"dataset": True} if aggregate and part.dataset else {}),
			}
		)
	return {
		"metric": m.key,
		"kind": "formula",
		"formula": m.formula,
		# the formula as a reader says it: "Net Sales ÷ Sales Invoices"
		"formula_text": readable_formula(
			m.formula, {ref: q.metrics[i].label for ref, i in q.refs[m.key].items()}
		),
		"column": engine.metric_column(m, q),
		"value": q.value_of(m, key),
		"parts": parts,
		"skipped_filters": q.skipped_filters,
	}


def readable_formula(formula: str, labels: dict | None = None) -> str:
	"""Only the operators between metric names change: a hyphen in a name stays a hyphen. A
	reference reads as its metric's label when `labels` gives one."""
	signs = {"/": " \u00f7 ", "*": " \u00d7 ", "-": " \u2212 ", "+": " + "}
	parts = FORMULA_REF.split(formula or "")
	labels = labels or {}
	# split keeps each {name}'s inside at the odd places
	out = [labels.get(p, p) if i % 2 else "".join(signs.get(ch, ch) for ch in p) for i, p in enumerate(parts)]
	return " ".join("".join(out).split())


def as_moment(value, end=False):
	"""A bound as a datetime: a day starts at its first moment, or, as an end, runs to its last."""
	if value is None or isinstance(value, datetime.datetime):
		return value
	return datetime.datetime.combine(value, datetime.time.max if end else datetime.time.min)


def point_key(q, point) -> tuple:
	key = []
	if q.interval:
		key.append(point.get("time"))
	group = point.get("group") or {}
	for g in q.group_keys:
		key.append(group.get(g))
	return tuple(key)


class Behind:
	def __init__(self, q, metric, point, group):
		self.q = q
		self.metric = metric
		self.point = point
		self.group = group

	def time_range(self):
		"""The dates the point covers: its period, cut to the spec's timespan; or the timespan
		alone when the point has no time. None when neither applies."""
		q = self.q
		start, end = q.date_bounds()
		period = None
		if q.interval == "hour" and self.point.get("time"):
			period = period_span("hour", self.point["time"])
		elif q.interval and self.point.get("time"):
			# the point's period starts where the database's truncation started it
			first = getdate(self.point["time"])
			period = (first, period_last(q.interval, first))
		if q.hourly():
			# a range or a period of hours: every bound a datetime, a day's end its last moment
			start, end = as_moment(start), as_moment(end, end=True)
			if period:
				period = (as_moment(period[0]), as_moment(period[1], end=True))
		if period:
			out = max(period[0], start or period[0]), min(period[1], end or period[1])
		elif start and end:
			out = start, end
		elif q.is_snapshot(self.metric):
			return self.grain_read(None)
		else:
			return None
		if kind := self.metric.offset:
			# a value read a period or a year before: the rows of that period
			out = moment_before(kind, q.interval, out[0]), end_before(kind, q.interval, out[1])
		if q.is_snapshot(self.metric):
			return self.grain_read(out) or out
		return out

	def grain_read(self, bounds):
		"""A level's point is its last grain with rows in `bounds` (any time for None), the whole
		value's as the engine reads it: the days of that grain, None when it has no rows."""
		q, m = self.q, self.metric
		given = q.given.get(m.key)
		if given is None:
			return None
		time = Time(None, DateRange(str(bounds[0]), str(bounds[1]))) if bounds else None
		spec = replace(q.spec, metrics=(replace(given, offset=None),), group_by=(), time=time)
		spec = replace(spec, order_by=(), limit=None, other=False)
		result = engine.run(spec, replace(q.options, time_range=None, any_time=False, interval=None))
		at = next((c.get("at") for c in result["columns"] if c["kind"] == "metric"), None)
		if not isinstance(at, str):
			return None
		first = period_start(m.grain, getdate(at))
		return first, period_last(m.grain, first)

	def time_filters(self, has_field, datetime_field=False):
		"""The conditions on the metric's date field, as one `between` where possible."""
		metric = self.metric
		time_range = self.time_range()
		if time_range is None:
			if self.q.range:
				filters = []
				self.q.time_filter(metric, filters, has_field)
				return filters
			return []
		if not metric.date_field:
			frappe.throw(_("Metric {0} has no date field").format(metric.label))
		first, last = (str(d) for d in time_range)
		if datetime_field and not isinstance(time_range[1], datetime.datetime):
			last = f"{last} 23:59:59.999999"
		return [[metric.date_field, "between", [first, last]]]

	def group_filters(self):
		out = []
		for g in self.q.group_keys:
			if g not in self.group or g in self.q.each:
				continue
			value = self.group[g]
			out.append([g, "is", "not set"] if value in (None, "") else [g, "=", value])
		return out

	def each_conditions(self, doctype: str) -> list:
		"""A point's member of a list column: the records that hold it, or, for the empty group, the
		ones that hold none."""
		table = frappe.qb.DocType(doctype)
		out = []
		for key, g in self.q.each.items():
			if key not in self.group:
				continue
			column, member = table[g.field], self.group[key]
			if member in (None, ""):
				# what Desk leaves when the last member goes, or never wrote one
				out.append(column.isnull() | column.isin(["", "[]" if g.field == "_assign" else ","]))
			elif g.field == "_assign":
				out.append(column.like(f'%"{like_text(json.dumps(member)[1:-1])}"%'))
			else:
				# Desk writes `a,b`; older records hold `,a,b`
				tag = like_text(member)
				out.append(
					(column == member)
					| column.like(f"{tag},%")
					| column.like(f"%,{tag},%")
					| column.like(f"%,{tag}")
				)
		return out

	# a metric on a DocType

	def doctype_rows(self, start, limit) -> dict:
		q, metric = self.q, self.metric
		doctype = metric.doctype
		meta = frappe.get_meta(doctype)
		derived = q.derived
		parent_doctype = q.parent_of(metric)
		need_read(doctype, parent_doctype)
		links = Links(doctype, parent_doctype)
		terms = engine.doctype_terms(derived, links)

		def has_field(fieldname):
			return links.can_make(fieldname, derived)

		date_df = meta.get_field(metric.date_field) if metric.date_field else None
		filters = list(metric.filters)
		filters += q.spec_filters_for(
			metric, has_field, source=doctype, tree_of=lambda name: links.link_target_of(name, derived)
		)
		filters += self.time_filters(
			has_field, datetime_field=bool(date_df and date_df.fieldtype == "Datetime")
		)
		for f in self.group_filters():
			if not has_field(f[0]):
				frappe.throw(_("{0} has no field {1}").format(doctype, f[0]))
			filters.append(f)
		plain, conditions = engine.split_derived(filters, derived, terms)
		# the count joins only what its conditions need, not the page's columns
		count_terms = engine.doctype_terms(derived, links.fork())
		count_conditions = engine.split_derived(filters, derived, count_terms)[1]
		count_conditions += self.each_conditions(doctype)
		conditions += self.each_conditions(doctype)
		if parent_doctype:
			plain.append(["parenttype", "=", parent_doctype])
		# Desk's list reads a group of a tree by the same operator, on a field of the DocType itself
		trees = [list(f) for f in filters if engine.is_tree_filter(f, derived)]
		desk = list_view(doctype, [*plain, *trees], len(conditions) > len(trees))

		columns = [{"name": "name", "label": _("ID"), "fieldtype": "Link", "options": doctype}]
		fields = ["name"]
		title = meta.get_title_field()
		if title and title != "name" and engine.source_has_field(meta, title):
			fields.append(title)
			columns.append(column_of(meta, title))
		names = set(fields)
		for fieldname in list_view_fields(meta, parent_doctype):
			if fieldname not in names:
				names.add(fieldname)
				fields.append(fieldname)
				columns.append(column_of(meta, fieldname))

		def add(fieldname, alias):
			if fieldname in names:
				return
			names.add(fieldname)
			if fieldname in derived:
				fields.append(terms(fieldname).as_(alias))
				columns.append(
					{**derived_group_column(derived[fieldname], links, derived), "name": fieldname}
				)
			elif "." in fieldname:
				fields.append(terms(fieldname).as_(alias))
				columns.append({**links.column(fieldname), "name": fieldname})
			else:
				fields.append(fieldname)
				columns.append(column_of(meta, fieldname))

		aliases = {}
		if metric.date_field:
			add(metric.date_field, metric.date_field)
		if metric.field:
			add(metric.field, metric.field)
		for i, g in enumerate(q.group_keys):
			if g in q.each:
				add(q.each[g].field, q.each[g].field)
				continue
			aliases[f"_g{i}"] = g
			add(g, f"_g{i}" if engine.is_term(g, derived) else g)
		said = {}
		if metric.currency:
			# a number the value says is an amount prints as one, in the currency it says
			said[metric.field] = metric.currency
			for c in columns:
				if c["name"] == metric.field:
					c["fieldtype"] = "Currency"
		for j, path in enumerate(currency_columns(links, columns, names, derived, said)):
			alias = f"_x{j}" if "." in path else path
			fields.append(links.field_term(path, {}).as_(alias) if "." in path else path)
			aliases[alias] = path
		for c in columns:
			c.pop("kind", None)

		order_by = (
			f"{metric.date_field} desc"
			if metric.date_field and not engine.is_term(metric.date_field, derived)
			else None
		)
		query = engine.select_terms(
			doctype,
			fields,
			filters=plain,
			order_by=order_by,
			limit=limit,
			offset=start,
			ignore_permissions=False,
			parent_doctype=parent_doctype,
		)
		with fields_by_label():
			count = frappe.qb.get_query(
				doctype,
				fields=["name"],
				filters=plain,
				ignore_permissions=False,
				parent_doctype=parent_doctype,
			)
		if metric.date_field and engine.is_term(metric.date_field, derived):
			query = query.orderby(terms(metric.date_field, for_filtering=True), order=Order.desc)
		query, count = links.apply(query), count_terms.links.apply(count)
		for condition in conditions:
			query = query.where(condition)
		for condition in count_conditions:
			count = count.where(condition)
		data = []
		for row in query.run(as_dict=True):
			data.append({aliases.get(k, k): as_json_value(v) for k, v in row.items()})
		# counted as Desk's list counts, and always past this page, so a reader can page on
		bound = max(engine.COUNT_UPPER_BOUND, start + limit + 1)
		total = engine.capped_count(count, bound)
		# the engine leaves out fields the user may not read
		present = set(data[0]) if data else None

		columns = [c for c in columns if present is None or c["name"] in present]
		return {
			"kind": "doctype",
			"doctype": doctype,
			"columns": columns,
			# the column that names a row, when the DocType has one besides its ID
			"title_field": title if title != "name" and any(c["name"] == title for c in columns) else None,
			# the column the number reads, so a screen can show it beside the name; None for a count
			"value_field": metric.field if any(c["name"] == metric.field for c in columns) else None,
			"rows": data,
			"total": total,
			# the count stopped at `total`: there are at least that many rows
			"total_capped": total >= bound,
			"list_view": desk,
		}

	# a metric on an earlier step

	def step_rows(self, start, limit) -> dict:
		q, metric = self.q, self.metric
		step = q.load_step(metric.step)
		date_column = step.columns.get(metric.date_field)
		derived = q.derived
		source, local = q.step_plan(
			metric,
			time_filters=lambda has_field: self.time_filters(
				has_field, datetime_field=bool(date_column and date_column.fieldtype == "Datetime")
			),
		)
		for f in self.group_filters():
			if f[0] not in source.columns and f[0] not in derived:
				frappe.throw(no_column_words(source.label, f[0]))
			local.append(f)

		dq = StepQuery(source, derived, metric)
		names = list(source.columns)
		for name in [n for n in names if source.columns[n].get("as_it_is")]:
			# a converted amount as it is, right before the converted one
			names.remove(name)
			names.insert(names.index(metric.field) if metric.field in names else len(names), name)
		for g in q.group_keys:
			if g in derived and g not in names:
				names.append(g)
		order_by = [(metric.field, "desc")] if metric.field in source.columns else []
		data, total = dq.rows(local, names, start=start, limit=limit, order_by=order_by)

		out_columns = []
		for name in names:
			if name in derived:
				column = derived_group_column(derived[name])
			else:
				c = source.columns[name]
				column = {
					"name": name,
					"label": c.label or name,
					"fieldtype": c.fieldtype,
					"options": c.options,
				}
				# an amount prints in its row's currency, or in the one a value converted it to
				column |= {k: c[k] for k in ("currency", "currency_field") if c.get(k)}
			column.pop("kind", None)
			out_columns.append(column)

		inner_metric = None
		if metric.field and metric.field in source.result_columns:
			c = source.result_columns[metric.field]
			inner_metric = c["name"] if c.get("kind") == "metric" else None
		return {
			"kind": "step",
			"step": source.label,
			"columns": out_columns,
			"rows": [
				{**{k: as_json_value(v) for k, v in row.items()}, "_point": source.point_of(row)}
				for row in data
			],
			"total": total,
			"list_view": None,
			# the step's own spec, with the steps it reads, to drill one level further; a Dataset's row
			# is the bottom
			"drill": {"spec": dump(replace(source.spec, steps=q.steps)), "metric": inner_metric}
			if source.spec
			else None,
		}


def list_view_fields(meta, parent_doctype: str | None = None) -> list[str]:
	"""The fields Desk's list shows for the DocType, in its order, that the user may read: each is
	returned as a value, so it passes the read check (or, for a user with select only, the select
	check), never the wider filter check. A virtual field has no column to select."""
	permitted = set(
		meta.get_permitted_fieldnames(
			parenttype=parent_doctype, permission_type=None, with_virtual_fields=False
		)
	)
	return [f for f in meta.get_list_fields() if f != "name" and f in permitted]


def list_view(doctype, filters, conditions: bool) -> dict | None:
	"""Where the list view shows the same documents: only plain filters on the DocType's own
	fields, at most one per field. A condition through a Link, on a derived value, or a second
	condition on a field cannot be put in its filters."""
	if conditions:
		return None
	seen = set()
	out = []
	for field, op, value in filters:
		if "." in field or field in seen:
			return None
		seen.add(field)
		out.append([doctype, field, op, value])
	return {"doctype": doctype, "filters": out}
