# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json

import frappe
from frappe import _
from frappe.analytics.links import Links
from frappe.analytics.spec import FORMULA_REF, dump_stored, metric_version, parse_stored, rename_metric
from frappe.analytics.usage import charts_naming, formulas_naming, metric_users
from frappe.model.document import Document


class Metric(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		aggregate: DF.Literal["Count", "Sum", "Average", "Min", "Max", "Count Distinct"]
		certified: DF.Check
		currency: DF.Data | None
		date_field: DF.Literal[None]
		decimals: DF.Literal["", "0", "1", "2", "3", "4", "5", "6"]
		description: DF.SmallText | None
		document_type: DF.Link | None
		field: DF.Literal[None]
		filters: DF.Code | None
		format: DF.Literal["Number", "Currency", "Percent"]
		formula: DF.Code | None
		good_direction: DF.Literal["", "Higher", "Lower"]
		metric_name: DF.Data
		type: DF.Literal["Aggregate", "Formula"]
		version: DF.Int
	# end: auto-generated types

	def validate(self):
		if self.filters:
			try:
				filters = json.loads(self.filters)
			except ValueError as e:
				frappe.throw(_("Filters must be valid JSON: {0}").format(str(e)), title=_("Invalid Metric"))
			if not isinstance(filters, list):
				frappe.throw(
					_("Filters must be a list of [field, operator, value]"), title=_("Invalid Metric")
				)
		if self.type == "Formula" and not self.formula:
			frappe.throw(_("A Formula metric needs a formula"), title=_("Invalid Metric"))
		if self.type != "Formula" and self.aggregate != "Count" and not self.field:
			frappe.throw(_("{0} needs a field").format(_(self.aggregate)), title=_("Invalid Metric"))
		# the metric the spec reads, as the lowest version that reads it: refuses an aggregate, a
		# format, a filter or a formula it cannot read
		self.version = metric_version(self)

		if self.type == "Formula":
			for ref in FORMULA_REF.findall(self.formula):
				if ref == self.name or ref == self.metric_name:
					frappe.throw(_("A formula cannot use its own metric"), title=_("Invalid Metric"))
				if not frappe.db.exists("Metric", ref):
					frappe.throw(
						_("Metric {0} in the formula does not exist").format(frappe.bold(ref)),
						title=_("Invalid Metric"),
					)
			self.validate_no_cycle()
			return

		meta = frappe.get_meta(self.document_type)
		if meta.istable:
			# a Metric names no document to read the rows through, which the engine needs, so it
			# could never be shown (critic 7 #3)
			frappe.throw(
				_(
					"{0} holds rows of other documents: a Metric counts a DocType of its own. Save a chart of its rows instead."
				).format(_(self.document_type)),
				title=_("Invalid Metric"),
			)
		valid = set(meta.get_valid_columns())
		for fieldname in (self.field, self.date_field):
			if fieldname and fieldname not in valid:
				frappe.throw(
					_("{0} has no field {1}").format(self.document_type, frappe.bold(fieldname)),
					title=_("Invalid Metric"),
				)
		if self.currency:
			# checked as a spec's value is (`Links.amount_currency_path`)
			Links(self.document_type).amount_currency_path(self.field, {}, self.currency, strict=True)

	def validate_no_cycle(self):
		"""A formula that reaches this metric again through the formulas it names would never resolve."""
		own = {self.name, self.metric_name}
		seen = set()
		pending = [(ref, ref) for ref in FORMULA_REF.findall(self.formula)]
		while pending:
			ref, through = pending.pop()
			if ref in seen:
				continue
			seen.add(ref)
			metric = frappe.db.get_value("Metric", ref, ["type", "formula"], as_dict=True)
			if not metric or metric.type != "Formula":
				continue
			for inner in FORMULA_REF.findall(metric.formula or ""):
				if inner in own:
					frappe.throw(
						_("A formula cannot use its own metric, also not through {0}").format(
							frappe.bold(through)
						),
						title=_("Invalid Metric"),
					)
				pending.append((inner, through))

	def on_trash(self):
		"""A Metric that a Chart or a formula reads stays: deleting it would break them."""
		users = metric_users(self.name)
		names = [_("formula {0}").format(m) for m in users["metrics"]]
		names += [_("chart {0}").format(c["title"] or c["name"]) for c in users["charts"]]
		if names:
			frappe.throw(
				_("Metric {0} is used by {1}. Remove it from them first.").format(
					frappe.bold(self.name), ", ".join(names)
				),
				frappe.LinkExistsError,
				title=_("Metric in Use"),
			)

	def before_rename(self, old: str, new: str, merge: bool = False) -> None:
		if merge and "{" + old + "}" in (frappe.db.get_value("Metric", new, "formula") or ""):
			frappe.throw(
				_("Metric {0} names {1} in its formula: merged, it would name itself").format(
					frappe.bold(new), frappe.bold(old)
				),
				title=_("Cannot Merge"),
			)

	def after_rename(self, old: str, new: str, merge: bool = False) -> None:
		"""Every formula and Chart that names the Metric names it by its new name."""
		ref = "{" + old + "}"
		for name in formulas_naming(old):
			formula = frappe.db.get_value("Metric", name, "formula")
			frappe.db.set_value("Metric", name, "formula", formula.replace(ref, "{" + new + "}"))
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
