# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Links in the engine: a Link followed forward gives a field of the linked record, at
any depth (`customer.customer_group.parent_customer_group`); followed backward it gives a summary
of the related records, one value per row (the spec's `related`). A child DocType is a source of
its own, its parent reached as `parent.<field>`.

The framework's query engine reads one level (`link.field`). Deeper paths and summaries are joined
here, onto the query the engine built, with the same permission rules the engine applies to a
`link.field`: the user needs select on every DocType on the path, the field must be one they may
read, and the linked DocType's row conditions (role, user permissions, permission query hooks)
go into the join's ON clause, so a linked record the user may not read gives an empty value and
the row stays. Inside a summary the related DocType is queried by the engine itself, as the user.
"""

import re
from contextlib import contextmanager

from pypika import Order
from pypika import functions as fn
from pypika.analytics import RowNumber
from pypika.terms import Criterion, Field, Term

import frappe
from frappe import _
from frappe.analytics.calculated import Column, is_calculated
from frappe.analytics.periods import period_span
from frappe.analytics.spec import (
	ZERO_WHEN_EMPTY,
	AllOf,
	AnyOf,
	Filter,
	PeriodColumn,
	RangeGroup,
	Related,
	is_currency_code,
	leaves,
)
from frappe.analytics.terms import (
	AGGREGATES,
	DESCENDANTS,
	REST,
	aggregate_term,
	column_of,
	currency_path,
	filter_criterion,
	local_dict,
	range_case,
)
from frappe.database.operator_map import func_is
from frappe.database.query import IS_SET_EMPTY_VALUES, Engine
from frappe.model import table_fields

PATH = re.compile(r"\w+(\.\w+)*")
MAX_DEPTH = 6
PARENT = "parent"


def refuse(message, exc=frappe.ValidationError):
	frappe.throw(message, exc, title=_("Linked field"))


# the framework engine's refusal of a field names it in bold, in any language:
# "…access field: <strong>Sales Order.ignore_pricing_rule</strong>"
FIELD_REFUSAL = re.compile(r"<strong>([^<.]+)\.(\w+)</strong>")


def refuse_field(doctype: str, fieldname: str):
	"""A field the user may not read, said by its label, since a screen says it to a person
	(grammar N2; critic 7 #2)."""
	df = frappe.get_meta(doctype).get_field(fieldname)
	label = _(df.label) if df and df.label else fieldname
	frappe.throw(
		_("You cannot read {0} of {1}").format(label, _(doctype)),
		frappe.PermissionError,
		title=_("Not permitted"),
	)


@contextmanager
def fields_by_label():
	"""Around a query the framework's engine checks (its filters, a metric's own): a field it
	refuses is said by `refuse_field`."""
	try:
		yield
	except frappe.PermissionError as e:
		if not (m := FIELD_REFUSAL.search(str(e))):
			raise
		frappe.clear_last_message()
		refuse_field(m[1], m[2])


def can_read(doctype: str, parent_doctype: str | None = None) -> bool:
	"""What a person may open: a chart, a metric, a card, a list or Explore on a DocType, and a
	value over its rows (a related value), needs read on it, as Desk's list, report and dashboard
	ask (`frappe.desk.reportview`, Dashboard Chart's and Number Card's `has_permission`). Select
	gives what it gives in Desk: a record to pick, its name and title to show, and a linked
	record's field as `frappe.get_list` gives `link.field` (`Links.check`). `get_list` counts a
	DocType's rows with select alone; that count is refused here, as a 0 that is not true is a
	wrong answer. A child table is read through the parent it is read through. Asked once per
	request: home and a dashboard ask it for every chart's sources."""
	answers = local_dict("analytics_can_read")
	key = (frappe.session.user, doctype, parent_doctype)
	if key not in answers:
		answers[key] = frappe.has_permission(doctype, "read", parent_doctype=parent_doctype)
	return answers[key]


def need_read(doctype: str, parent_doctype: str | None = None):
	"""Refuse a read of `doctype`'s rows that `can_read` does not give, in the framework's words."""
	if not can_read(doctype, parent_doctype):
		frappe.throw(
			_("Insufficient Permission for {0}").format(frappe.bold(_(doctype))), frappe.PermissionError
		)


def check_path(path: str):
	if not isinstance(path, str) or not PATH.fullmatch(path):
		refuse(_("Invalid field: {0}").format(path))
	if path.count(".") >= MAX_DEPTH:
		refuse(_("{0} follows more than {1} Links").format(path, MAX_DEPTH))


def parents_of(doctype: str) -> list[str]:
	"""The DocTypes that hold a child DocType as a table, by name."""
	table = {"fieldtype": ["in", table_fields], "options": doctype}
	parents = set(frappe.get_all("DocField", filters=table, pluck="parent")) | set(
		frappe.get_all("Custom Field", filters=table, pluck="dt")
	)
	return sorted(parents)


def readable_parent(doctype: str, parents: list[str]) -> str:
	"""Of a child DocType's parents (by name), the first the user reads it through; the first when
	they read none, whose refusal is then the one said (critic 7 #3)."""
	return next((p for p in parents if can_read(doctype, p)), parents[0])


def parent_of(doctype: str, wanted: str | None = None) -> str:
	"""The parent a child DocType is read through: `wanted` when it is one, else the first by name
	the user reads it through (`readable_parent`)."""
	parents = parents_of(doctype)
	if not parents:
		refuse(_("{0} is not a table of any DocType").format(doctype))
	if wanted:
		if wanted not in parents:
			refuse(_("{0} is not a table of {1}").format(doctype, wanted))
		return wanted
	return readable_parent(doctype, parents)


class Links:
	"""The joins one query on a DocType needs for linked fields and related summaries. Ask for a
	term with `term(path)` or `derived(d, derived)`, build the query, then `apply(query)` adds the
	joins its terms asked for. Another query on the same source takes `fork()`: the forks share the
	permission checks and each join's table and ON clause, made once, and each joins only what its
	own terms ask for."""

	def __init__(self, doctype: str, parent_doctype: str | None = None):
		self.doctype = doctype
		self.meta = frappe.get_meta(doctype)
		self.parent_doctype = (parent_doctype or parent_of(doctype)) if self.meta.istable else None
		self.table = frappe.qb.DocType(doctype)
		self.hops = {}  # path prefix -> (table, doctype, ON criterion), shared by the forks
		self.summaries = {}  # a related value's key -> (subquery, ON criterion, term), shared
		self.checked = set()  # shared
		self._engine = {}  # the framework's engine for the source, made when first asked; shared
		# the plain filters every query on the source takes, which a summary is limited by; set on
		# a read's own `Links` before its queries fork, which copy it
		self.reach = None
		self.joins = []  # this query's: (table or subquery, ON criterion)
		self.made = {}  # (a new column's key, for_filtering) -> term, this query's

	def fork(self) -> "Links":
		"""A `Links` for another query on the same source, which joins only what it asks for."""
		other = object.__new__(Links)
		other.__dict__.update(
			{
				name: getattr(self, name)
				for name in (
					"doctype",
					"meta",
					"parent_doctype",
					"table",
					"hops",
					"summaries",
					"checked",
					"_engine",
					"reach",
				)
			}
		)
		other.joins, other.made = [], {}
		return other

	def join(self, table, on):
		if not any(t is table for t, _on in self.joins):
			self.joins.append((table, on))

	@property
	def engine(self):
		if "engine" not in self._engine:
			self._engine["engine"] = Engine.for_doctype(self.doctype, parent_doctype=self.parent_doctype)
		return self._engine["engine"]

	# structure, no permission

	def target(self, doctype: str, segment: str) -> str | None:
		"""The DocType a path segment on `doctype` leads to, or None when it is not a Link."""
		meta = frappe.get_meta(doctype)
		if segment == PARENT and meta.istable and doctype == self.doctype:
			return self.parent_doctype
		df = meta.get_field(segment)
		if df and df.fieldtype == "Link" and df.options:
			return df.options
		# who made the record, a Link to User as the framework reads it (`column_of`)
		if segment == "owner" and not df:
			return "User"
		return None

	def walk(self, path: str) -> tuple[list[tuple[str, str, str]], str, str]:
		"""The hops of a path as (from doctype, link field, to doctype), and the DocType and field at
		its end. Raises when a hop is not a Link or the field does not exist."""
		check_path(path)
		*links, fieldname = path.split(".")
		hops = []
		doctype = self.doctype
		for segment in links:
			to = self.target(doctype, segment)
			if not to:
				refuse(_("{0} has no Link field {1} (in {2})").format(_(doctype), frappe.bold(segment), path))
			hops.append((doctype, segment, to))
			doctype = to
		meta = frappe.get_meta(doctype)
		if fieldname not in meta.get_valid_columns() and not (
			fieldname == PARENT and meta.istable and doctype == self.doctype
		):
			refuse(_("{0} has no field {1} (in {2})").format(_(doctype), frappe.bold(fieldname), path))
		return hops, doctype, fieldname

	def has(self, path: str) -> bool:
		try:
			self.walk(path)
			return True
		except frappe.ValidationError:
			frappe.clear_last_message()
			return False

	def can_read(self, path: str, *, for_filtering: bool = False) -> bool:
		"""Whether the path exists and `check(path)` passes, without the message a refusal leaves."""
		if not self.has(path):
			return False
		try:
			self.check(path, for_filtering=for_filtering)
		except frappe.PermissionError:
			frappe.clear_last_message()
			return False
		return True

	def title_path(self, f) -> str | None:
		"""The path of the title a Link field shows (its DocType's title field, shown in links), for
		a `like` or `not like` on the field: the words a person searches by are the ones the screen
		shows. None for any other filter, a Link whose DocType shows its ID, or one whose title the
		user may not filter by: the ID is matched alone, as before."""
		if isinstance(f, AnyOf | AllOf) or str(f[1]).lower() not in ("like", "not like") or "." in f[0]:
			return None
		target = self.target(self.doctype, f[0])
		meta = frappe.get_meta(target) if target else None
		if not meta or not meta.show_title_field_in_link or meta.title_field in (None, "", "name"):
			return None
		path = f"{f[0]}.{meta.title_field}"
		return path if self.can_read(path, for_filtering=True) else None

	def link_target(self, path: str) -> str | None:
		"""The DocType the field at the end of a path links to, when it is a Link."""
		_hops, doctype, fieldname = self.walk(path)
		return self.target(doctype, fieldname)

	def link_target_of(self, name: str, derived: dict) -> str:
		"""The DocType a field or a path links to, its own DocType for `name`; "" when it is no Link."""
		if name in derived or not self.has(name):
			return ""
		column = self.column(name)
		return column["options"] if column["fieldtype"] == "Link" else ""

	def column(self, path: str) -> dict:
		"""A group column for a path: the field's own column (`terms.column_of`), and `path_label`
		with every hop."""
		hops, doctype, fieldname = self.walk(path)
		labels = [_(frappe.get_meta(d).get_label(s)) if s != PARENT else _(t) for d, s, t in hops]
		if fieldname == PARENT:
			column = {"name": path, "label": _(self.parent_doctype), "fieldtype": "Link"}
			column["options"] = self.parent_doctype
		else:
			meta = frappe.get_meta(doctype)
			column = {**column_of(meta, fieldname), "name": path}
			if fieldname == "name":
				column.update(fieldtype="Link", options=doctype)
			if (df := meta.get_field(fieldname)) and df.ignore_user_permissions:
				column["ignore_user_permissions"] = 1
		column.update(kind="group", path_label=": ".join([*labels, column["label"]]))
		return column

	# permission
	#
	# A field whose value the caller gets back, or computes from, needs the check `frappe.get_list`
	# makes for a field it returns. That is the default. A filter, a sort or a join key needs only
	# the check `get_list` makes for a filter, which lets a user with select alone use every
	# permlevel-0 field: a caller asks for it by name with `for_filtering=True`.

	def check_field(self, doctype: str, fieldname: str, *, for_filtering: bool = False):
		"""The engine's check; its refusal names the field by its label, not `doctype.fieldname`,
		since a screen says it to a person (grammar N2; critic 7 #2)."""
		parent = self.parent_doctype if doctype == self.doctype else None
		try:
			if for_filtering:
				self.engine.check_filter_field_permission(doctype, fieldname, parent)
			else:
				self.engine.check_select_field_permission(doctype, fieldname, parent)
		except frappe.PermissionError:
			frappe.clear_last_message()
			refuse_field(doctype, fieldname)

	def check(self, path: str, *, for_filtering: bool = False):
		"""The user may select every DocType on the path, and may read (or, `for_filtering`, filter
		by) each Link field on it and the field it ends on, as `get_list` checks `link.field`."""
		key = (path, for_filtering)
		if key in self.checked:
			return
		hops, doctype, fieldname = self.walk(path)
		for from_doctype, segment, to in hops:
			# a hop many paths share (a picker asks every field of a Link) is checked once
			hop = (from_doctype, segment, for_filtering)
			if hop in self.checked:
				continue
			if segment != PARENT:
				self.check_field(from_doctype, segment, for_filtering=for_filtering)
			if not frappe.has_permission(to, "select"):
				refuse(
					_("Insufficient Permission for {0}").format(frappe.bold(_(to))), frappe.PermissionError
				)
			self.checked.add(hop)
		if fieldname != PARENT:
			self.check_field(doctype, fieldname, for_filtering=for_filtering)
		self.checked.add(key)

	# joins

	def table_of(self, segments: list[str]):
		"""The table a path prefix lands on, joined once per prefix."""
		if not segments:
			return self.table, self.doctype
		key = ".".join(segments)
		prev, prev_doctype = self.table_of(segments[:-1])
		if key not in self.hops:
			to = self.target(prev_doctype, segments[-1])
			alias = frappe.qb.DocType(to).as_(f"_l{len(self.hops) + 1}")
			self.hops[key] = (alias, to, self.engine.get_link_join_condition(alias, to, prev[segments[-1]]))
		alias, to, on = self.hops[key]
		self.join(alias, on)
		return alias, to

	def term(self, path: str, *, for_filtering: bool = False):
		"""The pypika field of a path, after the permission checks; its joins are kept for `apply`."""
		self.check(path, for_filtering=for_filtering)
		*links, fieldname = path.split(".")
		table, _doctype = self.table_of(links)
		return table[fieldname]

	def apply(self, query):
		for table, on in self.joins:
			query = query.left_join(table).on(on)
		return query

	def criterion(self, path: str, path_term, op, value) -> Criterion:
		"""A filter on a linked field, with the engine's reading of an empty value: a record with
		no linked record (or one the user may not read) is not equal to anything, and is not set.
		Set is read as the framework reads it on the field's own DocType, by its type."""
		op_l = str(op or "=").lower()
		fieldtype = self.column(path)["fieldtype"]
		if op_l == "is":
			return func_is(path_term, value, IS_SET_EMPTY_VALUES.get(fieldtype, ""))
		criterion = filter_criterion(path_term, op, value, fieldtype)
		if op_l in ("!=", "not in", "not like"):
			return path_term.isnull() | criterion
		return criterion

	# the spec's own values of a row: a related value, a group in ranges

	def field_term(self, name: str, derived: dict, *, for_filtering: bool = False):
		"""The term of a field, a path, or one of the spec's derived values, after its checks."""
		if name in derived:
			return self.derived(derived[name], derived, for_filtering=for_filtering)
		if "." in name:
			return self.term(name, for_filtering=for_filtering)
		self.check(name, for_filtering=for_filtering)
		return self.table[name]

	def derived(self, d, derived: dict, *, for_filtering: bool = False):
		"""The term of a related value, a group in ranges or a new column. The fields a range or a
		new column reads are checked as ones whose value is returned, unless the term only filters
		(`for_filtering`)."""
		if isinstance(d, Related):
			return self.related(d)
		if is_calculated(d):
			key = (d.key, for_filtering)
			if key not in self.made:
				column = Column(d, self, derived)
				column.check()
				self.made[key] = column.term(for_filtering)
			return self.made[key]
		if isinstance(d, RangeGroup):
			if d.field in derived and isinstance(derived[d.field], RangeGroup):
				refuse(_("A group in ranges cannot read another group in ranges: {0}").format(d.field))
			return range_case(self.field_term(d.field, derived, for_filtering=for_filtering), d.ranges)
		refuse(_("Not a derived value: {0}").format(d))

	def can_make(self, name: str, derived: dict) -> bool:
		"""Whether a name is a field of this DocType, a path to one, or a value the spec makes of a
		row: a new column, when every field it reads is one."""
		if name in derived:
			d = derived[name]
			if isinstance(d, Related):
				# a summary of the records that point at one DocType is a value of that DocType's rows only
				anchor = (self.link_target(d.via) if self.has(d.via) else None) if d.via else self.doctype
				return bool(anchor) and points_at(d, anchor)
			return not is_calculated(d) or all(self.can_make(n, derived) for n in d.names())
		return self.has(name)

	def of_parent(self, name: str, derived: dict) -> bool:
		"""Whether a value of a child table's row is its parent's, the same on each of the parent's
		rows: a field of the parent or of a record it links to (`parent.grand_total`,
		`parent.customer.credit_limit`), a summary of the records that point at one of those, or a
		new column that reads only such values."""
		if not self.parent_doctype:
			return False
		d = derived.get(name)
		if isinstance(d, Related):
			return bool(d.via) and is_parent_path(d.via)
		if is_calculated(d):
			names = d.names()
			return bool(names) and all(self.of_parent(n, derived) for n in names)
		return d is None and is_parent_path(name)

	def fieldtype_of(self, name: str, derived: dict) -> str:
		"""The fieldtype of a field, a path, or a value the spec makes of a row."""
		if name not in derived:
			return self.column(name)["fieldtype"]
		d = derived[name]
		if isinstance(d, RangeGroup):
			return "Data"
		if isinstance(d, Related):
			return related_fieldtype(d)
		return Column(d, self, derived).fieldtype_of_result()

	def currency_path_of(self, name: str | None, derived: dict) -> str | None:
		"""Where each row's currency of an amount is read (`terms.currency_path`): a new column's too,
		and a linked record's amount's, through the same Links."""
		if name in derived:
			d = derived[name]
			return Column(d, self, derived).currency_path() if is_calculated(d) else None
		if name and "." in name:
			if not self.has(name):
				return None
			hops, doctype, fieldname = self.walk(name)
			meta = frappe.get_meta(doctype)
			path = None if meta.istable else currency_path(meta, fieldname)
			return f"{'.'.join(s for _d, s, _t in hops)}.{path}" if path else None
		parent = frappe.get_meta(self.parent_doctype) if self.parent_doctype else None
		return currency_path(self.meta, name, parent)

	def amount_currency_path(
		self, name: str | None, derived: dict, said: str | None, *, strict: bool = False
	) -> str | None:
		"""Where each row's currency of an amount is read: its field's (`currency_path_of`), else the
		one the spec says (`currency_said`). A field that says its own is not said twice where a spec
		is written (`strict`): the form and the chart would disagree. Where it runs, the field's own
		wins, so a field given options in Customize Form after the spec was saved breaks nothing."""
		own = self.currency_path_of(name, derived)
		if not said or (own and not strict):
			return own
		if own:
			label = name if name in derived else self.column(name)["path_label"]
			frappe.throw(
				_("{0} says its currency already: leave out currency").format(frappe.bold(label)),
				title=_("Currency"),
			)
		return self.currency_said(said)

	def currency_said(self, said: str) -> str:
		"""The currency path of a currency a spec says (`currency` on a value or a new column), in
		the words of a Currency field's options: a code is itself; a field, or a path of Links to
		one, that holds a currency (a Link to Currency) is its own path; an amount (a Currency field
		that says its currency) is in its currency. Refuses one that says none."""
		if is_currency_code(said):
			if not frappe.db.exists("Currency", said, cache=True):
				refuse(_("{0} is not a currency").format(frappe.bold(said)))
			return said
		if not self.has(said):
			refuse(_("{0} has no field {1}").format(_(self.doctype), frappe.bold(said)))
		if self.link_target(said) == "Currency":
			return said
		if self.fieldtype_of(said, {}) == "Currency" and (path := self.currency_path_of(said, {})):
			return path
		refuse(
			_(
				"{0} does not say a currency: name a currency, a Link to Currency, or an amount that says its own"
			).format(frappe.bold(said))
		)

	def derived_column(self, d, derived: dict) -> dict:
		"""The column a result shows for a new column."""
		return Column(d, self, derived).column()

	def condition(self, item, derived: dict, *, for_filtering: bool = True) -> Criterion:
		"""A filter, or an `any` or `all` of them, as one criterion, read as the same filter reads
		at the top of a spec: a field of this DocType by the framework's own filter path, a linked
		field by `criterion`, a derived value by `filter_criterion`. A filter of a new column's `when`
		that is read as a value checks its fields as read (`for_filtering=False`)."""
		if isinstance(item, AnyOf):
			return Criterion.any(
				[self.condition(f, derived, for_filtering=for_filtering) for f in item.items]
			)
		if isinstance(item, AllOf):
			return Criterion.all(
				[self.condition(f, derived, for_filtering=for_filtering) for f in item.items]
			)
		field, op, value = item
		if str(op).lower() == REST:
			term = self.field_term(field, derived, for_filtering=for_filtering)
			return filter_criterion(term, op, value)
		d = derived.get(field)
		if isinstance(d, PeriodColumn) and str(op).lower() in ("=", "between"):
			# the column's own checks first: its path is a date of the interval
			self.field_term(field, derived, for_filtering=for_filtering)
			ends = [value, value] if str(op).lower() == "=" else list(value)
			if any(e in (None, "") for e in ends):
				# an empty end is no period: the date's own filter reads it, as it reads its own
				leaf = Filter(d.path, op, value)
			else:
				# a period is a range of its date: the date's own filter, which its index serves
				first, last = period_span(d.interval, ends[0])[0], period_span(d.interval, ends[1])[1]
				leaf = Filter(d.path, "between", [str(first), str(last)])
			return self.condition(leaf, derived, for_filtering=for_filtering)
		if d is not None:
			term = self.field_term(field, derived, for_filtering=for_filtering)
			return filter_criterion(term, op, value, self.fieldtype_of(field, derived))
		if str(op).lower() == DESCENDANTS:
			# in the query, by the tree's bounds: the framework's own filter reads the names first
			column = self.column(field)
			target = column["options"] if column["fieldtype"] == "Link" else None
			term = self.field_term(field, derived, for_filtering=for_filtering)
			return filter_criterion(term, op, value, options=target)
		if "." in field:
			return self.criterion(field, self.term(field, for_filtering=for_filtering), op, value)
		# a bare name the walk refuses would make the engine join a child table onto its own query,
		# which is thrown away, and the criterion would name a table that is not joined
		self.walk(field)
		if not for_filtering:
			self.check(field)
		out = []
		self.engine.apply_filters([[field, op, value]], collect=out)
		own = Criterion.all(out)
		if title := self.title_path(item):
			# a Link that shows its title: its ID or its title contains the words, or neither does
			by_title = self.criterion(title, self.term(title, for_filtering=True), op, value)
			return own | by_title if str(op).lower() == "like" else own & by_title
		return own

	def related(self, r: Related):
		"""A summary of related records as a term: a grouped query on the related DocType, built by
		the engine as the user, left-joined on the record the row's Link points at. It is a value of
		each row, so the Link it goes through is checked as a field that is read."""
		if r.key not in self.summaries:
			check_related(r)
		if r.via:
			anchor = self.term(r.via)
			anchor_doctype = self.link_target(r.via)
			if not anchor_doctype:
				refuse(_("{0} is not a Link: a summary goes through a Link").format(r.via))
		else:
			anchor = self.table.name
			anchor_doctype = self.doctype
		if r.key not in self.summaries:
			reach = self.reach_query() if not r.via else None
			alias = related_query(r, anchor_doctype, reach=reach).as_(f"_r{len(self.summaries) + 1}")
			value = Field("_v", table=alias)
			if r.aggregate in ZERO_WHEN_EMPTY:
				value = fn.Coalesce(value, 0)
			self.summaries[r.key] = (alias, Field("_k", table=alias) == anchor, value)
		alias, on, value = self.summaries[r.key]
		self.join(alias, on)
		return value

	def reach_query(self):
		"""The names of the source's rows that every query on it keeps (its plain filters, `reach`),
		as a subquery a summary keeps its keys to, so it adds up only the related records the outer
		query can reach. None when no filter limits them. It only narrows: the outer query and the
		summary each apply the user's permissions, so it does not read them again."""
		if not self.reach or self.parent_doctype:
			return None
		return frappe.qb.get_query(self.doctype, fields=["name"], filters=self.reach, ignore_permissions=True)


# related records


def is_parent_path(path: str) -> bool:
	return path == PARENT or path.startswith(f"{PARENT}.")


def check_related(r: Related):
	"""What the spec could not check without the database: the related DocType exists. A Dataset's
	rows are related on a Dataset's or a step's rows, where DuckDB holds both; a DocType's records
	are read into a step for it (L4)."""
	if r.dataset:
		refuse(
			_(
				"{0} sums rows of Dataset {1}: use it on a DocType or Dataset whose records they point at"
			).format(r.label or r.key, r.dataset)
		)
	if not frappe.db.exists("DocType", r.doctype, cache=True):
		refuse(_("Related records need a DocType: {0} not found").format(r.doctype))
	if r.via:
		check_path(r.via)


def points_at(r: Related, doctype: str) -> bool:
	"""Whether the related records point at `doctype`: what `related_link` would not refuse. A
	Dataset's rows do through a Link column to it (L4)."""
	if r.dataset:
		from frappe.analytics.datasets import column_of

		c = column_of(r.dataset, r.link_field)
		return (
			bool(c)
			and c.fieldtype == "Link"
			and (c.link_to or "DocType") == "DocType"
			and c.options == doctype
		)
	meta = frappe.get_meta(r.doctype)
	if r.link_field == PARENT:
		return bool(meta.istable) and doctype in parents_of(r.doctype)
	df = meta.get_field(r.link_field)
	if not df:
		return False
	if df.fieldtype == "Link":
		return df.options == doctype
	return df.fieldtype == "Dynamic Link"


def related_owner(r: Related) -> str | None:
	"""The DocType whose rows a summary is a value of, when its Link names one."""
	if r.dataset:
		return None
	if r.link_field == PARENT:
		return r.parent_doctype
	df = frappe.get_meta(r.doctype).get_field(r.link_field)
	return df.options if df and df.fieldtype == "Link" else None


def related_link(r, anchor_doctype: str) -> tuple[list, str | None]:
	"""The conditions that tie the related DocType to `anchor_doctype` besides its Link field, and
	the parent a child DocType is read through. Refuses a field that does not point there."""
	meta = frappe.get_meta(r.doctype)
	extra, parent = [], None
	if r.link_field == PARENT:
		if not meta.istable:
			refuse(_("{0} is not a child table: it has no parent").format(r.doctype))
		if anchor_doctype not in parents_of(r.doctype):
			refuse(_("{0} is not a table of {1}").format(r.doctype, anchor_doctype))
		return [["parenttype", "=", anchor_doctype]], anchor_doctype
	df = meta.get_field(r.link_field)
	if not df:
		refuse(_("{0} has no field {1}").format(r.doctype, r.link_field))
	if df.fieldtype == "Link":
		if df.options != anchor_doctype:
			refuse(
				_("{0}.{1} links to {2}, not to {3}").format(
					r.doctype, r.link_field, df.options, anchor_doctype
				)
			)
	elif df.fieldtype == "Dynamic Link":
		if not df.options or not meta.get_field(df.options):
			refuse(_("{0}.{1} has no type field").format(r.doctype, r.link_field))
		extra.append([df.options, "=", anchor_doctype])
	else:
		refuse(_("{0}.{1} is not a Link field").format(r.doctype, r.link_field))
	if meta.istable:
		parent = parent_of(r.doctype, r.parent_doctype)
		extra.append(["parenttype", "=", parent])
	return extra, parent


def related_query(r, anchor_doctype: str, key_in: list | None = None, reach=None):
	"""`SELECT key AS _k, <aggregate> AS _v FROM related WHERE <the user's
	permissions> AND <filters> GROUP BY key`, built by the engine as the session user. The key is
	the Link field that points at `anchor_doctype`; `reach`, a subquery of the names it may be."""
	extra, parent = related_link(r, anchor_doctype)
	saved = related_saved(r, "DocType", r.doctype)
	filters = [list(f) for f in r.filters if f[0] not in saved]
	for f in filters:
		if "." in f[0]:
			refuse(_("A filter of related records names one of their own fields: {0}").format(f[0]))
	# a filter on a column saved on the related DocType is made on its rows, joined inside the
	# subquery as the user (`Links`), as a chart's own column is
	on_saved = [f for f in r.filters if f[0] in saved]
	if key_in is not None:
		# only the keys a result holds (a summary on a result, read in chunks)
		filters.append([r.link_field, "in", key_in])
	need_read(r.doctype, parent)
	engine = Engine.for_doctype(r.doctype, parent_doctype=parent)
	# the key and the field are checked as read: the engine would leave out a key the user may not
	# read and still group by it
	with fields_by_label():
		if r.link_field != PARENT:
			engine.check_select_field_permission(r.doctype, r.link_field, parent)
		if r.field:
			engine.check_select_field_permission(r.doctype, r.field, parent)
		if r.aggregate in ("first", "last"):
			return first_or_last_query(r, filters + extra, parent, engine, reach, on_saved, saved)
		q = frappe.qb.get_query(
			r.doctype,
			fields=[
				f"{r.link_field} as _k",
				aggregate_term(r.aggregate, frappe.qb.DocType(r.doctype)[r.field]).as_("_v")
				if r.aggregate == "avg"
				else {AGGREGATES[r.aggregate]: r.field or "*", "as": "_v"},
			],
			filters=filters + extra,
			group_by=r.link_field,
			ignore_permissions=False,
			parent_doctype=parent,
		)
	if reach is not None:
		q = q.where(frappe.qb.DocType(r.doctype)[r.link_field].isin(reach))
	return on_saved_columns(q, r, parent, on_saved, saved)


def related_saved(r: Related, source_type: str, source: str) -> dict:
	"""The columns saved on the rows a related value sums, that its filters name. One that reads
	related records itself is refused: a related value reads one level (R257)."""
	from frappe.analytics import columns

	saved = columns.derived_of([(source_type, source)])
	named = {f[0] for f in leaves(r.filters)} & set(saved)
	for name in named:
		if columns.reads_related(saved[name], saved):
			refuse(
				_("{0}: a related value cannot filter on {1}, a column that reads related records").format(
					r.label or r.key, frappe.bold(saved[name].label or name)
				)
			)
	return saved if named else {}


def on_saved_columns(q, r, parent, on_saved: list, saved: dict):
	"""`q`, on the related DocType, kept to the rows where each filter on a saved column holds."""
	if not on_saved:
		return q
	rows = Links(r.doctype, parent)
	for f in on_saved:
		q = q.where(rows.condition(f, saved))
	return rows.apply(q)


def first_or_last_query(r, filters: list, parent: str | None, engine, reach=None, on_saved=(), saved=None):
	"""`first` and `last`: the field of each key's earliest or latest related record by `order_by`,
	under the filters and the user's permissions, numbered in a subquery and the first kept. On one
	date the smaller name is first and the larger last, so the answer is stable; a record with no
	date is never first or last."""
	order_by = r.order_by or "creation"
	df = frappe.get_meta(r.doctype).get_field(order_by)
	fieldtype = df.fieldtype if df else {"creation": "Datetime", "modified": "Datetime"}.get(order_by)
	if fieldtype not in ("Date", "Datetime"):
		refuse(_("{0} orders the related records by a date: {1} is not one").format(r.key, order_by))
	engine.check_select_field_permission(r.doctype, order_by, parent)
	table = frappe.qb.DocType(r.doctype)
	q = frappe.qb.get_query(
		r.doctype,
		fields=[f"{r.link_field} as _k", f"{r.field} as _v"],
		filters=[*filters, [order_by, "is", "set"]],
		ignore_permissions=False,
		parent_doctype=parent,
	)
	if reach is not None:
		q = q.where(table[r.link_field].isin(reach))
	q = on_saved_columns(q, r, parent, list(on_saved), saved or {})
	direction = Order.asc if r.aggregate == "first" else Order.desc
	number = RowNumber().over(table[r.link_field]).orderby(table[order_by], order=direction)
	q = q.select(number.orderby(table.name, order=direction).as_("_n"))
	return (
		frappe.qb.from_(q).select(Field("_k", table=q), Field("_v", table=q)).where(Field("_n", table=q) == 1)
	)


def derived_fieldtype(d) -> str:
	"""The fieldtype of a group in ranges or a related value."""
	return "Data" if isinstance(d, RangeGroup) else related_fieldtype(d)


def derived_group_column(d, links: Links | None = None, derived: dict | None = None) -> dict:
	"""The group column a result shows for a value the spec makes of a row: a new column (made
	through `links`), a group in ranges, a related value."""
	if is_calculated(d):
		return links.derived_column(d, derived)
	if isinstance(d, RangeGroup):
		return {
			"name": d.key,
			"label": d.label or d.key,
			"kind": "group",
			"fieldtype": "Data",
			"options": None,
		}
	return {
		"name": d.key,
		"label": d.label or d.key,
		"kind": "group",
		"fieldtype": related_fieldtype(d),
		"options": None,
		"related": True,
	}


def related_fieldtype(r: Related) -> str:
	if r.aggregate in ("count", "count_distinct"):
		return "Int"
	if r.dataset:
		from frappe.analytics.datasets import column_of

		c = column_of(r.dataset, r.field)
		fieldtype = c.fieldtype if c else "Float"
	else:
		df = frappe.get_meta(r.doctype).get_field(r.field)
		fieldtype = (
			df.fieldtype if df else {"creation": "Datetime", "modified": "Datetime"}.get(r.field, "Float")
		)
	if r.aggregate == "avg":
		return "Currency" if fieldtype == "Currency" else "Float"
	if fieldtype in ("Date", "Datetime", "Currency", "Int", "Float"):
		return fieldtype
	if fieldtype in ("Percent", "Duration"):
		return "Float"
	return "Data"


# what a DocType can reach (describe_source)


def related_doctypes(doctype: str) -> list[dict]:
	"""DocTypes whose records relate to a record of `doctype`, that the user may read: its child
	tables, then what the form's Connections tab lists, then the other DocTypes with a Link to it,
	then those with a Dynamic Link. One entry per (doctype, link_field)."""
	meta = frappe.get_meta(doctype)
	children = [df for df in meta.fields if df.fieldtype in table_fields and df.options]
	links = {}  # (doctype, fieldname) -> label
	for row in frappe.get_all(
		"DocField",
		filters={"fieldtype": "Link", "options": doctype},
		fields=["parent", "fieldname", "label"],
	) + frappe.get_all(
		"Custom Field",
		filters={"fieldtype": "Link", "options": doctype},
		fields=["dt as parent", "fieldname", "label"],
	):
		links[(row.parent, row.fieldname)] = _(row.label or row.fieldname)
	connections = meta.get_dashboard_data() or {}
	default_field = connections.get("fieldname")
	non_standard = connections.get("non_standard_fieldnames") or {}
	listed = [
		related for group in connections.get("transactions") or [] for related in group.get("items") or []
	]
	dynamic = frappe.get_all(
		"DocField", filters={"fieldtype": "Dynamic Link"}, fields=["parent", "fieldname", "label"]
	)
	names = (
		{df.options for df in children} | {r for r, _f in links} | set(listed) | {r.parent for r in dynamic}
	)
	kinds = {
		d.name: d
		for d in frappe.get_all(
			"DocType",
			filters={"name": ["in", list(names)]},
			fields=["name", "istable", "issingle", "is_virtual"],
		)
	}
	table_parents = None
	out, seen = [], set()

	def add(related, label, link_field, link_label, kind):
		nonlocal table_parents
		key = (related, link_field)
		if key in seen or related not in kinds:
			return
		if kinds[related].issingle or kinds[related].is_virtual:
			return
		parent = doctype if kind == "child" else None
		if kind != "child" and kinds[related].istable:
			if table_parents is None:
				table_parents = parents_of_tables()
			parents = table_parents.get(related)
			if not parents:
				return
			parent = readable_parent(related, parents)
		if not can_read(related, parent):
			return
		seen.add(key)
		entry = {
			"doctype": related,
			"label": label,
			"link_field": link_field,
			"link_label": link_label,
			"kind": kind,
		}
		if parent and kind != "child":
			entry["parent_doctype"] = parent
		out.append(entry)

	for df in children:
		add(df.options, _(df.label or df.options), PARENT, _(doctype), "child")
	for related in listed:
		field = non_standard.get(related) or default_field
		if (related, field) in links:
			add(related, _(related), field, links[(related, field)], "link")
		elif field and related in kinds:
			df = frappe.get_meta(related).get_field(field)
			if df and df.fieldtype == "Dynamic Link":
				add(related, _(related), field, _(df.label or field), "dynamic")
	rest = [(related, field, label, "link") for (related, field), label in links.items()]
	rest += [(r.parent, r.fieldname, _(r.label or r.fieldname), "dynamic") for r in dynamic]
	for related, field, label, kind in sorted(rest):
		add(related, _(related), field, label, kind)
	return out


def parents_of_tables() -> dict[str, list[str]]:
	"""Each child DocType's parents by name, as `parents_of` gives them, read for all at once."""
	table = {"fieldtype": ["in", table_fields]}
	parents = {}
	for row in frappe.get_all("DocField", filters=table, fields=["options", "parent"]) + frappe.get_all(
		"Custom Field", filters=table, fields=["options", "dt as parent"]
	):
		parents.setdefault(row.options, set()).add(row.parent)
	return {child: sorted(names) for child, names in parents.items()}


def select_terms(doctype: str, fields: list, **kwargs):
	"""`frappe.qb.get_query` with pypika terms selected after the engine built the query: the
	engine keeps only fields of its own DocType in a select, and a linked field's term (checked by
	`Links`) is a field of another table."""
	own = [f for f in fields if not isinstance(f, Term)]
	terms = [f for f in fields if isinstance(f, Term)]
	with fields_by_label():
		q = frappe.qb.get_query(doctype, fields=own or None, **kwargs)
	if terms:
		if not own:
			# the engine selects `name` when it is given no field
			q = q.__copy__()
			q._selects = []
		q = q.select(*terms)
	return q
