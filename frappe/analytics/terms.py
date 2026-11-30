# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The words every layer of the engine shares: the aggregates in SQL, a filter as a criterion built
by the framework's operator map, a value as JSON, a DocType field as a result column. It imports
no other module of `frappe.analytics`; the spec's own words are in `spec`."""

import datetime
from decimal import Decimal

from pypika.terms import Case, Criterion

import frappe
from frappe import _
from frappe.database.operator_map import OPERATOR_MAP, func_is
from frappe.database.query import IS_SET_EMPTY_VALUES
from frappe.utils import add_days, get_datetime, getdate
from frappe.utils.data import convert_type_for_between_filters, get_timespan_date_range
from frappe.utils.dateutils import get_period_beginning, get_period_ending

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


MAX_FORMULA_DEPTH = 10


def source_has_field(meta, fieldname: str) -> bool:
	if "." in fieldname:
		link, target = fieldname.split(".", 1)
		df = meta.get_field(link)
		if not df or df.fieldtype != "Link" or not df.options:
			return False
		return source_has_field(frappe.get_meta(df.options), target)
	return fieldname in meta.get_valid_columns()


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


def filter_criterion(
	field, op, value, fieldtype: str | None = None, options: str | None = None, *, names=False
) -> Criterion:
	"""A filter on a term, built by `frappe.database.operator_map`. `between` and `timespan` on a
	Datetime run to the end of their last day, as the engine reads them on a Datetime field.
	`options` is the DocType a Link term points at, which `descendants of (inclusive)` reads
	(`tree_criterion`, with `names`)."""
	op = (op or "=").lower()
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


def is_tree(doctype: str | None) -> bool:
	return bool(
		doctype and frappe.db.exists("DocType", doctype, cache=True) and frappe.get_meta(doctype).is_tree
	)


def holds_groups(doctype: str | None) -> bool:
	"""A tree whose records may be groups (Territory, Item Group, Account): a filter on a group holds
	the records under it. A tree with no groups, such as Employee by Reports To, is read by its record."""
	return is_tree(doctype) and frappe.get_meta(doctype).has_field("is_group")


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
	tree = frappe.qb.DocType(doctype).as_("_tree")
	node = frappe.qb.DocType(doctype).as_("_node")
	under = (
		frappe.qb.from_(tree)
		.join(node)
		.on((tree.lft >= node.lft) & (tree.rgt <= node.rgt))
		.where(node.name.isin(value) if isinstance(value, list | tuple) else node.name == value)
		.select(tree.name)
	)
	if names:
		return term.isin(under.run(pluck=True) or [""])
	return term.isin(under)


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


def period_span(interval: str, value):
	"""The first and last moment of the period a date or datetime falls in: days for a day or
	longer, as `DateTrunc` starts them (a week on System Settings' first day), datetimes for an hour."""
	if interval == "hour":
		start = get_datetime(value).replace(minute=0, second=0, microsecond=0)
		return start, start + datetime.timedelta(hours=1) - datetime.timedelta(microseconds=1)
	start = getdate(get_period_beginning(getdate(value), DESK_INTERVALS[interval]))
	if interval == "week":
		return start, add_days(start, 6)
	return start, getdate(get_period_ending(start, DESK_INTERVALS[interval]))


def like_text(text: str) -> str:
	"""`text` inside a LIKE pattern, matched as itself: its backslashes, `%` and `_` escaped with
	the backslash MariaDB and Postgres use by default, and the framework's `like` names on SQLite
	(`query_builder.terms.LikeCriterion`)."""
	return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def range_case(term, ranges):
	"""The label of the first range `term`'s value falls in (both ends included), else NULL."""
	case = Case()
	for r in ranges:
		conditions = []
		if r.start is not None:
			conditions.append(term >= r.start)
		if r.end is not None:
			conditions.append(term <= r.end)
		case = case.when(Criterion.all(conditions), r.label)
	return case
