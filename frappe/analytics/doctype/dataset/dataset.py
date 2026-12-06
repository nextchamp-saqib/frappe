# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json

import frappe
from frappe import _
from frappe.analytics import datasets, standard
from frappe.analytics.spec import (
	dump_stored,
	dump_stored_metric,
	parse_stored,
	parse_stored_metric,
	rename_dataset,
)
from frappe.analytics.usage import dataset_users
from frappe.model.document import Document

# what a refresh says of itself (`datasets.refresh`)
REFRESHED = ("last_refreshed", "refreshed_rows", "refresh_seconds", "last_error")


class Dataset(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.analytics.doctype.dataset_column.dataset_column import DatasetColumn
		from frappe.core.doctype.has_role.has_role import HasRole
		from frappe.types import DF

		columns: DF.Table[DatasetColumn]
		data_source: DF.Link | None
		dataset_name: DF.Data
		description: DF.SmallText | None
		is_standard: DF.Check
		kind: DF.Literal["SQL", "Table"]
		last_error: DF.SmallText | None
		last_refreshed: DF.Datetime | None
		module: DF.Link | None
		query: DF.Code | None
		refresh: DF.Literal["Live", "Stored"]
		refresh_every: DF.Literal["Hourly", "Daily", "Weekly"]
		refresh_seconds: DF.Float
		refreshed_rows: DF.Int
		roles: DF.Table[HasRole]
		table: DF.Data | None
	# end: auto-generated types

	def validate(self):
		"""Only a System Manager writes one. Its query, or its table, is read-only and runs, on its Data
		Source or the site's database: run once here, with every guard a read has, its columns are
		filled when none are declared, else checked against what it gives."""
		datasets.only_writers()
		standard.check_change(self)
		self.dataset_name = (self.dataset_name or "").strip()
		if self.is_standard and self.data_source:
			frappe.throw(
				_("A standard Dataset reads the site's own database: a Data Source is one site's"),
				title=_("Not Standard"),
			)
		standard.validate(self, {})
		if self.kind == "Table":
			self.query = None
		else:
			self.table = None
		label = _("Dataset {0}").format(frappe.bold(self.dataset_name))
		names, rows = datasets.dataset_rows(self, datasets.SAMPLE, label)
		if not self.columns:
			for c in datasets.guess_columns(names, rows):
				if self.kind == "SQL" or datasets.nameable(c["fieldname"]):
					self.append("columns", c)
		datasets.check_columns(self.columns, names, label)
		self.validate_options()
		roles = [r.role for r in self.roles]
		if len(set(roles)) != len(roles):
			frappe.throw(_("{0}: a role is listed twice").format(label))
		self.validate_refresh()

	def validate_refresh(self):
		"""What a refresh said is of the file of its definition: a Live Dataset, or one whose
		definition changed, has none yet. Only a refresh writes it: a save keeps what is stored."""
		self.refresh_every = self.refresh_every or "Daily"
		before = self.get_doc_before_save()
		changed = not before or datasets.definition_hash(before) != datasets.definition_hash(self)
		for fieldname in REFRESHED:
			self.set(fieldname, None if self.refresh != "Stored" or changed else before.get(fieldname))

	def before_export(self, doc_export):
		"""A site's refresh is not the app's: the shipped file says only how it refreshes."""
		for fieldname in REFRESHED:
			doc_export.pop(fieldname, None)

	def validate_options(self):
		"""A Link column names a DocType; a Currency column says its currency, as a DocField does: a
		code, or a column of this Dataset whose values are codes."""
		names = {c.fieldname for c in self.columns}
		for c in self.columns:
			c.options = (c.options or "").strip() or None
			if c.fieldtype == "Link":
				if not c.options or not frappe.db.exists("DocType", c.options):
					frappe.throw(
						_("Column {0} is a Link: its options must name a DocType").format(
							frappe.bold(c.fieldname)
						),
						title=_("Dataset column"),
					)
			elif c.fieldtype == "Currency":
				if not c.options or not (
					datasets.CURRENCY_CODE.fullmatch(c.options)
					or (c.options in names and c.options != c.fieldname)
				):
					frappe.throw(
						_(
							"Column {0} is Currency: its options must say its currency, as a code such as USD or as another column that holds each row's"
						).format(frappe.bold(c.fieldname)),
						title=_("Dataset column"),
					)
			elif c.fieldtype != "Select":
				c.options = None
			if c.fieldtype != "Link":
				# only a Link's DocType has User Permissions to ignore
				c.ignore_user_permissions = 0

	def on_update(self):
		standard.export(self)
		if self.refresh != "Stored":
			name = self.name
			frappe.db.after_commit.add(lambda: datasets.remove_stored(name))
		elif not datasets.stored_file(self):
			datasets.enqueue_refresh_after_commit(self.name)

	def on_trash(self):
		"""A Dataset that a Chart or a Metric reads stays: deleting it would break them."""
		datasets.only_writers()
		standard.check_change(self)
		users = dataset_users(self.name)
		names = [_("metric {0}").format(m) for m in users["metrics"]]
		names += [_("chart {0}").format(c["title"] or c["name"]) for c in users["charts"]]
		if names:
			frappe.throw(
				_("Dataset {0} is used by {1}. Remove it from them first.").format(
					frappe.bold(self.name), ", ".join(names)
				),
				frappe.LinkExistsError,
				title=_("Dataset in Use"),
			)
		standard.remove_file(self)
		name = self.name
		frappe.db.after_commit.add(lambda: datasets.remove_stored(name))

	def before_rename(self, old: str, new: str, merge: bool = False) -> None:
		datasets.only_writers()
		standard.check_rename(self)
		if merge:
			frappe.throw(_("Two Datasets cannot be merged"), title=_("Cannot Merge"))

	def after_rename(self, old: str, new: str, merge: bool = False) -> None:
		"""Every Metric and Chart that reads the Dataset reads it by its new name, and its stored rows
		are its new name's."""
		frappe.db.after_commit.add(lambda: datasets.move_stored(old, new))
		users = dataset_users(old)
		for name in users["metrics"]:
			metric = parse_stored_metric(frappe.db.get_value("Metric", name, "spec"), name)
			spec = frappe.as_json(dump_stored_metric(rename_dataset(metric, old, new)), indent=1)
			frappe.db.set_value("Metric", name, "spec", spec)
		frappe.db.set_value(
			"Analytics Source",
			{"parenttype": "Metric", "source_type": "Dataset", "source": old},
			"source",
			new,
		)
		for c in users["charts"]:
			chart = frappe.get_doc("Chart", c["name"])
			renamed = rename_dataset(parse_stored(chart.spec, chart.chart_type), old, new)
			chart.spec = frappe.as_json(dump_stored(renamed, chart.chart_type), indent=1)
			if chart.options:
				options = json.loads(chart.options)
				_rename_explore_source(options.get("explore"), old, new)
				chart.options = json.dumps(options)
			chart.flags.ignore_permissions = True
			# a rename rewrites charts the renamer may not read: their shape is checked, not their sources
			chart.flags.renaming_metric = True
			chart.save()


def _rename_explore_source(value, old: str, new: str) -> None:
	"""Rename the Dataset in the Explore steps a Chart keeps beside its spec (a step's source
	`{"type": "Dataset", "name": old}`, wherever it sits)."""
	if isinstance(value, dict):
		if value.get("type") == "Dataset" and value.get("name") == old:
			value["name"] = new
		for v in value.values():
			_rename_explore_source(v, old, new)
	elif isinstance(value, list):
		for v in value:
			_rename_explore_source(v, old, new)
