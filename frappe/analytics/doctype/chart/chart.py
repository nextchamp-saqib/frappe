# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json

import frappe
from frappe import _
from frappe.analytics import OFTEN_GROUPED, engine, standard
from frappe.analytics.api import columns_used
from frappe.analytics.spec import (
	Rows,
	datasets_read,
	dump_dashboard_filters,
	dump_options,
	dump_stored,
	loads_options,
	options_of_type,
	parse_dashboard_compare,
	parse_dashboard_filters,
	parse_options,
	parse_stored,
	refuse_overlapping_ranges,
	rename_metric,
	saved_metrics,
	without_values,
)
from frappe.analytics.terms import like_text
from frappe.model.document import Document


class Chart(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.analytics.doctype.analytics_source.analytics_source import AnalyticsSource
		from frappe.types import DF

		chart_name: DF.Data
		chart_type: DF.Literal["Number", "Line", "Bar", "Row", "Donut", "Funnel", "Table", "List"]
		description: DF.SmallText | None
		is_standard: DF.Check
		module: DF.Link | None
		options: DF.Code | None
		sources: DF.Table[AnalyticsSource]
		spec: DF.Code | None
	# end: auto-generated types

	def autoname(self):
		# an app's Chart is named by its title: its file, Dashboards and other apps' specs hold the
		# name. A site's keeps a hash
		if self.is_standard:
			self.name = (self.chart_name or "").strip()

	def clear_cache(self):
		super().clear_cache()
		# which fields charts group by, for Group By's "Often used"
		frappe.cache.delete_value(OFTEN_GROUPED)

	def before_validate(self):
		"""What the chart reads, for its lists (`list_conditions`); here, as an app's file is imported
		without `validate`."""
		from frappe.analytics.api import read_chart, set_sources

		set_sources(self, read_chart(self)[0] if self.spec else None)

	def validate(self):
		standard.check_change(self)
		self.chart_name = (self.chart_name or "").strip()
		before = None if self.is_new() else self.get_doc_before_save()
		if self.is_standard and before and not before.is_standard and self.name != self.chart_name:
			frappe.throw(
				_(
					"A standard Chart is named by its title, and {0} has a name of its own: duplicate it, and make the copy standard"
				).format(frappe.bold(self.chart_name)),
				title=_("Not Standard"),
			)
		if not self.spec:
			frappe.throw(_("A chart needs a spec"), title=_("Invalid Chart"))
		if before and not self.flags.ignore_permissions:
			self.check_can_compute(before)
		# a List holds a list of rows, every other type a query
		spec = parse_stored(self.spec, self.chart_type)
		if isinstance(spec, Rows):
			engine.check_rows(spec)
		else:
			# the Metric's own name, as typed: a name in another case finds it in MariaDB but not in
			# `where_used`, the delete guard or a rename
			for name in saved_metrics(spec):
				real = frappe.db.get_value("Metric", name, "name")
				if real and real != name:
					spec = rename_metric(spec, name, real)
			# a rename of a Metric rewrites charts the renamer may not read: their shape is checked,
			# not their sources
			if not self.flags.renaming_metric:
				engine.check(spec)
				# a spec saved now has no two ranges that hold one value; one saved before still opens,
				# and saves again unchanged (its stored form compared, not the text sent)
				if not before or json.loads(before.spec or "{}") != dump_stored(spec, self.chart_type):
					refuse_overlapping_ranges(spec)
		standard.validate(
			self,
			{
				"Metric": saved_metrics(spec),
				"Dataset": datasets_read(spec),
				"Analytics Column": set(columns_used(spec)),
			},
		)
		# stored in one canonical form, so a change shows as a change in the chart's history
		self.spec = frappe.as_json(dump_stored(spec, self.chart_type), indent=1)
		if self.options:
			# a rename of a Metric rewrites charts whose options this version may not read
			if self.flags.renaming_metric:
				options = json.loads(self.options)
			else:
				options = loads_options(self.options)
				if self.has_value_changed("chart_type") and isinstance(options, dict):
					options = options_of_type(options, self.chart_type)
				options = parse_options(options, self.chart_type)
			# Explore reopens a chart from the steps it saved with it; a spec changed without them
			# (in the form, through the API) would reopen as it was
			if (
				options.get("explore")
				and self.has_value_changed("spec")
				and not self.has_value_changed("options")
			):
				del options["explore"]
			if not self.flags.renaming_metric:
				options = dump_options(options, self.chart_type)
			self.options = json.dumps(options) if options else None

	def check_can_compute(self, before):
		"""A user who may not compute the chart saves no change to it: they were shown it without the
		values that name its sources' records (`apply_fieldlevel_read_permissions`), and a save would
		write that back for everyone."""
		from frappe.analytics.api import _locked_message, chart_access, read_chart

		spec = read_chart(before)[0]
		if spec is not None and (denied := chart_access(spec)):
			frappe.throw(_locked_message(denied), frappe.PermissionError, title=_("Not Saved"))

	def apply_fieldlevel_read_permissions(self):
		"""A chart the user may not compute is shown to them locked, by every method that reads it
		(`frappe.read_doc`, the REST API, the form): its spec and options keep no filter value and no
		other value of its sources, which name records they may not read."""
		super().apply_fieldlevel_read_permissions()
		from frappe.analytics.api import chart_access, read_chart

		spec = read_chart(self)[0]
		if spec is not None and chart_access(spec):
			hide_values(self)

	def validate_share(self, docshare):
		"""Shared only with a person who may compute it (`refuse_share`)."""
		from frappe.analytics.api import chart_access, read_chart, refuse_share

		spec = read_chart(self)[0]
		refuse_share(self.chart_name, docshare, lambda: chart_access(spec) if spec is not None else [])

	def on_update(self):
		standard.export(self)

	def on_trash(self):
		standard.check_change(self)
		standard.remove_file(self)

	def before_rename(self, old: str, new: str, merge: bool = False) -> None:
		standard.check_rename(self)

	def after_rename(self, old: str, new: str, merge: bool = False) -> None:
		"""A Dashboard's filter names the charts it reaches: by the new name. Its items follow as links,
		and so does a site's layer, whose `insert_after` names a Chart too."""
		frappe.db.set_value("Custom Dashboard Item", {"insert_after": old}, "insert_after", new)
		for d in frappe.get_all(
			"Dashboard",
			filters={"filters_json": ["like", f"%{like_text(old)}%"]},
			fields=["name", "filters_json"],
		):
			filters = parse_dashboard_filters(d.filters_json)
			for f in filters:
				if isinstance(f.get("applies_to"), list):
					f["applies_to"] = [new if c == old else c for c in f["applies_to"]]
			frappe.db.set_value(
				"Dashboard",
				d.name,
				"filters_json",
				json.dumps(
					dump_dashboard_filters(filters, parse_dashboard_compare(d.filters_json)),
					indent=1,
					ensure_ascii=False,
				),
			)


def hide_values(chart) -> None:
	"""A locked chart, or its row in a list, without the values of its sources: its spec keeps no filter
	value, and its options no Explore steps, which hold the filters as they were picked."""
	if chart.get("spec"):
		chart.spec = frappe.as_json(without_values(json.loads(chart.spec)), indent=1)
	options = loads_options(chart.options) if chart.get("options") else None
	if isinstance(options, dict) and "explore" in options:
		del options["explore"]
		chart.options = json.dumps(options) if options else None
