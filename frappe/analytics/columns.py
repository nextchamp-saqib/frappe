# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A rule about a row, defined once (`mvp/defined-once-design.md`): an Analytics Column is a new
column (`spec.Calculated`) or a related value (`spec.Related`) saved on a DocType or a Dataset. It
holds no data: the engine makes it where a chart's own column is made, as a field of its source
that every chart, Metric and list on the source names by its fieldname.

A spec's own column of the same key wins in that spec, so an older chart keeps its meaning (R272).
"""

import json

import frappe
from frappe import _
from frappe.analytics.frappe_sites import no_column_words
from frappe.analytics.spec import (
	DatasetStep,
	Related,
	_column,
	_dump_related,
	_related,
	dump_column,
)
from frappe.analytics.terms import local_dict

DOCTYPE = "Analytics Column"


def parse(fieldname: str, label: str | None, value) -> "frappe.analytics.spec.Calculated | Related":
	"""A saved column's definition, as a spec's own column or related value of key `fieldname`."""
	if isinstance(value, str):
		value = json.loads(value or "{}")
	if not isinstance(value, dict):
		frappe.throw(_("A column is one of the kinds of a new column, or a related value"))
	if "related" in value:
		return _related({**value["related"], "key": fieldname, "label": label}, "column")
	return _column({**value, "key": fieldname, "label": label}, "column", in_rows=False)


def dump(c) -> dict:
	"""The stored definition: the column without its key and label, which the document holds."""
	if isinstance(c, Related):
		out = _dump_related(c)
		out.pop("key", None)
		out.pop("label", None)
		return {"related": out}
	out = dump_column(c)
	out.pop("key", None)
	out.pop("label", None)
	return out


def of_source(source_type: str, source: str) -> dict[str, tuple[str, object]]:
	"""The saved columns of a DocType or a Dataset, by fieldname, each as (its document's name, its
	definition). Read once per request; every user reads the definitions, as they read a Metric's.
	One that no longer reads (a spec of a newer version) is left out."""
	cache = local_dict("analytics_saved_columns")
	key = (source_type, source)
	if key not in cache:
		out = {}
		if frappe.db.table_exists(DOCTYPE, cached=True):
			for row in frappe.get_all(
				DOCTYPE,
				filters={"source_type": source_type, "source": source},
				fields=["name", "fieldname", "label", "column"],
				order_by="creation asc",
			):
				try:
					out[row.fieldname] = (row.name, parse(row.fieldname, row.label, row.column))
				except (frappe.ValidationError, ValueError):
					frappe.clear_last_message()
		cache[key] = out
	return cache[key]


def forget() -> None:
	"""After a column is saved or deleted: the next read sees it."""
	frappe.local.analytics_saved_columns = None


def derived_of(sources, names=None) -> dict:
	"""The saved columns of `sources` (("DocType", name) or ("Dataset", name)) as `derived` holds
	a spec's own. A key two sources both save, with two meanings, is refused when the spec names it
	(`names`): which one a chart means cannot be told."""
	out, where = {}, {}
	for source_type, source in dict.fromkeys(sources):
		for fieldname, (_name, c) in of_source(source_type, source).items():
			if fieldname in out and out[fieldname] != c:
				if names is None or fieldname in names:
					frappe.throw(
						_("{0} and {1} each have a column {2}: rename one of them").format(
							frappe.bold(where[fieldname]), frappe.bold(source), frappe.bold(fieldname)
						),
						title=_("Column"),
					)
				continue
			out.setdefault(fieldname, c)
			where.setdefault(fieldname, source)
	return out


def spec_sources(spec, depth: int = 0) -> list[tuple[str, str]]:
	"""The DocTypes and Datasets whose rows a spec's values read themselves, through saved Metrics
	and formulas, not through its steps: a step's result has columns of its own."""
	from frappe.analytics.engine import read_metric
	from frappe.analytics.spec import AggregateMetric, SavedMetric, Spec, all_metrics
	from frappe.analytics.terms import MAX_FORMULA_DEPTH

	out = []
	for m in all_metrics(spec):
		if isinstance(m, SavedMetric) and depth < MAX_FORMULA_DEPTH:
			if inner := read_metric(m.metric):
				out += spec_sources(Spec(metrics=(inner,)), depth + 1)
		elif isinstance(m, AggregateMetric) and m.doctype:
			out.append(("DocType", m.doctype))
		elif isinstance(m, AggregateMetric) and m.dataset:
			out.append(("Dataset", m.dataset))
	return list(dict.fromkeys(out))


def spec_derived(spec) -> dict:
	"""The saved columns of the sources a spec's values read, as `derived` holds them: under the
	spec's own of the same key (R272). A key it makes itself is never one of two sources' meanings."""
	own = {*spec.related_by_key(), *spec.calculated_by_key()}
	return derived_of(spec_sources(spec), names_in(spec) - own)


def rows_sources(rows) -> list[tuple[str, str]]:
	"""The DocType or Dataset a list's rows are read from."""
	s = rows.source
	if s.doctype:
		return [("DocType", s.doctype)]
	if s.dataset:
		return [("Dataset", s.dataset)]
	step = rows.steps.get(s.step) if s.step else None
	return [("Dataset", step.dataset)] if isinstance(step, DatasetStep) else []


def rows_derived(rows) -> dict:
	"""A list's `derived`: its source's saved columns, then its own related values and columns."""
	own = {**rows.related_by_key(), **rows.calculated_by_key()}
	saved = derived_of(rows_sources(rows))
	return {**{k: v for k, v in saved.items() if k not in own}, **own}


def names_in(value, out: set | None = None) -> set[str]:
	"""Every text a spec holds (a field, a filter's field, a formula's braces), wherever it sits:
	the names among them that are saved columns are the columns it uses."""
	import dataclasses

	from frappe.analytics.spec import FORMULA_REF

	out = set() if out is None else out
	if isinstance(value, str):
		out.add(value)
		out.update(FORMULA_REF.findall(value))
		# a path's head is the source's own column
		out.add(value.split(".", 1)[0])
	elif dataclasses.is_dataclass(value):
		for f in dataclasses.fields(value):
			names_in(getattr(value, f.name), out)
	elif isinstance(value, tuple | list):
		for v in value:
			names_in(v, out)
	elif isinstance(value, dict):
		for v in value.values():
			names_in(v, out)
	return out


def used(sources, value, own=()) -> list[str]:
	"""The Analytics Columns of `sources` that `value` (a spec, a metric, a column) names, by their
	document's name, except where its own column or related value of that key (`own`) wins. A
	column that reads another of its source's is that one's user too."""
	names = names_in(value)
	out = []
	for source_type, source in dict.fromkeys(sources):
		saved = of_source(source_type, source)
		pending = [n for n in names if n in saved and n not in own]
		while pending:
			fieldname = pending.pop()
			docname, c = saved[fieldname]
			if docname in out:
				continue
			out.append(docname)
			pending += [n for n in reads(c) if n in saved and n not in own]
	return out


def reads(c) -> list[str]:
	"""The names a column reads on its own source's rows."""
	if isinstance(c, Related):
		return [c.via.split(".", 1)[0]] if c.via else []
	return [n.split(".", 1)[0] for n in c.names()]


def reads_related(c, saved: dict, depth: int = 0) -> bool:
	"""Whether a column is a related value, or reads one of the source's that is."""
	if isinstance(c, Related):
		return True
	return depth < 4 and any(n in saved and reads_related(saved[n], saved, depth + 1) for n in reads(c))


class DatasetFields:
	"""What a column's type asks of a Dataset's declared columns, without reading its rows: each
	column's, a path's through its Link columns (`api.dataset_named_field`), another saved one's."""

	dialect = "duckdb"

	def __init__(self, dataset: str):
		self.doctype = dataset
		self.dataset = dataset

	def named(self, name: str) -> dict | None:
		from frappe.analytics.api import dataset_named_field

		return dataset_named_field(self.dataset, name)

	def has(self, name: str) -> bool:
		return self.named(name) is not None

	def fieldtype_of(self, name: str, derived: dict) -> str:
		from frappe.analytics.calculated import Column, is_calculated
		from frappe.analytics.links import related_fieldtype

		if name in derived:
			d = derived[name]
			return (
				Column(d, self, derived).fieldtype_of_result() if is_calculated(d) else related_fieldtype(d)
			)
		f = self.named(name)
		if not f:
			frappe.throw(no_column_words(self.dataset, name))
		return f.get("fieldtype") or "Data"
