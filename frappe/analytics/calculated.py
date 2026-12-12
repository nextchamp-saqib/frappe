# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""New columns on a DocType's rows (`spec.Calculated`), as pypika terms built from the framework's
own classes: no SQL text is parsed.

A column's term is made on a `Links`, which checks every field it names as the column is used: a
column whose value is returned, grouped on or summed reads each of its fields with the read check;
one used only in a filter checks them as a filter (`for_filtering`). A stored field is empty as the
framework's `is set` reads it, by its fieldtype; a new column only when NULL, and a text one is
never `''`.
"""

import re

from pypika import functions as fn
from pypika.terms import Case, Criterion, Term, ValueWrapper

import frappe
from frappe import _, _lt
from frappe.analytics.spec import (
	Arithmetic,
	Calculated,
	DaysBetween,
	FirstSet,
	IfColumn,
	PeriodColumn,
	TextColumn,
	is_currency_code,
	is_date,
	parse_formula,
)
from frappe.analytics.terms import DATE_TYPES, MARIADB, POSTGRES, Fraction, Position, RowsTerm
from frappe.database.query import IS_SET_EMPTY_VALUES
from frappe.query_builder.custom import DateTrunc
from frappe.query_builder.functions import Coalesce, DateDiff, Locate
from frappe.utils import get_system_timezone, today

TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d:[0-5]\d")
CALCULATED = (IfColumn, DaysBetween, FirstSet, Arithmetic, TextColumn, PeriodColumn)
# what each kind of value is called in a refusal
KIND_WORDS = {"number": _lt("a number"), "text": _lt("text"), "date": _lt("a date"), "time": _lt("a time")}


def refuse(message, exc=frappe.ValidationError):
	frappe.throw(message, exc, title=_("New column"))


def is_calculated(d) -> bool:
	return isinstance(d, CALCULATED)


def kind_of(fieldtype: str | None) -> str:
	"""What a value of a fieldtype is, as the framework's `is set` reads it: its empty value."""
	if fieldtype in DATE_TYPES:
		return "date"
	empty = IS_SET_EMPTY_VALUES.get(fieldtype, "")
	if empty == 0:
		return "number"
	if empty == "00:00:00":
		return "time"
	return "text"


def name_of(c: Calculated) -> str:
	return c.label or c.key


class Column:
	"""One new column on one `Links`: its term, its fieldtype and the column a result shows."""

	def __init__(self, c: Calculated, links, derived: dict):
		self.c = c
		self.links = links
		self.derived = derived

	# what a name the column reads is

	def fieldtype(self, name: str) -> str:
		return self.links.fieldtype_of(name, self.derived)

	def label(self, name: str) -> str:
		if name in self.derived:
			return name_of(self.derived[name]) if is_calculated(self.derived[name]) else name
		return self.links.column(name)["path_label"]

	def is_stored(self, name: str) -> bool:
		"""A field of the row's own DocType, which Frappe stores as 0 or `''` when unfilled."""
		return name not in self.derived and "." not in name

	def empty_value(self, name: str):
		"""What a name reads as when it is not set: by its fieldtype for a stored field, through a Link
		too (a missing record is NULL either way); NULL alone for a new column."""
		if name in self.derived:
			return None
		return IS_SET_EMPTY_VALUES.get(self.fieldtype(name), "")

	def ref(self, name: str, for_filtering: bool):
		return self.links.field_term(name, self.derived, for_filtering=for_filtering)

	# checks: what each kind may read, said with the column's and the field's labels

	def check(self):
		c, name = self.c, name_of(self.c)
		if self.links.has(c.key):
			refuse(
				_("{0} is a field of {1}: give the new column another key").format(
					frappe.bold(c.key), _(self.links.doctype)
				)
			)
		for ref in c.names():
			if ref not in self.derived and not self.links.has(ref):
				refuse(_("{0}: {1} has no field {2}").format(name, _(self.links.doctype), frappe.bold(ref)))
		match c:
			case DaysBetween() | PeriodColumn():
				for ref in c.names():
					if kind_of(self.fieldtype(ref)) != "date":
						refuse(_("{0}: {1} is not a date").format(name, frappe.bold(self.label(ref))))
				if (
					isinstance(c, PeriodColumn)
					and c.interval == "hour"
					and self.fieldtype(c.path) != "Datetime"
				):
					refuse(
						_("{0}: {1} holds days: pick Day or longer").format(
							name, frappe.bold(self.label(c.path))
						)
					)
			case TextColumn():
				if kind_of(self.fieldtype(c.path)) != "text":
					refuse(_("{0}: {1} is not text").format(name, frappe.bold(self.label(c.path))))
			case FirstSet():
				self.check_first_set()
			case Arithmetic():
				for ref in c.names():
					if kind_of(self.fieldtype(ref)) != "number":
						refuse(_("{0}: {1} is not a number").format(name, frappe.bold(self.label(ref))))
				self.currency_path()

	def check_first_set(self):
		c, name = self.c, name_of(self.c)
		kinds = {ref: kind_of(self.fieldtype(ref)) for ref in c.paths}
		first = c.paths[0]
		for ref, kind in kinds.items():
			if kind != kinds[first]:
				refuse(
					_("{0}: {1} holds {2} and {3} {4}").format(
						name,
						frappe.bold(self.label(first)),
						KIND_WORDS[kinds[first]],
						frappe.bold(self.label(ref)),
						KIND_WORDS[kind],
					)
				)
		if c.otherwise is None:
			return
		kind, value = kinds[first], c.otherwise
		ok = {
			"number": not isinstance(value, str),
			"text": isinstance(value, str),
			"date": is_date(value),
			"time": isinstance(value, str) and _is_time_text(value),
		}[kind]
		if not ok:
			refuse(
				_("{0}: else is {1} and the fields are {2}").format(
					name,
					_("text") if isinstance(value, str) else _("a number"),
					{"number": _("numbers"), "text": _("text"), "date": _("dates"), "time": _("times")}[kind],
				)
			)

	# the value

	def fieldtype_of_result(self) -> str:
		c = self.c
		match c:
			case IfColumn():
				values = [b.then for b in c.branches] + ([c.otherwise] if c.otherwise is not None else [])
				if any(isinstance(v, str) for v in values):
					return "Data"
				return "Int" if all(isinstance(v, int) for v in values) else "Float"
			case DaysBetween():
				return "Int"
			case FirstSet():
				types = {self.fieldtype(p) for p in c.paths}
				if len(types) == 1:
					return types.pop()
				kind = kind_of(next(iter(types)))
				return {"number": "Float", "date": "Datetime", "time": "Time"}.get(kind, "Data")
			case Arithmetic():
				if c.format in ("number", None) and self.amounts_in_one() not in (None, "?"):
					# Amount - Credits is an amount, as its parts are, unless said otherwise: in the
					# currency code they are in (a step's rows in USD, ticket 220, N3), or in the one
					# each row's currency field names (ticket 221, C1 for a DocType)
					return "Currency"
				return {"currency": "Currency", "percent": "Percent"}.get(c.format, "Float")
			case PeriodColumn():
				return "Datetime" if c.interval == "hour" else "Date"
		return "Data"

	def term(self, for_filtering: bool) -> Term:
		c = self.c
		match c:
			case IfColumn():
				case = Case()
				for b in c.branches:
					when = [
						self.links.condition(f, self.derived, for_filtering=for_filtering) for f in b.when
					]
					case = case.when(Criterion.all(when), ValueWrapper(b.then))
				if c.otherwise is not None:
					case = case.else_(ValueWrapper(c.otherwise))
				return case
			case DaysBetween():
				start, end = (
					self.ref(p, for_filtering) if p else ValueWrapper(today()) for p in (c.start, c.end)
				)
				return self.days_between(start, end)
			case FirstSet():
				terms = []
				for p in c.paths:
					term, empty = self.ref(p, for_filtering), self.empty_value(p)
					terms.append(term if empty is None else fn.NullIf(term, ValueWrapper(empty)))
				if c.otherwise is not None:
					terms.append(ValueWrapper(c.otherwise))
				value = terms[0] if len(terms) == 1 else Coalesce(*terms)
				pairs = self.amounts()[1]
				if not pairs:
					return value
				# only where its amounts are in one currency (`amounts`), as an arithmetic's
				same = [self.side(a, for_filtering) == self.side(b, for_filtering) for a, b in pairs]
				return Case().when(Criterion.all(same), value)
			case Arithmetic():
				value = self.arithmetic(parse_formula(c.formula), for_filtering)
				# only where its amounts are in one currency (`in_one_currency`)
				one = self.in_one_currency(for_filtering)
				return value if one is None else Case().when(one, value)
			case TextColumn():
				text = fn.Trim(self.ref(c.path, for_filtering))
				if c.take == "first_word":
					space = self.locate(" ", text)
					text = Case().when(space > 0, fn.Substring(text, 1, space - 1)).else_(text)
				if c.case == "lower":
					text = fn.Lower(text)
				elif c.case == "upper":
					text = fn.Upper(text)
				return fn.NullIf(text, ValueWrapper(""))
			case PeriodColumn():
				if self.on_rows:
					return self.links.period(c.interval, self.ref(c.path, for_filtering))
				return DateTrunc(c.interval, self.ref(c.path, for_filtering))

	# a step's or a Dataset's rows are read in DuckDB (`steps.StepFields`), the rest in the site's
	# database

	@property
	def on_rows(self) -> bool:
		return getattr(self.links, "dialect", None) == "duckdb"

	def days_between(self, start: Term, end: Term) -> Term:
		if self.on_rows:
			return DuckDaysBetween(start, end)
		return DateDiff(end, start)

	def locate(self, needle: str, text: Term) -> Term:
		if self.on_rows:
			return Position(text, ValueWrapper(needle))
		return Locate(needle, text)

	def arithmetic(self, node, for_filtering: bool) -> Term:
		kind = node[0]
		if kind == "num":
			return ValueWrapper(node[1])
		if kind == "ref":
			term = self.ref(node[1], for_filtering)
			# Frappe stores an unfilled number of the row as 0; a linked value that is missing, or
			# that the user may not read, leaves the result empty, never 0
			return fn.Coalesce(term, 0) if self.is_stored(node[1]) else term
		if kind == "neg":
			return ValueWrapper(0) - self.arithmetic(node[1], for_filtering)
		if kind == "pos":
			return self.arithmetic(node[1], for_filtering)
		_op, cls, left, right = node
		a, b = self.arithmetic(left, for_filtering), self.arithmetic(right, for_filtering)
		name = cls.__name__
		if name == "Add":
			return a + b
		if name == "Sub":
			return a - b
		if name == "Mult":
			return a * b
		# a whole number divided by another stays exact; by 0 it is empty
		if self.on_rows:
			return Fraction(a) / fn.NullIf(b, 0)
		return (a * ValueWrapper(1.0)) / fn.NullIf(b, 0)

	# currency (standard 4: no number adds amounts of currencies a reader cannot tell apart)

	def side(self, path: str, for_filtering: bool) -> Term:
		"""One currency of a pair (`amounts`): a column over a column that names its code compares
		that code."""
		# a currency field stored empty says none, as one not set does
		if is_currency_code(path):
			return ValueWrapper(path)
		return fn.NullIf(self.ref(path, for_filtering), ValueWrapper(""))

	def currency_parts(self) -> list[tuple[str, str]]:
		"""The amounts an arithmetic reads, each by name with its currency path: a Currency field
		whose row says its currency, or a new column that is itself an amount."""
		out = []
		for name in dict.fromkeys(self.c.names()):
			if name in self.derived:
				d = self.derived[name]
				path = (
					Column(d, self.links, self.derived).amounts_path()
					if isinstance(d, Arithmetic | FirstSet)
					else None
				)
			elif self.fieldtype(name) == "Currency":
				path = self.links.currency_path_of(name, {})
			else:
				path = None
			if path and path != "?":
				out.append((name, path))
		return out

	def in_one_currency(self, for_filtering: bool) -> Criterion | None:
		"""Where an arithmetic's value is in one currency, the one its result is said in (`amounts`,
		its first amount's): that amount says its currency, and each other amount is in it, or is
		0, which is 0 in any currency, as a sum's zero amount adds no currency
		(`engine.amounts_term`). Grand Total - Advance Paid of an order whose advance is 0 is its
		Grand Total, whatever currency the advance says, or none (critic 6 #2). A result in no
		currency (a ratio of two amounts) only needs its amounts in one. None when every row has
		one currency."""
		found, pairs = self.amounts()
		if not pairs:
			return None
		parts = self.currency_parts()
		same = []
		for name, _path in parts:
			if name in self.derived and (inner := Column(self.derived[name], self.links, self.derived)):
				if isinstance(inner.c, Arithmetic) and (own := inner.in_one_currency(for_filtering)):
					same.append(own)
				# a first set whose amounts' currencies differ has no value: nor has this column
				elif isinstance(inner.c, FirstSet) and (gap := inner.currency_gap()) is not None:
					same.append(gap.negate())
		amount = {name: self.arithmetic(("ref", name), for_filtering) for name, _path in parts}

		def one(a: str, b: str) -> Criterion | None:
			# two codes are compared here: a database cannot type two bare parameters
			if is_currency_code(a) and is_currency_code(b):
				return None if a == b else False
			return self.side(a, for_filtering) == self.side(b, for_filtering)

		if found and found != "?":
			# the amount the result is said in says its currency, zero or not: its rows are shown in it
			if not is_currency_code(found):
				same.append(self.side(found, for_filtering).notnull())
			for name, path in parts:
				if path == found or (match := one(path, found)) is None:
					continue
				same.append(amount[name] == 0 if match is False else (amount[name] == 0) | match)
		else:
			for k, (a, pa) in enumerate(parts):
				for b, pb in parts[k + 1 :]:
					if pa == pb or (match := one(pa, pb)) is None:
						continue
					zero = (amount[a] == 0) | (amount[b] == 0)
					same.append(zero if match is False else zero | match)
		return Criterion.all(same) if same else None

	def unset_parts(self) -> list[tuple[str, str, Criterion]]:
		"""The amounts of an arithmetic that say no currency where they need one, each with its
		currency path and the rows where it does, for the screen to name the field to fill in
		(critic 6 #2): the amount the result is said in on every row, another one where it is not 0."""
		found, pairs = self.amounts()
		if not pairs or not isinstance(self.c, Arithmetic):
			return []
		out = []
		for name, path in self.currency_parts():
			if is_currency_code(path):
				continue
			unset = self.side(path, True).isnull()
			if path != found:
				unset = (self.arithmetic(("ref", name), True) != 0) & unset
			out.append((name, path, unset))
		return out

	def currency_gap(self, unset_only: bool = False) -> Criterion | None:
		"""The rows on which this arithmetic has no value because two of its amounts are in different
		currencies, or one says none (`term`); None when every row has one currency. A number over it
		says how many it leaves out (critic 5 C-6). `unset_only`: those where one says none."""
		if not isinstance(self.c, Arithmetic | FirstSet):
			return None
		pairs = self.amounts()[1]
		if not pairs:
			return None
		if isinstance(self.c, Arithmetic):
			if unset_only:
				return Criterion.any([gap for _n, _p, gap in self.unset_parts()])
			# a row where the condition is unknown (an amount says none) has no value either
			one = self.in_one_currency(True)
			return None if one is None else Case().when(one, 0).else_(1) == 1
		gaps = []
		for a, b in pairs:
			x, y = self.side(a, True), self.side(b, True)
			gaps += [x.isnull(), y.isnull()] if unset_only else [x != y, x.isnull(), y.isnull()]
		return Criterion.any(gaps)

	def currency_path(self) -> str | None:
		"""Where the currency of an arithmetic's result is read on each row, as a Currency field's is
		(`terms.currency_path`): the one its `currency` says (`Links.currency_said`; a code is
		itself), else that of the amounts it adds. None for a plain number. Refuses amounts of a
		linked record added to others, and a named currency its amounts may not be in (`amounts`)."""
		found = self.amounts_path()
		return None if found == "?" else found

	def amounts_path(self) -> str | None:
		"""`currency_path`, with "?" for amounts of a linked record, whose currency no row names: a
		column over this one must not add them to an amount of its own."""
		return self.amounts()[0]

	def amounts(self) -> tuple[str | None, list[tuple[str, str]]]:
		"""`amounts_path`, and the pairs of currency paths of the amounts it adds or subtracts that
		are not one path: on a row whose two say different currencies it has no value (`term`), so
		each value it has is in one currency, never ₹ less $ (critic 5 C-6)."""
		c = self.c
		pairs: list[tuple[str, str]] = []
		if not isinstance(c, Arithmetic | FirstSet):
			return None, pairs

		def of(name):
			if name in self.derived:
				d = self.derived[name]
				if not isinstance(d, Arithmetic | FirstSet):
					return None
				# a column over a column has no value where that one has none: its pairs are ours
				inner, inner_pairs = Column(d, self.links, self.derived).amounts()
				pairs.extend(p for p in inner_pairs if p not in pairs)
				return inner
			if self.fieldtype(name) != "Currency":
				return None
			path = self.links.currency_path_of(name, {})
			# an amount through a Link whose currency this row cannot name
			return path if path or self.is_stored(name) else "?"

		if isinstance(c, FirstSet):
			# each row's value is the amount set first, as an arithmetic's: only on a row whose
			# amounts are in one currency, that of the first (critic 5 C-24)
			if self.fieldtype_of_result() != "Currency":
				return None, pairs
			paths = [of(p) for p in c.paths]
			first = paths[0]
			for b in paths[1:]:
				if first and b and "?" in (first, b) and first != b:
					refuse(
						_("{0} takes amounts of two currencies: {1}. Filter to one currency").format(
							frappe.bold(name_of(c)), ", ".join(self.label(p) for p in c.paths)
						)
					)
				if first and b and first != b and is_currency_code(first) and is_currency_code(b):
					refuse(
						_("{0} takes amounts of two currencies: {1} and {2}").format(
							frappe.bold(name_of(c)), first, b
						)
					)
				if first and b and first != b and (first, b) not in pairs:
					pairs.append((first, b))
			return first, pairs

		def walk(node):
			kind = node[0]
			if kind == "num":
				return None
			if kind == "ref":
				return of(node[1])
			if kind in ("neg", "pos"):
				return walk(node[1])
			_op, cls, left, right = node
			a, b = walk(left), walk(right)
			name = cls.__name__
			if name in ("Add", "Sub"):
				if a and b and "?" in (a, b):
					# a linked record's amount: no row names its currency to tell the two apart
					refuse(
						_("{0} adds amounts of two currencies: {1}. Filter to one currency").format(
							frappe.bold(name_of(c)),
							", ".join(self.label(r) for r in c.names() if self.fieldtype(r) == "Currency"),
						)
					)
				if a and b and a != b and is_currency_code(a) and is_currency_code(b):
					# two currencies named, which no row can make one
					refuse(
						_("{0} adds amounts of two currencies: {1} and {2}").format(
							frappe.bold(name_of(c)), a, b
						)
					)
				if a and b and a != b and (a, b) not in pairs:
					pairs.append((a, b))
				return a or b
			if name == "Mult":
				if a and b:
					refuse(_("{0} multiplies two amounts").format(frappe.bold(name_of(c))))
				return a or b
			# an amount divided by an amount is a plain ratio
			return None if b else a

		found = walk(parse_formula(c.formula))
		if not c.currency:
			return found, pairs
		said = self.links.currency_said(c.currency)
		if pairs and not all(said in pair for pair in pairs):
			# each value is in the currency of both its amounts: a currency named must be theirs
			refuse(
				_(
					"{0} is in the currency of {1}, not the one it names. Name the currency of one of them"
				).format(
					frappe.bold(name_of(c)),
					", ".join(self.label(r) for r in c.names() if self.fieldtype(r) == "Currency"),
				)
			)
		return said, pairs

	def amounts_in_one(self) -> str | None:
		"""Where the amounts an arithmetic adds, subtracts or scales say their currency, when it is
		one place (`amounts`); None for a plain number, a ratio, or one the column refuses (its own
		check says why)."""
		try:
			return self.amounts()[0]
		except frappe.ValidationError:
			frappe.clear_last_message()
			return None

	def column(self) -> dict:
		"""The column a result shows for it."""
		c = self.c
		out = {
			"name": c.key,
			"label": name_of(c),
			"kind": "group",
			"fieldtype": self.fieldtype_of_result(),
			"options": None,
			"calculated": True,
		}
		if isinstance(c, FirstSet):
			options = {self.links.column(p).get("options") for p in c.paths if p not in self.derived}
			if out["fieldtype"] in ("Link", "Select") and len(options) == 1:
				out["options"] = options.pop()
		if isinstance(c, Arithmetic):
			out["format"] = "currency" if out["fieldtype"] == "Currency" else c.format
			if c.precision is not None:
				out["precision"] = c.precision
			if out["fieldtype"] == "Currency" and is_currency_code(path := self.amounts_in_one() or ""):
				# every amount it reads is in this one currency, as a step's converted rows are
				out["currency"] = path
		if isinstance(c, PeriodColumn):
			out["interval"] = c.interval
			if c.interval == "hour":
				out["time_zone"] = get_system_timezone()
		return out


class DuckDaysBetween(RowsTerm):
	"""`end` - `start` in whole days on rows, each read as a date, as MariaDB's DATEDIFF reads
	them: a time of day does not count. Written for DuckDB, or for the far database a Dataset's
	query is pushed down to."""

	def __init__(self, start: Term, end: Term, alias=None):
		super().__init__(start, end, alias=alias)

	def sql(self, db, start, end):
		if db == MARIADB:
			return f"DATEDIFF({end}, {start})"
		if db == POSTGRES:
			return f"(CAST({end} AS DATE) - CAST({start} AS DATE))"
		return f"date_diff('day', CAST({start} AS DATE), CAST({end} AS DATE))"


def _is_time_text(value: str) -> bool:
	return bool(TIME.fullmatch(value))
