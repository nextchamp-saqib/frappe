# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json

import frappe
from frappe import _
from frappe.analytics import engine, standard
from frappe.analytics.api import columns_used
from frappe.analytics.spec import (
	MAX_VARIANT_DEPTH,
	FormulaMetric,
	Spec,
	Time,
	datasets_read,
	dump_stored,
	dump_stored_metric,
	parse_stored,
	parse_stored_metric,
	periods_back,
	rename_metric,
	saved_parts,
	variant_of,
)
from frappe.analytics.usage import charts_naming, datasets_reading, formulas_naming, metric_users
from frappe.model.document import Document


class Metric(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.analytics.doctype.analytics_source.analytics_source import AnalyticsSource
		from frappe.types import DF

		certified: DF.Check
		description: DF.SmallText | None
		document_type: DF.Link | None
		is_standard: DF.Check
		metric_name: DF.Data
		module: DF.Link | None
		sources: DF.Table[AnalyticsSource]
		spec: DF.Code
		type: DF.Literal["Aggregate", "Formula", "Variant"]
	# end: auto-generated types

	def before_validate(self):
		"""What the metric reads, for its lists (`list_conditions`); here, as an app's file is imported
		without `validate`."""
		from frappe.analytics.api import set_sources

		try:
			metric = parse_stored_metric(self.spec, self.name) if self.spec else None
		except frappe.ValidationError:
			frappe.clear_last_message()
			metric = None
		set_sources(self, Spec(metrics=(metric,)) if metric else None)

	def validate(self):
		"""The spec is the metric; what lists filter by is set from it here, and only here."""
		standard.check_change(self)
		if not self.spec:
			frappe.throw(_("A Metric needs a spec"), title=_("Invalid Metric"))
		if not self.is_new() and not self.flags.ignore_permissions:
			self.check_can_compute()
		metric = parse_stored_metric(self.spec, self.name)
		if isinstance(metric, FormulaMetric):
			metric = self.validate_parts(metric)
		# checked as a chart that held it would be: its DocType, its parent, its fields, its
		# currency, and a formula's parts as Metrics the user may read. A part read periods before
		# is read over time: by month, as a chart of it is (ticket 220, C2)
		over_time = any(periods_back(getattr(p, "offset", None)) for p in getattr(metric, "parts", ()))
		engine.check(Spec(metrics=(metric,), time=Time(interval="month") if over_time else Time()))
		standard.validate(
			self,
			{
				"Metric": {p.metric for p in saved_parts(metric)},
				"Dataset": datasets_read(metric),
				"Analytics Column": set(columns_used(Spec(metrics=(metric,)))),
			},
		)
		self.type = (
			"Variant"
			if variant_of(metric)
			else "Formula"
			if isinstance(metric, FormulaMetric)
			else "Aggregate"
		)
		# a formula's DocTypes are its parts', which change when a part does: none is kept
		self.document_type = None if isinstance(metric, FormulaMetric) else metric.doctype
		# stored in one canonical form, so a change shows as a change in the metric's history
		self.spec = frappe.as_json(dump_stored_metric(metric), indent=1)

	def check_can_compute(self):
		"""As a Chart's (`Chart.check_can_compute`): a user who may not compute the metric was shown it
		without its values (`apply_fieldlevel_read_permissions`), and saves no change to it."""
		from frappe.analytics.api import _locked_message
		from frappe.analytics.page.insights.api import metric_access

		if denied := metric_access(self.name):
			frappe.throw(_locked_message(denied), frappe.PermissionError, title=_("Not Saved"))

	def apply_fieldlevel_read_permissions(self):
		"""As a Chart's: a metric the user may not compute opens without the values of its sources
		(`hide_values`), by every method that reads it (`frappe.read_doc`, the REST API, the form)."""
		super().apply_fieldlevel_read_permissions()
		from frappe.analytics.doctype.chart.chart import hide_values
		from frappe.analytics.page.insights.api import metric_access

		if not self.is_new() and metric_access(self.name):
			hide_values(self)

	def validate_share(self, docshare):
		"""Shared only with a person who may compute it (`refuse_share`)."""
		from frappe.analytics.api import refuse_share
		from frappe.analytics.page.insights.api import metric_access

		refuse_share(self.metric_name, docshare, lambda: metric_access(self.name))

	def validate_parts(self, metric: FormulaMetric) -> FormulaMetric:
		"""Each part is another Metric, named as it is stored, and none reaches this one again. A
		variant narrows a Metric that narrows another at most `MAX_VARIANT_DEPTH` deep."""
		for name in {p.metric for p in saved_parts(metric)}:
			# by the name as stored: MariaDB finds "net sales" as "Net Sales"
			real = frappe.db.get_value("Metric", name, "name") or name
			if real in (self.name, self.metric_name):
				frappe.throw(
					_("A Metric cannot narrow itself")
					if variant_of(metric)
					else _("A formula cannot use its own metric"),
					title=_("Invalid Metric"),
				)
			if not frappe.db.exists("Metric", real):
				frappe.throw(
					_("Metric {0} in the formula does not exist").format(frappe.bold(name)),
					title=_("Invalid Metric"),
				)
			# a name in another case finds it in MariaDB but not in `where_used`, the delete guard or a
			# rename, as a Chart's saved metrics
			if real != name:
				metric = _renamed(metric, name, real)
		self.validate_no_cycle(metric)
		if base := variant_of(metric):
			self.validate_variant_depth(base)
		return metric

	def validate_variant_depth(self, base: str):
		"""This variant, and each variant it narrows, at most `MAX_VARIANT_DEPTH` (R259)."""
		depth, name = 1, base
		while name := variant_of(engine.read_metric(name)):
			depth += 1
			if depth > MAX_VARIANT_DEPTH:
				frappe.throw(
					_("A variant narrows at most {0} Metrics deep: {1} is already {2} deep").format(
						MAX_VARIANT_DEPTH, frappe.bold(base), MAX_VARIANT_DEPTH
					),
					title=_("Invalid Metric"),
				)

	def validate_no_cycle(self, metric: FormulaMetric):
		"""A formula that reaches this metric again through the formulas it names would never resolve."""
		own = {self.name, self.metric_name}
		seen = set()
		pending = [(p.metric, p.metric) for p in saved_parts(metric)]
		while pending:
			ref, through = pending.pop()
			if ref in seen:
				continue
			seen.add(ref)
			for inner in engine.metric_parts(ref):
				if inner in own:
					frappe.throw(
						_("A formula cannot use its own metric, also not through {0}").format(
							frappe.bold(through)
						),
						title=_("Invalid Metric"),
					)
				pending.append((inner, through))

	def on_update(self):
		standard.export(self)

	def on_trash(self):
		"""A Metric that a Chart or a formula reads stays: deleting it would break them."""
		standard.check_change(self)
		users = metric_users(self.name)
		names = [_("formula {0}").format(m) for m in users["metrics"]]
		names += [_("chart {0}").format(c["title"] or c["name"]) for c in users["charts"]]
		names += [_("Dataset {0}").format(d) for d in users["datasets"]]
		if names:
			frappe.throw(
				_("Metric {0} is used by {1}. Remove it from them first.").format(
					frappe.bold(self.name), ", ".join(names)
				),
				frappe.LinkExistsError,
				title=_("Metric in Use"),
			)
		standard.remove_file(self)

	def before_rename(self, old: str, new: str, merge: bool = False) -> None:
		standard.check_rename(self)
		if merge and old in engine.metric_parts(new):
			frappe.throw(
				_("Metric {0} names {1} in its formula: merged, it would name itself").format(
					frappe.bold(new), frappe.bold(old)
				),
				title=_("Cannot Merge"),
			)

	def after_rename(self, old: str, new: str, merge: bool = False) -> None:
		"""Every formula and Chart that names the Metric names it by its new name."""
		for name in formulas_naming(old):
			formula = parse_stored_metric(frappe.db.get_value("Metric", name, "spec"), name)
			spec = frappe.as_json(dump_stored_metric(_renamed(formula, old, new)), indent=1)
			frappe.db.set_value("Metric", name, "spec", spec)
		# a Dataset defined in steps that reads it, by its new name
		from frappe.analytics.datasets import rename_in_steps

		rename_in_steps(datasets_reading("Metric", old), lambda spec: rename_metric(spec, old, new))
		for parenttype in ("Metric", "Dataset"):
			frappe.db.set_value(
				"Analytics Source",
				{"parenttype": parenttype, "source_type": "Metric", "source": old},
				"source",
				new,
			)
		for c in charts_naming({old}):
			chart = frappe.get_doc("Chart", c["name"])
			renamed = rename_metric(parse_stored(chart.spec, chart.chart_type), old, new)
			chart.spec = frappe.as_json(dump_stored(renamed, chart.chart_type), indent=1)
			if chart.options:
				options = json.loads(chart.options)
				if _rename_saved_numbers(options.get("explore"), old, new):
					chart.options = json.dumps(options)
			chart.flags.ignore_permissions = True
			chart.flags.renaming_metric = True
			chart.save()


def _renamed(formula: FormulaMetric, old: str, new: str) -> FormulaMetric:
	"""The formula with its part `old` named `new`; the part's key, which the formula names, stays."""
	return rename_metric(Spec(metrics=(formula,)), old, new).metrics[0]


def _rename_saved_numbers(value, old: str, new: str) -> bool:
	"""Rename the saved Metric in the Explore steps a Chart keeps beside its spec (a number
	`{"kind": "saved", "name": old}`, wherever it sits). True when one was renamed."""
	renamed = False
	if isinstance(value, dict):
		if value.get("kind") == "saved" and value.get("name") == old:
			value["name"] = new
			renamed = True
		for v in value.values():
			renamed = _rename_saved_numbers(v, old, new) or renamed
	elif isinstance(value, list):
		for v in value:
			renamed = _rename_saved_numbers(v, old, new) or renamed
	return renamed
