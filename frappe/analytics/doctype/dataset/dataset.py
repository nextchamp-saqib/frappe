# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import contextlib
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
		from frappe.analytics.doctype.analytics_source.analytics_source import AnalyticsSource
		from frappe.analytics.doctype.dataset_column.dataset_column import DatasetColumn
		from frappe.analytics.doctype.dataset_input.dataset_input import DatasetInput
		from frappe.core.doctype.has_role.has_role import HasRole
		from frappe.types import DF

		columns: DF.Table[DatasetColumn]
		data_source: DF.Link | None
		dataset_name: DF.Data
		description: DF.SmallText | None
		file: DF.Attach | None
		inputs: DF.Table[DatasetInput]
		is_standard: DF.Check
		key_column: DF.Data | None
		kind: DF.Literal["SQL", "Table", "Query", "File"]
		last_error: DF.SmallText | None
		last_refreshed: DF.Datetime | None
		module: DF.Link | None
		query: DF.Code | None
		refresh: DF.Literal["Live", "Stored"]
		refresh_every: DF.Literal["Hourly", "Daily", "Weekly"]
		refresh_seconds: DF.Float
		refreshed_rows: DF.Int
		roles: DF.Table[HasRole]
		sources: DF.Table[AnalyticsSource]
		spec: DF.Code | None
		table: DF.Data | None
		title_column: DF.Data | None
	# end: auto-generated types

	def validate(self):
		"""Only a System Manager writes one. Its query, or its table, is read-only and runs, on its Data
		Source or the site's database: run once here, with every guard a read has, its columns are
		filled when none are declared, else checked against what it gives. A Query Dataset defined in
		steps (`spec`) runs them instead (`validate_steps`)."""
		if self.spec:
			# its steps are what it reads: no SQL, table or file sent beside them is kept
			self.kind = "Query"
			self.query = self.table = self.data_source = self.file = None
		datasets.only_writers(self)
		standard.check_change(self)
		self.dataset_name = (self.dataset_name or "").strip()
		if self.is_standard and self.data_source:
			frappe.throw(
				_("A standard Dataset reads the site's own database: a Data Source is one site's"),
				title=_("Not Standard"),
			)
		if self.is_standard and self.kind == "File":
			frappe.throw(
				_("A standard Dataset reads the site's own database: a file is one site's"),
				title=_("Not Standard"),
			)
		if self.kind == "File":
			# its rows are its file's, on disk already: nothing to keep, nothing to connect to
			self.data_source = self.query = None
			self.refresh = "Live"
		else:
			self.file = None
		standard.validate(self, {})
		if self.kind == "Table":
			self.query = None
		else:
			self.table = None
		self.validate_source_doctype()
		if self.kind == "Query":
			# it reads other Datasets, never a database of its own
			self.data_source = None
			if self.spec:
				self.validate_steps()
			else:
				# its rows are kept, as its inputs may be slow live reads and its rows are no reader's own
				self.refresh = "Stored"
			datasets.check_inputs(self)
		else:
			self.inputs = []
		if not self.spec:
			self.sources = []
		label = _("Dataset {0}").format(frappe.bold(self.dataset_name))
		if self.spec:
			# its steps run once, as they will be read, and say their columns with their meanings
			given = datasets.spec_columns(self)
			names = [c["fieldname"] for c in given]
			if not self.columns:
				for c in given:
					self.append("columns", c)
			# what a column holds is its steps' to say, saved again with them
			meanings = {c["fieldname"]: c for c in given}
			for c in self.columns:
				if own := meanings.get(c.fieldname):
					for key in ("metric", "level_date", "grain"):
						c.set(key, own.get(key))
		else:
			names, rows = datasets.dataset_rows(self, datasets.SAMPLE, label)
			if not self.columns:
				guessed = datasets.guess_columns(names, rows)
				for c in datasets.carried_columns(self, guessed) if self.kind == "Query" else guessed:
					if self.kind not in ("Table", "File") or datasets.nameable(c["fieldname"]):
						self.append("columns", c)
		datasets.check_columns(self.columns, names, label)
		self.validate_options()
		self.validate_key_column()
		self.validate_title_column()
		roles = [r.role for r in self.roles]
		if len(set(roles)) != len(roles):
			frappe.throw(_("{0}: a role is listed twice").format(label))
		self.validate_refresh()

	def validate_source_doctype(self):
		"""A Dataset of a Frappe site's DocType reads its table on that site, and its columns are the
		sync's: a person leaves one out or adds back one the sync offers, and adds no other (a saved
		column is the way to add one)."""
		if not self.get("source_doctype"):
			self.source_parent_doctype = self.source_fields = self.synced_on = None
			return
		from frappe.analytics import frappe_sites

		label = _("Dataset {0}").format(frappe.bold(self.dataset_name))
		if self.kind != "Table" or not self.data_source:
			frappe.throw(
				_("{0} reads a DocType of a Frappe site: it is a Table Dataset on that Data Source").format(
					label
				)
			)
		frappe_sites.text(self.source_doctype)
		if self.source_parent_doctype:
			frappe_sites.text(self.source_parent_doctype)
		self.table = "tab" + self.source_doctype
		entries = frappe_sites.entries_of(self)
		by_name = {e["fieldname"]: e for e in entries}
		shown = {c.fieldname for c in self.columns}
		for c in self.columns:
			e = by_name.get(c.fieldname)
			if not e or e["state"] in ("left_out", "gone"):
				frappe.throw(
					_(
						"{0}: {1} is not a field of {2} it can read. Add a saved column to compute one."
					).format(label, frappe.bold(c.fieldname), self.source_doctype),
					title=_("Dataset column"),
				)
			if e["state"] == "hidden":
				e["state"] = "column"
		for e in entries:
			if e["state"] == "column" and e["fieldname"] not in shown:
				e["state"] = "hidden"
		self.source_fields = json.dumps(entries, indent=1, default=str)

	def validate_steps(self):
		"""A Dataset defined in a chart's steps: Live, read as each reader, for anyone who may save a
		Chart; Stored, read as the system for its role list, only for one who may make Datasets. Its
		saver reads what its steps read. Its inputs are the Datasets its steps read (refreshed after
		them, never itself), its sources what a chart's lock would name, and its key, when it has
		one, the one field it is grouped by (R221: a link needs one row per key)."""
		from frappe.analytics.api import _denied_sources, set_sources

		self.refresh = self.refresh or "Live"
		spec = datasets.parsed_spec(self)
		self.spec = frappe.as_json(dump_stored(spec, "Table"), indent=1)
		if denied := _denied_sources(spec):
			frappe.throw(
				_("You cannot read {0}: a Dataset reads what its steps read").format(", ".join(denied)),
				frappe.PermissionError,
				title=_("Not permitted"),
			)
		if datasets.is_live_spec(self):
			# each reader reads it as themselves: no list of readers
			self.roles = []
		self.set("inputs", [])
		aliases = set()
		for name in datasets.spec_inputs(spec):
			# a far source's Dataset is "Sales Invoice (ERP)": its alias keeps letters, digits and _
			alias = base = datasets.file_column_names([name])[0]
			n = 2
			while alias in aliases:
				alias, n = f"{base}_{n}", n + 1
			aliases.add(alias)
			self.append("inputs", {"dataset": name, "alias": alias})
		set_sources(self, spec)
		if self.key_column and datasets.spec_key(spec) != self.key_column:
			frappe.throw(
				_("A key names one row: {0} has one row for each {1}").format(
					frappe.bold(self.dataset_name), datasets.grouped_words(spec)
				),
				title=_("Key column"),
			)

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
		"""A Link column names a DocType, or a Dataset with a key column (`link_to`); a Currency
		column says its currency, as a DocField does: a code, or a column of this Dataset whose values
		are codes."""
		names = {c.fieldname for c in self.columns}
		for c in self.columns:
			c.options = (c.options or "").strip() or None
			c.link_to = "Dataset" if c.fieldtype == "Link" and c.link_to == "Dataset" else "DocType"
			if c.link_to == "Dataset":
				self.validate_dataset_link(c)
			elif c.fieldtype == "Link":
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
					or self.through_link(c.options)
				):
					frappe.throw(
						_(
							"Column {0} is Currency: its options must say its currency, as a code such as USD, as another column that holds each row's, or as a path through a Link to a Dataset (company.default_currency)"
						).format(frappe.bold(c.fieldname)),
						title=_("Dataset column"),
					)
			elif c.fieldtype != "Select":
				c.options = None
			if c.fieldtype != "Link" or c.link_to == "Dataset":
				# only a Link's DocType has User Permissions to ignore
				c.ignore_user_permissions = 0

	def through_link(self, path: str) -> bool:
		"""Whether `path` starts at a Link column of this Dataset to a Dataset (`company` of
		`company.default_currency`): a value each row reads through it, as a DocField's options read
		`Company:company:default_currency`. The rest of the path is checked where it is read."""
		head, dot, rest = path.partition(".")
		return bool(dot and rest) and any(
			c.fieldname == head and c.fieldtype == "Link" and c.link_to == "Dataset" for c in self.columns
		)

	def validate_dataset_link(self, c):
		"""A Link to a Dataset names one that has a key column: this one's own, or another's."""
		target = self if c.options in (self.name, self.dataset_name) else None
		if not target and c.options and frappe.db.exists("Dataset", c.options):
			target = frappe.get_cached_doc("Dataset", c.options)
		if not target:
			frappe.throw(
				_("Column {0} is a Link to a Dataset: its options must name one").format(
					frappe.bold(c.fieldname)
				),
				title=_("Dataset column"),
			)
		if not target.key_column:
			frappe.throw(datasets.no_key_words(target.name or target.dataset_name), title=_("Dataset column"))
		if target is not self and (target.data_source or None) != (self.data_source or None):
			self.check_keys_meet(c, target)

	def check_keys_meet(self, c, target):
		"""A link to another source's Dataset compares the values as they are (a customer's name on
		both sides): a sample of this column's values is read when the link is declared or moved, and
		a link whose values are mostly no key there is refused with how many meet."""
		before = self.get_doc_before_save()
		was = before and next((b for b in before.columns if b.fieldname == c.fieldname), None)
		if was and was.fieldtype == "Link" and was.link_to == "Dataset" and was.options == c.options:
			return
		# a Stored one's steps are saved under its refresh's limits, its link's check too (R483)
		stored = self.spec and self.refresh == "Stored"
		with datasets.refresh_limits() if stored else contextlib.nullcontext():
			met, sampled = datasets.keys_meet(self, c)
		label = frappe.bold(c.label or c.fieldname)
		if sampled and met * 2 < sampled:
			frappe.throw(
				_(
					"Only {0} of {1} {2} values are keys of {3}: link on a column both keep, or make a Query Dataset that maps them"
				).format(met, sampled, label, frappe.bold(target.name)),
				title=_("Dataset column"),
			)
		if sampled:
			frappe.msgprint(
				_("{0} of {1} {2} values are keys of {3}").format(
					met, sampled, label, frappe.bold(target.name)
				),
				alert=True,
			)

	def validate_key_column(self):
		"""The key names one of its columns. While other Datasets' columns link to it, it stays (R225)."""
		self.key_column = (self.key_column or "").strip() or None
		if self.key_column and self.key_column not in {c.fieldname for c in self.columns}:
			frappe.throw(
				_("Its key column {0} is none of its columns").format(frappe.bold(self.key_column)),
				title=_("Key column"),
			)
		before = self.get_doc_before_save()
		if not before or not before.key_column or before.key_column == self.key_column:
			return
		if linking := datasets.linking_columns(self.name):
			frappe.throw(
				_("Its key column {0} stays while {1} link to it").format(
					frappe.bold(before.key_column), datasets.column_words(linking)
				),
				title=_("Key column"),
			)

	def validate_title_column(self):
		"""The title names one of its columns, a row's other than its key, and a Dataset with a key:
		what a Link to a row shows in place of the key."""
		self.title_column = (self.title_column or "").strip() or None
		if not self.title_column:
			return
		if self.title_column not in {c.fieldname for c in self.columns}:
			frappe.throw(
				_("Its title column {0} is none of its columns").format(frappe.bold(self.title_column)),
				title=_("Title column"),
			)
		if not self.key_column or self.title_column == self.key_column:
			self.title_column = None

	def on_update(self):
		standard.export(self)
		self.replace_file()
		if self.refresh != "Stored":
			name = self.name
			frappe.db.after_commit.add(lambda: datasets.remove_stored(name))
		elif not datasets.stored_file(self):
			datasets.enqueue_refresh_after_commit(self.name)

	def replace_file(self):
		"""A new upload replaces a File Dataset's file: the one before goes, and the Query Datasets that
		read it are refreshed, as after a refresh of a Stored Dataset."""
		before = self.get_doc_before_save()
		if not before or before.kind != "File" or before.file == self.file:
			return
		for name in frappe.get_all(
			"File",
			filters={
				"file_url": before.file,
				"attached_to_doctype": "Dataset",
				"attached_to_name": self.name,
			},
			pluck="name",
		):
			frappe.delete_doc("File", name, ignore_permissions=True)
		for dependent in datasets.dependents(self.name):
			datasets.enqueue_refresh_after_commit(dependent)

	def on_trash(self):
		"""A Dataset that a Chart or a Metric reads stays: deleting it would break them."""
		datasets.only_writers(self)
		standard.check_change(self)
		users = dataset_users(self.name)
		names = [_("metric {0}").format(m) for m in users["metrics"]]
		# R229: a Query Dataset that reads it would fail its next refresh
		names += [_("Query Dataset {0}").format(d) for d in datasets.dependents(self.name)]
		names += [_("chart {0}").format(c["title"] or c["name"]) for c in users["charts"]]
		# R223: a Dataset's own Link to itself goes with it
		if linking := datasets.linking_columns(self.name):
			names.append(_("the Link columns {0}").format(datasets.column_words(linking)))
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
		datasets.only_writers(self)
		standard.check_rename(self)
		if merge:
			frappe.throw(_("Two Datasets cannot be merged"), title=_("Cannot Merge"))

	def after_rename(self, old: str, new: str, merge: bool = False) -> None:
		"""Every Metric and Chart that reads the Dataset reads it by its new name, and its stored rows
		are its new name's."""
		frappe.db.after_commit.add(lambda: datasets.move_stored(old, new))
		# R224: a Link to it names it by its new name, as a DocType's rename updates Link options
		linking = frappe.get_all(
			"Dataset Column",
			filters={"parenttype": "Dataset", "fieldtype": "Link", "link_to": "Dataset", "options": old},
			fields=["name", "parent"],
		)
		for c in linking:
			frappe.db.set_value("Dataset Column", c.name, "options", new)
			frappe.clear_document_cache("Dataset", c.parent)
		users = dataset_users(old)
		for name in users["metrics"]:
			metric = parse_stored_metric(frappe.db.get_value("Metric", name, "spec"), name)
			spec = frappe.as_json(dump_stored_metric(rename_dataset(metric, old, new)), indent=1)
			frappe.db.set_value("Metric", name, "spec", spec)
		for parenttype in ("Metric", "Dataset"):
			frappe.db.set_value(
				"Analytics Source",
				{"parenttype": parenttype, "source_type": "Dataset", "source": old},
				"source",
				new,
			)
		# and a dashboard's filters on it (ticket 211)
		from frappe.analytics.api import rename_dataset_in_dashboards

		rename_dataset_in_dashboards(old, new)
		# a Dataset defined in steps that reads it (its input, renamed with it as a Link)
		datasets.rename_in_steps(datasets.dependents(new), lambda spec: rename_dataset(spec, old, new))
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
