# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The query spec: the JSON a Chart and a Metric store and the screens post, as typed objects.

This is the only module that reads or writes that JSON. `parse` turns it into frozen dataclasses,
refusing a key or a value it does not know with a message that names it; `dump` writes the
canonical JSON back. It reads no database: whether a DocType, a field, a step's column or a saved
Metric exists is checked where the spec runs (`frappe.analytics.engine.check`).

A spec, a rows query and a chart's options carry `version`: the lowest version of Frappe that reads
them as they are stored. `KEY_VERSIONS` says, for each place a value sits and for each value a place
takes from a fixed list, the version in which it last changed form or meaning; the readers accept
exactly what it lists, and `dump` writes the highest entry among what it holds. A value of an older
version is upgraded through `UPGRADES` before it is read; one of a newer version is refused with the
first thing this version cannot read.
"""

import ast
import json
import math
import re
from collections.abc import Callable, Iterator
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, NamedTuple

import frappe
from frappe import _, _lt
from frappe.utils import add_days, add_to_date, getdate

CURRENT_VERSION = 5

# the periods a time interval takes, shortest first; a snapshot's grain is one of them from a day
GRAIN_ORDER = ("hour", "day", "week", "month", "quarter", "year")
GRAINS = GRAIN_ORDER[1:]

# A place is `<shape>.<key>`, a value of a fixed list `<shape>.<key>=<value>`. A shape is what the
# readers read wherever it sits: a step and a formula's part are a query and a metric. A filter is a
# list: its operator is `filter.operator`, and the values of `is` and `timespan` are named by them. A
# chart's options are read by its type, `options.<chart type>`. A release that adds a place or a
# value, or changes one, gives it the release's version, and never edits an entry of a released one.
KEY_VERSIONS: dict[str, int] = dict.fromkeys(
	(
		*("query.version", "query.metrics", "query.group_by", "query.time", "query.filters"),
		*("query.related", "query.order_by", "query.limit", "query.steps"),
		# the groups past the limit as one row, "Other"
		"query.other",
		*("saved_metric.metric", "saved_metric.key", "saved_metric.label", "saved_metric.show_as"),
		*("saved_metric.show_as=change", "saved_metric.show_as=percent_change"),
		*("saved_metric.show_as=running_total", "saved_metric.show_as=share_of_total"),
		*("metric.key", "metric.label", "metric.show_as", "metric.doctype", "metric.step"),
		*("metric.parent_doctype", "metric.aggregate", "metric.field", "metric.filters"),
		*("metric.date_field", "metric.format", "metric.precision"),
		# where an amount's currency is read when its field does not say it
		"metric.currency",
		*("metric.show_as=change", "metric.show_as=percent_change", "metric.show_as=running_total"),
		"metric.show_as=share_of_total",
		# which way a change of the number reads as good, as a Number card colours it
		*("metric.good_direction", "metric.good_direction=higher", "metric.good_direction=lower"),
		*("metric.aggregate=count", "metric.aggregate=count_distinct", "metric.aggregate=sum"),
		*("metric.aggregate=avg", "metric.aggregate=min", "metric.aggregate=max"),
		*("metric.format=number", "metric.format=currency", "metric.format=percent"),
		*("formula.key", "formula.label", "formula.show_as", "formula.formula", "formula.parts"),
		*("formula.format", "formula.precision"),
		*("formula.show_as=change", "formula.show_as=percent_change", "formula.show_as=running_total"),
		"formula.show_as=share_of_total",
		*("formula.good_direction", "formula.good_direction=higher", "formula.good_direction=lower"),
		*("formula.format=number", "formula.format=currency", "formula.format=percent"),
		*("group.field", "group.ranges", "group.each", "group.key", "group.label"),
		*("group_range.label", "group_range.from", "group_range.to"),
		*("time.interval", "time.range"),
		*("time.interval=day", "time.interval=week", "time.interval=month", "time.interval=quarter"),
		*("time.interval=year", "time.interval=hour"),
		*("date_range.from", "date_range.to"),
		*("rolling_range.last", "rolling_range.unit", "rolling_range.periods"),
		*("rolling_range.unit=hour", "rolling_range.unit=day", "rolling_range.unit=week"),
		*("rolling_range.unit=month", "rolling_range.unit=quarter", "rolling_range.unit=year"),
		"rolling_range.periods=to_date",
		*("calendar_range.calendar", "calendar_range.unit"),
		*("calendar_range.calendar=current", "calendar_range.calendar=previous"),
		*("calendar_range.unit=day", "calendar_range.unit=week", "calendar_range.unit=month"),
		*("calendar_range.unit=quarter", "calendar_range.unit=year", "calendar_range.unit=fiscal_year"),
		*("related.key", "related.label", "related.doctype", "related.link_field", "related.aggregate"),
		*("related.field", "related.filters", "related.via", "related.parent_doctype"),
		*("related.aggregate=count", "related.aggregate=count_distinct", "related.aggregate=sum"),
		*("related.aggregate=avg", "related.aggregate=min", "related.aggregate=max"),
		*("order.by", "order.order", "order.order=asc", "order.order=desc"),
		# a group's values in the order a person gave
		"order.values",
		# the operators `frappe.database.operator_map` builds a filter with
		*("filter.operator==", "filter.operator=!=", "filter.operator=<", "filter.operator=>"),
		*("filter.operator=<=", "filter.operator=>=", "filter.operator=in", "filter.operator=not in"),
		*("filter.operator=like", "filter.operator=not like", "filter.operator=is"),
		*("filter.operator=between", "filter.operator=timespan"),
		# a record of a tree and the records under it, matched by the tree's bounds
		"filter.operator=descendants of (inclusive)",
		*("filter.is=set", "filter.is=not set"),
		# the timespans `frappe.utils.data.get_timespan_date_range` reads
		*("filter.timespan=today", "filter.timespan=yesterday", "filter.timespan=tomorrow"),
		*("filter.timespan=this week", "filter.timespan=this month", "filter.timespan=this quarter"),
		*("filter.timespan=this year", "filter.timespan=last week", "filter.timespan=last month"),
		*("filter.timespan=last quarter", "filter.timespan=last 6 months", "filter.timespan=last year"),
		*("filter.timespan=last 7 days", "filter.timespan=last 14 days", "filter.timespan=last 30 days"),
		*("filter.timespan=last 90 days", "filter.timespan=next week", "filter.timespan=next month"),
		*("filter.timespan=next quarter", "filter.timespan=next 6 months", "filter.timespan=next year"),
		*("filter.timespan=next 7 days", "filter.timespan=next 14 days", "filter.timespan=next 30 days"),
		*("rows.version", "rows.source", "rows.columns", "rows.filters", "rows.related"),
		*("rows.order_by", "rows.steps"),
		# a list of records saved as a chart: its period and how many rows it shows
		*("rows.date_field", "rows.time", "rows.limit"),
		# what a Chart draws: a List holds a rows query, every other type a query
		*("chart.chart_type=Number", "chart.chart_type=Line", "chart.chart_type=Bar"),
		*("chart.chart_type=Row", "chart.chart_type=Donut", "chart.chart_type=Table"),
		"chart.chart_type=List",
		# conditions of several filters: an any of filters and of alls, an all of filters
		*("any_filter.any", "all_filter.all"),
		# new columns, made of each row: one shape for each kind
		*("query.calculated", "rows.calculated"),
		*("if_column.key", "if_column.label", "if_column.if", "if_column.else"),
		*("branch.when", "branch.then"),
		*("days_between_column.key", "days_between_column.label", "days_between_column.days_between"),
		"today.today",
		*("first_set_column.key", "first_set_column.label", "first_set_column.first_set"),
		"first_set_column.else",
		*("arithmetic_column.key", "arithmetic_column.label", "arithmetic_column.arithmetic"),
		*("arithmetic_column.format", "arithmetic_column.precision", "arithmetic_column.currency"),
		*("arithmetic_column.format=number", "arithmetic_column.format=currency"),
		"arithmetic_column.format=percent",
		*("text_column.key", "text_column.label", "text_column.text", "text_column.take"),
		*("text_column.case", "text_column.take=first_word"),
		*("text_column.case=lower", "text_column.case=upper"),
		*("period_column.key", "period_column.label", "period_column.period", "period_column.interval"),
		*("period_column.interval=hour", "period_column.interval=day", "period_column.interval=week"),
		*("period_column.interval=month", "period_column.interval=quarter", "period_column.interval=year"),
		*("source.doctype", "source.parent_doctype", "source.step"),
		# what each chart type draws, and what the Chart tab writes on every type
		*(
			f"options.{chart_type}.{key}"
			for chart_type in ("Number", "Line", "Bar", "Row", "Donut", "Table")
			for key in (
				*("version", "explore", "title", "description", "x_label", "y_label", "y_min"),
				*("show_values", "show_legend", "show_period"),
			)
		),
		*("options.Bar.stacked", "options.Bar.color", "options.Bar.palette", "options.Bar.max_series"),
		*("options.Row.stacked", "options.Row.color", "options.Row.palette", "options.Row.max_series"),
		*("options.Line.color", "options.Line.palette", "options.Line.max_series"),
		*("options.Donut.palette", "options.Donut.max_series"),
		*("options.Number.color", "options.Number.sparkline"),
		*("options.List.version", "options.List.explore", "options.List.title"),
		*("options.List.description", "options.List.show_period"),
		*(
			f"options.{chart_type}.palette={ramp}"
			for chart_type in ("Line", "Bar", "Row", "Donut")
			for ramp in ("sequential", "categorical", "diverging")
		),
		# the Chart tab's options by type (spec part 11): each series' mark and axis, every line as
		# an area, a stack to 100%, lines at fixed values, the time axis to the range's end, a half
		# ring, a table's total row and its colour scale
		*("options.Bar.series", "options.Row.series", "options.Line.series"),
		*("options.Line.area", "options.Line.stacked"),
		*("chart_series.type", "chart_series.axis", "chart_series.color"),
		*("chart_series.type=bar", "chart_series.type=line", "chart_series.type=area"),
		*("chart_series.axis=y", "chart_series.axis=y2"),
		# a series' colour: the chart palette's named colours (chart_config.js SERIES_COLORS)
		*(
			f"chart_series.color={color}"
			for shade in ("", "light_")
			for color in (f"{shade}{hue}" for hue in ("blue", "green", "violet", "amber", "red"))
		),
		*(f"options.{chart_type}.stacked=percent" for chart_type in ("Bar", "Row", "Line")),
		*(f"options.{chart_type}.reference_lines" for chart_type in ("Bar", "Row", "Line")),
		*("reference_line.value", "reference_line.label"),
		*("options.Bar.axis_to_range_end", "options.Line.axis_to_range_end"),
		*("options.Donut.shape", "options.Donut.shape=full", "options.Donut.shape=half"),
		*("options.Table.totals", "options.Table.color_scale", "options.Table.color_scale=sequential"),
		# a table read across: the result column whose values become columns, and a total of each row
		*("options.Table.across", "options.Table.total_column"),
		# a dashboard's filters, as `Dashboard.filters_json` stores them; `api.clean_filters` reads each
		*("dashboard_filters.version", "dashboard_filters.filters"),
	),
	1,
)
KEY_VERSIONS |= {
	# a Dataset as a metric's and a list's source, beside a DocType (`frappe.analytics.datasets`)
	"metric.dataset": 2,
	"source.dataset": 2,
	# how a metric reads over time: absent, it adds up each period; `to_date`, every row up to each
	# period's end, a balance (`mvp/growth-design.md` topic 1)
	"metric.over_time": 2,
	"metric.over_time=to_date": 2,
	# what every Number card on a dashboard compares with while it is set: a year before
	"dashboard_filters.compare": 2,
	"dashboard_filters.compare=year": 2,
	"dashboard_filters.compare=previous": 2,
	# N periods before: `{"periods": N}`
	"dashboard_filters.compare=periods": 2,
	# a value of the period that far before, shown at this period
	**{
		f"{shape}.offset{value}": 2
		for shape in ("metric", "saved_metric")
		for value in ("", "=previous", "=year")
	},
	# what a change is against: the period before, or the same period a year before
	**{
		f"{shape}.compare{value}": 2
		for shape in ("metric", "saved_metric", "formula", "options.Number")
		for value in ("", "=previous", "=year")
	},
	# N periods of the interval before, beside `previous` and `year` (`{"periods": N}`)
	**{
		f"{place}=periods": 2
		for place in (
			*(f"{shape}.offset" for shape in ("metric", "saved_metric")),
			*(f"{shape}.compare" for shape in ("metric", "saved_metric", "formula", "options.Number")),
		)
	},
	"periods_back.periods": 2,
	# the field of the earliest or the latest related record, by `order_by` (a date)
	**{f"related.{key}": 2 for key in ("aggregate=first", "aggregate=last", "order_by")},
	# the rows of a Dataset that point at each row, in place of a DocType's records
	"related.dataset": 2,
	# a filter's value as a day relative to today: `{"ago": 30, "unit": "day"}`
	**{f"relative_date.{key}": 2 for key in ("ago", "unit")},
	**{f"relative_date.unit={unit}": 2 for unit in ("day", "week", "month", "year")},
	# a Dataset's amounts in one currency, each row at the rate on its own date, from a Dataset of rates
	"metric.convert": 2,
	**{f"convert.{key}": 2 for key in ("to", "rates")},
	"rates.dataset": 2,
	# a DocType of rates in place of a Dataset: ERPNext's Currency Exchange
	"rates.doctype": 2,
	# a saved Metric narrowed by filters of its own (a variant), and a formula's filters, which
	# narrow every part, so a share's two sides count the same rows (`mvp/defined-once-design.md`)
	"saved_metric.filters": 3,
	"formula.filters": 3,
	# the same rows of a saved Metric, another value: its field, and how it reads it (ticket 220, C4)
	"saved_metric.field": 3,
	"saved_metric.aggregate": 3,
	**{f"saved_metric.aggregate={a}": 3 for a in ("count", "count_distinct", "sum", "avg", "min", "max")},
	# a level stated for each period of a fixed grain (a bill for a month): a longer period reads its
	# last grain with rows, not their sum (`mvp/remaining-gaps-design.md` part 1)
	"metric.over_time=snapshot": 4,
	"metric.grain": 4,
	**{f"metric.grain={g}": 4 for g in GRAINS},
	# which rows a limit keeps, apart from the order they show in: a flip of the order keeps them
	"query.rank_by": 5,
	# a Table's row of filters under its head, and a value's colour scale centred on zero
	"options.Table.filter_row": 5,
	"options.Table.color_scale=diverging": 5,
	# a Table read across a time grouping: the values drawn as a trend in one cell a row, beside
	# their figure at the last period, in place of a column a period
	"options.Table.trend": 5,
	# the column a click on a row, a bar or a slice opens the figure by, in place of its rows: the
	# chart's next level (`frappe.analytics.breakdown`, R493)
	**{f"options.{t}.drill_by": 5 for t in ("Bar", "Row", "Line", "Donut", "Table", "Number")},
	# the last N whole periods, without the one still running (R513)
	"rolling_range.periods=complete": 5,
	# a value over every row of its group at any time, on each row the other values make, which
	# makes none of its own: a customer's first month beside its months (R512)
	"metric.over_time=ever": 5,
}
KEY_VERSIONS |= {
	# the values in order, each a stage: a funnel (`mvp/remaining-gaps-design.md` part 3)
	"chart.chart_type=Funnel": 4,
	**{
		f"options.Funnel.{key}": 4
		for key in (
			*("version", "explore", "title", "description", "x_label", "y_label", "y_min"),
			*("show_values", "show_legend", "show_period"),
		)
	},
}
# the readings over time a later version adds; refused as not read yet, never as unknown words
NOT_READ_YET = {"last": "over_time", "per": "per", "latest_by": "latest_by"}


class Upgrade(NamedTuple):
	"""Turns a stored value of version n into one of version n + 1. `writes` names the places the
	rewrite writes; each has n + 1 in `KEY_VERSIONS`, so what it rewrote is stored at n + 1 and never
	upgraded again. `before` and `after` are its example: `dump(parse(before)) == after`."""

	rewrite: Callable[[dict], dict]
	writes: tuple[str, ...] = ()
	before: dict | None = None
	after: dict | None = None


def as_it_is(value: dict) -> dict:
	"""The upgrade of a version whose next only adds places: what it stored reads as it is."""
	return value


# what is stored -> version n -> its upgrade to n + 1
UPGRADES: dict[str, dict[int, Upgrade]] = {
	kind: {
		1: Upgrade(as_it_is, before=example, after=example),
		# versions 3 and 4 only add places
		2: Upgrade(as_it_is, before={**example, "version": 2}, after=example),
		3: Upgrade(as_it_is, before={**example, "version": 3}, after=example),
		# version 5 only adds `rank_by`; a query without it ranks by its `order_by`, as before
		4: Upgrade(as_it_is, before={**example, "version": 4}, after=example),
	}
	for kind, example in (
		(
			"query",
			{"version": 1, "metrics": [{"key": "n", "label": "N", "doctype": "ToDo", "aggregate": "count"}]},
		),
		("rows", {"version": 1, "source": {"doctype": "ToDo"}, "columns": ["description"]}),
		("options", {"version": 1, "title": "ToDos"}),
		("dashboard_filters", {"version": 1, "filters": [{"fieldname": "status"}]}),
		("metric", {"version": 1, "doctype": "ToDo", "aggregate": "count"}),
	)
}

# the places and values read while `dump` reads what it writes, to learn its version
_seen: ContextVar[set | None] = ContextVar("analytics_spec_seen", default=None)
# while a value of a newer version is read for the first thing this version cannot read
_newer: ContextVar[bool] = ContextVar("analytics_spec_newer", default=False)


def keys_at(shape: str) -> tuple[str, ...]:
	"""The keys `KEY_VERSIONS` lists for a shape."""
	start = f"{shape}."
	return tuple(p[len(start) :] for p in KEY_VERSIONS if p.startswith(start) and "=" not in p)


def values_at(place: str) -> tuple[str, ...]:
	"""The values `KEY_VERSIONS` lists for a place that takes one of a fixed list."""
	start = f"{place}="
	return tuple(p[len(start) :] for p in KEY_VERSIONS if p.startswith(start))


def _use(place: str):
	if (seen := _seen.get()) is not None:
		seen.add(place)


# no rows means 0 for these; for the others no rows means no value
ZERO_WHEN_EMPTY = frozenset({"count", "count_distinct", "sum"})
# a change compares each period with the one before
NEEDS_TIME = frozenset({"change", "percent_change"})

KEY = re.compile(r"[a-z][a-z0-9_]{0,63}")
# a currency as its code: a fieldname is lower-case, so the two are never confused
CURRENCY_CODE = re.compile(r"[A-Z]{3}")
PATH = re.compile(r"[A-Za-z0-9_]+(\.[A-Za-z0-9_]+){0,6}")
FORMULA_REF = re.compile(r"\{([^{}]+)\}")
# the time axis's column in a result
PERIOD = "period"
# the framework's list columns a group reads each member of, with what a person calls them, and the
# key of their result column, the same in every language
EACH_FIELDS = {"_assign": _lt("Assigned To"), "_user_tags": _lt("Tags")}
EACH_KEYS = {"_assign": "assigned_to", "_user_tags": "tags"}
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

MAX_METRICS = 20
MAX_GROUPS = 5
MAX_RANGES = 20
MAX_ORDERS = 5
MAX_LIMIT = 100_000
MAX_STEP_DEPTH = 3
MAX_STEP_NAME = 140
MAX_CALCULATED = 20
# a new column may read an earlier one, which may read one before it
MAX_CALCULATED_DEPTH = 3
# a variant of a variant of a variant: no deeper, as a new column reads at most 3 others
MAX_VARIANT_DEPTH = 3
MAX_BRANCHES = 20
MAX_FIRST_SET = 5
MAX_ANY = 20
MAX_ORDER_VALUES = 100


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
		if isinstance(self.value, RelativeDate):
			return [self.field, self.value.op, self.value.said()]
		return [self.field, self.operator, self.value]


class RelativeDate(str):
	"""A filter's day relative to today, `{"ago": 30, "unit": "day"}`: the day that far before today
	in the site's time zone, as the spec is read, so every reader compares a plain day. A `<=` or a `>`
	reads the next day with `<` or `>=`, so a Datetime field's whole last day is in: "at least 30 days
	old" keeps a record made at any hour of the 30th day before today. `op` and `said` give back
	what was written."""

	def __new__(cls, ago: int, unit: str, op: str):
		day = getdate(add_to_date(getdate(), **{f"{unit}s": -ago}))
		if op in ("<=", ">"):
			day = add_days(day, 1)
		self = super().__new__(cls, day.isoformat())
		self.ago, self.unit, self.op = ago, unit, op
		return self

	def __getnewargs__(self):
		return (self.ago, self.unit, self.op)

	def said(self) -> dict:
		return {"ago": self.ago, "unit": self.unit}


# a comparison with a day relative to today, as it is read: the day after for `<=` and `>`
RELATIVE_OPERATORS = {"<": "<", "<=": "<", ">": ">=", ">=": ">="}
# the most units back a relative day reads
MAX_AGO = 1000


@dataclass(frozen=True, slots=True)
class AnyOf:
	"""`{"any": [...]}`: a row is kept when one of its items keeps it. Inside an `any`, an item may be
	an `AllOf`."""

	items: tuple["FilterItem", ...]


@dataclass(frozen=True, slots=True)
class AllOf:
	"""`{"all": [...]}`, inside an `any`: a row is kept when every one of its filters keeps it."""

	items: tuple[Filter, ...]


FilterItem = Filter | AnyOf | AllOf


def leaves(filters) -> Iterator[Filter]:
	"""The filters of a list, those inside its `any` and `all` items included."""
	for f in filters:
		if isinstance(f, AnyOf | AllOf):
			yield from leaves(f.items)
		else:
			yield f


def filter_fields(item) -> list[str]:
	"""The fields a filter, or every filter of an `any` or `all`, names."""
	return [f[0] for f in leaves([item])]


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


@dataclass(frozen=True, slots=True)
class EachGroup:
	"""Each member of a list column (`EACH_FIELDS`): a record counts in the group of every member it
	holds, and in the one empty group when it holds none."""

	field: str
	key: str
	label: str | None = None


Group = FieldGroup | RangeGroup | EachGroup


@dataclass(frozen=True, slots=True)
class DateRange:
	start: str | None = None
	end: str | None = None


@dataclass(frozen=True, slots=True)
class RollingRange:
	"""The `last` units up to today; with `periods: "to_date"`, the current period and the `last` - 1
	before it, from the first one's start; with `periods: "complete"`, the `last` whole periods
	before the current one, which is left out."""

	last: int
	unit: str
	periods: str | None = None


@dataclass(frozen=True, slots=True)
class CalendarRange:
	"""This (`current`) or the previous calendar period; a fiscal year is the one an app names
	(`engine.fiscal_year`)."""

	calendar: str
	unit: str


TimeRange = DateRange | RollingRange | CalendarRange


@dataclass(frozen=True, slots=True)
class Time:
	interval: str | None = None
	range: TimeRange | None = None


@dataclass(frozen=True, slots=True)
class Related:
	"""A value of each row from the records of another DocType, or the rows of a Dataset
	(`dataset`), that point at it through a Link."""

	key: str
	doctype: str | None
	link_field: str
	aggregate: str
	label: str | None = None
	field: str | None = None
	filters: tuple[Filter, ...] = ()
	via: str | None = None
	parent_doctype: str | None = None
	# with `first` or `last`: the date field earliest means; None is `creation`
	order_by: str | None = None
	# the Dataset whose rows point here, in place of `doctype`
	dataset: str | None = None


@dataclass(frozen=True, slots=True)
class Order:
	"""A sort on a column. With `values`, a group's: those values first, in that order (None is the
	empty group), the others after them by `order`."""

	by: str
	order: str = "asc"
	values: tuple | None = None


@dataclass(frozen=True, slots=True)
class SavedMetric:
	"""A Metric document, by its name."""

	metric: str
	key: str
	label: str | None = None
	show_as: str | None = None
	# the value of the period that far before, shown at this period: `previous`, `year`, or N
	# periods back (`{"periods": N}`, read as the number N)
	offset: str | int | None = None
	# what a change (`show_as`) is against: the period before (None), a year before, or N periods back
	compare: str | int | None = None
	# the Metric narrowed: only its rows these hold for, as well as its own (a variant)
	filters: tuple[FilterItem, ...] = ()
	# the same rows, another value: what it adds up or compares in place of the Metric's own, with
	# its filters, date and currency (ticket 220, C4)
	field: str | None = None
	aggregate: str | None = None


@dataclass(frozen=True, slots=True)
class AggregateMetric:
	"""An aggregate of a DocType's rows (`doctype`), of an earlier step's rows (`step`) or of a
	Dataset's rows (`dataset`). The engine reads a Dataset's as a step's: while a query runs, a
	metric on a Dataset holds both, the step being the query's own (`engine.Query.resolve`)."""

	key: str
	label: str
	aggregate: str
	doctype: str | None = None
	step: str | None = None
	dataset: str | None = None
	parent_doctype: str | None = None
	field: str | None = None
	filters: tuple[Filter, ...] = ()
	date_field: str | None = None
	format: str = "number"
	precision: int | None = None
	# where each row's currency is read when the field does not say it (`currency_said`)
	currency: str | None = None
	show_as: str | None = None
	# which way a change reads as good
	good_direction: str | None = None
	# the Metric document this was read from
	name: str | None = None
	# `to_date`: each period's value is the aggregate of every row dated on or before its end;
	# `snapshot`: the aggregate of the rows of its last `grain` with rows; `ever`: the aggregate of
	# every row of its group at any time, the same on each of the group's rows
	over_time: str | None = None
	grain: str | None = None
	offset: str | int | None = None
	compare: str | int | None = None
	# its amounts in one currency (`Convert`); absent, one figure per currency (R1)
	convert: "Convert | None" = None


@dataclass(frozen=True, slots=True)
class Convert:
	"""A value's amounts in the currency `to`: each row at the latest rate on or before its date,
	from `rates`, a Dataset or a DocType (`rates_kind`) with the fields from_currency, to_currency,
	date and exchange_rate, as Currency Exchange has them."""

	to: str
	rates: str
	rates_kind: str = "Dataset"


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
	compare: str | int | None = None
	# a saved formula read a period before, as the chart that names it says (`SavedMetric.offset`)
	offset: str | int | None = None
	# what narrows every part, so each counts the same rows: a share's "only where"
	filters: tuple[FilterItem, ...] = ()
	# a Metric stored as another narrowed, `{"metric": base, "filters": [...]}`: read as the formula
	# `{base}` of its one part with the filters, so it follows its base and is locked as it is
	variant: bool = False


Metric = SavedMetric | AggregateMetric | FormulaMetric


# new columns: a value each row makes of its fields, by a kind with its own rules, never a free
# expression. Each names the fields (or earlier new columns) it reads with `names()`.


@dataclass(frozen=True, slots=True)
class Branch:
	when: tuple[FilterItem, ...]
	then: str | int | float


@dataclass(frozen=True, slots=True)
class IfColumn:
	"""The `then` of the first branch whose `when` holds, else `else`, else empty."""

	key: str
	branches: tuple[Branch, ...]
	otherwise: str | int | float | None = None
	label: str | None = None

	def names(self) -> list[str]:
		return [f for b in self.branches for item in b.when for f in filter_fields(item)]


@dataclass(frozen=True, slots=True)
class DaysBetween:
	"""`end` - `start` in whole days; either side None is today."""

	key: str
	start: str | None
	end: str | None
	label: str | None = None

	def names(self) -> list[str]:
		return [p for p in (self.start, self.end) if p]


@dataclass(frozen=True, slots=True)
class FirstSet:
	"""The first of `paths` that is set, as the framework's `is set` reads each, else `else`."""

	key: str
	paths: tuple[str, ...]
	otherwise: str | int | float | None = None
	label: str | None = None

	def names(self) -> list[str]:
		return list(self.paths)


@dataclass(frozen=True, slots=True)
class Arithmetic:
	"""`+ - * / ( )` over number fields, numbers and earlier number columns, as a formula names
	them: `({grand_total} - {discount_amount}) * {conversion_rate}`."""

	key: str
	formula: str
	format: str = "number"
	precision: int | None = None
	# where the result's currency is read (`currency_said`), over what its amounts say
	currency: str | None = None
	label: str | None = None

	def names(self) -> list[str]:
		return list(dict.fromkeys(FORMULA_REF.findall(self.formula)))


@dataclass(frozen=True, slots=True)
class TextColumn:
	"""A text field, trimmed, its first word when `take` says so, in a `case` when one is given."""

	key: str
	path: str
	take: str | None = None
	case: str | None = None
	label: str | None = None

	def names(self) -> list[str]:
		return [self.path]


@dataclass(frozen=True, slots=True)
class PeriodColumn:
	"""A date as the first day of its period (an hour: its start): a list's column only."""

	key: str
	path: str
	interval: str
	label: str | None = None

	def names(self) -> list[str]:
		return [self.path]


Calculated = IfColumn | DaysBetween | FirstSet | Arithmetic | TextColumn | PeriodColumn
# a new column's kind, the key that holds it, and the shape it is read as
CALCULATED_KINDS = {
	"if": "if_column",
	"days_between": "days_between_column",
	"first_set": "first_set_column",
	"arithmetic": "arithmetic_column",
	"text": "text_column",
	"period": "period_column",
}


@dataclass(frozen=True, slots=True)
class Spec:
	metrics: tuple[Metric, ...]
	group_by: tuple[Group, ...] = ()
	time: Time | None = None
	filters: tuple[Filter, ...] = ()
	related: tuple[Related, ...] = ()
	order_by: tuple[Order, ...] = ()
	limit: int | None = None
	# with a limit, the order that picks which rows it keeps (Top 10 by a value, Bottom 10); the
	# rows kept then show in `order_by`. None: the first N of `order_by`, as a spec before it ranked
	rank_by: tuple[Order, ...] | None = None
	# with a limit, the groups past it as one row, "Other", its numbers the rest's own aggregates
	other: bool = False
	steps: dict[str, "Spec"] = field(default_factory=dict)
	calculated: tuple[Calculated, ...] = ()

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

	def each_groups(self) -> dict[str, EachGroup]:
		return {g.key: g for g in self.group_by if isinstance(g, EachGroup)}

	def calculated_by_key(self) -> dict[str, Calculated]:
		return {c.key: c for c in self.calculated}


@dataclass(frozen=True, slots=True)
class DatasetStep:
	"""The rows of a Dataset as an earlier step's: a query's own step, made while it runs, never
	parsed or stored (`dump` leaves it out). With `convert`, its column `field` in one currency, each
	row at the rate on its `date_field` (`datasets.converted`); a row with no rate undoes it only
	when its date is in `within`, the days the value reads (first, last; None for every row)."""

	dataset: str
	convert: Convert | None = None
	field: str | None = None
	date_field: str | None = None
	within: tuple | None = None


@dataclass(frozen=True, slots=True)
class DocTypeStep:
	"""The rows of a DocType as an earlier step's, read as the session user: its `fields` (`name`
	and the fields the query names), each Currency field with the field its currency is read from.
	A query's own step, as `DatasetStep` is, for what the site's database cannot do with them: a
	Dataset's value on each record, an amount in one currency (`convert`, as `DatasetStep`'s). With
	`summed`, a value that only converts, the database reads `field` by that aggregate per day, per
	currency and per each other field, and those rows are converted (R251)."""

	doctype: str
	fields: tuple[str, ...]
	convert: Convert | None = None
	field: str | None = None
	date_field: str | None = None
	within: tuple | None = None
	summed: str | None = None


@dataclass(frozen=True, slots=True)
class Source:
	doctype: str | None = None
	parent_doctype: str | None = None
	step: str | None = None
	dataset: str | None = None


@dataclass(frozen=True, slots=True)
class Rows:
	"""The rows of a source, as Explore's table reads them, and a List chart holds them."""

	source: Source
	columns: tuple[str, ...] = ()
	filters: tuple[Filter, ...] = ()
	related: tuple[Related, ...] = ()
	order_by: tuple[Order, ...] = ()
	steps: dict[str, Spec] = field(default_factory=dict)
	calculated: tuple[Calculated, ...] = ()
	# the date a period is read on: the list's own `range`, or a dashboard's in its place
	date_field: str | None = None
	range: TimeRange | None = None
	# the most rows the list shows
	limit: int | None = None

	def related_by_key(self) -> dict[str, Related]:
		return {r.key: r for r in self.related}

	def calculated_by_key(self) -> dict[str, Calculated]:
		return {c.key: c for c in self.calculated}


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

	def object(self, shape: str, what: str, without: tuple[str, ...] = ()) -> dict:
		"""The object, holding only keys `KEY_VERSIONS` lists for its shape."""
		if not isinstance(self.value, dict):
			refuse(_("{0} must be an object").format(self.where or what))
		keys = tuple(k for k in keys_at(shape) if k not in without)
		for k in self.value:
			if k not in keys:
				if _newer.get() or not keys:
					refuse(_("{0} is not a key of {1}").format(frappe.bold(self.at(k)), what))
				refuse(
					_("{0} is not a key of {1}. Use one of: {2}").format(
						frappe.bold(self.at(k)), what, ", ".join(keys)
					)
				)
			_use(f"{shape}.{k}")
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


def _choice(value, place: str, where: str, required=True):
	"""One of the values `KEY_VERSIONS` lists for the place."""
	if value is None and not required:
		return None
	choices = values_at(place)
	if not isinstance(value, str) or value not in choices:
		if _newer.get():
			refuse(_("{0} is not a value of {1}").format(frappe.bold(repr(value)), where))
		refuse(
			_("{0} is not a value of {1}. Use one of: {2}").format(
				frappe.bold(repr(value)), where, ", ".join(choices)
			)
		)
	_use(f"{place}={value}")
	return value


# the most periods `{"periods": N}` reads back: twice 12-month compounding
MAX_PERIODS_BACK = 24


def _period_kind(value, place: str, where: str, required=True) -> str | int | None:
	"""Which period before a value reads or a change is against: `previous`, `year`, or
	`{"periods": N}`, N periods of the interval before, read as the number N. One period back is
	`previous`, and is written so."""
	if value is None and not required:
		return None
	if isinstance(value, dict):
		if "periods" not in values_at(place):
			refuse(_("{0} does not take a number of periods back").format(where))
		r = _Reader(value, where).object("periods_back", _("a number of periods back"))
		n = _int(r.get("periods"), f"{where}.periods", 1, MAX_PERIODS_BACK)
		if n == 1:
			_use(f"{place}=previous")
			return "previous"
		_use(f"{place}=periods")
		return n
	if value == "periods" or not isinstance(value, str) or value not in values_at(place):
		choices = [c for c in values_at(place) if c != "periods"]
		refuse(
			_("{0} is not a value of {1}. Use one of: {2}").format(
				frappe.bold(repr(value)), where, ", ".join([*choices, '{"periods": N}'])
			)
		)
	return _choice(value, place, where)


def periods_back(kind) -> int | None:
	"""How many periods of the interval `kind` reads back: 1 for `previous`, N for `{"periods": N}`;
	None for a year before, which is not a count of periods."""
	if kind == "previous":
		return 1
	return kind if isinstance(kind, int) and not isinstance(kind, bool) else None


def dump_period_kind(kind):
	"""`kind` as `_period_kind` reads it."""
	return {"periods": kind} if periods_back(kind) and kind != "previous" else kind


def _int(value, where: str, least: int, most: int, required=True) -> int | None:
	if value is None and not required:
		return None
	if not isinstance(value, int) or isinstance(value, bool) or not least <= value <= most:
		refuse(_("{0} must be a whole number from {1} to {2}").format(where, least, most))
	return value


def _bool(value, where: str) -> bool:
	if not isinstance(value, bool):
		refuse(_("{0} must be true or false").format(where))
	return value


def _explore(value, where: str) -> None:
	"""Explore's own state, which reopens the chart's steps; it draws nothing. Its steps are
	Explore's, read by `use_explore.js`: here only their shape is checked."""
	if not isinstance(value, dict):
		refuse(_("{0} must be an object").format(where))
	for key in value:
		if key not in ("steps", "at"):
			refuse(_("{0} is not a key of {1}").format(frappe.bold(key), where))
	steps = value.get("steps")
	if not isinstance(steps, list) or not all(isinstance(s, dict) for s in steps):
		refuse(_("{0}.steps must be a list of steps").format(where))
	# the step Explore opens on; without it, the last
	_int(value.get("at"), f"{where}.at", 0, max(len(steps) - 1, 0), required=False)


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
	_choice(op, "filter.operator", f"{where}[1]")
	v = value[2]
	if isinstance(v, dict) and "ago" in v:
		if op not in RELATIVE_OPERATORS:
			refuse(_("{0}: a day before today is compared with <, <=, > or >=").format(f"{where}[2]"))
		r = _Reader(v, f"{where}[2]").object("relative_date", _("a day before today"))
		ago = _int(r.get("ago"), f"{where}[2].ago", 0, MAX_AGO)
		unit = _choice(r.get("unit"), "relative_date.unit", f"{where}[2].unit")
		v = RelativeDate(ago, unit, op)
		return Filter(fieldname, RELATIVE_OPERATORS[op], v)
	if op in ("in", "not in"):
		v = [_scalar(x, f"{where}[2]") for x in _list(v, f"{where}[2]", least=1)]
	elif op == "between":
		v = [_scalar(x, f"{where}[2]") for x in _list(v, f"{where}[2]", most=2, least=2)]
	elif op == "is":
		_choice(v, "filter.is", f"{where}[2]")
	elif op == "timespan":
		_choice(v, "filter.timespan", f"{where}[2]")
	elif op == "descendants of (inclusive)" and isinstance(v, list):
		# several groups: a record under any of them (a dashboard filter of several territories)
		v = [_text(x, f"{where}[2]") for x in _list(v, f"{where}[2]", least=1)]
	elif op in ("like", "not like", "descendants of (inclusive)"):
		_text(v, f"{where}[2]")
	else:
		_scalar(v, f"{where}[2]")
	return Filter(fieldname, op, v)


def parse_filters(value, where: str = "filters", any_of: bool = False) -> tuple[FilterItem, ...]:
	"""A list of filters, all of which hold. With `any_of`, an item may be `{"any": [...]}`, whose
	items may be filters or `{"all": [...]}` of filters."""
	return tuple(
		parse_filter_item(f, f"{where}[{i}]", 0 if any_of else None)
		for i, f in enumerate(_list(value, where))
	)


def parse_filter_item(value, where: str, depth: int | None) -> FilterItem:
	"""A filter, or at `depth` 0 an `any`, at 1 (inside an `any`) an `all`; None allows neither."""
	if not isinstance(value, dict):
		return parse_filter(value, where)
	kind = "any" if "any" in value else "all" if "all" in value else None
	if depth is None or kind is None:
		refuse(
			_("{0} must be [field, operator, value]: {1}").format(where, frappe.as_json(value))
			if depth is None
			else _('{0} must be [field, operator, value], or {{"any": [...]}}: {1}').format(
				where, frappe.as_json(value)
			)
		)
	if kind == "any" and depth != 0:
		refuse(_("{0}: an any inside an any is one any: put its filters in the outer one").format(where))
	if kind == "all" and depth != 1:
		refuse(_("{0}: all is for inside an any: every filter of the list holds already").format(where))
	shape, what = ("any_filter", _("any of these")) if kind == "any" else ("all_filter", _("all of these"))
	r = _Reader(value, where).object(shape, what)
	items = tuple(
		parse_filter_item(x, f"{where}.{kind}[{i}]", depth + 1 if kind == "any" else None)
		for i, x in enumerate(_list(r[kind], f"{where}.{kind}", MAX_ANY, least=2))
	)
	return AnyOf(items) if kind == "any" else AllOf(items)


def _literal(value, where: str, empty: str):
	"""A then or an else: a text or a number. An empty text is refused with `empty`."""
	if isinstance(value, str) and not value.strip():
		refuse(empty)
	if isinstance(value, str):
		return _text(value, where)
	if not isinstance(value, int | float) or isinstance(value, bool) or not math.isfinite(value):
		refuse(_("{0} must be a text or a number").format(where))
	return value


def _calculated(value, where: str, in_rows: bool) -> tuple[Calculated, ...]:
	columns = tuple(
		_column(c, f"{where}[{i}]", in_rows) for i, c in enumerate(_list(value, where, MAX_CALCULATED))
	)
	depths = {}
	for i, c in enumerate(columns):
		name = c.label or c.key
		if c.key in depths:
			refuse(_("{0}: the key {1} is used twice").format(where, frappe.bold(c.key)))
		later = {x.key for x in columns[i:]}
		inner = []
		for ref in c.names():
			if ref in later:
				refuse(
					_(
						"{0} reads {1}, which is not made before it: a new column reads only those above it"
					).format(frappe.bold(name), frappe.bold(ref))
				)
			if ref in depths:
				inner.append(depths[ref])
		depths[c.key] = 1 + max(inner, default=0)
		if depths[c.key] > MAX_CALCULATED_DEPTH:
			refuse(
				_("{0} reads new columns more than {1} deep").format(frappe.bold(name), MAX_CALCULATED_DEPTH)
			)
	return columns


def _column(value, where: str, in_rows: bool) -> Calculated:
	if not isinstance(value, dict):
		refuse(_("{0} must be an object").format(where))
	kinds = [k for k in CALCULATED_KINDS if k in value]
	if len(kinds) != 1:
		refuse(_("{0} needs exactly one of {1}").format(where, ", ".join(CALCULATED_KINDS)))
	kind = kinds[0]
	r = _Reader(value, where).object(CALCULATED_KINDS[kind], _("a new column ({0})").format(kind))
	key = _key(r.get("key"), f"{where}.key")
	label = _text(r.get("label"), f"{where}.label", required=False)
	name = label or key
	at = f"{where}.{kind}"
	match kind:
		case "if":
			branches = []
			for i, b in enumerate(_list(r["if"], at, MAX_BRANCHES, least=1)):
				x = _Reader(b, f"{at}[{i}]").object("branch", _("a branch"))
				when = parse_filters(x.get("when"), f"{at}[{i}].when", any_of=True)
				if not when:
					refuse(_("{0} needs a filter").format(f"{at}[{i}].when"))
				if "then" not in x:
					refuse(_("{0} needs then").format(f"{at}[{i}]"))
				then = _literal(x["then"], f"{at}[{i}].then", _("{0}: a branch gives a value").format(name))
				branches.append(Branch(when, then))
			otherwise = None
			if r.get("else") is not None:
				otherwise = _literal(
					r["else"], f"{where}.else", _("{0}: leave out else for Not set").format(name)
				)
			values = [b.then for b in branches] + ([otherwise] if otherwise is not None else [])
			if len({isinstance(v, str) for v in values}) > 1:
				refuse(_("{0}: the branches give text and a number").format(name))
			return IfColumn(key, tuple(branches), otherwise, label)
		case "days_between":
			sides = []
			for i, e in enumerate(_list(r["days_between"], at, 2, least=2)):
				if isinstance(e, dict):
					t = _Reader(e, f"{at}[{i}]").object("today", _("today"))
					if t.get("today") is not True:
						refuse(_("{0} must be true").format(f"{at}[{i}].today"))
					sides.append(None)
				else:
					sides.append(_path(e, f"{at}[{i}]"))
			if sides == [None, None]:
				refuse(_("{0}: both ends are today").format(name))
			return DaysBetween(key, sides[0], sides[1], label)
		case "first_set":
			paths = tuple(
				_path(p, f"{at}[{i}]")
				for i, p in enumerate(_list(r["first_set"], at, MAX_FIRST_SET, least=1))
			)
			otherwise = None
			if r.get("else") is not None:
				otherwise = _literal(
					r["else"], f"{where}.else", _("{0}: leave out else for Not set").format(name)
				)
			return FirstSet(key, paths, otherwise, label)
		case "arithmetic":
			formula = _text(r["arithmetic"], at, most=1000)
			parse_formula(formula)
			if "^" in formula:
				# a power is a formula's, over the values of a period; a row's column is + - * /
				refuse(_("{0}: a new column uses + - * /; a power is for a value's formula").format(name))
			refs = FORMULA_REF.findall(formula)
			if not refs:
				refuse(_("{0} names no field: put one in braces, as {{grand_total}}").format(name))
			for ref in refs:
				_path(ref, at)
			currency = _currency(r.get("currency"), f"{where}.currency")
			fmt = _choice(r.get("format", "number"), "arithmetic_column.format", f"{where}.format")
			if currency and fmt == "percent":
				refuse(_("{0}: a percent has no currency").format(where))
			return Arithmetic(
				key,
				formula,
				# a column that says its currency is an amount, as a value that says it is
				"currency" if currency else fmt,
				_int(r.get("precision"), f"{where}.precision", 0, 9, required=False),
				currency,
				label,
			)
		case "text":
			return TextColumn(
				key,
				_path(r["text"], at),
				_choice(r.get("take"), "text_column.take", f"{where}.take", required=False),
				_choice(r.get("case"), "text_column.case", f"{where}.case", required=False),
				label,
			)
		case "period":
			if not in_rows:
				refuse(
					_("{0}: a chart groups by one period, its time: a period column is for a list").format(
						name
					)
				)
			return PeriodColumn(
				key,
				_path(r["period"], at),
				_choice(r.get("interval"), "period_column.interval", f"{where}.interval"),
				label,
			)


def is_date(value) -> bool:
	if not isinstance(value, str) or not DATE.fullmatch(value):
		return False
	try:
		date.fromisoformat(value)
	except ValueError:
		return False
	return True


def parse_range(value, where: str = "time.range") -> TimeRange:
	if isinstance(value, dict) and "last" in value:
		r = _Reader(value, where).object("rolling_range", "a rolling range")
		if r.get("unit") == "fiscal_year":
			refuse(_("{0}: a fiscal year is this one or the last one: pick the dates for more").format(where))
		return RollingRange(
			_int(r.get("last"), f"{where}.last", 1, 1000),
			_choice(r.get("unit"), "rolling_range.unit", f"{where}.unit"),
			_choice(r.get("periods"), "rolling_range.periods", f"{where}.periods", required=False),
		)
	if isinstance(value, dict) and "calendar" in value:
		r = _Reader(value, where).object("calendar_range", "a calendar range")
		if r.get("unit") == "hour":
			refuse(
				_('{0}: this hour is not a calendar period: use {{"last": 1, "unit": "hour"}}').format(where)
			)
		return CalendarRange(
			_choice(r.get("calendar"), "calendar_range.calendar", f"{where}.calendar"),
			_choice(r.get("unit"), "calendar_range.unit", f"{where}.unit"),
		)
	r = _Reader(value, where).object("date_range", "a range")
	ends = []
	for end in ("from", "to"):
		v = r.get(end)
		if v is not None and not is_date(v):
			refuse(_("{0} must be a date as YYYY-MM-DD: {1}").format(f"{where}.{end}", repr(v)))
		ends.append(v)
	if not any(ends):
		refuse(_("{0} needs from, to or both").format(where))
	if all(ends) and ends[0] > ends[1]:
		refuse(_("{0} ends before it starts").format(where))
	return DateRange(*ends)


# a dashboard's period that drops each chart's own range
ANY_TIME = "any"


def parse_period(value, where: str = "time_range") -> TimeRange | str | None:
	"""A dashboard's period, as `Dashboard.time_range` stores it and its cards send it: the spec's
	`time.range` (JSON or its dict), `"any"` for any time, or none for each chart's own range."""
	if value in (ANY_TIME, f'"{ANY_TIME}"'):
		return ANY_TIME
	value = loads(value)
	if value is None or value == ANY_TIME:
		return value
	return parse_range(value, where)


def dump_period(period: TimeRange | str | None) -> dict | str | None:
	"""A period as `parse_period` reads it."""
	return dump_range(period) if period and period != ANY_TIME else period


def parse_compare(value, where: str = "compare") -> str | int | None:
	"""What a Number card's change is against, as a request says it (`options.Number.compare`): a
	request's form sends `{"periods": N}` as its JSON text."""
	if isinstance(value, str) and value.startswith("{"):
		value = loads(value)
	if isinstance(value, int) and not isinstance(value, bool):
		value = {"periods": value}
	return _period_kind(value or None, "options.Number.compare", where, required=False)


def parse_interval(value, where: str = "interval") -> str | None:
	"""An interval sent on its own, as a dashboard's "Show by" sends it; None for none."""
	return _choice(value or None, "time.interval", where, required=False)


def _time(value, where="time") -> Time:
	r = _Reader(value, where).object("time", "time")
	interval = _choice(r.get("interval"), "time.interval", f"{where}.interval", required=False)
	time_range = parse_range(r["range"], f"{where}.range") if r.get("range") is not None else None
	if not interval and not time_range:
		refuse(_("{0} needs an interval, a range or both").format(where))
	return Time(interval, time_range)


def _each_message(fieldname: str) -> str:
	return _('{0} holds a list: group by each of its values, as {{"field": "{1}", "each": true}}').format(
		frappe.bold(fieldname), fieldname
	)


def _group(value, where: str) -> Group:
	if isinstance(value, str):
		if value in EACH_FIELDS:
			refuse(_each_message(value))
		return FieldGroup(_path(value, where))
	if isinstance(value, dict) and "each" in value:
		r = _Reader(value, where).object("group", "a group by each value", ("ranges",))
		fieldname = _path(r.get("field"), f"{where}.field")
		if r["each"] is not True:
			refuse(_("{0} must be true").format(f"{where}.each"))
		if fieldname not in EACH_FIELDS:
			refuse(
				_("{0}: each value is for {1} only").format(
					f"{where}.field", ", ".join(f"{v!s} ({k})" for k, v in EACH_FIELDS.items())
				)
			)
		label = _text(r.get("label"), f"{where}.label", required=False)
		key = _key(r["key"], f"{where}.key") if r.get("key") is not None else EACH_KEYS[fieldname]
		return EachGroup(fieldname, key, label)
	r = _Reader(value, where).object("group", "a group in ranges", ("each",))
	fieldname = _path(r.get("field"), f"{where}.field")
	if fieldname in EACH_FIELDS:
		refuse(_each_message(fieldname))
	ranges = []
	for i, item in enumerate(_list(r.get("ranges"), f"{where}.ranges", MAX_RANGES, least=1)):
		at = f"{where}.ranges[{i}]"
		x = _Reader(item, at).object("group_range", "a range")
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
	r = _Reader(value, where).object("related", "a related value")
	aggregate = _choice(r.get("aggregate"), "related.aggregate", f"{where}.aggregate")
	fieldname = _path(r.get("field"), f"{where}.field", required=aggregate != "count")
	if fieldname and "." in fieldname:
		refuse(_("{0} must be a field of the related DocType itself").format(f"{where}.field"))
	link_field = _path(r.get("link_field"), f"{where}.link_field")
	if "." in link_field:
		refuse(_("{0} must be a field of the related DocType itself").format(f"{where}.link_field"))
	order_by = _path(r.get("order_by"), f"{where}.order_by", required=False)
	if order_by and aggregate not in ("first", "last"):
		refuse(_("{0}: order_by says which record is first or last; use it with first or last").format(where))
	if order_by and "." in order_by:
		refuse(_("{0} must be a field of the related DocType itself").format(f"{where}.order_by"))
	dataset = _text(r.get("dataset"), f"{where}.dataset", required=False)
	if dataset and r.get("doctype") is not None:
		refuse(_("{0} names a DocType or a Dataset, not both").format(where))
	if dataset and aggregate in ("first", "last") and not order_by:
		refuse(_("{0}: a Dataset's rows have no creation date: say which date orders them").format(where))
	if dataset and r.get("parent_doctype") is not None:
		refuse(_("{0}: a Dataset's rows have no parent").format(where))
	return Related(
		key=_key(r.get("key"), f"{where}.key"),
		doctype=None if dataset else _text(r.get("doctype"), f"{where}.doctype"),
		dataset=dataset,
		link_field=link_field,
		aggregate=aggregate,
		label=_text(r.get("label"), f"{where}.label", required=False),
		field=fieldname if aggregate != "count" else None,
		filters=parse_filters(r.get("filters"), f"{where}.filters"),
		via=_path(r.get("via"), f"{where}.via", required=False),
		parent_doctype=_text(r.get("parent_doctype"), f"{where}.parent_doctype", required=False),
		order_by=order_by,
	)


def _order(value, where: str, in_rows: bool = False) -> Order:
	if in_rows and isinstance(value, dict) and "values" in value:
		refuse(_("{0}: an order of your own is for a group's values: a list sorts by a column").format(where))
	r = _Reader(value, where).object("order", "an order")
	if not isinstance(r.get("by"), str) or not r["by"]:
		refuse(_("{0} must name a column").format(f"{where}.by"))
	values = None
	if r.get("values") is not None:
		at = f"{where}.values"
		values = tuple(
			_scalar(v, f"{at}[{i}]") for i, v in enumerate(_list(r["values"], at, MAX_ORDER_VALUES, least=1))
		)
		if len({frappe.as_json(v) for v in values}) != len(values):
			refuse(_("{0} names a value twice").format(at))
	return Order(r["by"], _choice(r.get("order", "asc"), "order.order", f"{where}.order"), values)


def _metric(value, where: str, part=False) -> Metric:
	if isinstance(value, str):
		refuse(
			_('{0} must be an object; a saved Metric is {{"metric": {1}}}').format(
				where, frappe.as_json(value)
			)
		)
	if not isinstance(value, dict):
		refuse(_("{0} must be an object").format(where))
	shape = "saved_metric" if "metric" in value else "formula" if "formula" in value else "metric"
	_not_read_yet(value, where)
	show_as = _choice(value.get("show_as"), f"{shape}.show_as", f"{where}.show_as", required=False)
	if part and show_as:
		refuse(_("{0}: a part of a formula has no show_as; give it to the formula").format(where))
	compare = _period_kind(value.get("compare"), f"{shape}.compare", f"{where}.compare", required=False)
	if compare and show_as not in NEEDS_TIME:
		refuse(
			_("{0}: compare says what a change is against; show it as a change or a % change").format(where)
		)
	offset = None
	if shape != "formula" and value.get("offset") is not None:
		offset = _period_kind(value["offset"], f"{shape}.offset", f"{where}.offset")
	if offset and compare:
		# the period a change compares is read once: a year before's change has no year before it here
		refuse(
			_("{0}: a value read a period before is not shown as a change; read it as it is").format(where)
		)
	label = _text(value.get("label"), f"{where}.label", required=False)
	if label and ("{" in label or "}" in label):
		refuse(_("{0} cannot hold braces").format(f"{where}.label"))

	def key(default):
		if value.get("key") is not None:
			return _key(value["key"], f"{where}.key")
		return key_of(default)

	if "metric" in value:
		_Reader(value, where).object("saved_metric", "a saved metric")
		name = _text(value.get("metric"), f"{where}.metric")
		filters = parse_filters(value.get("filters"), f"{where}.filters", any_of=True)
		field = _text(value.get("field"), f"{where}.field", required=False)
		aggregate = _choice(
			value.get("aggregate"), "saved_metric.aggregate", f"{where}.aggregate", required=False
		)
		if field and not aggregate:
			refuse(_("{0}.field: a saved metric reads another field only with aggregate").format(where))
		if field and aggregate == "count":
			refuse(_("{0}: a count reads no field").format(where))
		if aggregate and aggregate != "count" and not field:
			refuse(_("{0}: give the field it reads with {1}").format(where, aggregate))
		return SavedMetric(
			name, key(label or name), label, show_as, offset, compare, filters, field, aggregate
		)

	if "formula" in value:
		if part:
			refuse(_("{0}: a part of a formula cannot be a formula").format(where))
		r = _Reader(value, where).object("formula", "a formula")
		formula = _text(r.get("formula"), f"{where}.formula", most=1000)
		parse_formula(formula)
		parts = tuple(
			_metric(p, f"{where}.parts[{i}]", part=True)
			for i, p in enumerate(_list(r.get("parts"), f"{where}.parts", 10))
		)
		if not label and value.get("key") is None:
			refuse(_("{0} needs a key or a label").format(where))
		filters = parse_filters(r.get("filters"), f"{where}.filters", any_of=True)
		own = {p.key for p in parts}
		if filters and (other := [ref for ref in FORMULA_REF.findall(formula) if ref not in own]):
			# its filters narrow the values it holds; another value of the chart is that value's own
			refuse(
				_("{0}: a formula with filters narrows its own parts; {1} is no part of it").format(
					where, frappe.bold(other[0])
				)
			)
		k = key(label)
		return FormulaMetric(
			key=k,
			label=label or k,
			formula=formula,
			parts=parts,
			format=_choice(r.get("format", "number"), "formula.format", f"{where}.format"),
			precision=_int(r.get("precision"), f"{where}.precision", 0, 9, required=False),
			show_as=show_as,
			good_direction=_choice(
				r.get("good_direction"), "formula.good_direction", f"{where}.good_direction", required=False
			),
			compare=compare,
			filters=filters,
		)

	r = _Reader(value, where).object("metric", "a metric")
	aggregate = _choice(r.get("aggregate"), "metric.aggregate", f"{where}.aggregate")
	doctype, step, dataset = _source(r, where)
	if dataset and r.get("currency") is not None:
		refuse(_("{0}: a Dataset's value says its currency in its Currency column").format(where))
	if not label and value.get("key") is None:
		refuse(_("{0} needs a key or a label").format(where))
	k = key(label)
	filters = parse_filters(r.get("filters"), f"{where}.filters", any_of=True)
	date_field = _path(r.get("date_field"), f"{where}.date_field", required=False)
	over_time = _choice(r.get("over_time"), "metric.over_time", f"{where}.over_time", required=False)
	grain = _choice(r.get("grain"), "metric.grain", f"{where}.grain", required=False)
	if over_time == "to_date":
		_check_balance(label or k, aggregate, date_field, filters, show_as)
	_check_snapshot(label or k, over_time, grain, date_field, show_as)
	if over_time == "ever":
		_check_ever(label or k, aggregate, r)
	convert = _convert(r.get("convert"), f"{where}.convert", aggregate, step, date_field)
	return AggregateMetric(
		key=k,
		label=label or k,
		aggregate=aggregate,
		doctype=doctype,
		step=step,
		dataset=dataset,
		parent_doctype=_text(r.get("parent_doctype"), f"{where}.parent_doctype", required=False),
		field=_path(r.get("field"), f"{where}.field", required=aggregate != "count"),
		filters=filters,
		date_field=date_field,
		**_amount(
			_choice(r.get("format", "number"), "metric.format", f"{where}.format"),
			_currency(r.get("currency"), f"{where}.currency"),
			aggregate,
			bool(step),
			where,
		),
		precision=_int(r.get("precision"), f"{where}.precision", 0, 9, required=False),
		show_as=show_as,
		good_direction=_choice(
			r.get("good_direction"), "metric.good_direction", f"{where}.good_direction", required=False
		),
		over_time=over_time,
		grain=grain,
		offset=offset,
		compare=compare,
		convert=convert,
	)


def _convert(value, where: str, aggregate: str, step: str | None, date_field: str | None):
	"""`{"to": "USD", "rates": {"dataset": "Rates"}}` or `{"doctype": "Currency Exchange"}`: a
	DocType's or a Dataset's sum, average, lowest or highest of an amount, each row converted at the
	rate on its own date (`date_field`). An earlier step's value says its own currency."""
	if value is None:
		return None
	r = _Reader(value, where).object("convert", _("a conversion"))
	if step:
		refuse(_("{0}: an amount is read in one currency on a DocType's or a Dataset's value").format(where))
	if aggregate not in ("sum", "avg", "min", "max"):
		refuse(_("{0}: only a sum, an average, a lowest or a highest is read in one currency").format(where))
	if not date_field:
		refuse(
			_("{0}: each row converts at the rate on its own date: give the value a date_field").format(where)
		)
	to = r.get("to")
	if not is_currency_code(to):
		refuse(_("{0}.to must be a currency code, such as USD").format(where))
	rates = _Reader(r.get("rates"), f"{where}.rates").object("rates", _("where the rates are read"))
	if ("dataset" in rates) == ("doctype" in rates):
		refuse(_("{0}.rates names one of a dataset and a doctype").format(where))
	if "doctype" in rates:
		return Convert(to, _text(rates.get("doctype"), f"{where}.rates.doctype"), "DocType")
	return Convert(to, _text(rates.get("dataset"), f"{where}.rates.dataset"))


def _not_read_yet(value: dict, where: str):
	"""A reading over time a later version adds (each record's last row) is refused as not read yet,
	so a person or an agent who asks for it learns it is coming, not that the word is wrong."""
	if value.get("over_time") == "last":
		refuse(
			_(
				"{0}: each record's last row (over_time last) is not read yet; a balance reads every row up to each period's end, over_time to_date"
			).format(where)
		)
	for key in ("per", "latest_by"):
		if key in value:
			refuse(
				_(
					"{0} is not read yet: it goes with each record's last row, which a later version reads"
				).format(frappe.bold(f"{where}.{key}" if where else key))
			)


def _check_balance(label: str, aggregate: str, date_field: str | None, filters, show_as: str | None):
	"""A balance (`over_time: to_date`) adds up every row up to each period's end: a sum or a count,
	read by its date field, never cut by a filter on that date, and never run again as a total."""
	if aggregate not in ("sum", "count"):
		refuse(
			_(
				"{0} is a balance: it adds up every row up to each period's end, so it is a sum or a count"
			).format(frappe.bold(label))
		)
	if not date_field:
		refuse(
			_("{0} is a balance: give it the date its rows are read up to, as date_field").format(
				frappe.bold(label)
			)
		)
	if any(date_field in filter_fields(f) for f in filters):
		refuse(balance_date_filter_words())
	if show_as == "running_total":
		refuse(balance_runs_words(label))


# what a value over every row of its group at any time may be: one that is no amount
EVER_AGGREGATES = ("count", "count_distinct", "min", "max")


def _check_ever(label: str, aggregate: str, r):
	"""A value at any time (`over_time: ever`) is the same in every period: it has no change, no
	period before and no grain; it counts, or reads a first or a last value."""
	if aggregate not in EVER_AGGREGATES:
		refuse(
			_("{0}: a value at any time (over_time ever) is a {1}").format(label, ", ".join(EVER_AGGREGATES))
		)
	for name in ("show_as", "offset", "compare", "grain", "convert"):
		if r.get(name) is not None:
			refuse(_("{0}: a value at any time (over_time ever) takes no {1}").format(label, name))


def _check_snapshot(label: str, over_time: str | None, grain: str | None, date_field, show_as):
	"""A snapshot (`over_time: snapshot`) states a level for each period of its `grain`, by its date
	field; it is never run again as a total. A grain says nothing without it."""
	if over_time != "snapshot":
		if grain:
			refuse(
				_(
					"{0}: a grain goes with a level read at each period's last grain, over_time snapshot"
				).format(frappe.bold(label))
			)
		return
	if not grain:
		refuse(
			_("{0} is a level: give the period each row states it for, as grain (such as month)").format(
				frappe.bold(label)
			)
		)
	if not date_field:
		refuse(
			_("{0} is a level: give it the date that says which {1} each row is for, as date_field").format(
				frappe.bold(label), grain
			)
		)
	if show_as == "running_total":
		refuse(level_runs_words(label))


def level_runs_words(label: str) -> str:
	return _("{0} is a level at each period's end: a running total would add it up again").format(
		frappe.bold(label)
	)


def finer_than_grain(interval: str | None, grain: str | None) -> bool:
	"""Whether a period is shorter than a snapshot's grain: a week of a monthly level is not known."""
	return bool(interval and grain) and GRAIN_ORDER.index(interval) < GRAIN_ORDER.index(grain)


def grain_words(label: str, grain: str) -> str:
	return _("{0} is read by {1}: group by {1} or longer").format(frappe.bold(label), _(grain))


def balance_date_filter_words() -> str:
	return _(
		"A number read at each period's end counts every row up to it, so its date is not filtered: pick the period instead"
	)


def balance_runs_words(label: str) -> str:
	return _("{0} is read at each period's end: it already counts everything before").format(
		frappe.bold(label)
	)


def _source(r: dict, where: str) -> tuple[str | None, str | None, str | None]:
	"""What a metric or a rows query reads: one of a DocType, an earlier step and a Dataset. Only a
	DocType's rows are a child table's, read through a `parent_doctype`."""
	doctype = _text(r.get("doctype"), f"{where}.doctype", required=False)
	step = _text(r.get("step"), f"{where}.step", required=False, most=MAX_STEP_NAME)
	dataset = _text(r.get("dataset"), f"{where}.dataset", required=False)
	if sum(map(bool, (doctype, step, dataset))) != 1:
		refuse(_("{0} needs one of doctype, step and dataset").format(where or _("The source")))
	if step and r.get("parent_doctype"):
		refuse(_("{0}: a step has no parent_doctype").format(where))
	if dataset and r.get("parent_doctype"):
		refuse(_("{0}: a Dataset has no parent_doctype").format(where))
	return doctype, step, dataset


def is_currency_code(value) -> bool:
	"""Whether a spec's currency, or a currency path, is a code (`INR`) rather than a field."""
	return isinstance(value, str) and bool(CURRENCY_CODE.fullmatch(value))


def _currency(value, where: str) -> str | None:
	"""A currency as a spec says it: a code (`INR`), or a field or path whose values say it."""
	if value is None or is_currency_code(value):
		return value
	return _path(value, where)


def _amount(fmt: str, currency: str | None, aggregate: str, step: bool, where: str) -> dict:
	"""A value's format and currency: one that says its currency is an amount, as a Currency field
	is; a count, a percent and a step's value say none (the step's own value says it)."""
	if not currency:
		return {"format": fmt}
	if aggregate in ("count", "count_distinct"):
		refuse(_("{0}: a count is not an amount: it has no currency").format(where))
	if fmt == "percent":
		refuse(_("{0}: a percent has no currency").format(where))
	if step:
		refuse(_("{0}: a step's value says its currency in the step").format(where))
	return {"format": "currency", "currency": currency}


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
	r = _Reader(value, where).object("query", "a query", ("steps", "version") if in_step else ())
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
	rank_by = None
	if r.get("rank_by") is not None:
		rank_by = tuple(
			_order(o, f"{at('rank_by')}[{i}]")
			for i, o in enumerate(_list(r["rank_by"], at("rank_by"), MAX_ORDERS, least=1))
		)
	spec = Spec(
		metrics=metrics,
		group_by=group_by,
		time=_time(r["time"], at("time")) if r.get("time") is not None else None,
		filters=parse_filters(r.get("filters"), at("filters"), any_of=True),
		related=related,
		order_by=order_by,
		limit=_int(r.get("limit"), at("limit"), 1, MAX_LIMIT, required=False),
		rank_by=rank_by,
		other=_bool(r["other"], at("other")) if "other" in r else False,
		calculated=_calculated(r.get("calculated"), at("calculated"), in_rows=False),
	)
	_check_names(spec, where)
	if spec.rank_by and not spec.limit:
		refuse(_("{0}: rank_by picks which rows a limit keeps: give limit").format(where or _("The query")))
	_check_other(spec)
	if in_step and spec.other:
		# a later step reads the step's groups: "Other" would be read as one of them
		refuse(
			_(
				"{0}: the rest as Other shows only on the last step; a step that reads this one would take Other for a group"
			).format(step_name or where)
		)
	return spec


def _check_other(spec: Spec):
	"""The rest as one row is one right number for each value: the query run again over the records
	of the groups left out. So it takes a limit, one grouping of a field's values besides the time,
	and no value that is a share or a change, which the rest's row cannot be."""
	if not spec.other:
		return
	if not spec.limit:
		refuse(_("The rest as Other needs a limit: how many groups show before it"))
	if len(spec.group_by) != 1:
		refuse(_("The rest as Other takes one grouping besides the time"))
	group = spec.group_by[0]
	if isinstance(group, RangeGroup):
		refuse(_("{0} is in ranges: each range shows, and none is left over").format(frappe.bold(group.key)))
	if isinstance(group, EachGroup):
		refuse(_("A record can be in several {0}: the rest is not one row").format(frappe.bold(group.key)))
	for m in spec.metrics:
		if m.show_as:
			refuse(
				_("{0} is a share or a change: the rest as Other has no one number for it").format(
					frappe.bold(m.label or m.key)
				)
			)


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
	for c in spec.calculated:
		claim(c.key, "calculated")
	groups = set()
	for g in spec.group_by:
		if g.key in groups:
			refuse(_("{0} is grouped by twice").format(frappe.bold(g.key)))
		groups.add(g.key)
		# a result column is named by its key: a group's and a metric's cannot be one; a group by a
		# related value or a new column is that value's column
		if keys.get(g.key) not in ("related", "calculated"):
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
		for p in (m, *getattr(m, "parts", ())):
			if periods_back(getattr(p, "offset", None)) and not spec.interval:
				refuse(previous_needs_time_words(p.key))
	_check_formula_cycles(spec)
	columns = metric_keys | groups | ({PERIOD} if spec.interval else set())
	labels = {m.key: m.label for m in spec.metrics}
	for o in (*spec.order_by, *(spec.rank_by or ())):
		if o.by not in columns:
			refuse(
				_(
					"The sort is on {0}, which is not a column of the result: sort by a value or a group"
				).format(frappe.bold(o.by))
			)
		if o.values is None:
			continue
		if o.by in metric_keys:
			refuse(
				_("An order of your own is for a group's values: {0} is a number").format(
					frappe.bold(labels[o.by])
				)
			)
		if o.by not in groups:
			refuse(_("An order of your own is for a group's values: the time axis runs in its order"))
		if o.by in spec.range_groups():
			refuse(
				_("{0} keeps the order of its ranges: arrange the ranges instead").format(frappe.bold(o.by))
			)


def previous_needs_time_words(key: str) -> str:
	return _("{0} is the value of the period before: give time.interval").format(key)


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


def _stored(kind: str) -> dict:
	"""What the messages call a stored value of each kind."""
	return {
		"query": {
			"what": _("A query"),
			"newer": _("This query was made by a newer version of Frappe: {0}"),
			"newer_version": _(
				"This query is of version {0}, made by a newer version of Frappe; this one reads up to {1}"
			),
			"old": _("A query of version {0} cannot be read"),
		},
		"rows": {
			"what": _("A rows query"),
			"newer": _("This rows query was made by a newer version of Frappe: {0}"),
			"newer_version": _(
				"This rows query is of version {0}, made by a newer version of Frappe; this one reads up to {1}"
			),
			"old": _("A rows query of version {0} cannot be read"),
		},
		"options": {
			"what": _("A chart's options"),
			"newer": _("This chart's drawing was made by a newer version of Frappe: {0}"),
			"newer_version": _(
				"This chart's drawing is of version {0}, made by a newer version of Frappe; this one draws up to {1}"
			),
			"old": _("A chart's options of version {0} cannot be read"),
		},
		"dashboard_filters": {
			"what": _("A dashboard's filters"),
			"newer": _("This dashboard's filters were made by a newer version of Frappe: {0}"),
			"newer_version": _(
				"This dashboard's filters are of version {0}, made by a newer version of Frappe; this one reads up to {1}"
			),
			"old": _("A dashboard's filters of version {0} cannot be read"),
		},
		"metric": {
			"what": _("A Metric"),
			"newer": _("This Metric was made by a newer version of Frappe: {0}"),
			"newer_version": _(
				"This Metric is of version {0}, made by a newer version of Frappe; this one reads up to {1}"
			),
			"old": _("A Metric of version {0} cannot be read"),
		},
	}[kind]


def _read(value, kind: str, read: Callable[[dict], Any]):
	"""`read` of a stored or posted value, upgraded first when it is of an older version. One of a
	newer version is refused with the first thing this version's reader refuses in it, or, when it
	reads it all, with the two versions: a newer version can change what a place means."""
	words = _stored(kind)
	if not isinstance(value, dict):
		refuse(_("{0} must be an object").format(words["what"]))
	if "version" not in value and kind != "options":
		refuse(_("{0} needs its version: {1}").format(words["what"], frappe.bold('"version": 1')))
	# options stored before they had a version are version 1
	version = value.get("version", 1)
	if not isinstance(version, int) or isinstance(version, bool) or version < 0:
		refuse(_("version must be a whole number: {0}").format(repr(version)))
	if version > CURRENT_VERSION:
		token = _newer.set(True)
		try:
			read(value)
		except SpecError as e:
			frappe.clear_last_message()
			refuse(words["newer"].format(str(e)))
		finally:
			_newer.reset(token)
		refuse(words["newer_version"].format(version, CURRENT_VERSION))
	return read(upgrade(value, kind))


def upgrade(value: dict, kind: str = "query") -> dict:
	"""A stored value of an older version, brought to the current one, one version at a time."""
	version = value.get("version", 1)
	while version < CURRENT_VERSION:
		if version not in UPGRADES[kind]:
			refuse(_stored(kind)["old"].format(version))
		value = UPGRADES[kind][version].rewrite(dict(value))
		version += 1
		value["version"] = version
	return value


def _lowest_version(read: Callable[[dict], Any], body: dict) -> int:
	"""The lowest version of Frappe that reads `body`: the highest `KEY_VERSIONS` entry among the
	places and values its reader meets in it."""
	seen = set()
	token = _seen.set(seen)
	try:
		read(body)
	finally:
		_seen.reset(token)
	return max((KEY_VERSIONS[p] for p in seen), default=1)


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
	return _read(loads(value), "query", _query)


def _query(value: dict) -> Spec:
	spec = _spec(value, "", in_step=False)
	steps = _steps(value.get("steps"))
	spec = replace(spec, steps=steps)
	_check_steps(spec, steps)
	return spec


def parse_source(value, where="source") -> Source:
	r = _Reader(value, where).object("source", "a source")
	doctype, step, dataset = _source(r, where)
	return Source(
		doctype, _text(r.get("parent_doctype"), f"{where}.parent_doctype", required=False), step, dataset
	)


def parse_rows(value) -> Rows:
	"""What a table of a source's rows reads."""
	return _read(loads(value), "rows", _rows)


def _rows(value: dict) -> Rows:
	r = _Reader(value, "").object("rows", "a rows query")
	source = parse_source(r.get("source"))
	columns = tuple(_path(c, f"columns[{i}]") for i, c in enumerate(_list(r.get("columns"), "columns", 200)))
	related = tuple(
		_related(x, f"related[{i}]") for i, x in enumerate(_list(r.get("related"), "related", 10))
	)
	calculated = _calculated(r.get("calculated"), "calculated", in_rows=True)
	keys = [x.key for x in (*related, *calculated)]
	if len(set(keys)) != len(keys):
		refuse(_("related and calculated: a key is used twice"))
	steps = _steps(r.get("steps"))
	time_range = None
	if r.get("time") is not None:
		t = r["time"]
		if isinstance(t, dict) and "interval" in t:
			refuse(_("time.interval: a list has no time axis: show a date by its period as a new column"))
		time_range = _time(t).range
	date_field = _path(r.get("date_field"), "date_field", required=False)
	if time_range and not date_field:
		refuse(_("time.range needs date_field: the date the list's period is read on"))
	rows = Rows(
		source=source,
		columns=columns,
		filters=parse_filters(r.get("filters"), any_of=True),
		related=related,
		order_by=tuple(
			_order(o, f"order_by[{i}]", in_rows=True)
			for i, o in enumerate(_list(r.get("order_by"), "order_by", MAX_ORDERS))
		),
		steps=steps,
		calculated=calculated,
		date_field=date_field,
		range=time_range,
		limit=_int(r.get("limit"), "limit", 1, MAX_LIMIT, required=False),
	)
	if source.step:
		_check_steps(Spec(metrics=(AggregateMetric("x", "x", "count", step=source.step),)), steps)
	return rows


def parse_dashboard_filters(value) -> list[dict]:
	"""A dashboard's filters as `Dashboard.filters_json` stores them, `{"version": 1, "filters": [...]}`;
	no text is no filter. Each filter is an object, of which `api.clean_filters` keeps what it reads."""
	value = loads(value)
	if value is None:
		return []
	return _read(value, "dashboard_filters", _dashboard_filters)


def parse_dashboard_compare(value) -> str | None:
	"""What every Number card on the dashboard compares with while it is set (`compare`: `year`, the
	same days a year before), as `Dashboard.filters_json` stores it; None leaves each card its own."""
	value = loads(value)
	if value is None:
		return None
	return _read(value, "dashboard_filters", _dashboard_options)[1]


def _dashboard_options(value: dict) -> tuple[list[dict], str | None]:
	r = _Reader(value, "").object("dashboard_filters", "a dashboard's filters")
	filters = _list(r.get("filters"), "filters")
	for i, f in enumerate(filters):
		if not isinstance(f, dict):
			refuse(_("{0} must be an object").format(f"filters[{i}]"))
	compare = _period_kind(r.get("compare"), "dashboard_filters.compare", "compare", required=False)
	return filters, compare


def _dashboard_filters(value: dict) -> list[dict]:
	return _dashboard_options(value)[0]


def dump_dashboard_filters(filters: list[dict], compare: str | None = None) -> dict:
	"""What `Dashboard.filters_json` stores, with the lowest version that reads it."""
	body = {"filters": filters, **({"compare": dump_period_kind(compare)} if compare else {})}
	return {"version": _lowest_version(_dashboard_filters, body), **body}


def parse_chart_type(value) -> str:
	"""A Chart's type, as this version draws it."""
	return _choice(value, "chart.chart_type", "chart_type")


def refuse_overlapping_ranges(spec: Spec) -> None:
	"""Refuse a group in ranges, in the spec or any of its steps, whose ranges share more than an
	end, in the words of Explore's ranges editor. A value in two ranges is counted in the first
	only, so the second's group would be short with no word. Ranges that only touch, as steps do
	(0-50,000, 50,000-1,00,000), give the shared end to the first and stand. Called where a
	chart is saved, so Flow and the API meet it; a query of a spec saved before still reads its
	ranges first-wins (`terms.range_case`), with no version step (ticket 154)."""
	for g in spec.group_by:
		if isinstance(g, RangeGroup) and (both := ranges_overlap(g.ranges)):
			i, j, held = both
			refuse(
				_("{0}: ranges {1} and {2} both hold {3}: a value can be in one range only").format(
					frappe.bold(g.label or g.key), i + 1, j + 1, said_number(held)
				)
			)
	for step in spec.steps.values():
		refuse_overlapping_ranges(step)


def said_number(n: float) -> str:
	"""A number as the site writes it, "1" not "1.000"; 0 for ranges open at both ends."""
	n = 0 if math.isinf(n) else n
	return frappe.utils.fmt_money(n, precision=0 if float(n).is_integer() else None)


def ranges_overlap(ranges) -> tuple[int, int, float] | None:
	"""The first two ranges that share more than an end, as their places and a number both hold
	(island `ranges.js` `ranges_overlap`, the one rule on both sides); None when none do."""
	ends = [
		(float("-inf") if r.start is None else r.start, float("inf") if r.end is None else r.end)
		for r in ranges
	]
	for i, (a, b) in enumerate(ends):
		for j in range(i + 1, len(ends)):
			c, d = ends[j]
			lo, hi = max(a, c), min(b, d)
			# both ends are in a range: a one-number range on another's end is in both too
			if lo < hi or (lo == hi and (a == b or c == d)):
				starts = [x for x in (ranges[i].start, ranges[j].start) if x is not None]
				return i, j, max(starts) if starts else min(b, d)
	return None


def parse_stored(value, chart_type: str) -> Spec | Rows:
	"""What a Chart of `chart_type` holds: a rows query for a List, a query for any other type. Its
	type is read as a value of the stored spec, so a type a newer version adds is refused as one."""

	def read(v):
		if parse_chart_type(chart_type) == "List":
			return _rows(v)
		return _query(v)

	value = loads(value)
	kind = "rows" if chart_type == "List" else "query"
	if chart_type in values_at("chart.chart_type") and isinstance(value, dict):
		if chart_type == "List" and "metrics" in value:
			refuse(_("A List chart holds a list of rows, not numbers: use another chart type for them"))
		if chart_type != "List" and "source" in value:
			refuse(_("A list of rows is a List chart: {0} draws numbers").format(_(chart_type)))
	return _read(value, kind, read)


def dump_stored(stored: Spec | Rows, chart_type: str) -> dict:
	"""What a Chart of `chart_type` stores, with the lowest version that reads it as one."""
	out = dump_rows(stored) if isinstance(stored, Rows) else dump(stored)
	body = {k: v for k, v in out.items() if k != "version"}

	def read(v):
		parse_chart_type(chart_type)
		return _rows(v) if isinstance(stored, Rows) else _query(v)

	return {"version": _lowest_version(read, body), **body}


def parse_steps(value) -> dict[str, Spec]:
	"""A spec's `steps` sent on their own, with what reads them (describe a step's columns)."""
	steps = _steps(loads(value))
	for name in steps:
		_check_steps(Spec(metrics=(AggregateMetric("x", "x", "count", step=name),)), steps)
	return steps


# a chart's options

# the options' keys before version 1, refused by name
OLD_OPTION_KEYS = {"limit": "max_series"}


def loads_options(value):
	"""A chart's options as stored or sent: JSON text, or the value itself; `{}` for none."""
	if isinstance(value, str):
		if not value.strip():
			return {}
		try:
			value = json.loads(value)
		except ValueError as e:
			refuse(_("Options must be valid JSON: {0}").format(str(e)))
	return {} if value is None else value


def parse_options(value, chart_type: str) -> dict:
	"""A chart's options as its type draws them, `{}` when it has none. Refuses a key or a value its
	type does not draw: an option ignored in silence draws other numbers."""
	value = loads_options(value)
	if value == {}:
		return {}
	return _read(value, "options", lambda v: _options(v, chart_type))


def options_of_type(options: dict, chart_type: str) -> dict:
	"""The options a chart keeps as one of `chart_type`: a key only other types draw goes with the
	type it was set on. One no type draws stays, for the reader to refuse."""
	keys = set(keys_at(f"options.{chart_type}"))
	elsewhere = {p.split(".")[2] for p in KEY_VERSIONS if p.startswith("options.") and "=" not in p}
	return {k: v for k, v in options.items() if k in keys or k not in elsewhere}


def _options(value: dict, chart_type: str) -> dict:
	shape = f"options.{chart_type}"
	if not keys_at(shape):
		refuse(_("{0} is not a chart type").format(frappe.bold(repr(chart_type))))
	for old, new in OLD_OPTION_KEYS.items():
		if old in value:
			refuse(_("{0} is not a key of this version: use {1}").format(frappe.bold(f"options.{old}"), new))
	r = _Reader(value, "options").object(shape, _("a {0} chart's options").format(_(chart_type)))
	out = {}
	for k, v in r.items():
		at = f"options.{k}"
		match k:
			case "version":
				continue
			case "explore":
				_explore(v, at)
			case "title" | "x_label" | "y_label" | "color":
				_text(v, at)
			case "description":
				_text(v, at, most=1000)
			case "y_min":
				_number(v, at)
			case (
				"show_values"
				| "show_legend"
				| "show_period"
				| "sparkline"
				| "area"
				| "totals"
				| "total_column"
				| "filter_row"
				| "axis_to_range_end"
			):
				_bool(v, at)
			case "trend":
				# the values' keys: the table draws them plain when it is not read across a time
				for i, key in enumerate(_list(v, at, 20, least=1)):
					_key(key, f"{at}[{i}]")
				if len(set(v)) < len(v):
					refuse(_("{0} names a value twice").format(at))
			case "across":
				# a result column's key: the table draws it plain when the result has no such column
				_key(v, at)
			case "drill_by":
				# a column of the value's source, or through its Links: whether the reader may read it is
				# asked when it opens, so a column they may not read opens the rows instead
				_path(v, at)
			case "stacked":
				# stacked, or each category's stack to 100%
				if not isinstance(v, bool):
					_choice(v, f"{shape}.stacked", at)
			case "series":
				if not isinstance(v, dict) or not v:
					refuse(_("{0} must be an object of a value's key and how it is drawn").format(at))
				for key, how in v.items():
					where = f"{at}.{_key(key, at)}"
					_Reader(how, where).object("chart_series", _("a series"))
					_choice(how.get("type"), "chart_series.type", f"{where}.type", required=False)
					_choice(how.get("axis"), "chart_series.axis", f"{where}.axis", required=False)
					_choice(how.get("color"), "chart_series.color", f"{where}.color", required=False)
					if chart_type == "Row" and (
						how.get("type", "bar") != "bar" or how.get("axis", "y") != "y"
					):
						# a Row draws bars on one axis: a series differs by its colour alone
						refuse(_("{0}: a Row chart draws each series as a bar on one axis").format(where))
			case "reference_lines":
				for i, line in enumerate(_list(v, at, 5, least=1)):
					where = f"{at}[{i}]"
					_Reader(line, where).object("reference_line", _("a reference line"))
					if line.get("value") is None:
						refuse(_("{0} needs a value").format(where))
					_number(line["value"], f"{where}.value")
					_text(line.get("label"), f"{where}.label", required=False)
			case "shape":
				_choice(v, f"{shape}.shape", at)
			case "color_scale":
				if not isinstance(v, dict) or not v:
					refuse(_("{0} must be an object of a value's key and its scale").format(at))
				for key, scale in v.items():
					_choice(scale, f"{shape}.color_scale", f"{at}.{_key(key, at)}")
			case "palette":
				if isinstance(v, list):
					for i, color in enumerate(_list(v, at, 20, least=1)):
						_text(color, f"{at}[{i}]")
				else:
					_choice(v, f"{shape}.palette", at)
			case "max_series":
				_int(v, at, 1, 1000)
			case "compare":
				# what a Number card's change is against
				v = dump_period_kind(_period_kind(v, f"{shape}.compare", at))
			case _:
				refuse(_("{0} has no reader").format(at))
		out[k] = v
	return out


# writing


def dump(spec: Spec) -> dict:
	"""The canonical JSON of a spec, `parse(dump(spec)) == spec`, with the lowest version that
	reads it."""
	out = _dump_spec(spec)
	if steps := query_steps(spec.steps):
		out["steps"] = {name: _dump_spec(s) for name, s in steps.items()}
	return {"version": _lowest_version(_query, out), **out}


def dump_rows(rows: Rows) -> dict:
	"""The canonical JSON of a rows query, `parse_rows(dump_rows(rows)) == rows`, with the lowest
	version that reads it."""
	out = {
		"source": _clean(
			{
				"doctype": rows.source.doctype,
				"parent_doctype": rows.source.parent_doctype,
				"step": rows.source.step,
				"dataset": rows.source.dataset,
			}
		),
		**_clean(
			{
				"columns": list(rows.columns),
				"calculated": [dump_column(c) for c in rows.calculated],
				"filters": [dump_filter(f) for f in rows.filters],
				"related": [_dump_related(r) for r in rows.related],
				"order_by": [dump_order(o) for o in rows.order_by],
				"date_field": rows.date_field,
				"time": {"range": dump_range(rows.range)} if rows.range else None,
				"limit": rows.limit,
			}
		),
	}
	if steps := query_steps(rows.steps):
		out["steps"] = {name: _dump_spec(s) for name, s in steps.items()}
	return {"version": _lowest_version(_rows, out), **out}


def query_steps(steps: dict) -> dict[str, Spec]:
	"""A spec's steps that are queries: those a person made, not a query's own for a Dataset."""
	return {name: s for name, s in steps.items() if isinstance(s, Spec)}


def dump_step(spec: Spec | DatasetStep | DocTypeStep) -> dict:
	"""The canonical JSON of a step's query, as it sits in a spec's `steps`: no version of its own.
	A Dataset's step, a query's own, is said by its Dataset; a DocType's rows by the DocType."""
	if isinstance(spec, DatasetStep):
		return {"dataset": spec.dataset}
	if isinstance(spec, DocTypeStep):
		return {"doctype": spec.doctype, "fields": list(spec.fields)}
	return _dump_spec(spec)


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
		out["filters"] = [dump_filter(f) for f in spec.filters]
	if spec.calculated:
		out["calculated"] = [dump_column(c) for c in spec.calculated]
	if spec.related:
		out["related"] = [_dump_related(r) for r in spec.related]
	if spec.order_by:
		out["order_by"] = [dump_order(o) for o in spec.order_by]
	if spec.limit:
		out["limit"] = spec.limit
	if spec.limit and spec.rank_by:
		out["rank_by"] = [dump_order(o) for o in spec.rank_by]
	if spec.other:
		out["other"] = True
	return out


def dump_order(o: Order) -> dict:
	out = {"by": o.by, "order": o.order}
	if o.values is not None:
		out["values"] = list(o.values)
	return out


def _clean(d: dict) -> dict:
	return {k: v for k, v in d.items() if v not in (None, (), [], "")}


def dump_metric(m: Metric) -> dict:
	if isinstance(m, SavedMetric):
		return _clean(
			{
				"metric": m.metric,
				"key": m.key,
				"label": m.label,
				"show_as": m.show_as,
				"offset": dump_period_kind(m.offset),
				"compare": dump_period_kind(m.compare),
				"filters": [dump_filter(f) for f in m.filters],
				"field": m.field,
				"aggregate": m.aggregate,
			}
		)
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
				"compare": dump_period_kind(m.compare),
				"good_direction": m.good_direction,
				"filters": [dump_filter(f) for f in m.filters],
			}
		)
	return _clean(
		{
			**common,
			"doctype": m.doctype,
			# while a query runs, a metric on a Dataset reads it as a step of its own: it is stored as read
			"step": None if m.dataset else m.step,
			"dataset": m.dataset,
			"parent_doctype": m.parent_doctype,
			"aggregate": m.aggregate,
			"field": m.field,
			"filters": [dump_filter(f) for f in m.filters],
			"date_field": m.date_field,
			"format": m.format if m.format != "number" else None,
			"precision": m.precision,
			"currency": m.currency,
			"over_time": m.over_time,
			"grain": m.grain,
			"show_as": m.show_as,
			"offset": dump_period_kind(m.offset),
			"compare": dump_period_kind(m.compare),
			"good_direction": m.good_direction,
			"convert": {"to": m.convert.to, "rates": {m.convert.rates_kind.lower(): m.convert.rates}}
			if m.convert
			else None,
		}
	)


def dump_filter(f: FilterItem):
	if isinstance(f, AnyOf):
		return {"any": [dump_filter(x) for x in f.items]}
	if isinstance(f, AllOf):
		return {"all": [dump_filter(x) for x in f.items]}
	return f.as_list()


def without_values(stored):
	"""A stored spec, or a part of one, with no value it compares or lists, which can name a record:
	no filters, no order of one's own, and a new column's branches tell only which fields they test.
	What is left still reads as a spec of the same metrics and sources."""
	if isinstance(stored, list):
		return [without_values(x) for x in stored]
	if not isinstance(stored, dict):
		return stored
	out = {}
	for k, v in stored.items():
		if k == "filters":
			# a variant or a share is its filters: it keeps the fields they test, as a new column's
			# branches, so it still reads as one
			if ("metric" in stored or "formula" in stored) and (fields := _filtered_fields(v)):
				out[k] = [[field, "is", "set"] for field in fields]
			continue
		if k == "values" and "by" in stored:
			continue
		if k == "when":
			v = [[field, "is", "set"] for field in _filtered_fields(v)]
		out[k] = without_values(v)
	return out


def _filtered_fields(filters) -> list[str]:
	"""The fields a stored list of filters names, in order, once each."""
	fields = []
	for f in filters if isinstance(filters, list) else ():
		if isinstance(f, dict):
			fields += _filtered_fields(next(iter(f.values()), None))
		elif isinstance(f, list) and f and isinstance(f[0], str):
			fields.append(f[0])
	return list(dict.fromkeys(fields))


def dump_column(c: Calculated) -> dict:
	out = {"key": c.key, "label": c.label}
	match c:
		case IfColumn():
			out["if"] = [{"when": [dump_filter(f) for f in b.when], "then": b.then} for b in c.branches]
			out["else"] = c.otherwise
		case DaysBetween():
			out["days_between"] = [p if p else {"today": True} for p in (c.start, c.end)]
		case FirstSet():
			out["first_set"] = list(c.paths)
			out["else"] = c.otherwise
		case Arithmetic():
			out.update(
				arithmetic=c.formula,
				format=c.format if c.format != "number" else None,
				precision=c.precision,
				currency=c.currency,
			)
		case TextColumn():
			out.update(text=c.path, take=c.take, case=c.case)
		case PeriodColumn():
			out.update(period=c.path, interval=c.interval)
	return _clean(out)


def _dump_group(g: Group):
	if isinstance(g, FieldGroup):
		return g.field
	if isinstance(g, EachGroup):
		return _clean({"field": g.field, "each": True, "key": g.key, "label": g.label})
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
		return _clean({"last": r.last, "unit": r.unit, "periods": r.periods})
	if isinstance(r, CalendarRange):
		return {"calendar": r.calendar, "unit": r.unit}
	return _clean({"from": r.start, "to": r.end})


def _dump_related(r: Related) -> dict:
	return _clean(
		{
			"key": r.key,
			"label": r.label,
			"doctype": r.doctype,
			"dataset": r.dataset,
			"link_field": r.link_field,
			"aggregate": r.aggregate,
			"field": r.field,
			"filters": [f.as_list() for f in r.filters],
			"via": r.via,
			"parent_doctype": r.parent_doctype,
			"order_by": r.order_by,
		}
	)


def dump_options(options: dict, chart_type: str) -> dict:
	"""A chart's options as stored, with the lowest version that reads them; none stay `{}`."""
	out = {k: v for k, v in options.items() if k != "version"}
	if not out:
		return {}
	return {"version": _lowest_version(lambda v: _options(v, chart_type), out), **out}


def dumps(spec: Spec) -> str:
	return frappe.as_json(dump(spec), indent=1)


# what names what


def all_metrics(spec: Spec) -> Iterator[Metric]:
	"""The spec's metrics and the formulas' parts, not its steps'."""
	for m in spec.metrics:
		yield m
		yield from getattr(m, "parts", ())


def saved_metrics(spec: Spec | Rows) -> set[str]:
	"""The names of the Metric documents a spec reads, its steps included: a list's, in its steps."""
	names = set()
	for s in (*((spec,) if isinstance(spec, Spec) else ()), *spec.steps.values()):
		names |= {m.metric for m in all_metrics(s) if isinstance(m, SavedMetric)}
	return names


def saved_parts(metric) -> list[SavedMetric]:
	"""The saved Metrics a formula names; a balance it holds inline names none."""
	return [p for p in getattr(metric, "parts", ()) if isinstance(p, SavedMetric)]


def rename_metric(spec: Spec | Rows, old: str, new: str) -> Spec | Rows:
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

	steps = {name: in_spec(s) for name, s in spec.steps.items()}
	return replace(in_spec(spec) if isinstance(spec, Spec) else spec, steps=steps)


def datasets_read(spec: Spec | Rows | AggregateMetric | FormulaMetric) -> set[str]:
	"""The names of the Datasets a spec, a list or a metric reads, its steps and formulas' parts
	included, and the Datasets of rates its amounts convert with. A saved Metric's own are its
	document's, not this spec's."""
	names = set()

	def visit(m):
		if isinstance(m, AggregateMetric) and m.dataset:
			names.add(m.dataset)
		if isinstance(m, AggregateMetric) and m.convert and m.convert.rates_kind == "Dataset":
			names.add(m.convert.rates)
		for p in getattr(m, "parts", ()):
			visit(p)

	if isinstance(spec, AggregateMetric | FormulaMetric):
		visit(spec)
		return names
	if isinstance(spec, Rows) and spec.source.dataset:
		names.add(spec.source.dataset)
	names.update(r.dataset for r in spec.related if r.dataset)
	for s in (*((spec,) if isinstance(spec, Spec) else ()), *spec.steps.values()):
		if isinstance(s, DatasetStep | DocTypeStep):
			continue
		names.update(r.dataset for r in s.related if r.dataset)
		for m in s.metrics:
			visit(m)
	return names


def rename_dataset(spec: Spec | Rows | AggregateMetric | FormulaMetric, old: str, new: str):
	"""The spec, list or metric with every read of the Dataset `old` reading `new`."""

	def renamed(m):
		if (
			isinstance(m, AggregateMetric)
			and m.convert
			and m.convert.rates_kind == "Dataset"
			and m.convert.rates == old
		):
			m = replace(m, convert=replace(m.convert, rates=new))
		if isinstance(m, AggregateMetric) and m.dataset == old:
			return replace(m, dataset=new)
		if isinstance(m, FormulaMetric):
			return replace(m, parts=tuple(renamed(p) for p in m.parts))
		return m

	if isinstance(spec, AggregateMetric | FormulaMetric):
		return renamed(spec)

	def in_related(related) -> tuple:
		return tuple(replace(r, dataset=new) if r.dataset == old else r for r in related)

	def in_spec(s: Spec) -> Spec:
		return replace(s, metrics=tuple(renamed(m) for m in s.metrics), related=in_related(s.related))

	steps = {
		name: s if isinstance(s, DatasetStep | DocTypeStep) else in_spec(s) for name, s in spec.steps.items()
	}
	if isinstance(spec, Rows):
		source = replace(spec.source, dataset=new) if spec.source.dataset == old else spec.source
		return replace(spec, source=source, steps=steps, related=in_related(spec.related))
	return replace(in_spec(spec), steps=steps)


# a Metric document's spec: a metric of the spec, named by its document


def parse_stored_metric(value, name: str) -> AggregateMetric | FormulaMetric:
	"""What a Metric document stores, as the metric it computes: the spec's `metric` or `formula`
	shape with its `version`. Its key and label are the document's name, and a formula's parts are
	saved Metrics, so what names what is a graph of Metric names."""
	return _read(loads(value), "metric", lambda v: _stored_metric(v, name))


def dump_stored_metric(m: AggregateMetric | FormulaMetric) -> dict:
	"""What a Metric document stores of `m` (read by `parse_stored_metric`), with the lowest version
	that reads it."""
	if variant_of(m):
		part = m.parts[0]
		body = {"metric": part.metric, "filters": [dump_filter(f) for f in m.filters]}
		if part.aggregate:
			body |= _clean({"field": part.field, "aggregate": part.aggregate})
		if not body["filters"]:
			del body["filters"]
	else:
		body = {k: v for k, v in dump_metric(m).items() if k not in ("key", "label")}
	return {"version": _lowest_version(lambda v: _stored_metric(v, m.label), body), **body}


def variant_of(metric) -> str | None:
	"""The Metric a variant narrows; None for any other metric."""
	return metric.parts[0].metric if isinstance(metric, FormulaMetric) and metric.variant else None


def _stored_metric(value: dict, name: str) -> AggregateMetric | FormulaMetric:
	where = _("Metric {0}").format(name)
	if "metric" in value:
		return _stored_variant(value, name, where)
	for key in ("key", "label"):
		if key in value:
			refuse(_("{0} holds no {1}: its name is its key and its label").format(where, key))
	if "show_as" in value:
		refuse(_("{0} holds no show_as: a chart that uses it says how it is shown").format(where))
	for key in ("offset", "compare"):
		if key in value:
			refuse(_("{0} holds no {1}: a chart that uses it says which period it reads").format(where, key))
	if "step" in value:
		refuse(_("{0} reads a DocType or a Dataset: a step is a chart's own").format(where))
	body = {k: v for k, v in value.items() if k != "version"}
	m = _metric({**body, "label": name}, where)
	if isinstance(m, FormulaMetric):
		keys = [p.key for p in m.parts]
		for i, p in enumerate(m.parts):
			# open at each period's end (opened so far less closed so far) is two balances of one
			# source held inline: the Metric page names them by their dates, never as Metrics
			if not isinstance(p, SavedMetric) and not (
				isinstance(p, AggregateMetric) and p.over_time == "to_date"
			):
				refuse(
					_("{0}: a Metric's formula names saved Metrics; save {1} as a Metric first").format(
						where, f"parts[{i}]"
					)
				)
		if len(set(keys)) != len(keys):
			refuse(_("{0}: two parts have one key").format(where))
		for ref in FORMULA_REF.findall(m.formula):
			if ref not in keys:
				refuse(_("{0}: the formula names {1}, which no part has as its key").format(where, ref))
	return replace(m, name=name)


def _stored_variant(value: dict, name: str, where: str) -> FormulaMetric:
	"""Another Metric narrowed by filters: `{"metric": "Trial Signups", "filters": [...]}`. It holds
	nothing else: its format, date and how it reads are its base's, which it follows."""
	others = sorted(set(value) - {"version", "metric", "filters", "field", "aggregate"})
	if others:
		refuse(
			_("{0} narrows Metric {1} by filters; it holds no {2}").format(
				where, frappe.bold(str(value.get("metric"))), others[0]
			)
		)
	part = _metric({k: v for k, v in value.items() if k != "version"}, where)
	if not part.filters and not part.aggregate:
		refuse(
			_("{0} names Metric {1} with no filters: give it filters, or use {1} itself").format(
				where, frappe.bold(part.metric)
			)
		)
	# its base's rows with another value keeps it on the part: the base read that way
	base = replace(part, filters=(), key=key_of(part.metric), label=None)
	return FormulaMetric(
		key=key_of(name),
		label=name,
		formula=f"{{{base.key}}}",
		parts=(base,),
		filters=part.filters,
		variant=True,
		name=name,
	)


# formulas: numbers, {references} and + - * / ( )

_OPERATORS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)


def parse_formula(formula: str):
	"""`{a} / ({b} + 1)` as a tree of ("num", n), ("ref", name), ("neg" | "pos", node) and
	("op", ast operator class, left, right)."""
	refs = []

	def replace_ref(match):
		refs.append(match.group(1))
		return f"_ref{len(refs) - 1}"

	text = FORMULA_REF.sub(replace_ref, formula or "")
	if "**" in text:
		refuse(_("Invalid formula: {0}. A power is written ^").format(formula))
	# a power: `^` binds tighter than * and /, as Python's `**` does
	text = text.replace("^", "**")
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
		refuse(_("Invalid formula: {0}. Use numbers, {{name}} and + - * / ^ ( ).").format(formula))

	return build(tree)
