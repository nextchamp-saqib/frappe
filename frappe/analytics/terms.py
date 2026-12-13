# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The words every layer of the engine shares: the aggregates in SQL, a filter as a criterion built
by the framework's operator map, a value as JSON, a DocType field as a result column. It imports
no other module of `frappe.analytics`; the spec's own words are in `spec`."""

import contextlib
import datetime
from decimal import Decimal

from pypika import functions as fn
from pypika.enums import Dialects
from pypika.terms import Case, Criterion, Term
from pypika.utils import format_alias_sql

import frappe
from frappe import _
from frappe.database.operator_map import OPERATOR_MAP, func_is
from frappe.database.query import IS_SET_EMPTY_VALUES
from frappe.utils.data import convert_type_for_between_filters, fmt_money, get_timespan_date_range

# a metric's aggregate (spec.AGGREGATES) as the framework's query engine names it
AGGREGATES = {
	"count": "COUNT",
	"sum": "SUM",
	"avg": "AVG",
	"min": "MIN",
	"max": "MAX",
	"count_distinct": "COUNT_DISTINCT",
}


# a number is a fieldtype whose unfilled value is 0, so what counts as a number and what counts as
# set cannot disagree
NUMERIC_TYPES = frozenset(t for t, empty in IS_SET_EMPTY_VALUES.items() if empty == 0)


DATE_TYPES = {"Date", "Datetime"}


# a metric's query reads at most this many groups; one with more is refused, not loaded into memory
MAX_ROWS = 100_000


MAX_FORMULA_DEPTH = 10


def source_has_field(meta, fieldname: str) -> bool:
	if "." in fieldname:
		link, target = fieldname.split(".", 1)
		df = meta.get_field(link)
		if not df or df.fieldtype != "Link" or not df.options:
			return False
		return source_has_field(frappe.get_meta(df.options), target)
	return fieldname in meta.get_valid_columns()


def only_columns() -> bool:
	"""Whether a result is asked for its columns alone ("Save as Dataset"'s list of them, R526): the
	reads of its own values run with `LIMIT 0`. What says a column's meaning is read as for the
	values: its currencies, a path's keys, and the rows of what it reads (a Dataset read here, an
	earlier step, a DocType's rows), so a far Dataset's values alone are left unread."""
	return bool(getattr(frappe.local, "analytics_columns_only", False))


@contextlib.contextmanager
def reading_only_columns():
	was = only_columns()
	frappe.local.analytics_columns_only = True
	try:
		yield
	finally:
		frappe.local.analytics_columns_only = was


def local_dict(name) -> dict:
	"""A dict that lives as long as the request."""
	value = getattr(frappe.local, name, None)
	if value is None:
		value = {}
		setattr(frappe.local, name, value)
	return value


# the operators a filter may use, as the framework's operator map builds them (the map also holds
# arithmetic, which is not a filter)
FILTER_OPERATORS = (
	"=",
	"!=",
	"<",
	">",
	"<=",
	">=",
	"in",
	"not in",
	"like",
	"not like",
	"is",
	"between",
	"timespan",
	"descendants of (inclusive)",
)

# a record of a tree and every record under it, as the framework's filters name it
DESCENDANTS = "descendants of (inclusive)"
# the engine's own filter, never a spec's: the records of the groups a limit left out, read on the
# grouping's own term as it groups (NULL and "" apart, 0 never empty), which the framework's
# filters are not: `is not set` there is also "" (and 0 on MariaDB)
REST = "rest of"


def filter_criterion(
	field, op, value, fieldtype: str | None = None, options: str | None = None, *, names=False
) -> Criterion:
	"""A filter on a term, built by `frappe.database.operator_map`. `between` and `timespan` on a
	Datetime run to the end of their last day, as the engine reads them on a Datetime field.
	`options` is the DocType a Link term points at, which `descendants of (inclusive)` reads
	(`tree_criterion`, with `names`)."""
	op = (op or "=").lower()
	if op == REST:
		return rest_criterion(field, value)
	if op not in FILTER_OPERATORS:
		frappe.throw(_("Operator {0} is not supported").format(op))
	if op == DESCENDANTS:
		return tree_criterion(field, options, value, names=names)
	if op == "is":
		if str(value or "").lower() not in ("set", "not set"):
			frappe.throw(_("A filter with is takes set or not set, not {0}").format(value))
		# a term has no column type to read an empty value from: only NULL is not set
		return func_is(field, value, empty_value=None)
	if op in ("in", "not in"):
		value = as_list(value)
	if op == "timespan" and fieldtype == "Datetime":
		op, value = "between", get_timespan_date_range(value)
	if op == "between" and fieldtype == "Datetime":
		value = [
			convert_type_for_between_filters(value[0], set_time=datetime.time()),
			convert_type_for_between_filters(value[1], set_time=datetime.time(23, 59, 59, 999999)),
		]
	return OPERATOR_MAP[op](field, value)


def rest_criterion(term, value: dict) -> Criterion:
	"""The records whose `term` is none of `value["values"]`; with `value["null"]` the empty group
	(NULL) was shown too, so it is not in the rest."""
	values = list(value["values"])
	if value["null"]:
		return term.isnotnull() & term.notin(values) if values else term.isnotnull()
	return term.isnull() | term.notin(values) if values else term.isnull()


def is_tree(doctype: str | None) -> bool:
	"""A DocType that is a tree, or a Dataset read as one: a key and the `lft` and `rgt` its rows
	keep, as a tree DocType's table keeps them (another Frappe site's Territory)."""
	if not doctype:
		return False
	if frappe.db.exists("DocType", doctype, cache=True):
		return bool(frappe.get_meta(doctype).is_tree)
	return bool(tree_dataset_columns(doctype))


def tree_dataset_columns(name: str) -> set[str] | None:
	"""The columns of the Dataset `name` when it is read as a tree, else None."""
	if not frappe.db.exists("Dataset", name, cache=True):
		return None
	doc = frappe.get_cached_doc("Dataset", name)
	columns = {c.fieldname for c in doc.columns}
	return columns if doc.key_column and {"lft", "rgt"} <= columns else None


def holds_groups(doctype: str | None) -> bool:
	"""A tree whose records may be groups (Territory, Item Group, Account): a filter on a group holds
	the records under it. A tree with no groups, such as Employee by Reports To, is read by its record."""
	if not is_tree(doctype):
		return False
	if frappe.db.exists("DocType", doctype, cache=True):
		return frappe.get_meta(doctype).has_field("is_group")
	return "is_group" in tree_dataset_columns(doctype)


def tree_criterion(term, doctype: str | None, value, *, names=False) -> Criterion:
	"""`term` is `value` or a record under it in the tree of `doctype`: the records between the
	node's `lft` and `rgt`, as the framework's `descendants of (inclusive)` reads them, but inside
	the query. The framework's operator puts every name under the node in an `in`, which grows with
	the tree and has to be read first. A name that is no record matches nothing. `value` may be a
	list of nodes: a record under any of them. With `names`, for a query that cannot read the tree's
	table (a step's rows), the names are read here and kept in the query: never in an answer."""
	if not is_tree(doctype):
		frappe.throw(
			_(
				"{0} is not a tree: a group and the records under it are read on a Link to a tree, such as Territory"
			).format(_(doctype) if doctype else _("The field")),
			title=_("Invalid Filter"),
		)
	if not frappe.db.exists("DocType", doctype, cache=True):
		from frappe.analytics.datasets import tree_keys

		# a Dataset's tree is read from its rows the user reads
		return term.isin(tree_keys(doctype, value) or [""])
	under = tree_names(doctype, value)
	if names:
		return term.isin(under.run(pluck=True) or [""])
	return term.isin(under)


def tree_names(doctype: str, value):
	"""A query of the names of `value` and of every record under it in the tree of `doctype` (under
	any of them, for a list), by the tree's `lft` and `rgt`. Its table is aliased `_tree`."""
	tree = frappe.qb.DocType(doctype).as_("_tree")
	node = frappe.qb.DocType(doctype).as_("_node")
	return (
		frappe.qb.from_(tree)
		.join(node)
		.on((tree.lft >= node.lft) & (tree.rgt <= node.rgt))
		.where(node.name.isin(value) if isinstance(value, list | tuple) else node.name == value)
		.select(tree.name)
	)


def as_list(value):
	if isinstance(value, str):
		return [v.strip() for v in value.split(",") if v.strip()]
	return list(value)


def as_json_value(v):
	if isinstance(v, datetime.datetime | datetime.date):
		return v.isoformat()
	if isinstance(v, Decimal):
		return float(v)
	if isinstance(v, datetime.timedelta):
		return str(v)
	return v


def column_of(meta, fieldname) -> dict:
	df = meta.get_field(fieldname)
	if df:
		return {
			"name": fieldname,
			"label": _(df.label or fieldname),
			"fieldtype": df.fieldtype,
			"options": df.options if df.fieldtype in ("Link", "Select", "Dynamic Link") else None,
		}
	standard = {"creation": "Datetime", "modified": "Datetime", "docstatus": "Int", "owner": "Link"}
	return {
		"name": fieldname,
		"label": _(meta.get_label(fieldname)),
		"fieldtype": standard.get(fieldname, "Data"),
		"options": "User" if fieldname == "owner" else None,
	}


def currency_path(meta, fieldname: str | None, parent_meta=None) -> str | None:
	"""Where the currency of a Currency field's values is read, as the framework's formatter reads it
	(`frappe.model.meta.get_field_currency`): `link.currency_field` for options
	`DocType:link:currency_field`, else the field its options name. On a child row that has no such
	field, the parent's, as Desk's grid reads it from the form (`parent_meta`, the parent's meta, for
	a Link). None when the options say nothing."""
	df = meta.get_field(fieldname) if fieldname and "." not in fieldname else None
	if not df or df.fieldtype != "Currency" or not df.options:
		return None
	parts = df.options.split(":")
	if len(parts) == 3:
		link = meta.get_field(parts[1])
		if link and link.fieldtype == "Link":
			return f"{parts[1]}.{parts[2]}"
		link = parent_meta.get_field(parts[1]) if meta.istable and parent_meta else None
		return f"parent.{parts[1]}.{parts[2]}" if link and link.fieldtype == "Link" else None
	if len(parts) != 1:
		return None
	if meta.has_field(df.options):
		return df.options
	if meta.istable:
		return f"parent.{df.options}"
	return None


# the spec's intervals, as the framework's date helpers name them
DESK_INTERVALS = {
	"day": "Daily",
	"week": "Weekly",
	"month": "Monthly",
	"quarter": "Quarterly",
	"year": "Yearly",
}


# 38 digits is the widest decimal DuckDB holds, which reads a step's rows
AVG_TYPE = "DECIMAL(38, 9)"


def aggregate_term(aggregate: str, term):
	"""A metric's aggregate of a term, as pypika builds it."""
	if aggregate == "count_distinct":
		return fn.Count(term).distinct()
	if aggregate == "count":
		return fn.Count(term if term is not None else "*")
	if aggregate == "avg":
		# MariaDB gives an average of integers to 4 places; of a decimal, to its scale + 4
		return fn.Avg(fn.Cast(term, AVG_TYPE))
	return {"sum": fn.Sum, "min": fn.Min, "max": fn.Max}[aggregate](term)


# the database a rows term is written for, by the dialect pypika gives each term of a query: a
# query with none is DuckDB's (a step's or a Dataset's rows here), MySQL's is MariaDB's
MARIADB, POSTGRES, DUCKDB = "mariadb", "postgres", "duckdb"


def written_for(kwargs: dict) -> str:
	"""The database a term's SQL is for, as `get_sql` is called (`frappe.analytics.pushed`)."""
	dialect = kwargs.get("dialect")
	if dialect == Dialects.MYSQL:
		return MARIADB
	if dialect == Dialects.POSTGRESQL:
		return POSTGRES
	return DUCKDB


class RowsTerm(Term):
	"""A term written per database (`written_for`): `sql(kwargs, *args)` gives its SQL from its
	arguments' own."""

	def __init__(self, *args, alias=None):
		super().__init__(alias=alias)
		self.args = args

	def get_sql(self, with_alias=False, **kwargs):
		args = [a.get_sql(with_alias=False, **kwargs) for a in self.args]
		sql = self.sql(written_for(kwargs), *args)
		return format_alias_sql(sql, self.alias, **kwargs) if with_alias and self.alias else sql

	def sql(self, db: str, *args) -> str:
		raise NotImplementedError


class AsText(RowsTerm):
	"""A value as text: MariaDB casts to CHAR, not VARCHAR."""

	def sql(self, db, value):
		return f"CAST({value} AS {'CHAR' if db == MARIADB else 'VARCHAR'})"


class Fraction(RowsTerm):
	"""A number to divide in floating point: MariaDB's `x * 1.0` keeps 5 decimals of a quotient."""

	def sql(self, db, value):
		return f"CAST({value} AS DOUBLE)" if db == MARIADB else f"(({value})*1.0)"


class Position(RowsTerm):
	"""Where `needle` first is in `text`, from 1; 0 when it is not."""

	def sql(self, db, text, needle):
		return f"{'INSTR' if db == MARIADB else 'strpos'}({text}, {needle})"


def like_text(text: str) -> str:
	"""`text` inside a LIKE pattern, matched as itself: its backslashes, `%` and `_` escaped with
	the backslash MariaDB and Postgres use by default, and the framework's `like` names on SQLite
	(`query_builder.terms.LikeCriterion`)."""
	return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def singular(text: str) -> str:
	"""A search's words with its last one's plural ending dropped, so a LIKE on them finds the
	singular name and the plural alike ("orders" finds Order Value and Sales Orders, "entries"
	Journal Entry, "taxes" Tax), as the island's pickers find a plural typed (option_list.js
	`singulars`, critic 5 C-9). The stem is the shortest of the singulars it tries, so one LIKE
	holds them all."""
	words = text.rsplit(" ", 1)
	last = words[-1]
	lower = last.lower()
	if len(last) < 4 or not lower.endswith("s") or lower.endswith("ss"):
		return text
	cut = 3 if lower.endswith("ies") else 2 if lower.endswith("es") else 1
	return " ".join([*words[:-1], last[:-cut]])


def stem(text: str) -> str | None:
	"""A search's words with its last one's final "e" dropped, tried only when the words as typed
	find nothing, as the island's pickers do (option_list.js `stems`): "quote" finds Quotation, and
	"state" does not find Status where Statement holds it (critic 6 #43). None for a word under five
	letters or one that has no such "e"."""
	words = text.rsplit(" ", 1)
	last = words[-1]
	lower = last.lower()
	if len(last) < 5 or not lower.endswith("e") or lower.endswith("ee"):
		return None
	return " ".join([*words[:-1], last[:-1]])


def search_likes(text: str) -> list[str]:
	"""The LIKE patterns a search tries in turn, the next only when the one before finds nothing:
	the words (a plural as its singular), then their stem."""
	likes = [f"%{like_text(singular(text))}%"]
	if other := stem(text):
		likes.append(f"%{like_text(other)}%")
	return likes


def range_case(term, ranges):
	"""The label of the first range `term`'s value falls in (both ends included). A value in none
	says where it is (`outside_ranges`); only no value is NULL, "Not Set" (critic 5 C-4)."""
	case = Case()
	for r in ranges:
		conditions = []
		if r.start is not None:
			conditions.append(term >= r.start)
		if r.end is not None:
			conditions.append(term <= r.end)
		case = case.when(Criterion.all(conditions), r.label)
	below, above, between = outside_ranges(ranges)
	if below:
		case = case.when(term < below[0], below[1])
	if above:
		case = case.when(term > above[0], above[1])
	return case.when(term.notnull(), between)


def outside_ranges(ranges) -> tuple[tuple[float, str] | None, tuple[float, str] | None, str]:
	"""The groups of a value in none of `ranges`: below them all ("Below 0", when every range has a
	start), above them all ("Above 5,00,000", when every range has an end), and between two."""
	starts, ends = [r.start for r in ranges], [r.end for r in ranges]
	taken = {r.label for r in ranges}

	def own(label):
		# never a person's own range's label, whose rows it would join
		return label if label not in taken else _("{0} (outside the ranges)").format(label)

	below = above = None
	if None not in starts:
		least = min(starts)
		below = (least, own(_("Below {0}").format(range_number(least))))
	if None not in ends:
		most = max(ends)
		above = (most, own(_("Above {0}").format(range_number(most))))
	return below, above, own(_("In no range"))


def range_number(value) -> str:
	"""A range's end as the site writes a number, with its own decimals: "2,00,000", "0.125"."""
	decimals = max(0, -Decimal(str(value)).normalize().as_tuple().exponent)
	return fmt_money(value, precision=decimals)
