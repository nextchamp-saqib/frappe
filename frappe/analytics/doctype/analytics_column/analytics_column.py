# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json

import frappe
from frappe import _, _lt
from frappe.analytics import check_enabled, columns, datasets, engine, standard
from frappe.analytics.spec import MAX_CALCULATED_DEPTH, Related, Rows, Source, key_of
from frappe.model.document import Document
from frappe.utils import strip_html

DOCTYPE = "Analytics Column"


class AnalyticsColumn(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.analytics.doctype.analytics_source.analytics_source import AnalyticsSource
		from frappe.types import DF

		column: DF.Code
		description: DF.SmallText | None
		fieldname: DF.Data | None
		is_standard: DF.Check
		label: DF.Data
		module: DF.Link | None
		source: DF.DynamicLink
		source_type: DF.Literal["DocType", "Dataset"]
		sources: DF.Table[AnalyticsSource]
	# end: auto-generated types

	def autoname(self):
		self.fieldname = self.fieldname or key_of(self.label or "")
		self.name = f"{self.source}: {self.fieldname}"

	def before_validate(self):
		"""What the column reads besides its source, for the lock of every chart that uses it
		(`api.source_denied`); here, as an app's file is imported without `validate`."""
		try:
			c = self.parsed()
		except (frappe.ValidationError, ValueError):
			frappe.clear_last_message()
			return
		self.set("sources", [])
		for kind, name, parent in reads_besides(self, c):
			self.append("sources", {"source_type": kind, "source": name, "parent_doctype": parent})

	def validate(self):
		standard.check_change(self)
		self.fieldname = self.fieldname or key_of(self.label or "")
		if not self.fieldname:
			frappe.throw(_("Give the column a name"), title=_("Column"))
		self.check_source()
		c = self.parsed()
		self.check_name(c)
		self.check_label()
		self.check_copy(c)
		self.check_depth(c)
		# made as a list on the source makes it, as the user: each field it reads is one they may
		engine.check_rows(self.rows(c))
		standard.validate(
			self,
			{
				"Analytics Column": set(
					columns.used([(self.source_type, self.source)], c, own={self.fieldname})
				),
				"Dataset": {self.source} if self.source_type == "Dataset" else set(),
			},
		)
		# stored in one form, so a change shows as a change in its history
		self.column = frappe.as_json(columns.dump(c), indent=1)

	def parsed(self):
		try:
			return columns.parse(self.fieldname, self.label, self.column)
		except ValueError:
			frappe.throw(_("The column is not JSON"), title=_("Column"))

	def rows(self, c) -> Rows:
		source = Source(doctype=self.source) if self.source_type == "DocType" else Source(dataset=self.source)
		own = {"related": (c,)} if isinstance(c, Related) else {"calculated": (c,)}
		return Rows(source=source, columns=(self.fieldname,), **own)

	def check_source(self):
		if self.source_type == "DocType":
			if not frappe.db.exists("DocType", self.source, cache=True):
				frappe.throw(_("DocType {0} not found").format(self.source), frappe.DoesNotExistError)
			if frappe.get_meta(self.source).issingle:
				frappe.throw(_("{0} has one record: it has no rows to make a column on").format(self.source))
		elif not frappe.db.exists("Dataset", self.source):
			frappe.throw(_("Dataset {0} not found").format(self.source), frappe.DoesNotExistError)

	def check_name(self, c):
		"""A field of the source keeps its name: the column takes another (R268)."""
		if self.source_type == "DocType":
			taken = self.fieldname in frappe.get_meta(self.source).get_valid_columns()
		else:
			taken = bool(datasets.column_of(self.source, self.fieldname))
		if taken:
			frappe.throw(
				_("{0} already has a field {1}: name the column differently").format(
					frappe.bold(_(self.source)), frappe.bold(self.fieldname)
				),
				title=_("Column"),
			)

	def check_label(self):
		"""A label another column of the source holds, a field's or a saved column's, is refused,
		naming it: two "Set Up" in one list cannot be told apart (R311, ticket 221)."""
		said = (self.label or "").strip().lower()
		if not said:
			return
		if self.source_type == "DocType":
			meta = frappe.get_meta(self.source)
			labels = [(f.label, f.fieldname) for f in meta.fields if f.fieldname != self.fieldname]
			labels = [(_(label), name) for label, name in labels if label]
		else:
			labels = [(c.label, c.fieldname) for c in datasets.declared(self.source) if c.label]
		labels += [
			(c.label, c.fieldname)
			for c in frappe.get_all(
				"Analytics Column",
				filters={
					"source_type": self.source_type,
					"source": self.source,
					"name": ("!=", self.name or ""),
				},
				fields=["label", "fieldname"],
			)
			if c.label
		]
		for label, fieldname in labels:
			if label.strip().lower() == said and fieldname != self.fieldname:
				frappe.throw(
					_("{0} already has a column {1}: name this one differently").format(
						frappe.bold(_(self.source)), frappe.bold(label)
					),
					frappe.DuplicateEntryError,
					title=_("Column"),
				)

	def check_copy(self, c):
		"""One column saved twice on a source, under two names, is refused: the one it has is named,
		to use instead (216's ux 2)."""
		mine = json.dumps(columns.dump(c), sort_keys=True)
		for other in frappe.get_all(
			"Analytics Column",
			filters={"source_type": self.source_type, "source": self.source, "name": ("!=", self.name or "")},
			fields=["label", "column"],
		):
			try:
				theirs = json.dumps(json.loads(other.column or "{}"), sort_keys=True)
			except ValueError:
				continue
			if theirs == mine:
				frappe.throw(
					_("{0} already has this column as {1}: use it").format(
						frappe.bold(_(self.source)), frappe.bold(other.label)
					),
					frappe.DuplicateEntryError,
					title=_("Column"),
				)

	def check_depth(self, c):
		"""A column reads others of its source at most `MAX_CALCULATED_DEPTH` deep, and never itself
		(R273)."""
		saved = {k: v for k, (_n, v) in columns.of_source(self.source_type, self.source).items()}
		saved[self.fieldname] = c

		def depth(fieldname, trail=()):
			if fieldname in trail:
				frappe.throw(
					_("{0} reads itself, through {1}").format(
						frappe.bold(self.label), ", ".join(frappe.bold(t) for t in trail[1:]) or self.label
					),
					title=_("Column"),
				)
			inner = [n for n in columns.reads(saved[fieldname]) if n in saved]
			return 1 + max((depth(n, (*trail, fieldname)) for n in inner), default=0)

		if depth(self.fieldname) > MAX_CALCULATED_DEPTH:
			frappe.throw(
				_("{0} reads new columns more than {1} deep").format(
					frappe.bold(self.label), MAX_CALCULATED_DEPTH
				),
				title=_("Column"),
			)

	def on_update(self):
		columns.forget()
		standard.export(self)

	def on_trash(self):
		"""A column that a Chart, a Metric or another column uses stays: deleting it would break them
		(R270)."""
		standard.check_change(self)
		if names := users_words(self.name):
			frappe.throw(
				_("{0} is used by {1}. Remove it there first.").format(frappe.bold(self.label), names),
				frappe.LinkExistsError,
				title=_("Column in Use"),
			)
		columns.forget()
		standard.remove_file(self)


def reads_besides(doc, c) -> list[tuple[str, str, str | None]]:
	"""What a column reads besides its own source (`api.spec_sources` of a list of it): a related
	value's DocType or Dataset, a Dataset a path follows into, another saved column."""
	from frappe.analytics.api import spec_sources

	own = (doc.source_type, doc.source, None)
	return [s for s in spec_sources(doc.rows(c)) if s != own]


def users(name: str) -> dict:
	"""The Charts, Metrics and other columns that use the column `name`, as their sources say, and
	the Dashboards that filter on it."""
	out = {"charts": [], "metrics": [], "columns": [], "datasets": []}
	for row in frappe.get_all(
		"Analytics Source",
		filters={"source_type": "Analytics Column", "source": name, "parentfield": "sources"},
		fields=["parenttype", "parent"],
	):
		key = {
			"Chart": "charts",
			"Metric": "metrics",
			"Analytics Column": "columns",
			"Dataset": "datasets",
		}.get(row.parenttype)
		if key and row.parent not in out[key]:
			out[key].append(row.parent)
	out["dashboards"] = dashboards_filtering(name)
	if out["charts"]:
		titles = dict(
			frappe.get_all("Chart", {"name": ("in", out["charts"])}, ["name", "chart_name"], as_list=True)
		)
		out["charts"] = [{"name": n, "title": titles.get(n) or n} for n in out["charts"]]
	return out


def dashboards_filtering(name: str) -> list[str]:
	"""The Dashboards with a filter on the column: by its fieldname, or as the column a filter
	reaches its Dataset's cards by (`columns`)."""
	source, fieldname = frappe.db.get_value("Analytics Column", name, ["source", "fieldname"]) or (None, None)
	if not fieldname:
		return []
	out = []
	for row in frappe.get_all(
		"Dashboard",
		# a key holds letters, digits and _: a wider match, read exactly below
		filters={"filters_json": ["like", f"%{fieldname}%"]},
		fields=["name", "filters_json"],
	):
		try:
			filters = json.loads(row.filters_json or "{}").get("filters") or []
		except (ValueError, AttributeError):
			continue
		for f in filters:
			by = (f.get("columns") or {}).get(source, f.get("fieldname"))
			if by == fieldname:
				out.append(row.name)
				break
	return out


def users_words(name: str) -> str:
	used = users(name)
	names = [_("Metric {0}").format(m) for m in used["metrics"]]
	names += [_("chart {0}").format(c["title"]) for c in used["charts"]]
	names += [_("column {0}").format(c) for c in used["columns"]]
	names += [_("Dataset {0}").format(d) for d in used["datasets"]]
	names += [_("dashboard {0}'s filter").format(d) for d in used["dashboards"]]
	return ", ".join(names)


# the screens


@frappe.whitelist()
def save_column(
	source_type: str,
	source: str,
	label: str,
	column: str | dict,
	fieldname: str | None = None,
	description: str | None = None,
	name: str | None = None,
) -> dict:
	"""A new column of a chart, saved on its source ("Save on Workspaces"), or, with `name`, that
	saved column changed. Without `name` a key the source already has a saved column of is refused,
	never written over: every chart that uses that one would change unseen (R271, R272). Gives its
	name and fieldname."""
	check_enabled()
	value = json.loads(column) if isinstance(column, str) else column
	if name:
		doc = frappe.get_doc("Analytics Column", name)
		if (doc.source_type, doc.source) != (source_type, source):
			frappe.throw(_("{0} is a column of {1}").format(frappe.bold(doc.label), frappe.bold(doc.source)))
		doc.update({"label": label, "column": frappe.as_json(value), "description": description})
		doc.save()
		return {"name": doc.name, "fieldname": doc.fieldname, "label": doc.label}
	key = fieldname or key_of(label or "")
	if taken := frappe.db.get_value("Analytics Column", f"{source}: {key}", "label"):
		frappe.throw(
			_("{0} already has a column {1}: use it, or name yours differently").format(
				frappe.bold(_(source)), frappe.bold(taken)
			),
			frappe.DuplicateEntryError,
			title=_("Column"),
		)
	doc = frappe.get_doc(
		{
			"doctype": "Analytics Column",
			"source_type": source_type,
			"source": source,
			"label": label,
			"fieldname": key,
			"column": frappe.as_json(value),
			"description": description,
		}
	).insert()
	return {"name": doc.name, "fieldname": doc.fieldname, "label": doc.label}


@frappe.whitelist()
@frappe.read_only()
def column_users(name: str) -> dict:
	"""What uses a saved column, for its edit to say so before the save (R271)."""
	check_enabled()
	frappe.has_permission("Analytics Column", "read", name, throw=True)
	return users(name)


@frappe.whitelist()
@frappe.read_only()
def columns_list() -> list[dict]:
	"""The list "Columns" under Definitions (decision 4 A): every saved column the user may compute,
	with what it does, what uses it, and why it no longer reads, if it does not (R268, R269). One
	that reads a DocType or a Dataset they may not read is left out, as the pickers leave it out."""
	from frappe.analytics.api import source_denied

	check_enabled()
	out = []
	for row in frappe.get_list(
		"Analytics Column",
		fields=[
			"name",
			"label",
			"fieldname",
			"source_type",
			"source",
			"description",
			"is_standard",
			"modified",
		],
		order_by="modified desc",
		limit_page_length=0,
	):
		if source_denied(row.source_type, row.source) or source_denied(DOCTYPE, row.name):
			continue
		doc = frappe.get_doc("Analytics Column", row.name)
		used = users(row.name)
		entry = {
			**row,
			"column": json.loads(doc.column or "{}"),
			"labels": {},
			"charts": used["charts"],
			"metrics": used["metrics"],
			"columns": used["columns"],
			"dashboards": used["dashboards"],
			"problem": "",
		}
		try:
			c = doc.parsed()
			entry["labels"] = {n: label_of(doc, n) for n in [*columns.reads(c), *_paths(c)]}
			if isinstance(c, Related):
				entry["words"] = related_words(c)
			doc.check_name(c)
			engine.check_rows(doc.rows(c))
		except (frappe.ValidationError, frappe.PermissionError) as e:
			entry["problem"] = strip_html(str(e))
			frappe.clear_last_message()
		out.append(entry)
	return out


AGGREGATES = {
	"count": _lt("Count"),
	"sum": _lt("Sum"),
	"avg": _lt("Average"),
	"min": _lt("Minimum"),
	"max": _lt("Maximum"),
	"first": _lt("First"),
	"last": _lt("Last"),
}


def related_words(c) -> str:
	"""A related value in words: "Plan Moves: Minimum of Moved On, To Paid is Yes"."""
	from frappe.analytics.api import condition_words, dataset_named_field

	source = c.dataset or c.doctype

	def field(name):
		if c.dataset:
			f = dataset_named_field(c.dataset, name) or {}
			if f:
				return f.get("label") or name, f.get("fieldtype")
		else:
			df = frappe.get_meta(c.doctype).get_field(name)
			if df:
				return _(df.label), df.fieldtype
		# a column saved on the rows it reads, by its label: "Day N", not "day_n" (ticket 221)
		saved = frappe.db.get_value(
			DOCTYPE,
			{"source_type": "Dataset" if c.dataset else "DocType", "source": source, "fieldname": name},
			"label",
		)
		return saved or name, None

	what = str(AGGREGATES.get(c.aggregate, c.aggregate))
	if c.field and c.aggregate != "count":
		what = _("{0} of {1}").format(what, field(c.field)[0])
	conditions = []
	for f in c.filters or ():
		label, fieldtype = field(f[0])
		check = fieldtype == "Check"
		conditions.append(condition_words(label, f, kind="list" if check else None, check=check))
	return ", ".join([f"{_(source)}: {what}", *conditions])


def _paths(c) -> list[str]:
	return [] if isinstance(c, Related) else c.names()


def label_of(doc, name: str) -> str:
	"""A name a column reads, in a person's words: "Workspace > Signed Up", joined by the path sign."""
	from frappe.analytics.api import dataset_named_field

	saved = columns.of_source(doc.source_type, doc.source)
	if name in saved:
		return saved[name][1].label or name
	if doc.source_type == "Dataset":
		return (dataset_named_field(doc.source, name) or {}).get("label") or name
	labels, doctype = [], doc.source
	for part in name.split("."):
		df = frappe.get_meta(doctype).get_field(part) if doctype else None
		labels.append(_(df.label) if df else _(frappe.unscrub(part)))
		doctype = df.options if df and df.fieldtype == "Link" else None
	return " \u203a ".join(labels)
