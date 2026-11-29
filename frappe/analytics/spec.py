# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The query spec: the JSON a Chart and a Metric store and the screens post, as typed objects.

This is the only module that reads or writes that JSON. `parse` turns it into frozen dataclasses,
refusing a key or a value it does not know with a message that names it; `dump` writes the
canonical JSON back. It reads no database: whether a DocType, a field, a step's column or a saved
Metric exists is checked where the spec runs (`frappe.analytics.engine.check`).

A spec carries `version`. A spec of an older version is upgraded through `UPGRADES` before it is
parsed; one of a newer version is refused.
"""

import ast
import json
import math
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, NamedTuple

import frappe
from frappe import _

CURRENT_VERSION = 1

# version n -> a function that turns a spec of version n into one of version n + 1
UPGRADES: dict[int, Callable[[dict], dict]] = {}

AGGREGATES = ("count", "count_distinct", "sum", "avg", "min", "max")
# no rows means 0 for these; for the others no rows means no value
ZERO_WHEN_EMPTY = frozenset({"count", "count_distinct", "sum"})
# the Metric DocType's Select shows Desk's words; they mean these
DOCTYPE_AGGREGATES = {
	"Count": "count",
	"Count Distinct": "count_distinct",
	"Sum": "sum",
	"Average": "avg",
	"Min": "min",
	"Max": "max",
}
FORMATS = ("number", "currency", "percent")
DOCTYPE_FORMATS = {"Number": "number", "Currency": "currency", "Percent": "percent"}
SHOW_AS = ("change", "percent_change", "running_total", "share_of_total")
# a change compares each period with the one before
NEEDS_TIME = frozenset({"change", "percent_change"})
UNITS = ("day", "week", "month", "quarter", "year")
CALENDAR = ("current", "previous")
ORDERS = ("asc", "desc")
GOOD_DIRECTIONS = ("Higher", "Lower")
# the operators `frappe.database.operator_map` builds a filter with
OPERATORS = (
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
)
# the timespans `frappe.utils.data.get_timespan_date_range` reads
TIMESPANS = (
	"today",
	"yesterday",
	"tomorrow",
	"this week",
	"this month",
	"this quarter",
	"this year",
	"last week",
	"last month",
	"last quarter",
	"last 6 months",
	"last year",
	"last 7 days",
	"last 14 days",
	"last 30 days",
	"last 90 days",
	"next week",
	"next month",
	"next quarter",
	"next 6 months",
	"next year",
	"next 7 days",
	"next 14 days",
	"next 30 days",
)

KEY = re.compile(r"[a-z][a-z0-9_]{0,63}")
PATH = re.compile(r"[A-Za-z0-9_]+(\.[A-Za-z0-9_]+){0,6}")
FORMULA_REF = re.compile(r"\{([^{}]+)\}")
# the time axis's column in a result
PERIOD = "period"
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

MAX_METRICS = 20
MAX_GROUPS = 5
MAX_RANGES = 20
MAX_ORDERS = 5
MAX_LIMIT = 100_000
MAX_STEP_DEPTH = 3
MAX_STEP_NAME = 140


class SpecError(frappe.ValidationError):
	"""A spec that is not one of this version's shapes."""


def refuse(message: str):
	frappe.throw(message, SpecError, title=_("Invalid query"))


# the objects


class Filter(NamedTuple):
	"""`[field, operator, value]`; a tuple, so it goes to `frappe.qb.get_query` as it is."""

	field: str
	operator: str
	value: Any

	def as_list(self) -> list:
		return [self.field, self.operator, self.value]


@dataclass(frozen=True, slots=True)
class Range:
	"""One range of a group in ranges: both ends included, either may be open."""

	label: str
	start: float | None = None
	end: float | None = None


@dataclass(frozen=True, slots=True)
class FieldGroup:
	field: str

	@property
	def key(self) -> str:
		return self.field


@dataclass(frozen=True, slots=True)
class RangeGroup:
	field: str
	ranges: tuple[Range, ...]
	key: str
	label: str | None = None


Group = FieldGroup | RangeGroup


@dataclass(frozen=True, slots=True)
class DateRange:
	start: str | None = None
	end: str | None = None


@dataclass(frozen=True, slots=True)
class RollingRange:
	"""The `last` units up to today."""

	last: int
	unit: str


@dataclass(frozen=True, slots=True)
class CalendarRange:
	"""This (`current`) or the previous calendar period."""

	calendar: str
	unit: str


TimeRange = DateRange | RollingRange | CalendarRange


@dataclass(frozen=True, slots=True)
class Time:
	interval: str | None = None
	range: TimeRange | None = None


@dataclass(frozen=True, slots=True)
class Related:
	"""A value of each row from the records of another DocType that point at it through a Link."""

	key: str
	doctype: str
	link_field: str
	aggregate: str
	label: str | None = None
	field: str | None = None
	filters: tuple[Filter, ...] = ()
	via: str | None = None
	parent_doctype: str | None = None


@dataclass(frozen=True, slots=True)
class Order:
	by: str
	order: str = "asc"


@dataclass(frozen=True, slots=True)
class SavedMetric:
	"""A Metric document, by its name."""

	metric: str
	key: str
	label: str | None = None
	show_as: str | None = None


@dataclass(frozen=True, slots=True)
class AggregateMetric:
	"""An aggregate of a DocType's rows (`doctype`) or of an earlier step's rows (`step`)."""

	key: str
	label: str
	aggregate: str
	doctype: str | None = None
	step: str | None = None
	parent_doctype: str | None = None
	field: str | None = None
	filters: tuple[Filter, ...] = ()
	date_field: str | None = None
	format: str = "number"
	precision: int | None = None
	show_as: str | None = None
	# a saved Metric's own: which way a change reads as good
	good_direction: str | None = None
	# the Metric document this was read from
	name: str | None = None


@dataclass(frozen=True, slots=True)
class FormulaMetric:
	"""Arithmetic over other metrics, named by `{key}`: the formula's own `parts`, else the spec's
	metrics."""

	key: str
	label: str
	formula: str
	parts: tuple[SavedMetric | AggregateMetric, ...] = ()
	format: str = "number"
	precision: int | None = None
	show_as: str | None = None
	good_direction: str | None = None
	name: str | None = None


Metric = SavedMetric | AggregateMetric | FormulaMetric


@dataclass(frozen=True, slots=True)
class Spec:
	metrics: tuple[Metric, ...]
	group_by: tuple[Group, ...] = ()
	time: Time | None = None
	filters: tuple[Filter, ...] = ()
	related: tuple[Related, ...] = ()
	order_by: tuple[Order, ...] = ()
	limit: int | None = None
	steps: dict[str, "Spec"] = field(default_factory=dict)
	version: int = CURRENT_VERSION

	@property
	def interval(self) -> str | None:
		return self.time.interval if self.time else None

	@property
	def range(self) -> TimeRange | None:
		return self.time.range if self.time else None

	def related_by_key(self) -> dict[str, Related]:
		return {r.key: r for r in self.related}

	def range_groups(self) -> dict[str, RangeGroup]:
		return {g.key: g for g in self.group_by if isinstance(g, RangeGroup)}


@dataclass(frozen=True, slots=True)
class Source:
	doctype: str | None = None
	parent_doctype: str | None = None
	step: str | None = None


@dataclass(frozen=True, slots=True)
class Rows:
	"""The rows of a source, as Explore's table reads them."""

	source: Source
	columns: tuple[str, ...] = ()
	filters: tuple[Filter, ...] = ()
	related: tuple[Related, ...] = ()
	order_by: tuple[Order, ...] = ()
	steps: dict[str, Spec] = field(default_factory=dict)

	def related_by_key(self) -> dict[str, Related]:
		return {r.key: r for r in self.related}


# reading


class _Reader:
	"""Reads one JSON value, saying where it is in every refusal: `metrics[1].field`."""

	def __init__(self, value, where: str):
		self.value = value
		self.where = where

	def at(self, part) -> str:
		if isinstance(part, int):
			return f"{self.where}[{part}]"
		return f"{self.where}.{part}" if self.where else part

	def object(self, keys: tuple[str, ...], what: str) -> dict:
		if not isinstance(self.value, dict):
			refuse(_("{0} must be an object").format(self.where or what))
		for k in self.value:
			if k not in keys:
				refuse(
					_("{0} is not a key of {1}. Use one of: {2}").format(
						frappe.bold(self.at(k)), what, ", ".join(keys)
					)
				)
		return self.value


def _list(value, where: str, most: int | None = None, least: int = 0) -> list:
	if value is None:
		value = []
	if not isinstance(value, list):
		refuse(_("{0} must be a list").format(where))
	if len(value) < least:
		refuse(_("{0} needs at least {1}").format(where, least))
	if most is not None and len(value) > most:
		refuse(_("{0} takes at most {1}").format(where, most))
	return value


def _text(value, where: str, required=True, most: int = 140) -> str | None:
	if value is None and not required:
		return None
	if not isinstance(value, str) or not value.strip():
		refuse(_("{0} must be a text").format(where))
	if len(value) > most:
		refuse(_("{0} is longer than {1} characters").format(where, most))
	return value


def _choice(value, choices: tuple, where: str, required=True):
	if value is None and not required:
		return None
	if value not in choices:
		refuse(
			_("{0} is not a value of {1}. Use one of: {2}").format(
				frappe.bold(repr(value)), where, ", ".join(choices)
			)
		)
	return value


def _int(value, where: str, least: int, most: int, required=True) -> int | None:
	if value is None and not required:
		return None
	if not isinstance(value, int) or isinstance(value, bool) or not least <= value <= most:
		refuse(_("{0} must be a whole number from {1} to {2}").format(where, least, most))
	return value


def _number(value, where: str) -> float | None:
	if value is None:
		return None
	if not isinstance(value, int | float) or isinstance(value, bool) or not math.isfinite(value):
		refuse(_("{0} must be a number").format(where))
	return value


def _path(value, where: str, required=True) -> str | None:
	if value is None and not required:
		return None
	if not isinstance(value, str) or not PATH.fullmatch(value):
		refuse(_("{0} must be a field name or a path of Link fields: {1}").format(where, repr(value)))
	return value


def _key(value, where: str) -> str:
	if not isinstance(value, str) or not KEY.fullmatch(value):
		refuse(
			_("{0} must be lower-case letters, digits and _, starting with a letter: {1}").format(
				where, repr(value)
			)
		)
	return value


def key_of(text: str) -> str:
	"""A key made from a label or a name: "Net Sales" is `net_sales`."""
	key = re.sub(r"[^a-z0-9]+", "_", str(text or "").lower()).strip("_")[:64]
	if not key:
		return "value"
	return key if KEY.fullmatch(key) else f"v_{key}"[:64]


def _scalar(value, where: str):
	if value is not None and not isinstance(value, str | int | float | bool):
		refuse(_("{0} must be a text, a number or empty").format(where))
	return value


def parse_filter(value, where: str) -> Filter:
	if not isinstance(value, list) or len(value) != 3:
		refuse(_("{0} must be [field, operator, value]: {1}").format(where, frappe.as_json(value)))
	fieldname = _path(value[0], f"{where}[0]")
	op = value[1].lower() if isinstance(value[1], str) else value[1]
	_choice(op, OPERATORS, f"{where}[1]")
	v = value[2]
	if op in ("in", "not in"):
		v = [_scalar(x, f"{where}[2]") for x in _list(v, f"{where}[2]", least=1)]
	elif op == "between":
		v = [_scalar(x, f"{where}[2]") for x in _list(v, f"{where}[2]", most=2, least=2)]
	elif op == "is":
		_choice(v, ("set", "not set"), f"{where}[2]")
	elif op == "timespan":
		_choice(v, TIMESPANS, f"{where}[2]")
	elif op in ("like", "not like"):
		_text(v, f"{where}[2]")
	else:
		_scalar(v, f"{where}[2]")
	return Filter(fieldname, op, v)


def parse_filters(value, where: str = "filters") -> tuple[Filter, ...]:
	return tuple(parse_filter(f, f"{where}[{i}]") for i, f in enumerate(_list(value, where)))


def _is_date(value) -> bool:
	if not isinstance(value, str) or not DATE.fullmatch(value):
		return False
	try:
		date.fromisoformat(value)
	except ValueError:
		return False
	return True


def parse_range(value, where: str = "time.range") -> TimeRange:
	if isinstance(value, dict) and "last" in value:
		r = _Reader(value, where).object(("last", "unit"), "a rolling range")
		return RollingRange(
			_int(r.get("last"), f"{where}.last", 1, 1000), _choice(r.get("unit"), UNITS, f"{where}.unit")
		)
	if isinstance(value, dict) and "calendar" in value:
		r = _Reader(value, where).object(("calendar", "unit"), "a calendar range")
		return CalendarRange(
			_choice(r.get("calendar"), CALENDAR, f"{where}.calendar"),
			_choice(r.get("unit"), UNITS, f"{where}.unit"),
		)
	r = _Reader(value, where).object(("from", "to"), "a range")
	ends = []
	for end in ("from", "to"):
		v = r.get(end)
		if v is not None and not _is_date(v):
			refuse(_("{0} must be a date as YYYY-MM-DD: {1}").format(f"{where}.{end}", repr(v)))
		ends.append(v)
	if not any(ends):
		refuse(_("{0} needs from, to or both").format(where))
	if all(ends) and ends[0] > ends[1]:
		refuse(_("{0} ends before it starts").format(where))
	return DateRange(*ends)


def _time(value, where="time") -> Time:
	r = _Reader(value, where).object(("interval", "range"), "time")
	interval = _choice(r.get("interval"), UNITS, f"{where}.interval", required=False)
	time_range = parse_range(r["range"], f"{where}.range") if r.get("range") is not None else None
	if not interval and not time_range:
		refuse(_("{0} needs an interval, a range or both").format(where))
	return Time(interval, time_range)


def _group(value, where: str) -> Group:
	if isinstance(value, str):
		return FieldGroup(_path(value, where))
	r = _Reader(value, where).object(("field", "ranges", "key", "label"), "a group in ranges")
	fieldname = _path(r.get("field"), f"{where}.field")
	ranges = []
	for i, item in enumerate(_list(r.get("ranges"), f"{where}.ranges", MAX_RANGES, least=1)):
		at = f"{where}.ranges[{i}]"
		x = _Reader(item, at).object(("label", "from", "to"), "a range")
		start, end = _number(x.get("from"), f"{at}.from"), _number(x.get("to"), f"{at}.to")
		if start is None and end is None:
			refuse(_("{0} needs from, to or both").format(at))
		if start is not None and end is not None and start > end:
			refuse(_("{0} ends before it starts").format(at))
		ranges.append(Range(_text(x.get("label"), f"{at}.label"), start, end))
	labels = [r.label for r in ranges]
	if len(set(labels)) != len(labels):
		refuse(_("{0} has two ranges of one label").format(f"{where}.ranges"))
	key = _key(r["key"], f"{where}.key") if r.get("key") is not None else key_of(f"{fieldname}_range")
	return RangeGroup(fieldname, tuple(ranges), key, _text(r.get("label"), f"{where}.label", required=False))


def _related(value, where: str) -> Related:
	r = _Reader(value, where).object(
		("key", "label", "doctype", "link_field", "aggregate", "field", "filters", "via", "parent_doctype"),
		"a related value",
	)
	aggregate = _choice(r.get("aggregate"), AGGREGATES, f"{where}.aggregate")
	fieldname = _path(r.get("field"), f"{where}.field", required=aggregate != "count")
	if fieldname and "." in fieldname:
		refuse(_("{0} must be a field of the related DocType itself").format(f"{where}.field"))
	link_field = _path(r.get("link_field"), f"{where}.link_field")
	if "." in link_field:
		refuse(_("{0} must be a field of the related DocType itself").format(f"{where}.link_field"))
	return Related(
		key=_key(r.get("key"), f"{where}.key"),
		doctype=_text(r.get("doctype"), f"{where}.doctype"),
		link_field=link_field,
		aggregate=aggregate,
		label=_text(r.get("label"), f"{where}.label", required=False),
		field=fieldname if aggregate != "count" else None,
		filters=parse_filters(r.get("filters"), f"{where}.filters"),
		via=_path(r.get("via"), f"{where}.via", required=False),
		parent_doctype=_text(r.get("parent_doctype"), f"{where}.parent_doctype", required=False),
	)


def _order(value, where: str) -> Order:
	r = _Reader(value, where).object(("by", "order"), "an order")
	if not isinstance(r.get("by"), str) or not r["by"]:
		refuse(_("{0} must name a column").format(f"{where}.by"))
	return Order(r["by"], _choice(r.get("order", "asc"), ORDERS, f"{where}.order"))


SHARED_METRIC_KEYS = ("key", "label", "show_as")
AGGREGATE_KEYS = (
	*SHARED_METRIC_KEYS,
	"doctype",
	"step",
	"parent_doctype",
	"aggregate",
	"field",
	"filters",
	"date_field",
	"format",
	"precision",
)
FORMULA_KEYS = (*SHARED_METRIC_KEYS, "formula", "parts", "format", "precision")


def _metric(value, where: str, part=False) -> Metric:
	if isinstance(value, str):
		refuse(
			_('{0} must be an object; a saved Metric is {{"metric": {1}}}').format(
				where, frappe.as_json(value)
			)
		)
	if not isinstance(value, dict):
		refuse(_("{0} must be an object").format(where))
	show_as = _choice(value.get("show_as"), SHOW_AS, f"{where}.show_as", required=False)
	if part and show_as:
		refuse(_("{0}: a part of a formula has no show_as; give it to the formula").format(where))
	label = _text(value.get("label"), f"{where}.label", required=False)
	if label and ("{" in label or "}" in label):
		refuse(_("{0} cannot hold braces").format(f"{where}.label"))

	def key(default):
		if value.get("key") is not None:
			return _key(value["key"], f"{where}.key")
		return key_of(default)

	if "metric" in value:
		_Reader(value, where).object(("metric", *SHARED_METRIC_KEYS), "a saved metric")
		name = _text(value.get("metric"), f"{where}.metric")
		return SavedMetric(name, key(label or name), label, show_as)

	if "formula" in value:
		if part:
			refuse(_("{0}: a part of a formula cannot be a formula").format(where))
		r = _Reader(value, where).object(FORMULA_KEYS, "a formula")
		formula = _text(r.get("formula"), f"{where}.formula", most=1000)
		parse_formula(formula)
		parts = tuple(
			_metric(p, f"{where}.parts[{i}]", part=True)
			for i, p in enumerate(_list(r.get("parts"), f"{where}.parts", 10))
		)
		if not label and value.get("key") is None:
			refuse(_("{0} needs a key or a label").format(where))
		k = key(label)
		return FormulaMetric(
			key=k,
			label=label or k,
			formula=formula,
			parts=parts,
			format=_choice(r.get("format", "number"), FORMATS, f"{where}.format"),
			precision=_int(r.get("precision"), f"{where}.precision", 0, 9, required=False),
			show_as=show_as,
		)

	r = _Reader(value, where).object(AGGREGATE_KEYS, "a metric")
	aggregate = _choice(r.get("aggregate"), AGGREGATES, f"{where}.aggregate")
	doctype = _text(r.get("doctype"), f"{where}.doctype", required=False)
	step = _text(r.get("step"), f"{where}.step", required=False, most=MAX_STEP_NAME)
	if bool(doctype) == bool(step):
		refuse(_("{0} needs one of doctype and step").format(where))
	if step and r.get("parent_doctype"):
		refuse(_("{0}: a step has no parent_doctype").format(where))
	if not label and value.get("key") is None:
		refuse(_("{0} needs a key or a label").format(where))
	k = key(label)
	return AggregateMetric(
		key=k,
		label=label or k,
		aggregate=aggregate,
		doctype=doctype,
		step=step,
		parent_doctype=_text(r.get("parent_doctype"), f"{where}.parent_doctype", required=False),
		field=_path(r.get("field"), f"{where}.field", required=aggregate != "count"),
		filters=parse_filters(r.get("filters"), f"{where}.filters"),
		date_field=_path(r.get("date_field"), f"{where}.date_field", required=False),
		format=_choice(r.get("format", "number"), FORMATS, f"{where}.format"),
		precision=_int(r.get("precision"), f"{where}.precision", 0, 9, required=False),
		show_as=show_as,
	)


SPEC_KEYS = ("version", "metrics", "group_by", "time", "filters", "related", "order_by", "limit", "steps")
# the keys of the format before version 1, refused by name
OLD_KEYS = {
	"time_interval": "time.interval",
	"timespan": "time.range",
	"datasets": "steps",
	"calculated_fields": _("a group in ranges, or related"),
	"compare_to_date": _("a request option"),
	"parent_doctype": _("a metric's parent_doctype"),
	"keep": None,
}


def _spec(value, where: str, in_step: bool, step_name: str | None = None) -> Spec:
	if not isinstance(value, dict):
		refuse(_("{0} must be an object").format(where or _("A query")))
	for old, new in OLD_KEYS.items():
		if old in value:
			refuse(
				_("{0} is not a key of this version: use {1}").format(frappe.bold(old), new)
				if new
				else _("{0} is not a key of this version").format(frappe.bold(old))
			)
	keys = tuple(k for k in SPEC_KEYS if not (in_step and k in ("steps", "version")))
	r = _Reader(value, where).object(keys, "a query")
	at = (lambda k: f"{where}.{k}") if where else (lambda k: k)
	if not r.get("metrics"):
		# what every screen shows when a part of a query went: say it as the panel says it
		refuse(_("{0} has no value to show: add one, such as Count").format(step_name or _("The query")))
	metrics = tuple(
		_metric(m, f"{at('metrics')}[{i}]")
		for i, m in enumerate(_list(r.get("metrics"), at("metrics"), MAX_METRICS, least=1))
	)
	group_by = tuple(
		_group(g, f"{at('group_by')}[{i}]")
		for i, g in enumerate(_list(r.get("group_by"), at("group_by"), MAX_GROUPS))
	)
	related = tuple(
		_related(x, f"{at('related')}[{i}]") for i, x in enumerate(_list(r.get("related"), at("related"), 10))
	)
	order_by = tuple(
		_order(o, f"{at('order_by')}[{i}]")
		for i, o in enumerate(_list(r.get("order_by"), at("order_by"), MAX_ORDERS))
	)
	spec = Spec(
		metrics=metrics,
		group_by=group_by,
		time=_time(r["time"], at("time")) if r.get("time") is not None else None,
		filters=parse_filters(r.get("filters"), at("filters")),
		related=related,
		order_by=order_by,
		limit=_int(r.get("limit"), at("limit"), 1, MAX_LIMIT, required=False),
	)
	_check_names(spec, where)
	return spec


def _check_names(spec: Spec, where: str):
	"""The keys of the spec's metrics, parts, groups and related values are unique, a formula names
	only keys it can reach, and a sort names a column."""
	keys = {}

	def claim(key, at):
		if key in keys:
			refuse(_("{0}: the key {1} is used twice").format(where or _("The query"), frappe.bold(key)))
		keys[key] = at

	for m in spec.metrics:
		claim(m.key, "metric")
		for p in getattr(m, "parts", ()):
			claim(p.key, "part")
	for r in spec.related:
		claim(r.key, "related")
	groups = set()
	for g in spec.group_by:
		if g.key in groups:
			refuse(_("{0} is grouped by twice").format(frappe.bold(g.key)))
		groups.add(g.key)
		# a result column is named by its key: a group's and a metric's cannot be one; a group by a
		# related value is that value's column
		if keys.get(g.key) != "related":
			claim(g.key, "group")
	if spec.interval and PERIOD not in groups:
		claim(PERIOD, "time")
	metric_keys = {m.key for m in spec.metrics}
	for m in spec.metrics:
		if isinstance(m, FormulaMetric):
			reachable = {p.key for p in m.parts} | metric_keys
			for ref in FORMULA_REF.findall(m.formula):
				if ref == m.key:
					refuse(_("Formula {0} names itself").format(frappe.bold(m.label)))
				if ref not in reachable:
					refuse(
						_("Formula {0} names {1}, which is not a key of its parts or of the query").format(
							frappe.bold(m.label), frappe.bold(ref)
						)
					)
		if m.show_as in NEEDS_TIME and not spec.interval:
			refuse(_("{0} compares each period with the one before: give time.interval").format(m.key))
	_check_formula_cycles(spec)
	columns = metric_keys | groups | ({PERIOD} if spec.interval else set())
	for o in spec.order_by:
		if o.by not in columns:
			refuse(
				_(
					"The sort is on {0}, which is not a column of the result: sort by a value or a group"
				).format(frappe.bold(o.by))
			)


def _check_formula_cycles(spec: Spec):
	"""No formula reaches itself through the spec's other formulas: `{a}` is `{b} + 1`, `{b}` is
	`{a} + 1`."""
	formulas = {m.key: m for m in spec.metrics if isinstance(m, FormulaMetric)}
	done = set()

	def visit(key, trail):
		if key in trail:
			refuse(
				_("Formula {0} names itself through {1}").format(
					frappe.bold(formulas[key].label), ", ".join(trail[trail.index(key) + 1 :]) or key
				)
			)
		if key in done:
			return
		parts = {p.key for p in formulas[key].parts}
		for ref in FORMULA_REF.findall(formulas[key].formula):
			if ref in formulas and ref not in parts:
				visit(ref, (*trail, key))
		done.add(key)

	for key in formulas:
		visit(key, ())


def _steps(value, where="steps") -> dict[str, Spec]:
	if value is None:
		return {}
	if not isinstance(value, dict):
		refuse(_("{0} must be an object of a step's name to its query").format(where))
	out = {}
	for name, step in value.items():
		_text(name, f"{where} name", most=MAX_STEP_NAME)
		out[name] = _spec(
			step,
			f"{where}[{frappe.as_json(name)}]",
			in_step=True,
			step_name=_("The step {0}").format(frappe.bold(name)),
		)
	return out


def steps_read(spec: Spec) -> Iterator[str]:
	"""The names of the steps a spec's metrics read, directly."""
	for m in all_metrics(spec):
		if isinstance(m, AggregateMetric) and m.step:
			yield m.step


def _check_steps(spec: Spec, steps: dict[str, Spec]):
	"""Every step named exists, none reads itself through others, and none is deeper than
	`MAX_STEP_DEPTH`."""
	depths = {}

	def depth(name, trail):
		if name not in steps:
			refuse(_("{0} is not a step of this query").format(frappe.bold(name)))
		if name in trail:
			refuse(_("The step {0} reads itself").format(frappe.bold(name)))
		if name not in depths:
			inner = [depth(n, (*trail, name)) for n in steps_read(steps[name])]
			depths[name] = 1 + max(inner, default=0)
		return depths[name]

	for name in steps_read(spec):
		if depth(name, ()) > MAX_STEP_DEPTH:
			refuse(_("Steps nest more than {0} deep at {1}").format(MAX_STEP_DEPTH, frappe.bold(name)))
	for name in steps:
		depth(name, ())


def _version(value) -> dict:
	if not isinstance(value, dict):
		refuse(_("A query must be an object"))
	if "version" not in value:
		refuse(_("A query needs its version: {0}").format(frappe.bold('"version": 1')))
	version = value["version"]
	if not isinstance(version, int) or isinstance(version, bool) or version < 0:
		refuse(_("version must be a whole number: {0}").format(repr(version)))
	if version > CURRENT_VERSION:
		refuse(
			_(
				"This query is of version {0}, made by a newer version of Frappe; this one reads up to {1}"
			).format(version, CURRENT_VERSION)
		)
	return upgrade(value)


def upgrade(value: dict) -> dict:
	"""A spec of an older version, brought to the current one, one version at a time."""
	version = value["version"]
	while version < CURRENT_VERSION:
		if version not in UPGRADES:
			refuse(_("A query of version {0} cannot be read").format(version))
		value = UPGRADES[version](dict(value))
		version += 1
		value["version"] = version
	return value


def loads(value):
	"""JSON text as sent or stored, or the value itself; empty text is None."""
	if not isinstance(value, str):
		return value
	if not value.strip():
		return None
	try:
		return json.loads(value)
	except ValueError as e:
		refuse(_("A query must be JSON: {0}").format(str(e)))


def parse(value) -> Spec:
	"""A spec, stored or posted, as typed objects. Refuses what is not this version's shape."""
	value = _version(loads(value))
	spec = _spec({k: v for k, v in value.items() if k not in ("version", "steps")}, "", in_step=False)
	steps = _steps(value.get("steps"))
	spec = replace(spec, steps=steps)
	_check_steps(spec, steps)
	return spec


def parse_source(value, where="source") -> Source:
	r = _Reader(value, where).object(("doctype", "parent_doctype", "step"), "a source")
	doctype = _text(r.get("doctype"), f"{where}.doctype", required=False)
	step = _text(r.get("step"), f"{where}.step", required=False, most=MAX_STEP_NAME)
	if bool(doctype) == bool(step):
		refuse(_("{0} needs one of doctype and step").format(where))
	return Source(doctype, _text(r.get("parent_doctype"), f"{where}.parent_doctype", required=False), step)


def parse_rows(value) -> Rows:
	"""What a table of a source's rows reads."""
	value = _version(loads(value))
	r = _Reader(value, "").object(
		("version", "source", "columns", "filters", "related", "order_by", "steps"), "a rows query"
	)
	source = parse_source(r.get("source"))
	columns = tuple(_path(c, f"columns[{i}]") for i, c in enumerate(_list(r.get("columns"), "columns", 200)))
	related = tuple(
		_related(x, f"related[{i}]") for i, x in enumerate(_list(r.get("related"), "related", 10))
	)
	keys = [x.key for x in related]
	if len(set(keys)) != len(keys):
		refuse(_("related: a key is used twice"))
	steps = _steps(r.get("steps"))
	rows = Rows(
		source=source,
		columns=columns,
		filters=parse_filters(r.get("filters")),
		related=related,
		order_by=tuple(
			_order(o, f"order_by[{i}]")
			for i, o in enumerate(_list(r.get("order_by"), "order_by", MAX_ORDERS))
		),
		steps=steps,
	)
	if source.step:
		_check_steps(Spec(metrics=(AggregateMetric("x", "x", "count", step=source.step),)), steps)
	return rows


def parse_steps(value) -> dict[str, Spec]:
	"""A spec's `steps` sent on their own, with what reads them (describe a step's columns)."""
	steps = _steps(loads(value))
	for name in steps:
		_check_steps(Spec(metrics=(AggregateMetric("x", "x", "count", step=name),)), steps)
	return steps


# writing


def dump(spec: Spec) -> dict:
	"""The canonical JSON of a spec: `parse(dump(spec)) == spec`."""
	out = {"version": CURRENT_VERSION, **_dump_spec(spec)}
	if spec.steps:
		out["steps"] = {name: _dump_spec(s) for name, s in spec.steps.items()}
	return out


def _dump_spec(spec: Spec) -> dict:
	out = {"metrics": [dump_metric(m) for m in spec.metrics]}
	if spec.group_by:
		out["group_by"] = [_dump_group(g) for g in spec.group_by]
	if spec.time:
		time = {}
		if spec.time.interval:
			time["interval"] = spec.time.interval
		if spec.time.range:
			time["range"] = dump_range(spec.time.range)
		out["time"] = time
	if spec.filters:
		out["filters"] = [f.as_list() for f in spec.filters]
	if spec.related:
		out["related"] = [_dump_related(r) for r in spec.related]
	if spec.order_by:
		out["order_by"] = [{"by": o.by, "order": o.order} for o in spec.order_by]
	if spec.limit:
		out["limit"] = spec.limit
	return out


def _clean(d: dict) -> dict:
	return {k: v for k, v in d.items() if v not in (None, (), [], "")}


def dump_metric(m: Metric) -> dict:
	if isinstance(m, SavedMetric):
		return _clean({"metric": m.metric, "key": m.key, "label": m.label, "show_as": m.show_as})
	common = {"key": m.key, "label": m.label}
	if isinstance(m, FormulaMetric):
		return _clean(
			{
				**common,
				"formula": m.formula,
				"parts": [dump_metric(p) for p in m.parts],
				"format": m.format if m.format != "number" else None,
				"precision": m.precision,
				"show_as": m.show_as,
			}
		)
	return _clean(
		{
			**common,
			"doctype": m.doctype,
			"step": m.step,
			"parent_doctype": m.parent_doctype,
			"aggregate": m.aggregate,
			"field": m.field,
			"filters": [f.as_list() for f in m.filters],
			"date_field": m.date_field,
			"format": m.format if m.format != "number" else None,
			"precision": m.precision,
			"show_as": m.show_as,
		}
	)


def _dump_group(g: Group):
	if isinstance(g, FieldGroup):
		return g.field
	return _clean(
		{
			"field": g.field,
			"ranges": [_clean({"label": r.label, "from": r.start, "to": r.end}) for r in g.ranges],
			"key": g.key,
			"label": g.label,
		}
	)


def dump_range(r: TimeRange) -> dict:
	if isinstance(r, RollingRange):
		return {"last": r.last, "unit": r.unit}
	if isinstance(r, CalendarRange):
		return {"calendar": r.calendar, "unit": r.unit}
	return _clean({"from": r.start, "to": r.end})


def _dump_related(r: Related) -> dict:
	return _clean(
		{
			"key": r.key,
			"label": r.label,
			"doctype": r.doctype,
			"link_field": r.link_field,
			"aggregate": r.aggregate,
			"field": r.field,
			"filters": [f.as_list() for f in r.filters],
			"via": r.via,
			"parent_doctype": r.parent_doctype,
		}
	)


def dumps(spec: Spec) -> str:
	return frappe.as_json(dump(spec), indent=1)


# what names what


def all_metrics(spec: Spec) -> Iterator[Metric]:
	"""The spec's metrics and the formulas' parts, not its steps'."""
	for m in spec.metrics:
		yield m
		yield from getattr(m, "parts", ())


def saved_metrics(spec: Spec) -> set[str]:
	"""The names of the Metric documents a spec reads, its steps included."""
	names = set()
	for s in (spec, *spec.steps.values()):
		names |= {m.metric for m in all_metrics(s) if isinstance(m, SavedMetric)}
	return names


def rename_metric(spec: Spec, old: str, new: str) -> Spec:
	"""The spec with every saved metric named `old` named `new`. Its key stays (`dump` writes it), so
	the formulas, sorts and result columns that name it stay as they were."""

	def renamed(m):
		if isinstance(m, SavedMetric) and m.metric == old:
			return replace(m, metric=new)
		if isinstance(m, FormulaMetric):
			return replace(m, parts=tuple(renamed(p) for p in m.parts))
		return m

	def in_spec(s: Spec) -> Spec:
		return replace(s, metrics=tuple(renamed(m) for m in s.metrics))

	return replace(in_spec(spec), steps={name: in_spec(s) for name, s in spec.steps.items()})


# a Metric document as a metric of the spec


def metric_of_doc(doc) -> AggregateMetric | FormulaMetric:
	"""A Metric document (or its dict) as the metric it computes. A formula's references name
	Metric documents; here they become saved parts, so the formula is complete in itself."""
	d = frappe._dict(doc.as_dict() if hasattr(doc, "as_dict") else doc)
	name = d.name or d.metric_name
	where = _("Metric {0}").format(name)
	label = name
	fmt = _choice(DOCTYPE_FORMATS.get(d.format or "Number"), FORMATS, f"{where}: format")
	precision = int(d.precision) if d.precision not in (None, "") else None
	good = _choice(d.good_direction or None, GOOD_DIRECTIONS, f"{where}: good_direction", required=False)
	key = key_of(name)
	if d.type == "Formula":
		formula = _text(d.formula, f"{where}: formula", most=1000)
		parse_formula(formula)
		parts, refs = [], {}
		for ref in dict.fromkeys(FORMULA_REF.findall(formula)):
			k, n = key_of(ref), 2
			while k in {p.key for p in parts} or k == key:
				k, n = f"{key_of(ref)}_{n}", n + 1
			refs[ref] = k
			parts.append(SavedMetric(ref, k))
		return FormulaMetric(
			key=key,
			label=label,
			formula=FORMULA_REF.sub(lambda m: "{" + refs[m.group(1)] + "}", formula),
			parts=tuple(parts),
			format=fmt,
			precision=precision,
			good_direction=good,
			name=name,
		)
	aggregate = _choice(DOCTYPE_AGGREGATES.get(d.aggregate or "Count"), AGGREGATES, f"{where}: aggregate")
	filters = loads(d.filters) if isinstance(d.filters, str) else d.filters
	return AggregateMetric(
		key=key,
		label=label,
		aggregate=aggregate,
		doctype=_text(d.document_type, f"{where}: document_type"),
		field=_path(d.field or None, f"{where}: field", required=aggregate != "count")
		if aggregate != "count"
		else None,
		filters=parse_filters(filters or [], f"{where}: filters"),
		date_field=_path(d.date_field or None, f"{where}: date_field", required=False),
		format=fmt,
		precision=precision,
		good_direction=good,
		name=name,
	)


# formulas: numbers, {references} and + - * / ( )

_OPERATORS = (ast.Add, ast.Sub, ast.Mult, ast.Div)


def parse_formula(formula: str):
	"""`{a} / ({b} + 1)` as a tree of ("num", n), ("ref", name), ("neg" | "pos", node) and
	("op", ast operator class, left, right)."""
	refs = []

	def replace_ref(match):
		refs.append(match.group(1))
		return f"_ref{len(refs) - 1}"

	text = FORMULA_REF.sub(replace_ref, formula or "")
	try:
		tree = ast.parse(text, mode="eval").body
	except SyntaxError:
		refuse(_("Invalid formula: {0}").format(formula))

	def build(node):
		if isinstance(node, ast.BinOp) and isinstance(node.op, _OPERATORS):
			return ("op", type(node.op), build(node.left), build(node.right))
		if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
			return ("neg" if isinstance(node.op, ast.USub) else "pos", build(node.operand))
		if (
			isinstance(node, ast.Constant)
			and isinstance(node.value, int | float)
			and not isinstance(node.value, bool)
		):
			return ("num", node.value)
		if isinstance(node, ast.Name) and re.fullmatch(r"_ref\d+", node.id):
			return ("ref", refs[int(node.id[4:])])
		refuse(_("Invalid formula: {0}. Use numbers, {{name}} and + - * / ( ).").format(formula))

	return build(tree)
