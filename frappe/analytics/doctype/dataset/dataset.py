# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import frappe
from frappe import _
from frappe.analytics import datasets
from frappe.model.document import Document


class Dataset(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.analytics.doctype.dataset_column.dataset_column import DatasetColumn
		from frappe.core.doctype.has_role.has_role import HasRole
		from frappe.types import DF

		columns: DF.Table[DatasetColumn]
		dataset_name: DF.Data
		description: DF.SmallText | None
		kind: DF.Literal["SQL"]
		query: DF.Code | None
		roles: DF.Table[HasRole]
	# end: auto-generated types

	def validate(self):
		"""Only a System Manager writes one. Its query is read-only and runs: run once here, with
		every guard a read has, its columns are filled when none are declared, else checked against
		what it gives."""
		datasets.only_writers()
		self.dataset_name = (self.dataset_name or "").strip()
		label = _("Dataset {0}").format(frappe.bold(self.dataset_name))
		names, rows = datasets.read_rows(self.query, datasets.SAMPLE, label)
		if not self.columns:
			for c in datasets.guess_columns(names, rows):
				self.append("columns", c)
		datasets.check_columns(self.columns, names, label)
		self.validate_options()
		roles = [r.role for r in self.roles]
		if len(set(roles)) != len(roles):
			frappe.throw(_("{0}: a role is listed twice").format(label))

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

	def on_trash(self):
		datasets.only_writers()
