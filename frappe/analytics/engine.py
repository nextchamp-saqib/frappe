# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The metric query engine.

`run(spec)` computes a spec's metrics (`frappe.analytics.spec`) on DocTypes, through
`frappe.database.query.Engine` as the session user, or on an earlier step's result in DuckDB. It
buckets them by time and group columns, merges metrics of different sources on those columns,
applies formulas and `show_as`, and returns `{columns, rows, skipped_filters, drill}`.

What a request adds to a spec and does not store in it (a dashboard's filters and time range, the
Number card's comparison) comes as `RunOptions`.
"""

import dataclasses
import datetime
import itertools
import json
import math
import operator
import re
from dataclasses import dataclass, replace
from decimal import Decimal

from pypika import Order
from pypika import functions as fn
from pypika.terms import Case, Field, NullValue

import frappe
from frappe import _, _lt
from frappe.analytics import columns as saved_columns
from frappe.analytics import datasets
from frappe.analytics.calculated import Column, is_calculated, kind_of
from frappe.analytics.currency import Amounts, Context, currency_columns, keeps_apart
from frappe.analytics.links import (
	Links,
	derived_group_column,
	need_read,
	parent_of,
	related_owner,
	select_terms,
)
from frappe.analytics.periods import (
	end_before,
	fill_periods,
	moment,
	moment_before,
	partial_periods,
	period_after,
	period_before,
	period_bounds,
	period_key,
	period_last,
	period_of,
	period_start,
	periods_kept,
	previous_period,
	range_bounds,
	range_filters,
	same_days_before,
)
from frappe.analytics.periods import now as now_in
from frappe.analytics.spec import (
	EACH_FIELDS,
	FORMULA_REF,
	GRAIN_ORDER,
	GRAINS,
	MAX_VARIANT_DEPTH,
	NEEDS_TIME,
	PERIOD,
	ZERO_WHEN_EMPTY,
	AggregateMetric,
	AllOf,
	AnyOf,
	CalendarRange,
	DatasetStep,
	DateRange,
	DocTypeStep,
	EachGroup,
	FieldGroup,
	Filter,
	FormulaMetric,
	RangeGroup,
	Related,
	RelativeDate,
	RollingRange,
	Rows,
	SavedMetric,
	Source,
	Spec,
	Time,
	TimeRange,
	balance_date_filter_words,
	balance_runs_words,
	dump_filter,
	dump_period_kind,
	dump_step,
	filter_fields,
	finer_than_grain,
	grain_words,
	is_currency_code,
	leaves,
	level_runs_words,
	parse,
	parse_formula,
	parse_stored_metric,
	periods_back,
	previous_needs_time_words,
	saved_parts,
	variant_of,
)
from frappe.analytics.spec import Order as SpecOrder
from frappe.analytics.steps import StepQuery, StepSource, quoted
from frappe.analytics.terms import (
	AGGREGATES,
	DESCENDANTS,
	MAX_FORMULA_DEPTH,
	MAX_ROWS,
	NUMERIC_TYPES,
	REST,
	aggregate_term,
	as_json_value,
	column_of,
	is_tree,
	local_dict,
	only_columns,
	outside_ranges,
	source_has_field,
)
from frappe.analytics.user_permissions import limited_by, say_not_permitted, say_not_permitted_on
from frappe.query_builder.custom import DateTrunc
from frappe.utils import (
	add_days,
	get_system_timezone,
	getdate,
	now_datetime,
)

INTERVAL_LABELS = {
	"hour": _lt("Hour"),
	"day": _lt("Day"),
	"week": _lt("Week"),
	"month": _lt("Month"),
	"quarter": _lt("Quarter"),
	"year": _lt("Year"),
}
# how a result's column prints a metric (the framework's fieldtypes)
FORMAT_FIELDTYPES = {"number": "Number", "currency": "Currency", "percent": "Percent"}
# the aggregates that add, average or compare amounts: a count of them is a count
AMOUNT_AGGREGATES = frozenset({"sum", "avg", "min", "max"})
# the aggregates that read a value once for each row: over a child table's rows, a value of their
# parent is counted once for each of them (`Query.check_parent_value`)
ONCE_A_ROW = frozenset({"sum", "avg", "count"})
# a group by each member cannot be added up from the SQL groups for these: a record with two
# members is in two of them
NOT_BY_EACH = frozenset({"avg", "count_distinct"})
# how a number is shown: computed in Python on the merged result, where every value is
# the database's own, so it is exact
SHOW_AS_LABELS = {
	"change": _lt("{0}: Change"),
	"percent_change": _lt("{0}: % Change"),
	"running_total": _lt("{0}: Running Total"),
	"share_of_total": _lt("{0}: Share of Total"),
}
# a step's spec may name steps of its own, up to this deep
MAX_STEP_DEPTH = 3
# the row of the groups past a limit (`Spec.other`)
OTHER = _lt("Other")
# the rest's row when a shown group is itself named "Other", then when one is named "The rest"
OTHER_APART = (_lt("The rest"), _lt("Other (the rest)"))
# a count stops reading here, as Desk's list view counts (`count_upper_bound`): this many means more
COUNT_UPPER_BOUND = 1001


@dataclass(frozen=True, slots=True)
class RecordFilter:
	"""A dashboard filter on a record (`match: "record"`): its value is a record of `doctype`, and
	each source is filtered by the field its entry in the dashboard's `fields` map names. A Dynamic
	Link is filtered with its type field set to `doctype` too."""

	# the filter's own fieldname, as the dashboard sends it and `skipped_filters` names it
	fieldname: str
	doctype: str
	operator: str
	value: object
	# (source DocType, field, type field or None)
	fields: tuple[tuple[str, str, str | None], ...] = ()

	def filters_for(self, source: str | None) -> list[Filter] | None:
		"""The filters on `source`, or None when it has no field for the record. The map's entry
		first; a source it has none for, as a card added since it was saved, by the one rule the map
		is resolved by (`linking_field`)."""
		entries = self.fields
		if source and not any(doctype == source for doctype, _f, _t in entries):
			found = linking_field(source, self.doctype) if self.doctype else None
			entries = ((source, found, None),) if found else ()
		for doctype, fieldname, type_field in entries:
			if doctype == source:
				if type_field and self.operator == DESCENDANTS:
					# a Dynamic Link names no tree to read the group in: the source says it is not filtered
					return None
				out = [Filter(fieldname, self.operator, self.value)]
				if type_field:
					out.append(Filter(type_field, "=", self.doctype))
				return out
		return None

	def as_list(self) -> list:
		return [self.fieldname, self.operator, self.value]


def linking_field(doctype: str, target: str) -> str | None:
	"""The field of `doctype` a dashboard filter on a record of `target` reaches it by, with no
	person's pick: `name` of `target` itself, its one Link to `target`, or of several the one named
	as `target` is (Sales Invoice's Company, not Represents Company). None when it has none, or
	several and none so named: a person picks (`record_filters.js` offers the same)."""
	if doctype == target:
		return "name"
	if not frappe.db.exists("DocType", doctype, cache=True):
		return None
	found = [df.fieldname for df in frappe.get_meta(doctype).get_link_fields() if df.options == target]
	if len(found) == 1:
		return found[0]
	return frappe.scrub(target) if frappe.scrub(target) in found else None


def dataset_record_column(columns: dict, target: str) -> str | None:
	"""The column of a Dataset's rows a filter on a record of `target` reaches them by, by the rule
	of `linking_field`: its one Link column to `target`, or of several the one named as `target` is.
	`columns` maps a column's fieldname to it."""
	found = [
		name
		for name, c in columns.items()
		if getattr(c, "fieldtype", None) == "Link" and getattr(c, "options", None) == target
	]
	if len(found) == 1:
		return found[0]
	return frappe.scrub(target) if frappe.scrub(target) in found else None


def dataset_record_filters(record_filters, columns: dict, dataset: str, key=None):
	"""A dashboard's filters on a record on a Dataset's rows: each by the column that holds the
	record, and the skipped entries of those it has no such column for."""
	applied, skipped = [], []
	for r in record_filters:
		column = dataset_record_column(columns, r.doctype) if r.doctype else None
		if column and not (str(r.operator).lower() == DESCENDANTS and not is_tree(r.doctype)):
			applied.append(Filter(column, r.operator, r.value))
			continue
		entry = {"filter": r.as_list(), "dataset": dataset, "reason": "record"}
		skipped.append({"metric": key, **entry} if key else entry)
	return applied, skipped


@dataclass(frozen=True, slots=True)
class RunOptions:
	"""What a request adds to a spec, never stored in it."""

	# a dashboard's filters: a metric whose source has no such field skips one, and the result says so
	filters: tuple[Filter, ...] = ()
	# a dashboard's time range, in place of the spec's; `any_time` drops the spec's
	time_range: TimeRange | None = None
	any_time: bool = False
	# the Number card: the last period against the same days of the period before
	compare_to_date: bool = False
	# the Number card's change against a year before instead (`options.Number.compare`)
	compare: str | None = None
	# a dashboard's "Show by": the interval in place of the spec's, when it has one
	interval: str | None = None
	# a dashboard's filters on a record, each source by its own field
	record_filters: tuple[RecordFilter, ...] = ()
	# a Number card: a value with no currency of its own is read over none of the groups that keep
	# other values' currencies apart, one figure (`Query.read_without`). A table or a step reads
	# every value by every group, so each row's value is that row's
	number: bool = False


@datasets.one_deadline
def run(spec: Spec | dict | str, options: RunOptions | None = None) -> dict:
	if not isinstance(spec, Spec):
		spec = parse(spec)
	options = options or RunOptions()
	return Query(number_for_period(spec, options), options=options, stored=spec).run()


def totals(spec: Spec, options: RunOptions | None = None, columns=()) -> dict:
	"""A Table's total row: the spec run without its groups and periods, so the total of an average
	is the average of every row, not a sum of averages. Amounts kept apart by currency (a result's
	`columns` say which groups keep them apart) total once per currency, as
	`[{"currency", "value"}]`, never into one figure; an average over two companies of one currency
	has none. No total for a value shown as a change or a
	share or of the period before, or under an each group (a record in several groups), where one run is not the total, nor
	when the run gives no row, as when amounts in several currencies are refused. Nothing under a
	limit: its total is the sum of the rows shown, which the table adds itself."""
	if spec.each_groups() or spec.limit:
		return {}
	# a value shown as a change or a share goes, and so does a formula that names one gone
	metrics, gone = list(spec.metrics), set()
	# so does a value of the period before: a total has no period, so no period before it
	while dropped := [
		m
		for m in metrics
		if m.show_as
		or reads_periods_back(m)
		or set(FORMULA_REF.findall(getattr(m, "formula", None) or "")) & gone
	]:
		gone |= {m.key for m in dropped}
		metrics = [m for m in metrics if m not in dropped]
	# the groups that keep amounts apart, and the amounts they keep apart: those total per currency,
	# grouped by them; every other value totals once, from a run without any group
	apart = {c["name"] for c in columns if c.get("currency_group")}
	kept = {
		c["name"]
		for c in columns
		if c.get("kind") == "metric" and (c.get("currency_field") or c.get("currency_by"))
	}
	by_key = {m.key: m for m in metrics}

	def with_parts(keys: set) -> set:
		# a formula runs with the values it names
		out, todo = set(), list(keys)
		while todo:
			key = todo.pop()
			if key in out or key not in by_key:
				continue
			out.add(key)
			todo += FORMULA_REF.findall(getattr(by_key[key], "formula", None) or "")
		return out

	plain = {m.key for m in metrics if not with_parts({m.key}) & kept}
	options = options or RunOptions()
	out = {}
	if plain:
		out.update(_totals_of(spec, metrics, with_parts(plain), plain, (), options))
	if kept and apart:
		out.update(_totals_of(spec, metrics, with_parts(kept), kept, apart, options))
	return out


def reads_periods_back(metric, depth: int = 0) -> bool:
	"""A value that reads N periods before, itself or in a part, also inside a saved formula (a
	growth over 3 months): it has no total, which has no period."""
	if periods_back(getattr(metric, "offset", None)):
		return True
	if depth > 8:
		return False
	if isinstance(metric, SavedMetric):
		stored = read_metric(metric.metric)
		return bool(stored) and reads_periods_back(stored, depth + 1)
	return any(reads_periods_back(p, depth + 1) for p in getattr(metric, "parts", None) or ())


def whole_periods_range(spec: Spec, options: RunOptions):
	"""The spec's range and the options for a run without the spec's periods that reads the days its
	periods read: a rolling range read by periods starts at its first period's start
	(`periods.range_bounds`), so a total says those days as two fixed days."""
	r = None if options.any_time else options.time_range or spec.range
	interval = options.interval or spec.interval
	if not isinstance(r, RollingRange) or r.unit == "hour" or not interval or interval == "hour":
		return spec.range, options
	start, end = range_bounds(r, interval=interval)
	if start == range_bounds(r)[0]:
		return spec.range, options
	fixed = DateRange(str(start), str(end))
	return fixed, replace(options, time_range=fixed) if options.time_range else options


def _totals_of(spec: Spec, metrics: list, run_keys: set, keys: set, apart: set, options) -> dict:
	"""The totals of the values `keys`, run with `run_keys` and grouped by the groups `apart` (one
	total per currency of each), or by none (one total each)."""
	time_range, options = whole_periods_range(spec, options)
	whole = replace(
		spec,
		metrics=tuple(m for m in metrics if m.key in run_keys),
		group_by=tuple(g for g in spec.group_by if g.key in apart),
		time=Time(None, time_range) if time_range else None,
		order_by=(),
		limit=None,
	)
	result = run(whole, options)
	rows, at = result["rows"], {c["name"]: i for i, c in enumerate(result["columns"])}
	if not rows or (len(rows) > 1 and not whole.group_by):
		return {}
	out = {}
	for i, c in enumerate(result["columns"]):
		if c["kind"] != "metric" or c["name"] not in keys:
			continue
		if not whole.group_by:
			out[c["name"]] = rows[0][i]
			continue

		def currency(row, c=c):
			if field := c.get("currency_field"):
				return row[at[field]]
			if by := c.get("currency_by"):
				return by["currencies"].get(row[at[by["field"]]])
			return c.get("currency")

		by_currency = {}
		for row in rows:
			by_currency.setdefault(currency(row), []).append(row[i])
		# a row whose currency is not known is in no currency's total, so the value has none
		if None in by_currency:
			continue
		# two companies in one currency make that currency's total only where their numbers add
		# up or compare: an average of averages is not the average
		combine = {"count": sum, "sum": sum, "min": min, "max": max}.get(c.get("aggregate"))
		if not combine and any(len(v) > 1 for v in by_currency.values()):
			continue
		total = []
		for code, values in sorted(by_currency.items()):
			present = [v for v in values if v is not None]
			value = (present[0] if len(present) == 1 else combine(present)) if present else None
			total.append({"currency": code, "value": value})
		out[c["name"]] = total
	return out


def number_for_period(spec: Spec, options: RunOptions) -> Spec:
	"""A Number card read on a dashboard's period reads that period, not its own latest bucket in
	it: under a calendar period (this quarter, last month, today) its interval is the period's
	unit, so its one bucket is the period to date, compared with the same days of the one before;
	under any other range its interval goes, and it reads the whole range. A number kept apart by
	a grouping (one figure per company) reads it so for each figure. A number shown as a change
	keeps its interval: a change needs one."""
	if not options.compare_to_date or not (options.time_range or options.any_time):
		return spec
	if not spec.interval or any(m.show_as in NEEDS_TIME for m in spec.metrics):
		return spec
	r = options.time_range
	# a fiscal year is a range, not an interval
	interval = r.unit if isinstance(r, CalendarRange) and r.unit != "fiscal_year" else None
	if interval == spec.interval:
		return spec
	time = Time(interval, spec.range) if interval or spec.range else None
	return replace(spec, time=time)


def check(spec: Spec) -> None:
	"""What the spec's own shape cannot say: every saved Metric and DocType it names exists, a
	child table names its parent, and each field it names is one of its source's. Reads no rows."""
	q = Query(spec)
	q.check_each_shares()
	for metric in q.metrics.values():
		if isinstance(metric, AggregateMetric) and metric.doctype:
			q.check_doctype_metric(metric)
		elif isinstance(metric, AggregateMetric) and metric.dataset:
			q.check_dataset_metric(metric)
		elif isinstance(metric, AggregateMetric):
			q.check_each(metric)


class ParentValueError(frappe.ValidationError):
	"""A sum, an average or a count over a child table's rows of a value of their parent."""


def parent_value_words(label: str, parent: str, child: str) -> str:
	"""Why a value of a parent is not added up over its child rows, and where to add it up: one
	sentence for the engine's refusal and for the pickers that do not offer it."""
	return _(
		"{0} is a value of each {1}, not of its {2} rows: added up here, it counts once for each row. Add it up on {1}."
	).format(frappe.bold(label), _(parent), _(child))


class Query:
	def __init__(
		self,
		spec: Spec,
		*,
		steps: dict | None = None,
		options: RunOptions | None = None,
		label: str | None = None,
		fill_empty_periods: bool = True,
		stored: Spec | None = None,
		is_sub_query: bool = False,
	):
		self.spec = spec
		# the spec as it is saved, before a request changes it: the ways of a refusal are made of it
		self.stored = stored or spec
		# its own: a metric on a Dataset adds the Dataset's step while it is resolved
		self.steps = dict(spec.steps if steps is None else steps)
		self.options = options = options or RunOptions()
		self.interval = spec.interval
		self.group_by = spec.group_by
		self.group_keys = [g.key for g in spec.group_by]
		# values the spec makes of a row: related values, groups in ranges and new columns, by key
		self.derived = {**spec.related_by_key(), **spec.range_groups(), **spec.calculated_by_key()}
		# and the columns saved on the sources its values read, under its own (R272)
		self.derived = {**saved_columns.spec_derived(spec), **self.derived}
		# groups by each member of a list column, by key
		self.each = spec.each_groups()
		# the spec's own filters apply to every metric; a request's may be skipped
		self.filters = spec.filters
		self.extra_filters = options.filters
		if options.any_time:
			self.range, self.range_at_run = None, True
		elif options.time_range is not None:
			self.range, self.range_at_run = options.time_range, True
		else:
			self.range, self.range_at_run = spec.range, False
		self.order_by = spec.order_by
		self.limit = spec.limit
		# the orders that pick which rows a limit keeps: `rank_by`, else the shown order, as a
		# spec before `rank_by` was read
		self.rank_by = spec.rank_by if spec.rank_by is not None else spec.order_by
		self.compare_to_date = options.compare_to_date
		# what a refusal of too many rows names: a step's name, or the query itself
		self.label = label or _("The query")
		# a step's rows are the data's own: no zero rows for empty periods
		self.fill_empty_periods = fill_empty_periods
		# set when the series would pass `periods.MAX_FILLED_ROWS`: its empty periods are left out, and said so
		self.empty_periods_not_filled = False
		# over time under a limit: the groups of the whole range, in order, one past the limit, and
		# the first N of them in each currency, which the result shows
		self.ranked = []
		self.top = set()

		# every metric the query computes, resolved, by its id: a requested metric's id is its key,
		# a formula part's is the formula's id and the part's key
		self.metrics = {}
		self.refs = {}  # a formula's id -> {its reference: the id of the metric it names}
		self.skips = {}  # a value's id -> the places of the groups it is not read by (`read_without`)
		self.trees = {}  # a formula's id -> its parsed tree
		self.shows_how = set()  # saved metrics shown another way: their column's label says how
		# a value's id -> (what narrowed it: a formula's or a variant's label, the fields it named)
		self.narrowed_by = {}
		# built one by one: a value resolved after the first asks which source the first reads (`other_source`)
		self.requested = []
		for m in spec.metrics:
			self.requested.append(self.resolve(m, m.key))
		self.given = {m.key: m for m in spec.metrics}
		self.skipped_filters = []
		self.request_interval(options.interval)

		# filter values the user's User Permissions exclude: reported, never answered as zero
		self.not_permitted = []
		# a query this query runs itself: it runs no sub-query of its own
		self.is_sub_query = is_sub_query
		self._doctype_reads = {}  # an aggregate's id -> its DocTypeRead
		self._step_plans = {}  # an aggregate's id -> (its step's source, the filters on it)
		# a group's key -> what its values are of, on the first Dataset metric grouped by it (`meets`)
		self._group_domains = {}

		self.values = {}  # an aggregate's id -> {key: value}
		# a value's fieldtype where it is its field's, by the aggregate's id: a minimum or maximum of
		# a date holds dates; a sum, minimum or maximum of whole numbers holds whole numbers
		self.value_types = {}
		self.columns_meta = {}  # group key -> column
		self.group_orders = {}  # a group in ranges: its label -> its place among the ranges
		self.drill = {}
		self._bounds = None
		self._fraction_as_percent = {}  # a formula's id -> whether its fraction is shown as a percent
		# the query read again over the range a period or a year before, by kind (`before`), and
		# each value's first row (`first_row`)
		self._before = {}
		# the period before the running one over the same days, for a change against it
		# (`running_before`): None until read
		self._running_before = None
		# the period before the result's first, which its range leaves out (`before_first`)
		self._before_first = None
		self._periods_with_values = {}  # a step sum's periods whose rows hold no value (`holds_no_value`)
		self._groups_read = {}  # each value's groups that its own rows reach (`group_not_read`)
		self._two_sources = None  # whether values read two Data Sources (`group_not_read`)
		self._first_before = {}
		# a snapshot's id -> {the result's period, None with no interval: the grain it read}
		self.snapshot_at = {}
		self.amounts = Amounts(
			Context(
				requested=self.requested,
				metrics=self.metrics,
				parts_of=self.parts_of,
				group_keys=self.group_keys,
				order_by=self.order_by,
				limit=self.limit,
				rank_by=self.rank_by,
				interval=self.interval,
				stored=self.stored,
				steps=self.steps,
				derived=self.derived,
				read=self.doctype_read,
				step_plan=self.step_plan,
				groups=self.doctype_groups,
				load_step=self.load_step,
			)
		)

	def request_interval(self, interval: str | None):
		"""A dashboard's interval in place of the spec's, or, in `skipped_filters`, why not: a
		breakdown is not turned into a trend, a Number card reads its own period, and an hour is not
		read from a Date. A step keeps its own."""
		if not interval or interval == self.interval:
			return
		reason = None
		if not self.interval:
			reason = "no_interval"
		elif self.compare_to_date:
			reason = "number"
		elif interval == "hour" and any(
			self.date_fieldtype(m) not in ("Datetime", None)
			for m in self.metrics.values()
			if isinstance(m, AggregateMetric) and m.date_field
		):
			reason = "days"
		elif any(finer_than_grain(interval, getattr(m, "grain", None)) for m in self.metrics.values()):
			# a level stated for each month has no figure of its own for a week
			reason = "grain"
		if reason:
			self.skipped_filters.append({"interval": interval, "reason": reason})
			return
		self.interval = interval
		self.spec = replace(self.spec, time=replace(self.spec.time, interval=interval))

	def date_fieldtype(self, metric) -> str | None:
		if metric.step:
			column = self.load_step(metric.step).columns.get(metric.date_field)
			return column.get("fieldtype") if column else None
		links = Links(metric.doctype, self.parent_of(metric))
		if not links.can_make(metric.date_field, self.derived):
			return None
		return links.fieldtype_of(metric.date_field, self.derived)

	# resolving: saved metrics read, formulas tied to the metrics they name

	def resolve(self, m, id: str, depth: int = 0, trail: tuple = ()):
		if depth > MAX_FORMULA_DEPTH:
			frappe.throw(_("Formulas nest too deep"))
		if id in self.metrics:
			return self.metrics[id]
		if isinstance(m, SavedMetric):
			if m.metric in trail:
				frappe.throw(_("Formula {0} uses itself").format(m.metric))
			saved, trail, narrow, other = self.unvaried(load_metric(m.metric), (*trail, m.metric), id)
			if m.show_as and not m.label:
				self.shows_how.add(id)
			if m.filters:
				self.narrow_note(id, m.label or saved.label, m.filters)
			resolved = replace(
				narrowed(saved, (*narrow, *m.filters)),
				key=id,
				label=m.label or saved.label,
				show_as=m.show_as,
				offset=m.offset,
				compare=m.compare,
			)
			if m.aggregate or other:
				resolved = self.another_value(resolved, *((m.aggregate, m.field) if m.aggregate else other))
		else:
			resolved = replace(m, key=id)
		if isinstance(resolved, AggregateMetric) and resolved.dataset:
			# read as an earlier step's rows, so everything a step can do works on it; in one
			# currency, as rows whose amount is converted (`datasets.converted`)
			within = self.convert_window(resolved) if resolved.convert else None
			resolved = replace(resolved, step=dataset_step(self.steps, resolved.dataset, resolved, within))
		elif isinstance(resolved, AggregateMetric) and resolved.doctype and self.reads_rows(resolved):
			# its rows read as a step's: what the site's database cannot do with them runs in DuckDB
			within = self.convert_window() if resolved.convert else None
			summed = self.summed(resolved)
			fields = self.rows_fields(resolved, records=not summed)
			resolved = replace(resolved, step=doctype_step(self.steps, resolved, fields, within, summed))
		if isinstance(resolved, AggregateMetric) and resolved.step:
			resolved = self.step_level(resolved)
		resolved = self.as_amount(resolved)
		self.metrics[id] = resolved
		if isinstance(resolved, FormulaMetric):
			self.trees[id] = parse_formula(resolved.formula)
			# an inline formula's parts are the spec's; a saved one's are its own
			nested = resolved.name is not None or depth > 0
			parts = {p.key: p for p in resolved.parts}
			refs = {}
			for ref in dict.fromkeys(FORMULA_REF.findall(resolved.formula)):
				if ref in parts:
					part_id = f"{id}/{ref}" if nested else ref
					if resolved.filters:
						# a share's two sides count the same rows: its filters narrow each part
						self.narrow_note(part_id, resolved.label, resolved.filters)
					self.resolve(narrowed(parts[ref], resolved.filters), part_id, depth + 1, trail)
					refs[ref] = part_id
				elif not nested and ref in {x.key for x in self.spec.metrics}:
					refs[ref] = ref
				else:
					frappe.throw(
						_("Formula {0} names {1}, which it has no part for").format(resolved.label, ref)
					)
			self.refs[id] = refs
		if resolved.show_as in NEEDS_TIME and not self.interval:
			frappe.throw(
				_("{0} compares each period with the one before: pick a time interval").format(resolved.label)
			)
		if periods_back(resolved.offset) and not self.interval:
			frappe.throw(previous_needs_time_words(resolved.label))
		if resolved.show_as == "running_total" and self.reads_balance(resolved):
			frappe.throw(balance_runs_words(resolved.label))
		if resolved.show_as == "running_total" and self.reads_level(resolved):
			frappe.throw(level_runs_words(resolved.label))
		if isinstance(resolved, AggregateMetric) and finer_than_grain(self.interval, resolved.grain):
			frappe.throw(grain_words(resolved.label, resolved.grain), title=_("Finer than its grain"))
		return resolved

	def step_level(self, metric):
		"""A sum of an earlier step's level by its period (`steps.level_kept`) is read as a
		snapshot of that grain: a quarter of monthly levels is its last month, not three added."""
		if metric.over_time or metric.aggregate != "sum" or not metric.field or not metric.date_field:
			return metric
		if not isinstance(self.steps.get(metric.step), Spec | DatasetStep):
			return metric
		column = self.load_step(metric.step).columns.get(metric.field) or {}
		if column.get("over_time") != "snapshot" or column.get("level_date") != metric.date_field:
			return metric
		return replace(metric, over_time="snapshot", grain=column["grain"])

	def another_value(self, metric, aggregate: str, field: str | None):
		"""A saved Metric's rows, filters, date and currency, read as another value: the sum of
		another field, a count (ticket 220, C4). Its format follows the new field (`as_amount`)."""
		if not isinstance(metric, AggregateMetric):
			frappe.throw(
				_("{0} is a formula: it has no rows of its own to read another value of").format(
					frappe.bold(metric.label)
				)
			)
		return replace(
			metric,
			aggregate=aggregate,
			field=None if aggregate == "count" else field,
			format="number",
			precision=None,
			convert=metric.convert
			if aggregate in ("sum", "avg", "min", "max") and self.is_amount(metric, field)
			else None,
		)

	def is_amount(self, metric, field: str | None) -> bool:
		"""Whether `field` of a Metric's rows is an amount, so the Metric's `convert` still holds for
		it: Sum of Credits converts, Maximum of Period Month or Sum of a quantity does not (C4)."""
		if not field:
			return False
		if metric.dataset:
			columns = {c.fieldname: c for c in datasets.declared(metric.dataset)}
			if field in columns:
				return columns[field].fieldtype == "Currency"
			try:
				saved = datasets.saved_columns(metric.dataset)
				return bool(datasets.amount_parts(columns, saved, field, metric.label))
			except frappe.ValidationError:
				# amounts in two currency columns: kept, so the conversion's refusal names them
				frappe.clear_last_message()
				return True
		return self.field_type(replace(metric, aggregate="sum", field=field, step=None)) == "Currency"

	def unvaried(self, saved, trail: tuple, id: str):
		"""A saved Metric that is a variant (`variant_of`), read as its base with the variant's filters,
		through a variant of a variant at most `MAX_VARIANT_DEPTH` deep: the base, the trail with each
		Metric passed, and the filters to narrow it by. Its name and label stay the variant's."""
		narrow, name, label, other = (), saved.name, saved.label, None
		for _depth in range(MAX_VARIANT_DEPTH + 1):
			base = variant_of(saved)
			if not base:
				return replace(saved, name=name, label=label), trail, narrow, other
			if other is None and (part := saved.parts[0]).aggregate:
				# the variant nearest the chart says what it reads (ticket 220, C4)
				other = (part.aggregate, part.field)
			if base in trail:
				frappe.throw(_("Metric {0} narrows itself, through {1}").format(frappe.bold(name), base))
			narrow = (*saved.filters, *narrow)
			self.narrow_note(id, saved.label, saved.filters)
			saved, trail = load_metric(base), (*trail, base)
		frappe.throw(
			_("Metric {0} narrows Metrics more than {1} deep").format(frappe.bold(name), MAX_VARIANT_DEPTH)
		)

	def narrow_note(self, id: str, label: str, filters):
		"""What narrows a value, so a filter on a field its source lacks names both (`missing`)."""
		self.narrowed_by.setdefault(id, []).append((label, {f[0] for f in leaves(filters)}))

	def missing(self, metric, name: str, words: str) -> str:
		"""The refusal of a field `name` the metric's source lacks: one a formula's or a variant's
		filters put on it names that formula too (R258)."""
		for label, fields in reversed(self.narrowed_by.get(metric.key, ())):
			if name in fields and label != metric.label:
				return _("{0} filters on {1}, which its part {2} does not have: {3}").format(
					frappe.bold(label), frappe.bold(name), frappe.bold(metric.label), words
				)
		return words

	def reads_rows(self, metric) -> bool:
		"""Whether a DocType metric reads its rows as a step's (`DocTypeStep`): its amounts in one
		currency, or a value of a Dataset's rows on each record (L4), which the site's database
		cannot join."""
		if not (metric.convert or any(isinstance(d, Related) and d.dataset for d in self.derived.values())):
			return False
		if metric.parent_doctype or (
			frappe.db.exists("DocType", metric.doctype, cache=True)
			and frappe.get_meta(metric.doctype).istable
		):
			frappe.throw(
				_(
					"{0} reads a child table's rows: in one currency, or with a Dataset's value, it reads a DocType's own"
				).format(frappe.bold(metric.label))
			)
		return True

	def summed(self, metric) -> str | None:
		"""The aggregate the database applies per day, currency and group to a DocType metric that
		only converts, so its sum, lowest or highest crosses into DuckDB as those rows, not as
		records, and no cap of records holds it (R251): each day's sum at that day's rate is each
		row at its own date's rate. None when its rows are read as records: an average (its count
		too), a value with a column made in the query, one read by the hour (a dashboard's hour is
		set after the metrics are read: `request_interval`), or one grouped by its own date, which
		a day's sum would cut to the day."""
		if not metric.convert or metric.aggregate not in ("sum", "min", "max"):
			return None
		if self.derived or self.hourly() or self.options.interval == "hour":
			return None
		if any(getattr(g, "field", None) == metric.date_field for g in self.group_by):
			return None
		return metric.aggregate

	def rows_fields(self, metric, records: bool = True) -> tuple[str, ...]:
		"""The fields a DocType metric's rows are read with as a step's: `name` (with `records`),
		and the field each name the query reads on them starts with (`customer` of
		`customer.territory`), a request's filters and a related value's `via` included."""
		meta = frappe.get_meta(metric.doctype)
		named = [metric.field, metric.date_field]
		named += filter_fields_of(*metric.filters, *self.filters, *self.extra_filters)
		named += [g.field for g in self.group_by if hasattr(g, "field")]
		named += [d.via for d in self.derived.values() if isinstance(d, Related) and d.via]
		# a column made of fields (Amount * 2, saved on the DocType) is made on the step's rows from
		# them: they are read (ticket 221, C1 for a DocType)
		todo, seen = list(named), set()
		while todo:
			name = todo.pop()
			if name in self.derived and name not in seen and is_calculated(self.derived[name]):
				seen.add(name)
				parts = list(getattr(self.derived[name], "names", lambda: [])())
				named += parts
				todo += parts
		out = ["name"] if records else []
		for name in filter(None, named):
			head = name.split(".", 1)[0]
			if name not in self.derived and head not in out and source_has_field(meta, head):
				out.append(head)
		return tuple(out)

	def as_amount(self, metric, steps: bool = False):
		"""An aggregate of a Currency field reads amounts, whatever its `format` says: a sum, an
		average or a comparison of ₹ and $ is refused, and a spec that leaves `format` out (its
		default is "number") shows the field's currency. A percent is said on purpose and stays. An
		earlier step's column is read only with `steps`, when the query runs: building a query, as
		`check` does, runs no step."""
		if metric.format in ("currency", "percent"):
			return metric
		fieldtype = self.field_type(metric, steps)
		return replace(metric, format="currency") if fieldtype == "Currency" else metric

	def field_type(self, metric, steps: bool = False) -> str | None:
		"""The fieldtype of the field an aggregate adds up or compares, None when it reads none or
		it cannot be known yet (an earlier step's column before the query runs)."""
		if (
			not isinstance(metric, AggregateMetric)
			or metric.aggregate not in AMOUNT_AGGREGATES
			or not metric.field
			or bool(metric.step) != steps
		):
			return None
		if metric.step:
			if metric.step not in self.steps:
				return None
			source = self.load_step(metric.step)
			column = source.columns.get(metric.field)
			if column is None and is_calculated(self.derived.get(metric.field)):
				# a new column made on the step's rows: Amount - Credits is an amount (ticket 220, C1)
				return StepQuery(source, self.derived).fieldtype_of(metric.field)
			return column.get("fieldtype") if column else None
		if not frappe.db.exists("DocType", metric.doctype, cache=True):
			return None
		links = Links(metric.doctype, self.parent_of(metric))
		if not links.can_make(metric.field, self.derived):
			return None
		return links.fieldtype_of(metric.field, self.derived)

	def part(self, formula, ref: str):
		return self.metrics[self.refs[formula.key][ref]]

	def parts_of(self, formula) -> list:
		return [self.metrics[i] for i in self.refs[formula.key].values()]

	def prepare(self):
		"""Whether a filter names a record the user may not see, then the currencies of every
		amount, before any number is computed, and whether a number would add amounts of several
		(`Amounts.refusal`)."""
		for key, metric in list(self.metrics.items()):
			if (amount := self.as_amount(metric, steps=True)) is not metric:
				self.metrics[key] = amount
				self.requested[:] = [amount if m is metric else m for m in self.requested]
		self.read_filters()
		if self.not_permitted:
			return
		self.amounts.read_currencies()
		self.check_each_shares()
		self.amounts.keep_apart()

	@periods_kept()
	def run(self) -> dict:
		self.prepare()
		if self.amounts.refusals or self.not_permitted:
			return self.refused_result()
		for metric in self.requested:
			self.compute(metric)
		if self.amounts.from_rows:
			self.amounts.group_apart()

		keys = set()
		for metric in self.requested:
			keys.update(self.keys_of(metric))
		self.fill_periods(keys)
		if read := self.last_period_read(keys):
			# a Number reads its last period with rows or not: a value that fills no empty period
			# (an average) names the period a sum does, not the last one with rows (critic 7 #4).
			# Grouped with no row at all, it has no group to give that period
			groups = {k[1:] for k in keys} if self.group_by else {()}
			keys.update((*period, *group) for period in read for group in groups)

		rows = []
		for key in keys:
			row = list(key)
			for metric in self.requested:
				row.append(self.value_of(metric, key))
			rows.append(row)

		columns = self.result_columns()
		self.show_as(rows, columns, ordered=False)
		rows = self.sort(rows, columns)
		self.show_as(rows, columns, ordered=True)
		other = other_refused = None
		if self.limit:
			shown = self.first_rows(rows, columns)
			if self.rank_by != self.order_by:
				# the rows kept, in the order they show
				kept = {id(r) for r in shown}
				shown = [r for r in rows if id(r) in kept]
			if self.spec.other and self.has_rest(rows, shown):
				other, other_refused, rest_columns = self.other_rows(shown, columns)
			if other:
				shown += other
				# the rest's own label, in the grouping's column: "Other", or another beside a group of that name
				label = next(
					v for c, v in zip(columns, other[0], strict=True) if c["name"] == self.group_keys[0]
				)
				columns = [{**c, "other": label} if c["name"] == self.group_keys[0] else c for c in columns]
				columns = self.say_other_currency(columns, rest_columns, label)
			rows = shown

		result = {
			"columns": columns,
			"rows": rows,
			"skipped_filters": self.skipped_filters,
			"drill": self.drill,
		}
		if other:
			result["other"] = True
		elif other_refused:
			result["other_refused"] = other_refused
		if self.empty_periods_not_filled:
			result["empty_periods_not_filled"] = True
		if self.is_sub_query:
			return result
		result["columns"] = datasets.titled_columns(result["columns"], rows)
		if limits := limits_of(self.spec):
			result["limited_by"] = limits
		if apart := self.in_each_currency():
			result["in_each_currency"] = apart
		if conversions := self.conversions():
			result["convert"] = conversions
			result["columns"] = self.said_in_each_currency(result["columns"], conversions)
		if left_out := self.left_out():
			result["left_out"] = left_out
		if partial := self.partial_periods(keys or self.last_period_read()):
			result["partial"] = partial
		if cut := self.cut_by_age(keys, partial):
			result["partial"] = {**(partial or {}), "values": cut}
		if compare := self.number_against_before(keys or self.last_period_read()):
			result["compare"] = compare
		if self.range:
			# the days the numbers cover, for a card to say
			start, end = self.date_bounds()
			now = now_datetime() if isinstance(end, datetime.datetime) else getdate()
			result["covers"] = {
				"from": moment(start),
				"to": moment(min(end, now) if end else now),
				# the range's own last day, past today for "this year": a chart may draw its axis there
				"end": moment(end),
				"interval": self.interval,
			}
		return result

	def sub_query(self, spec: Spec, options: RunOptions) -> dict:
		spec = replace(spec, order_by=(), limit=None)
		if not spec.interval:
			# the raw numbers: a change needs periods
			spec = replace(spec, metrics=tuple(replace(m, show_as=None) for m in spec.metrics))
		return Query(
			spec, steps=self.steps, options=replace(options, compare_to_date=False), is_sub_query=True
		).run()

	# filters on a record the user may not see, and a refused result

	def read_filters(self):
		"""Every metric's filters, read before any number is computed, so a filter on a record the
		user may not see is known first."""
		for metric in self.metrics.values():
			if not isinstance(metric, AggregateMetric):
				continue
			if not metric.step:
				self.doctype_read(metric)
				continue
			# a filter pushed into the step is read in the step's own query
			for entry in self.step_plan(metric)[0].result.get("not_permitted") or ():
				if (entry := {**entry, "metric": metric.key}) not in self.not_permitted:
					self.not_permitted.append(entry)

	def refused_result(self) -> dict:
		"""The result of a spec whose number would add amounts of several currencies, or that filters
		on a record the user may not see: its columns, no rows, and `refused`, the reason and the
		ways, or `not_permitted`, which is said first: zero rows of a record the user may not see
		would read as "nothing sold". No number is computed."""
		self.group_columns()
		out = {
			"columns": self.result_columns(),
			"rows": [],
			"skipped_filters": self.skipped_filters,
			"drill": {},
		}
		if self.not_permitted:
			out["not_permitted"] = self.not_permitted
			return out
		# a query run beside another, for its numbers (the rest as Other, the groups over time), is
		# offered to no one: it has no ways
		out["refused"] = self.amounts.refusal(with_ways=not self.is_sub_query)
		# a condition says "in each currency" while the value is refused too (critic 6 #5)
		if apart := self.in_each_currency():
			out["in_each_currency"] = apart
		if not self.is_sub_query and (conversions := self.conversions()):
			out["convert"] = conversions
		return out

	def conversions(self) -> list[dict]:
		"""Each value whose amounts are asked in one currency: in which, from which rates, and, when
		they are not (a row with no rate, rates the user may not read), why: it then shows one figure
		per currency (R1)."""
		out = []
		for key, m in self.metrics.items():
			if not (isinstance(m, AggregateMetric) and m.convert and m.step):
				continue
			entry = {"metric": key, "to": m.convert.to, "rates": m.convert.rates}
			if why := datasets.not_converted(m.step):
				entry["not_converted"] = why
			out.append(entry)
		return out

	def said_in_each_currency(self, columns: list[dict], conversions: list[dict]) -> list[dict]:
		"""A value asked in one currency that fell back to one figure per currency is headed by its
		own amount's name ("Amount"), not by a name that may claim the one (210's review); a table says
		each row's currency beside it."""
		fell_back = {c["metric"] for c in conversions if c.get("not_converted")}
		out = []
		for column in columns:
			if column["name"] in fell_back:
				metric = self.metrics[column["name"]]
				own = self.load_step(metric.step).columns.get(metric.field) or {}
				column = {**column, "label": _(own.get("label") or metric.field)}
			out.append(column)
		return out

	def group_columns(self):
		"""The group columns a result would have, read without a row."""
		for metric in self.metrics.values():
			if not isinstance(metric, AggregateMetric):
				continue
			if not metric.step:
				read = self.doctype_read(metric)
				self.doctype_groups(metric, read, read.terms)
				continue
			query = StepQuery(self.step_plan(metric)[0], self.derived, metric)
			for g in self.group_by:
				query.term(g.key)
				self.columns_meta.setdefault(g.key, query.column_meta(g.key))

	def last_period_read(self, keys=()) -> set:
		"""The period a Number over time reads, with rows or not: the one that holds the last day
		its range reads, up to today's (or a later one with rows, a due date ahead), where
		`fill_periods` stops; with no range, today's. Its card names that period, not its range, and
		says it empty when nothing is in it yet (grammar U10). A range that starts after today reads
		no period yet, so it names none."""
		if not (self.compare_to_date and self.interval):
			return set()
		start, end = period_bounds(self.interval, self.date_bounds()) if self.range else (None, None)
		today = now_in(self.interval)
		if start and start > today:
			return set()
		seen = [period_of(self.interval, k[0]) for k in keys if k and k[0]]
		last = max([today, *seen])
		if end:
			last = min(end, last)
		return {(period_key(period_start(self.interval, last), self.interval),)}

	def partial_periods(self, keys) -> dict | None:
		"""`periods.partial_periods` of the result's keys. With `compare_to_date`, the last bucket's
		metrics over the same days of the period before, for a like-for-like change."""
		out = partial_periods(self.interval, self.date_bounds(), keys)
		if out and self.requested and all(self.reads_level(m) for m in self.requested):
			# a level at a period's end counts every row up to it, or reads its last grain, so a
			# range that starts inside its first period cuts nothing: only a last period not yet
			# ended is said
			out.pop("first", None)
			out = out or None
		last = (out or {}).get("last")
		# an amount per currency has no one reading to compare; an hour is not compared to date; a
		# value of another period is that period's, which no change of its own is told against
		if not last or not self.compare_to_date or self.group_by or self.interval == "hour":
			return out
		if self.reads_offset():
			return out
		start, end = same_days_before(self.interval, last["period"], last["to"])
		result = self.sub_query(
			replace(self.spec, time=None, group_by=()),
			replace(self.options, time_range=DateRange(str(start), str(end))),
		)
		if not result.get("not_permitted") and not result.get("refused"):
			row = result["rows"][0] if result["rows"] else [None] * len(self.requested)
			last["previous"] = {
				"from": str(start),
				"to": str(end),
				"values": {m.key: v for m, v in zip(self.requested, row, strict=False)},
			}
		return out

	def number_against_before(self, keys) -> dict | None:
		"""A Number card whose change is against a year before or N periods before
		(`options.Number.compare`): its period's values over the same days that far before. Its period is the last one it reads, or,
		with no interval, its range up to today; one with no rows a year before has no value. With no
		interval, its change against the period before is against the span of the same days just
		before its rolling range ("last 30 days" against the 30 days before them); a calendar or fixed
		range has none."""
		kind = self.options.compare
		if not self.compare_to_date or self.group_by:
			return None
		# only a rolling range ("last 30 days") has a span before of the same days: a calendar range
		# ("this year") or fixed dates would be read against days that are no period of their own
		rolling = isinstance(self.range, RollingRange) and not self.range.periods
		span = not self.interval and kind in (None, "previous") and rolling
		if kind in (None, "previous") and not span:
			return None
		if not span and kind != "year" and not self.interval:
			frappe.throw(
				_(
					"A change against {0} periods before needs an interval: add one, or compare with a year before"
				).format(kind)
			)
		if self.interval == "hour" or self.reads_offset():
			return None
		start, _end = self.date_bounds()
		up_to = self.read_up_to()
		if isinstance(up_to, datetime.datetime):
			up_to = up_to.date()
		period = None
		if span:
			# a range of hours, or one with no first day, has no span of days to move by (R240: by days)
			if not start or isinstance(start, datetime.datetime) or up_to < start:
				return None
			days = datetime.timedelta(days=(up_to - start).days + 1)
			start, up_to = start - days, start - datetime.timedelta(days=1)
		elif self.interval:
			periods = [k[0] for k in keys if k and k[0]]
			if not periods:
				return None
			period = max(periods)
			first = getdate(period)
			start = max(first, start) if start else first
			up_to = min(up_to, period_last(self.interval, first))
		if not span:
			start, up_to = moment_before(kind, self.interval, start), end_before(kind, self.interval, up_to)
		result = self.sub_query(
			replace(self.spec, time=None, group_by=()),
			replace(self.options, time_range=DateRange(str(start) if start else None, str(up_to))),
		)
		if result.get("not_permitted") or result.get("refused"):
			return None
		read = {c["name"] for c in result["columns"] if c.get("read_rows")}
		row = result["rows"][0] if result["rows"] else [None] * len(self.requested)
		values = {}
		for m, v in zip(self.requested, row, strict=False):
			# before the first row is no value, not 0: the card says no change; a 0 after it is a 0
			first = None if (v or m.key in read) else self.first_row(m)
			if v or m.key in read:
				values[m.key] = v
			elif first is not None and first <= up_to:
				# rows came before it: a count or a sum of nothing then is 0
				values[m.key] = 0 if v is None and self.zero_when_empty(m) else v
			else:
				values[m.key] = None
		return {
			"against": "previous" if span else dump_period_kind(kind),
			"period": period,
			"from": str(start) if start else None,
			"to": str(up_to),
			"values": values,
		}

	# showing a number another way

	def show_as(self, rows, columns, ordered: bool):
		"""Replace each metric's values by its `show_as`, in place. A running total with no time
		axis adds up along the sort order, so it runs after the sort (`ordered`); the others do not
		depend on the order and run before it, so a sort on them sorts what is shown."""
		dims = len(columns) - len(self.requested)
		if not ordered:
			self.add_groups_gone(rows, dims)
		for j, metric in enumerate(self.requested):
			how = metric.show_as
			if not how or (how == "running_total" and not self.interval) != ordered:
				continue
			index = dims + j
			values = [row[index] for row in rows]
			if how in NEEDS_TIME and metric.compare not in (None, "previous"):
				shown = self.changes_from_before(metric, rows, dims, values, how == "percent_change")
				if against := self.running_against(metric, rows):
					columns[index] = {**columns[index], "against_days": against}
			elif how in NEEDS_TIME:
				shown = self.changes(rows, dims, values, percent=how == "percent_change", metric=metric)
				if against := self.running_against(metric, rows):
					columns[index] = {**columns[index], "against_days": against}
			elif how == "running_total":
				shown = self.running_totals(rows, dims, values)
			else:
				shown = self.shares(rows, values)
			for row, value in zip(rows, shown, strict=True):
				row[index] = value

	def first_rows(self, rows: list, columns: list) -> list:
		"""The spec's limit: the first N rows; over time, every period of the first N groups of the
		whole range; or the first N in each value of the groups that keep currencies apart, since
		amounts of two currencies do not rank against each other."""
		if self.interval and self.group_by:
			at = [i for i, c in enumerate(columns) if c.get("kind") == "group"]
			self.ranked = self.ranked_by_change(rows, columns, at) or self.top_groups()
			# a group the whole range gives no value, as a level at its end, ranks after the others:
			# it is in the result, so it is shown when the limit leaves room (R485)
			ranked = set(self.ranked)
			for row in rows:
				if (group := tuple(row[i] for i in at)) not in ranked:
					ranked.add(group)
					self.ranked.append(group)
			# a group read as a row of this result, so its currency is read where a row's is
			self.top = set(self.first_of_each_currency(self.ranked, lambda group: (None, *group)))
			return [r for r in rows if tuple(r[i] for i in at) in self.top]
		if self.rank_by != self.order_by:
			rows = self.sort(list(rows), columns, self.rank_by)
		return self.first_of_each_currency(rows)

	def ranked_by_change(self, rows: list, columns: list, at: list) -> list[tuple] | None:
		"""The groups ranked as their last period's row shows them, when a value the limit ranks by
		is shown as a change: the largest falls are the groups of the largest falls there, not of the
		smallest values (R517). None otherwise: the groups rank by their values over the whole range
		(`top_groups`)."""
		orders = tuple(o for o in self.rank_by if o.by != PERIOD)
		shown = {m.key for m in self.requested if m.show_as in NEEDS_TIME}
		if not any(o.by in shown for o in orders):
			return None
		last = max((r[0] for r in rows if r[0]), default=None)
		ranked = self.sort([r for r in rows if r[0] == last], columns, orders)
		return [tuple(r[i] for i in at) for r in ranked]

	def first_of_each_currency(self, rows: list, as_row=lambda row: row) -> list:
		"""The first N of `rows`, in each currency the groups keep apart."""
		if not self.amounts.currency_groups:
			return rows[: self.limit]
		taken = {}
		out = []
		for row in rows:
			currency = self.amounts.currency_of_row(as_row(row), self.ranked_apart())
			taken[currency] = taken.get(currency, 0) + 1
			if taken[currency] <= self.limit:
				out.append(row)
		return out

	def ranked_apart(self) -> tuple:
		"""The groups that keep apart the currencies of the value the rows are ranked by: its order,
		else the first value."""
		key = next((o.by for o in self.rank_by if o.by in self.given), self.requested[0].key)
		return self.amounts.groups_apart(next(m for m in self.requested if m.key == key))

	def top_groups(self) -> list[tuple]:
		"""The groups over the whole range, as the spec orders them (its first value, largest first,
		when it names no order), one past the limit, in each currency the groups keep apart: so
		whether any is left over is known too."""
		order_by = tuple(o for o in self.rank_by if o.by != PERIOD) or (
			SpecOrder(self.requested[0].key, "desc"),
		)
		time = Time(None, self.spec.range) if self.spec.range else None
		# with no period, a value shown as its change from the one before is ranked by its own (R485)
		metrics = tuple(
			replace(m, show_as=None) if getattr(m, "show_as", None) in NEEDS_TIME else m
			for m in self.spec.metrics
		)
		spec = replace(
			self.spec,
			metrics=metrics,
			time=time,
			order_by=order_by,
			rank_by=None,
			limit=self.limit + 1,
			other=False,
		)
		rows = self.run_beside(spec)["rows"]
		return [tuple(r[: len(self.group_by)]) for r in rows]

	def has_rest(self, rows: list, shown: list) -> bool:
		if self.interval:
			return len(self.ranked) > len(self.top)
		return len(rows) > len(shown)

	def other_rows(self, shown: list, columns: list) -> tuple[list, str | None, list]:
		"""The rest as one row a period, "Other": the query run again without its grouping over the
		records of the groups not shown, so each number is the rest's own (an average of their
		records, a count of their distinct values), never a sum of the groups' numbers. The rest is
		read on the grouping's own term (`REST`), so a record is in a shown group or in Other, never
		both nor neither. A rest whose amounts are in several currencies is no one number: no row,
		and why."""
		at = [c["name"] for c in columns].index(self.group_keys[0])
		g = self.group_by[0]
		name = g.key if is_term(g.key, self.derived) else g.field
		taken = {r[at] for r in shown}
		rest = Filter(name, REST, {"values": [v for v in taken if v is not None], "null": None in taken})
		spec = replace(
			self.spec,
			group_by=(),
			filters=(*self.spec.filters, rest),
			order_by=(),
			limit=None,
			other=False,
		)
		result = self.run_beside(spec)
		if result.get("refused"):
			return [], _("The rest is in several currencies: it is not one number"), []
		# a shown group named "Other" keeps its name: the rest's row takes another
		said = {str(v) for v in taken}
		label = next((str(w) for w in (OTHER, *OTHER_APART) if str(w) not in said), str(OTHER))
		out = []
		for row in result["rows"]:
			row = list(row)
			row.insert(at, label)
			out.append(row)
		return out, None, result["columns"]

	def say_other_currency(self, columns: list, rest_columns: list, label: str) -> list:
		"""An amount whose rows say their currency by the grouping's records (`currency_by`) says the
		rest's too: its row (`label`) is in the one currency of its records, else it has no row. (A grouping by
		the currency itself shows the first N of each currency, so it leaves no rest.)"""
		rest = {c["name"]: c for c in rest_columns}
		out = []
		for c in columns:
			by, currency = c.get("currency_by"), rest.get(c["name"], {}).get("currency")
			if by and currency and by["field"] == self.group_keys[0]:
				c = {**c, "currency_by": {**by, "currencies": {**by["currencies"], label: currency}}}
			out.append(c)
		return out

	def run_beside(self, spec: Spec) -> dict:
		"""Another query over the same records, steps and request, for this one's result."""
		return Query(
			spec, steps=self.steps, options=replace(self.options, compare_to_date=False), is_sub_query=True
		).run()

	def changes_by_group(self, dims) -> list:
		"""The changes against the period before, of a count or a sum, with a group beside the time
		axis: there a group with no row in a period of the result counts as 0 in it (R-N1)."""
		if not self.interval or dims < 2:
			return []
		return [
			m
			for m in self.requested
			if m.show_as in NEEDS_TIME and m.compare in (None, "previous") and self.adds_up(m)
		]

	def adds_up(self, metric) -> bool:
		"""A count or a sum, or a formula that only adds and subtracts them: a group with no row
		counts as 0 in it. A ratio of them (a share) has no value there, not 0."""
		if isinstance(metric, FormulaMetric):
			if re.sub(r"\{[^}]+\}|[\s()+-]", "", metric.formula or ""):
				return False
			return all(self.adds_up(p) for p in self.parts_of(metric))
		return metric.aggregate in ZERO_WHEN_EMPTY

	def add_groups_gone(self, rows, dims):
		"""A row of 0 for a group that had a row in a period and none in the next period of the
		result, so its change (all it had, gone) is shown, as a group new in a period shows all it
		has (`changes`). An earlier step fills no empty period, so without it a group that stops
		has no change at all. Values that are not a count or a sum read nothing there."""
		by_group = self.changes_by_group(dims)
		if not by_group:
			return
		periods = {row[0] for row in rows if row[0]}
		# a period still running (or cut by the range's end) is not a period a group left: it may
		# have no row yet
		last = (partial_periods(self.interval, self.date_bounds(), {(p,) for p in periods}) or {}).get("last")
		running = last and last["period"]
		after = {previous_period(self.interval, p): p for p in periods if p != running}
		have = {tuple(row[:dims]) for row in rows}
		zero = [0 if self.adds_up(m) else None for m in self.requested]
		for row in list(rows):
			following = after.get(row[0]) if row[0] else None
			if not following or (following, *row[1:dims]) in have:
				continue
			if not any(row[dims + j] for j, z in enumerate(zero) if z == 0):
				continue
			have.add((following, *row[1:dims]))
			rows.append([following, *row[1:dims], *zero])
		# a group with a value in the period before the first, which the range leaves out, and no
		# row in the first
		first = self.before_first(by_group[0], rows)
		if not first:
			return
		start = min(periods)
		keys = [m.key for m in by_group]
		for key, values in first["values"].items():
			if (start, *key[1:]) in have or not any(values.get(k) for k in keys):
				continue
			have.add((start, *key[1:]))
			rows.append([start, *key[1:], *zero])

	def changes(self, rows, dims, values, percent=False, metric=None) -> list:
		"""Each period against the one before, for the same group. The first period is against the
		period before it, which the range leaves out (`before_first`). No period before (one the
		range cuts, which holds only some of its days, or one not read) gives no value, not 0. A period of the
		result in which a group has no row gives none either, except for a count or a sum beside a
		group (`changes_by_group`): the group counts as 0 there."""
		by_key = {tuple(row[:dims]): v for row, v in zip(rows, values, strict=True)}
		cut = self.cut_first_period(rows)
		periods = {row[0] for row in rows if row[0]}
		absent_is_zero = metric is not None and metric in self.changes_by_group(dims)
		# a period still running is set against the same days of the one before, not all of it
		running = self.running_before(metric, rows) if metric is not None else None
		# the first period against the one before it, which the range leaves out
		first = self.before_first(metric, rows)
		out = []
		for row, value in zip(rows, values, strict=True):
			before = previous_period(self.interval, row[0]) if row[0] else None
			previous = by_key.get((before, *row[1:dims])) if before and before != cut else None
			if running and row[0] == running["period"] and before != cut:
				whole = previous
				previous = running["values"].get(tuple(row[1:dims]), {}).get(metric.key)
				# rows then, none in its first days: a count or a sum of nothing is 0
				if previous is None and (whole is not None or absent_is_zero) and self.adds_up(metric):
					previous = 0
			if previous is None and absent_is_zero and before in periods and before != cut:
				previous = 0
			if first and before == first["period"]:
				previous = first["values"].get((before, *row[1:dims]), {}).get(metric.key)
				# a count or a sum of nothing is 0 once the value has rows; before them it has no value
				if not previous and self.adds_up(metric) and (absent_is_zero or dims == 1):
					previous = 0 if self.had_rows_by(metric, first) else None
			if value is None or previous is None:
				out.append(None)
			elif percent:
				out.append((value - previous) * 100 / abs(previous) if previous else None)
			else:
				out.append(value - previous)
		return out

	def running_period(self, rows) -> dict | None:
		"""The result's last period when it is still running, or cut by the range's end
		(`periods.partial_periods`): `{period, from, to}`. None for an hour, which is not compared to
		date, as a Number card's is not."""
		if not self.interval or self.interval == "hour" or not rows:
			return None
		keys = {(row[0],) for row in rows if row[0]}
		return (partial_periods(self.interval, self.date_bounds(), keys) or {}).get("last")

	def cut_to_date(self, metric) -> bool:
		"""A change of `metric` whose running period is read to date: one of a flow (a count, a sum).
		A level (a balance, a snapshot) is its value at a day, today's against the period before's
		end."""
		offset = getattr(metric, "offset", None) or any(
			getattr(p, "offset", None) for p in getattr(self.metrics.get(metric.key), "parts", ())
		)
		return bool(metric.show_as in NEEDS_TIME and not offset and not self.reads_level(metric))

	def running_against(self, metric, rows) -> dict | None:
		"""The days a change in the running period is against, for the column to say: the same days
		of the period before (`running_before`), or of the period a year or N periods before, which
		`before` reads up to the same day. None when no period is running."""
		if not self.cut_to_date(metric):
			return None
		last = self.running_period(rows)
		if not last:
			return None
		kind = metric.compare or "previous"
		if kind == "previous":
			running = self.running_before(metric, rows)
			if not running:
				return None
			start, end = running["from"], running["to"]
		else:
			start = period_before(kind, self.interval, last["period"])
			if start is None:
				return None
			start = max(getdate(start), moment_before(kind, self.interval, getdate(last["from"])))
			end = end_before(kind, self.interval, getdate(last["to"]))
		return {
			"period": last["period"],
			"interval": self.interval,
			"against": dump_period_kind(kind),
			"from": str(start),
			"to": str(end),
		}

	def running_before(self, metric, rows) -> dict | None:
		"""The period before the running one over the same days (`periods.same_days_before`), for a
		change against the period before: 12 days of this month against the first 12 of the last,
		31 March against all of February. One query, grouped as the result is, read once for every
		value that needs it: `{period, from, to, values: {group: {key: value}}}`. None when no period
		is running or `metric` reads a level."""
		if not self.cut_to_date(metric) or metric.compare not in (None, "previous"):
			return None
		if self._running_before is None:
			self._running_before = self.read_running_before(rows) or {}
		return self._running_before or None

	def read_running_before(self, rows) -> dict | None:
		last = self.running_period(rows)
		if not last:
			return None
		needs = {m.key for m in self.requested if self.cut_to_date(m) and m.compare in (None, "previous")}
		if not needs:
			return None
		start, end = same_days_before(self.interval, last["period"], last["to"])
		values = self.values_over(needs, start, end, by_period=False) or {}
		return {"period": last["period"], "from": str(start), "to": str(end), "values": values}

	def before_first(self, metric, rows) -> dict | None:
		"""The period before the result's first one, which the range leaves out, for a change
		against the period before: the first period has its change as every later one has, and a
		range of one period has any at all (R511). Read once, grouped as the result is:
		`{period, from, to, values: {(period, *group): {key: value}}}`. None when the first period
		is cut by the range (`cut_first_period`) or still running (`running_before` reads it), or
		the result has no range (its first period is the first with rows)."""
		if metric is None or metric.show_as not in NEEDS_TIME or metric.compare not in (None, "previous"):
			return None
		if self._before_first is None:
			self._before_first = self.read_before_first(rows) or {}
		return self._before_first or None

	def read_before_first(self, rows) -> dict | None:
		if not self.interval or self.interval == "hour" or not self.range:
			return None
		periods = {row[0] for row in rows if row[0]}
		if not periods:
			return None
		first = min(periods)
		# only a period the range leaves out is read: with no start, or rows from later than its
		# start, the period before the first row is one with none
		start = self.date_bounds()[0]
		if start is None or str(period_start(self.interval, start)) != str(first)[:10]:
			return None
		before = previous_period(self.interval, first)
		running = self.running_period(rows)
		if (
			before in periods
			or first == self.cut_first_period(rows)
			or (running and running["period"] == first)
		):
			return None
		needs = {m.key for m in self.requested if m.show_as in NEEDS_TIME and m.compare in (None, "previous")}
		if not needs:
			return None
		start = period_of(self.interval, before)
		end = period_last(self.interval, start)
		values = self.values_over(needs, start, end, by_period=True)
		if values is None:
			# not read: the first period has no change, rather than its whole value as one
			return None
		return {"period": before, "from": str(start), "to": str(end), "values": values}

	def had_rows_by(self, metric, before: dict) -> bool:
		"""Whether `metric` read any row up to the end of the period `before` read: a count or a
		sum of nothing then is 0, and before its first row it has no value."""
		had = before.setdefault("had_rows", {})
		if metric.key not in had:
			found = any(v.get(metric.key) for v in before["values"].values()) or self.first_row(metric)
			had[metric.key] = found is True or (found is not None and found <= getdate(before["to"]))
		return had[metric.key]

	def values_over(self, needs: set, start, end, by_period: bool) -> dict:
		"""The values `needs` names (and the values their formulas read), plain, over the days from
		`start` to `end`, by the result's groups, and by its periods when `by_period`:
		`{group key: {key: value}}`. None when the reader may not read them, or they are refused
		(amounts in several currencies)."""
		# a formula reads the values it names: those are read too
		own = {m.key: m for m in self.spec.metrics}
		keys, todo = set(needs), list(needs)
		while todo:
			for ref in FORMULA_REF.findall(getattr(own.get(todo.pop()), "formula", None) or ""):
				if ref in own and ref not in keys:
					keys.add(ref)
					todo.append(ref)

		# read by periods, a value N periods or a year before is read so too: its first period's
		# change is against its own period before, as each later one's is
		def plain(m):
			offset = m.offset if by_period else None
			if isinstance(m, FormulaMetric):
				return replace(
					m, show_as=None, compare=None, offset=offset, parts=tuple(plain(p) for p in m.parts)
				)
			return replace(m, show_as=None, compare=None, offset=offset)

		spec = replace(
			self.spec,
			metrics=tuple(plain(m) for m in self.spec.metrics if m.key in keys),
			order_by=(),
			limit=None,
			rank_by=None,
			other=False,
		)
		if not by_period:
			spec = replace(spec, time=None)
		options = replace(
			self.options,
			time_range=DateRange(str(start), str(end)),
			any_time=False,
			compare_to_date=False,
			compare=None,
		)
		if not by_period:
			options = replace(options, interval=None)
		result = Query(spec, steps=self.steps, options=options, is_sub_query=True).run()
		for entry in result.get("not_permitted") or ():
			if entry not in self.not_permitted:
				self.not_permitted.append(entry)
		if result.get("refused") or result.get("not_permitted"):
			return None
		at = [i for i, c in enumerate(result["columns"]) if c.get("kind") != "metric"]
		named = [(i, c["name"]) for i, c in enumerate(result["columns"]) if c.get("kind") == "metric"]
		return {tuple(row[i] for i in at): {name: row[i] for i, name in named} for row in result["rows"]}

	def cut_first_period(self, rows) -> str | None:
		"""The first period of the rows when the range starts inside it (`periods.partial_periods`):
		a change against it would set a whole period against a few of its days."""
		if not self.interval or not rows or all(self.reads_balance(m) for m in self.requested):
			return None
		first = (partial_periods(self.interval, self.date_bounds(), {(r[0],) for r in rows}) or {}).get(
			"first"
		)
		return first and first["period"]

	def changes_from_before(self, metric, rows, dims, values, percent: bool) -> list:
		"""Each period against the same period a year before, or N periods before (`compare`), for
		the same group, read over the range that far before (`before`). No value then gives no
		change."""
		out = []
		for row, value in zip(rows, values, strict=True):
			then = self.value_before(metric, metric.compare, tuple(row[:dims]))
			if value is None or then is None:
				out.append(None)
			elif percent:
				out.append((value - then) * 100 / abs(then) if then else None)
			else:
				out.append(value - then)
		return out

	def running_totals(self, rows, dims, values) -> list:
		"""Added up along the time axis for each group; with no time axis, along the rows' order."""
		order = range(len(rows))
		if self.interval:
			order = sorted(order, key=lambda i: (tuple(str(v) for v in rows[i][1:dims]), rows[i][0] or ""))
		out = [None] * len(rows)
		totals = {}
		for i in order:
			group = tuple(rows[i][1:dims]) if self.interval else self.amounts.currency_of_row(rows[i])
			totals[group] = totals.get(group, 0) + (values[i] or 0)
			out[i] = totals[group]
		return out

	def shares(self, rows, values) -> list:
		"""A value's share of the result's total, in percent; with a group beside the time axis, of
		its period's total."""
		per_period = bool(self.interval and len(self.group_by) > len(self.amounts.currency_groups))

		def key(row):
			return (row[0] if per_period else None, self.amounts.currency_of_row(row))

		totals = {}
		for row, value in zip(rows, values, strict=True):
			totals[key(row)] = totals.get(key(row), 0) + (value or 0)
		out = []
		for row, value in zip(rows, values, strict=True):
			total = totals[key(row)]
			out.append(value * 100 / total if value is not None and total else None)
		return out

	# computing

	def compute(self, metric):
		if metric.key in self.values:
			return
		if metric.offset:
			# read over the range before, each period shown at its own: its keys only, its values
			# read there (`value_of`)
			self.values[metric.key] = self.keys_before(metric)
			if metric.key in self.amounts.from_rows:
				# its currencies are those of the rows read before, which name each record
				before = self.before(metric.offset, metric).amounts
				self.amounts.currencies[metric.key] = set(before.currencies.get(metric.key) or ())
				self.amounts.head_currencies[metric.key] = dict(before.head_currencies.get(metric.key) or {})
			return
		if isinstance(metric, FormulaMetric):
			self.values[metric.key] = "formula"
			for part in self.parts_of(metric):
				self.compute(part)
			return
		if self.at_any_time(metric):
			self.values[metric.key] = self.read_ever(metric)
			return
		read = self.run_step_metric if metric.step else self.run_doctype_metric
		if self.is_snapshot(metric):
			self.values[metric.key] = self.run_snapshot(metric, read)
		else:
			self.values[metric.key] = read(metric)

	@staticmethod
	def at_any_time(metric) -> bool:
		return getattr(metric, "over_time", None) == "ever"

	def read_ever(self, metric) -> dict:
		"""A value over every row of its group at any time (`over_time: ever`): the query read again
		without its periods and range, by its other groups, `{group: value}`. It is the same on each
		row of a group the other values make, and makes no row of its own (a customer's first month
		beside its months, without a row for every customer in every month)."""
		spec = replace(
			self.spec,
			metrics=(replace(metric, over_time=None),),
			time=None,
			order_by=(),
			limit=None,
			rank_by=None,
			other=False,
		)
		options = replace(
			self.options, time_range=None, any_time=True, compare_to_date=False, compare=None, interval=None
		)
		query = Query(spec, steps=self.steps, options=options, is_sub_query=True)
		result = query.run()
		for entry in result.get("not_permitted") or ():
			if entry not in self.not_permitted:
				self.not_permitted.append(entry)
		if metric.key in query.value_types:
			self.value_types[metric.key] = query.value_types[metric.key]
		if result.get("refused"):
			frappe.throw(_("{0}: {1}").format(metric.label or metric.key, result["refused"]))
		if result.get("not_permitted"):
			return {}
		return {tuple(row[:-1]): row[-1] for row in result["rows"]}

	def read_without(self, metric) -> tuple[int, ...]:
		"""On a Number card (`RunOptions.number`), the places of the spec's groups a value is not
		read by: a group that keeps apart the
		currencies of other values only. A grouping that keeps currencies apart belongs to the values
		it keeps apart (one Net Sales per company currency, one Outstanding Amount per party
		currency), and a value with no currency of its own (a unique count of customers) is read
		over none of them: one figure, not one per pair (critic 6 #15). A sum or a count read over
		them adds up to the same answer, so it is read by every group, as the rows are; a value
		that does not add up is read without the others. A step's value, a part of a formula and an
		amount whose currency is read from its rows are read by every group."""
		# kept as first read, when its value is: a group found to keep currencies apart only once
		# amounts are read from their rows (`from_rows`) came after, and the value was read by it
		if metric.key not in self.skips:
			self.skips[metric.key] = self.groups_not_its_own(metric)
		return self.skips[metric.key]

	def groups_not_its_own(self, metric) -> tuple[int, ...]:
		groups = self.amounts.currency_groups
		if (
			not groups
			or not self.options.number
			or not isinstance(metric, AggregateMetric)
			or metric.step
			or metric.aggregate in ("count", "sum")
			or metric.key in self.amounts.from_rows
			or any(metric.key in refs.values() for refs in self.refs.values())
		):
			return ()
		own = keeps_apart(self.amounts.amount_paths.get(metric.key), self.group_keys)
		return tuple(i for i, g in enumerate(self.group_by) if g.key in groups and g.key != own)

	def own_key(self, metric, key: tuple) -> tuple:
		"""A row's key as `metric` is read (`read_without`): the groups it is not read by are None."""
		if not (skip := self.read_without(metric)):
			return key
		at = 1 if self.interval else 0
		return tuple(None if k - at in skip else v for k, v in enumerate(key))

	def read_values(self, metric):
		# a value read without some groups has no keys of its own: its values are read as they are
		if self.read_without(metric):
			return self.values[metric.key].values()
		return (self.value_of(metric, k) for k in self.keys_of(metric))

	def keys_of(self, metric):
		if self.read_without(metric) or self.at_any_time(metric):
			# its value is the same on every row of the groups it is not read by: it makes none
			return set()
		if metric.offset:
			return set(self.values[metric.key])
		if isinstance(metric, FormulaMetric):
			keys = set()
			for part in self.parts_of(metric):
				keys.update(self.keys_of(part))
			return keys
		return set(self.values[metric.key])

	def value_of(self, metric, key):
		if metric.offset:
			return self.value_before(metric, metric.offset, key)
		if self.at_any_time(metric):
			value = self.values[metric.key].get(tuple(key[1:] if self.interval else key))
			# a group with no row of its own at any time counts none
			return 0 if value is None and metric.aggregate in ("count", "count_distinct") else value
		if isinstance(metric, FormulaMetric):
			parts = {ref: self.value_of(self.metrics[i], key) for ref, i in self.refs[metric.key].items()}
			value = evaluate(self.trees[metric.key], parts)
			return value * 100 if value is not None and self.fraction_as_percent(metric) else value
		values = self.values[metric.key]
		own = self.own_key(metric, key)
		value = values.get(own)
		if (
			value is None
			and self.zero_when_empty(metric)
			and not self.holds_no_value(metric, own)
			and not self.group_not_read(metric, own)
		):
			return 0
		return value

	def group_not_read(self, metric, own: tuple) -> bool:
		"""Whether a group came only from another value's rows (Tickets of a customer group Net Sales
		has no invoice for): the value read nothing there, which is no value, not 0. A period with
		no row of a group the value does read still counts 0 (R-N1). Only in a chart of two sources,
		on either side: in one source a group with no row of a value is 0 (a customer with no
		orders)."""
		if not self.group_by:
			return False
		if self._two_sources is None:
			self._two_sources = any(self.other_source(m) for m in self.requested)
		if not self._two_sources:
			return False
		at = 1 if self.interval else 0
		# the groups a value is read without are the same on each of its rows (`own_key`)
		skip = self.read_without(metric) or ()
		if len(skip) == len(self.group_by):
			return False
		seen = self._groups_read.get(metric.key)
		if seen is None:
			seen = self._groups_read[metric.key] = {
				k[at:] for k in self.values[metric.key] if isinstance(k, tuple)
			}
		return own[at:] not in seen

	def holds_no_value(self, metric, own: tuple) -> bool:
		"""Whether a step's sum is empty at `own`, not 0: its rows there hold no value, or the period
		has rows and none of them holds one (a change in a step's first period, which has none before
		it, ticket 221). A group with no row counts as 0 in any other period."""
		if not metric.step:
			return False
		values = self.values[metric.key]
		if own in values:
			return True
		if not self.interval or not own:
			return False
		empty = self._periods_with_values.get(metric.key)
		if empty is None:
			rows, held = set(), set()
			for k, v in values.items():
				if isinstance(k, tuple) and k:
					rows.add(k[0])
					if v is not None:
						held.add(k[0])
			# periods with rows, none of which holds a value; a period with no row counts 0
			empty = self._periods_with_values[metric.key] = rows - held
		return own[0] in empty

	def fraction_as_percent(self, metric) -> bool:
		"""A formula shown as Percent gives a fraction, shown as a percent, as a spreadsheet does:
		23 / 114 reads 20.18%. A formula of values already in percent points (an average of a Percent
		field, another formula shown as Percent) keeps its points: their sum or difference is points."""
		if metric.format != "percent":
			return False
		if metric.key not in self._fraction_as_percent:
			self._fraction_as_percent[metric.key] = not any(self.in_points(p) for p in self.parts_of(metric))
		return self._fraction_as_percent[metric.key]

	def in_points(self, metric) -> bool:
		"""A value already in percent points: shown as Percent, or read from a Percent field."""
		if metric.format == "percent":
			return True
		return self.field_type(metric, steps=bool(getattr(metric, "step", None))) == "Percent"

	def read_rows(self, metric) -> bool:
		"""Whether the metric's value came from records. A sum of 0 over real rows is an answer, the
		same 0 over no record is nothing (T3): a column whose every value is 0 says it read records,
		as `read_rows`. A count of 0, or a value not set on any row, read none."""
		if metric.offset:
			return metric.key in self.values and any(v is not None for v in self.read_values(metric))
		if isinstance(metric, FormulaMetric):
			return any(self.read_rows(p) for p in self.parts_of(metric))
		values = self.values.get(metric.key)
		if not isinstance(values, dict):
			return False
		counts = metric.aggregate in ("count", "count_distinct")
		return any(v is not None and not (counts and v == 0) for v in values.values())

	def zero_when_empty(self, metric) -> bool:
		if isinstance(metric, FormulaMetric):
			return any(self.zero_when_empty(p) for p in self.parts_of(metric))
		# a snapshot with no rows in a period's last grain has no level there: a group that left
		# reads nothing, not 0
		return metric.aggregate in ZERO_WHEN_EMPTY and not self.is_snapshot(metric)

	def date_bounds(self) -> tuple[datetime.date | None, datetime.date | None]:
		"""The first and last day the time range covers (datetimes for a range of hours); an open end
		is None. Read once, so every part of a result reads one now and one fiscal year."""
		if self._bounds is None:
			# a Company filter every number holds names the fiscal year as one on the query does
			first, *rest = [getattr(m, "filters", ()) for m in self.requested] or [()]
			held = tuple(f for f in first if all(f in other for other in rest))
			self._bounds = self.ended_by_age(
				range_bounds(self.range, (*self.filters, *self.extra_filters, *held), self.range_interval()),
				held,
			)
		return self._bounds

	def range_interval(self) -> str | None:
		"""The period a rolling range is read by: the query's, or the grain of the period column every
		dated value reads when longer. A month's rows are dated its first day, so "last 3 months" on
		them starts on a 1st (`periods.range_bounds`), as it does read by month."""
		grains = set()
		for m in self.metrics.values():
			if isinstance(m, FormulaMetric) or not getattr(m, "date_field", None):
				continue
			grains.add(self.column_grain(m))
		if len(grains) != 1 or None in grains:
			return self.interval
		(grain,) = grains
		if not self.interval or GRAIN_ORDER.index(grain) > GRAIN_ORDER.index(self.interval):
			return grain
		return self.interval

	def column_grain(self, metric) -> str | None:
		"""The grain of the period column a value is dated by: a saved result's (`Dataset Column`
		`grain`), or an earlier step's own period (its interval). None for a date of days."""
		step = self.steps.get(getattr(metric, "step", None))
		if isinstance(step, DatasetStep):
			return datasets.column_grain(step.dataset, metric.date_field)
		if isinstance(step, Spec) and metric.date_field == PERIOD and step.interval in GRAINS:
			return step.interval
		return None

	def ended_by_age(self, bounds, held=()):
		"""A filter "at least 30 days ago" on the date every number is dated by, the query's or one
		every number holds, ends the range there (ticket 215), "Any time" too: a period after it reads
		no row and is left out, not a false 0, and the period it cuts says so (`partial_periods`), not
		a silent part."""
		start, end = bounds
		if isinstance(end, datetime.datetime) or self.hourly():
			return bounds
		dated = {
			getattr(m, "date_field", None) for m in self.metrics.values() if not isinstance(m, FormulaMetric)
		}
		if len(dated) != 1:
			return bounds
		for f in (*self.filters, *self.extra_filters, *held):
			if isinstance(f, AnyOf | AllOf) or f[0] not in dated or not isinstance(f[2], RelativeDate):
				continue
			if f[1] == "<":
				last = add_days(getdate(f[2]), -1)
				if (end is None or last < end) and (start is None or last >= start):
					end = last
		return start, end

	def cut_by_age(self, keys, partial: dict | None) -> dict:
		"""Each value whose own "at least N days ago" on its date ends inside a period of the result,
		which the range holds whole: that period and its last day the value counts (ticket 220, N4).
		Its other values count the whole period, so the period itself is not cut (`ended_by_age`): the
		value's cell says so. By the value's key."""
		if not self.interval or self.hourly():
			return {}
		periods = {k[0] for k in keys if k and k[0]}
		ended = (partial or {}).get("last") or {}
		out = {}
		for m in self.requested:
			parts = self.parts_of(m) if isinstance(m, FormulaMetric) and m.key in self.refs else [m]
			dated = {getattr(p, "date_field", None) for p in parts}
			if len(dated) != 1 or None in dated:
				continue
			last = None
			for f in getattr(m, "filters", None) or ():
				if isinstance(f, AnyOf | AllOf) or f[0] not in dated or f[1] != "<":
					continue
				if isinstance(f[2], RelativeDate):
					day = add_days(getdate(f[2]), -1)
					last = day if last is None else min(last, day)
			if last is None:
				continue
			start = period_start(self.interval, last)
			period = period_key(start, self.interval)
			if period not in periods or last == getdate(period_last(self.interval, start)):
				continue
			if ended.get("period") == period and getdate(ended.get("to")) <= last:
				continue
			out[m.key] = {"period": period, "to": str(last)}
		return out

	def convert_window(self, metric=None) -> tuple[str | None, str | None] | None:
		"""The days a value in one currency reads, for its check that each row has a rate: a row of
		another year without one does not undo it. None, every row, for no range or a fiscal one,
		whose days need the query's Company (`date_bounds` is read once, after every value). A
		value of a Dataset (`metric`) is narrowed by its own and the chart's filters on its date
		too: "on or after 1 June" checks no row before (R484)."""
		r = self.range
		day = lambda d: str(d.date() if isinstance(d, datetime.datetime) else d) if d else None  # noqa: E731
		start = end = None
		if r is not None and getattr(r, "unit", None) != "fiscal_year":
			start, end = (day(d) for d in range_bounds(r, interval=self.range_interval()))
		if metric is not None and metric.date_field:
			# only the chart's filters the value takes: one about another source's rows narrows none of its own
			taken = [
				f
				for f in self.filters
				if not any(self.filter_elsewhere(metric, name) for name in filter_fields(f))
			]
			low, high = filtered_days(metric.date_field, [*taken, *metric.filters])
			start = max(filter(None, (start, low)), default=None)
			end = min(filter(None, (end, high)), default=None)
		if start is None and end is None:
			return None
		return start, end

	def hourly(self) -> bool:
		return self.interval == "hour" or (isinstance(self.range, RollingRange) and self.range.unit == "hour")

	def check_date_field(self, metric, fieldtype: str | None):
		"""An hour is read from a Datetime: a Date holds days."""
		if self.hourly() and fieldtype not in ("Datetime", None):
			frappe.throw(
				_("{0} holds days: pick Day or longer for {1}").format(
					frappe.bold(metric.date_field), frappe.bold(metric.label)
				),
				title=_("Not an hour"),
			)

	def fill_periods(self, keys: set):
		"""Periods with no rows read 0 for counts and sums, as Desk's own charts do
		(`periods.fill_periods`), for each group combination the result has."""
		if not self.fill_empty_periods:
			return
		if not self.interval or not any(self.zero_when_empty(m) for m in self.requested):
			return
		if not fill_periods(keys, self.interval, self.date_bounds(), bool(self.group_by)):
			self.empty_periods_not_filled = True

	def time_filter(self, metric, filters: list, has_field):
		"""The time range on the metric's date field. A metric without one fails a stored range,
		and skips a request's, saying so. A balance reads every row up to the range's end, or
		today's (`read_up_to`); over time, its periods' own rows and its opening apart
		(`opening_at`)."""
		if self.is_balance(metric):
			if not has_field(metric.date_field):
				frappe.throw(
					_("{0} is a balance read by {1}, which its source does not have").format(
						frappe.bold(metric.label), frappe.bold(metric.date_field)
					)
				)
			end = self.read_up_to()
			if isinstance(end, datetime.datetime):
				filters.append(Filter(metric.date_field, "<=", str(end)))
			else:
				filters.extend(range_filters(metric.date_field, None, end))
			return
		if self.is_snapshot(metric) and has_field(metric.date_field):
			filters.extend(range_filters(metric.date_field, *self.grains_read(metric)))
			return
		if not self.range or self.at_any_time(metric):
			return
		date_field = metric.date_field
		if not date_field or not has_field(date_field):
			if not self.range_at_run:
				frappe.throw(
					_("Metric {0} has no date field for the query's time range").format(
						frappe.bold(metric.label)
					)
				)
			self.skipped_filters.append({"metric": metric.key, "filter": ["(date)", "range"]})
			return
		filters.extend(range_filters(date_field, *self.date_bounds()))

	def related_elsewhere(self, metric, name: str, doctype) -> tuple[str, str] | None:
		"""For a summary of the records that point at another DocType than the metric's: its label, and
		whose value it is in words."""
		related = self.derived.get(name)
		if not isinstance(related, Related) or related.via or not isinstance(doctype, str):
			return None
		if related.dataset:
			# a Dataset's summary is read on the records it points at, a DocType's or a Dataset's (L4)
			return related.label or name, _(
				"it sums rows of Dataset {0}: use it on a DocType or Dataset whose records they point at"
			).format(related.dataset)
		owner = related_owner(related)
		if not owner:
			return None
		label = related.label or name
		return label, _("{0} is a value of each {1}, and {2} reads {3}").format(
			frappe.bold(label), _(owner), frappe.bold(metric.label), _(doctype)
		)

	def spec_filters_for(
		self, metric, has_field, field_of=None, source=None, tree_of=None, records=True
	) -> list:
		"""The spec's filters, each of which the metric must take, and the request's, which it takes
		where its source has the field. A request's filter on a group of a tree takes a field that
		links to a tree (`tree_of`, the DocType a field links to). `field_of` gives a filter's
		field (a DocField, or a step's column), so a filter on a record the user may not see is said.
		A metric on a step takes the dashboard's filters on a record in the step (`records=False`)."""
		applied = []
		balance_date = metric.date_field if self.is_balance(metric) else None
		for f in self.filters:
			if balance_date in filter_fields(f):
				frappe.throw(balance_date_filter_words(), title=_("A balance"))
			if any(self.filter_elsewhere(metric, name) for name in filter_fields(f)):
				self.skipped_filters.append(self.skipped_elsewhere(metric, f))
				continue
			for name in filter_fields(f):
				if not has_field(name):
					if whose := self.related_elsewhere(metric, name, source):
						frappe.throw(
							_("The filter on {0} does not apply to {1}: {2}").format(
								frappe.bold(whose[0]), frappe.bold(metric.label), whose[1]
							)
						)
					frappe.throw(
						_("The filter on {0} does not apply to {1}: its source has no such field").format(
							frappe.bold(name), frappe.bold(metric.label)
						)
					)
			applied.append(f)
		for f in self.extra_filters:
			if balance_date in filter_fields(f):
				# a dashboard's filter on the date would cut the rows before it: its period says which show
				self.skipped_filters.append(
					{"metric": metric.key, "filter": dump_filter(f), "reason": "balance"}
				)
				continue
			if all(has_field(name) for name in filter_fields(f)) and any(
				self.filter_elsewhere(metric, name) for name in filter_fields(f)
			):
				# a column of the same name on the other source is not the first Dataset's (ticket 239)
				self.skipped_filters.append(self.skipped_elsewhere(metric, f))
			elif all(has_field(name) for name in filter_fields(f)) and reads_tree(f, tree_of):
				applied.append(f)
			else:
				self.skipped_filters.append({"metric": metric.key, "filter": dump_filter(f)})
		if field_of:
			# inside an `any` too: a filter on a record the user may not see is said, not answered
			for f in leaves(applied):
				self.check_permitted(metric, f, field_of(f[0]), source)
		if not records:
			return applied
		applied += record_filters_for(
			metric.key,
			self.options.record_filters,
			source,
			has_field,
			field_of or (lambda _name: None),
			self.skipped_filters,
			self.not_permitted,
		)
		return applied

	def check_relative_days(self, metric, filters, links):
		"""A day before today compares a date: a number or a text compared with one reads a wrong
		count on MariaDB, not an error."""
		for f in leaves(filters):
			if isinstance(f[2], RelativeDate) and links.fieldtype_of(f[0], self.derived) not in (
				"Date",
				"Datetime",
			):
				frappe.throw(
					_("{0}: a day before today compares a date, and {1} is not one").format(
						metric.label, frappe.bold(f[0])
					)
				)

	def check_permitted(self, metric, f: Filter, df, source):
		"""A filter that names a record of a Link the user's User Permissions restrict, and not one
		of theirs: the answer would be an empty result that reads as zero."""
		say_not_permitted_on(self.not_permitted, metric.key, f, df, source)

	def parent_of(self, metric) -> str | None:
		"""The parent a child-table metric is read through, which the spec must name."""
		meta = frappe.get_meta(metric.doctype)
		if not meta.istable:
			if metric.parent_doctype:
				frappe.throw(_("{0} is not a child table: it has no parent_doctype").format(metric.doctype))
			return None
		if not metric.parent_doctype:
			frappe.throw(
				_(
					"{0} is a table of other DocTypes: name the one it is read through as parent_doctype"
				).format(frappe.bold(metric.doctype))
			)
		return parent_of(metric.doctype, metric.parent_doctype)

	def check_doctype_metric(self, metric):
		"""Every field a metric on a DocType names, and every field of the spec it takes, exists."""
		if not frappe.db.exists("DocType", metric.doctype, cache=True):
			frappe.throw(
				_("Metric {0} reads {1}, which is not a DocType").format(metric.label, metric.doctype)
			)
		links = Links(metric.doctype, self.parent_of(metric))

		def has_field(name):
			return links.can_make(name, self.derived)

		named = [metric.field, metric.date_field, *filter_fields_of(*metric.filters, *self.filters)]
		named += [g.field for g in self.group_by if not isinstance(g, EachGroup)]
		for g in self.each.values():
			check_list_column(metric.doctype, g.field)
		# a new column says which of its fields is missing, in its own words
		self.check_made(metric, links, named)
		self.check_parent_value(metric, links)
		for name in filter(None, named):
			if not has_field(name):
				if whose := self.related_elsewhere(metric, name, metric.doctype):
					frappe.throw(
						_("{0} cannot be used with {1}: {2}").format(
							frappe.bold(whose[0]), frappe.bold(metric.label), whose[1]
						)
					)
				frappe.throw(
					self.missing(
						metric,
						name,
						_("{0} has no field {1} for {2}").format(
							metric.doctype, frappe.bold(name), metric.label
						),
					)
				)
		self.check_relative_days(metric, [*metric.filters, *self.filters], links)
		if metric.convert:
			datasets.check_convert_fields(
				metric.label,
				metric.field,
				links.fieldtype_of(metric.field, self.derived),
				metric.date_field,
				links.fieldtype_of(metric.date_field, self.derived) if metric.date_field else None,
			)
			datasets.check_rates(metric.convert, metric.label)
		if metric.currency:
			links.amount_currency_path(metric.field, self.derived, metric.currency, strict=True)
		self.check_each(metric)
		if self.range and not metric.date_field and not self.at_any_time(metric):
			frappe.throw(
				_("Metric {0} has no date field for the query's time range").format(frappe.bold(metric.label))
			)
		self.need_date_field(metric)

	def check_dataset_metric(self, metric):
		"""Every column a metric on a Dataset names, and every field of the spec it takes, is one of
		its declared columns, or a field of the DocType a Link column reaches. Reads no rows: a
		Dataset declares its columns."""
		columns = {c.fieldname: c for c in datasets.declared(metric.dataset)}
		named = [metric.field, metric.date_field, *filter_fields_of(*metric.filters, *self.filters)]
		named += [g.field for g in self.group_by if not isinstance(g, EachGroup)]
		for name in filter(None, named):
			if not dataset_has(columns, name, self.derived):
				frappe.throw(
					self.missing(
						metric,
						name,
						_("Dataset {0} has no column {1} for {2}").format(
							frappe.bold(metric.dataset), frappe.bold(name), metric.label
						),
					)
				)
		self.check_each(metric)
		if metric.convert:
			datasets.check_convert(
				metric.dataset, metric.field, metric.date_field, metric.convert, metric.label
			)
		if self.range and not metric.date_field and not self.at_any_time(metric):
			frappe.throw(
				_("Metric {0} has no date field for the query's time range").format(frappe.bold(metric.label))
			)
		self.need_date_field(metric)

	# balances and the period before (`mvp/growth-design.md` topic 1)

	def is_balance(self, metric) -> bool:
		return isinstance(metric, AggregateMetric) and metric.over_time == "to_date"

	def is_snapshot(self, metric) -> bool:
		return isinstance(metric, AggregateMetric) and metric.over_time == "snapshot"

	def reads_level(self, metric) -> bool:
		"""Whether a value is read at a point in time (`is_level`), a formula by its resolved parts:
		every part a level."""
		if isinstance(metric, FormulaMetric):
			parts = self.parts_of(metric) if metric.key in self.refs else ()
			return bool(parts) and all(self.reads_level(p) for p in parts)
		return is_level(metric)

	def grains_read(self, metric) -> tuple:
		"""The days a snapshot's rows are read over: every grain the range touches, whole, up to
		the grain of today. A row for a grain still to come is not a level yet."""
		start, end = self.date_bounds()
		grain = metric.grain
		start = period_start(grain, getdate(start)) if start else None
		today = period_last(grain, period_start(grain, getdate()))
		end = min(period_last(grain, period_start(grain, getdate(end))), today) if end else today
		return start, end

	def run_snapshot(self, metric, read) -> dict:
		"""A snapshot's values: its rows read by its grain, and each period, or the whole range with
		no interval, given the values of its last grain with rows. That grain is the whole value's,
		not each group's: a group with no rows in it has no value there, as an account that left
		has none (`mvp/remaining-gaps-design.md` part 1). Which grain each period read is kept for
		its column (`snapshot_at`)."""
		self.date_bounds()  # the range's days at the query's own interval, before the grain's
		interval = self.interval
		self.interval = metric.grain
		try:
			by_grain = read(metric)
		finally:
			self.interval = interval
		last = {}
		for key in by_grain:
			if key and key[0] is not None:
				period = self.period_of_grain(key[0], metric.grain)
				last[period] = max(last.get(period, key[0]), key[0])
		self.snapshot_at[metric.key] = last
		out = {}
		for key, value in by_grain.items():
			if not key or key[0] is None:
				continue
			period = self.period_of_grain(key[0], metric.grain)
			if last[period] == key[0]:
				out[(period, *key[1:]) if self.interval else key[1:]] = value
		return out

	def level_said(self, metric) -> dict:
		"""How a level's column says it: `over_time`, a snapshot's `grain` and `at`, the grain each
		period read (`{period: grain}`), or with no interval the one grain the value read. A formula
		of levels says its snapshots' latest grain for each period."""
		leaves, todo = [], [metric]
		while todo:
			m = todo.pop()
			if isinstance(m, FormulaMetric):
				todo += self.parts_of(m) if m.key in self.refs else ()
			else:
				leaves.append(m)
		snapshots = [m for m in leaves if self.is_snapshot(m)]
		if not snapshots:
			return {"over_time": "to_date"}
		grain = max((m.grain for m in snapshots), key=GRAIN_ORDER.index)
		at = {}
		for m in snapshots:
			for period, read in self.snapshot_at.get(m.key, {}).items():
				at[period] = max(at.get(period, read), read)
		out = {"over_time": "snapshot", "grain": grain}
		if self.interval:
			out["at"] = at
		elif at:
			out["at"] = at[None]
		return out

	def period_of_grain(self, grain_key: str, grain: str):
		"""The result's period a grain's key falls in: None with no interval."""
		if not self.interval:
			return None
		return period_key(period_start(self.interval, period_of(grain, grain_key)), self.interval)

	def reads_balance(self, metric) -> bool:
		"""Whether a value is a balance, or a formula over one."""
		if isinstance(metric, FormulaMetric):
			return metric.key in self.refs and any(self.reads_balance(p) for p in self.parts_of(metric))
		return self.is_balance(metric)

	def read_up_to(self):
		"""The last moment a balance reads: the range's end, or today when that is later or there is
		none. A balance at a day still to come is not known."""
		_start, end = self.date_bounds()
		now = now_datetime() if isinstance(end, datetime.datetime) else getdate()
		return min(end, now) if end else now

	def opening_at(self, metric):
		"""Where a balance over time starts reading its periods' own rows: the range's first day. Its
		rows before it are read apart, once, as the opening. None when it reads from its first row."""
		if not (self.is_balance(metric) and self.interval):
			return None
		start, _end = self.date_bounds()
		return start

	def balances(self, flows: dict, opening: dict) -> dict:
		"""Each period's value as every row up to its end: the opening, then each period's own rows
		added in turn. Every period of the range is read, and one with no rows carries the value
		before it. A group with no rows before a period has no value there."""
		if not self.interval:
			return flows
		keys = set(flows) | {(None, *group) for group in opening}
		start, _end = self.date_bounds()
		if not fill_periods(keys, self.interval, (start, self.read_up_to()), bool(self.group_by)):
			self.empty_periods_not_filled = True
			# too many to fill: a group whose rows are all before the range still has its balance, at
			# the last period read
			read = [k[0] for k in keys if k[0] is not None]
			if read:
				last = max(read, key=lambda p: period_of(self.interval, p))
				held = {k[1:] for k in keys if k[0] is not None}
				keys |= {(last, *k[1:]) for k in keys if k[0] is None and k[1:] not in held}
		periods = {}
		for key in keys:
			if key[0] is not None:
				periods.setdefault(key[1:], []).append(key[0])
		# a count stays whole
		whole = all(isinstance(v, int) for v in (*flows.values(), *opening.values()) if v is not None)
		out = {}
		for group, of_group in periods.items():
			total = opening.get(group)
			# added as decimals, so a sum of amounts equals the database's own
			running = None if total is None else Decimal(str(total))
			for period in sorted(of_group):
				value = flows.get((period, *group))
				if value is not None:
					running = (running or 0) + Decimal(str(value))
				out[(period, *group)] = None if running is None else (int if whole else float)(running)
		return out

	def reads_offset(self) -> bool:
		"""Whether a requested value is another period's (`offset`), itself or through its parts."""
		return any(
			getattr(m, "offset", None) or any(getattr(p, "offset", None) for p in getattr(m, "parts", ()))
			for m in self.requested
		)

	def before(self, kind: str, metric=None) -> "Query":
		"""The query read again over the range a period or a year before (`kind`), its values by the
		same ids, for the values that read it: an `offset`, and a change against a year before. A
		range's end past today reads up to the same day before, so a period still running is read
		over the same days.

		A formula read before itself whose parts read periods before too (a saved growth over 3
		months, read 3 months before) gets a query of its own (`metric`): there its parts keep their
		offsets, which the shared one, read for those parts' own values, cannot."""
		whole = self.formula_read_before(metric, kind)
		cache = (kind, metric.key) if whole else kind
		if cache in self._before:
			return self._before[cache]
		start, _end = self.date_bounds()
		end = self.read_up_to()
		if isinstance(end, datetime.datetime) and not self.hourly():
			end = end.date()
		time_range = DateRange(
			str(moment_before(kind, self.interval, start)) if start else None,
			str(end_before(kind, self.interval, end)),
		)

		def needs(m) -> bool:
			return (
				m.offset == kind
				or m.compare == kind
				or any(p.offset == kind for p in getattr(m, "parts", ()))
			)

		# a saved formula reads its parts before as an inline one does (ticket 220, C2): by its
		# resolved formula, whose parts keep their ids
		own = {
			m.key: self.metrics[m.key]
			if isinstance(m, SavedMetric) and isinstance(self.metrics.get(m.key), FormulaMetric)
			else m
			for m in self.spec.metrics
		}
		# a formula reads the values it names: those are read before too
		keys = {k for k, m in own.items() if needs(m)}
		by_key = own
		todo = list(keys)
		while todo:
			for ref in FORMULA_REF.findall(getattr(by_key.get(todo.pop()), "formula", None) or ""):
				if ref in by_key and ref not in keys:
					keys.add(ref)
					todo.append(ref)

		def plain(m):
			if isinstance(m, FormulaMetric):
				parts = tuple(plain(p) for p in m.parts)
				return replace(m, show_as=None, compare=None, offset=None, parts=parts)
			return replace(m, show_as=None, compare=None, offset=None)

		if whole:
			# its parts keep their offsets: its range before reads them once more, plain, and ends
			metrics = (replace(own[metric.key], show_as=None, compare=None, offset=None),)
		else:
			metrics = tuple(plain(own[m.key]) for m in self.spec.metrics if m.key in keys)
		spec = replace(
			self.spec,
			metrics=metrics,
			order_by=(),
			limit=None,
			other=False,
		)
		options = replace(
			self.options,
			time_range=time_range,
			any_time=False,
			compare_to_date=False,
			compare=None,
			interval=None,
		)
		query = Query(spec, steps=self.steps, options=options, is_sub_query=True)
		result = query.run()
		for entry in result.get("not_permitted") or ():
			if entry not in self.not_permitted:
				self.not_permitted.append(entry)
		self._before[cache] = query
		return query

	def formula_read_before(self, metric, kind) -> bool:
		"""`metric` is a formula read `kind` before itself (an offset or a change against then) with
		a part that reads periods before as well."""
		if metric is None or not (metric.offset == kind or metric.compare == kind):
			return False
		resolved = self.metrics.get(metric.key, metric)
		return isinstance(resolved, FormulaMetric) and any(periods_back(p.offset) for p in resolved.parts)

	def first_row(self, metric):
		"""The day of the first row a value reads, its filters and the query's applied, at any time:
		a period before it has no value, not 0. None when it reads no row at all."""
		if metric.key in self._first_before:
			return self._first_before[metric.key]
		leaves, todo = [], [metric]
		while todo:
			m = todo.pop()
			if isinstance(m, FormulaMetric):
				todo += self.parts_of(m)
			elif m.date_field:
				leaves.append(m)
		firsts = tuple(
			AggregateMetric(
				key=f"first_{i}",
				label=m.label,
				aggregate="min",
				doctype=m.doctype,
				step=None if m.dataset else m.step,
				dataset=m.dataset,
				parent_doctype=m.parent_doctype,
				field=m.date_field,
				filters=m.filters,
			)
			for i, m in enumerate(leaves)
		)
		found = None
		if firsts:
			spec = replace(
				self.spec, metrics=firsts, group_by=(), time=None, order_by=(), limit=None, other=False
			)
			options = replace(
				self.options,
				time_range=None,
				any_time=True,
				compare_to_date=False,
				compare=None,
				interval=None,
			)
			result = Query(spec, steps=self.steps, options=options, is_sub_query=True).run()
			days = [getdate(v) for row in result["rows"] for v in row if v]
			found = min(days, default=None)
		self._first_before[metric.key] = found
		return found

	def value_before(self, metric, kind: str, key):
		"""The value of `metric` at the period `kind` before the one `key` names, read over the range
		before (`before`). No value where that period has none (a year's 53rd week) or ends before
		the value's first row."""
		query = self.before(kind, metric)
		if metric.key not in query.metrics or metric.key not in query.values:
			# refused there: the user may not read it, or amounts of several currencies
			return None
		m = query.metrics[metric.key]
		first = self.first_row(metric)
		if first is None:
			return None
		if not self.interval:
			_start, end = query.date_bounds()
			return None if end and getdate(end) < first else query.value_of(m, key)
		period = period_before(kind, self.interval, key[0]) if key[0] else None
		if period is None or getdate(period_last(self.interval, period_of(self.interval, period))) < first:
			return None
		return query.value_of(m, (period, *key[1:]))

	def keys_before(self, metric) -> dict:
		"""The keys a value read a period before gives this result: each of the range before's,
		shown at the period after it."""
		kind = metric.offset
		query = self.before(kind, metric)
		if metric.key not in query.metrics or metric.key not in query.values:
			return {}
		keys = query.keys_of(query.metrics[metric.key])
		if not self.interval:
			return dict.fromkeys(keys)
		out = {}
		for key in keys:
			if key[0] and (after := period_after(kind, self.interval, key[0])):
				out[(after, *key[1:])] = None
		return out

	def need_date_field(self, metric):
		"""A metric read by a time interval needs a date field to put its rows on."""
		if self.interval and not metric.date_field and not self.at_any_time(metric):
			frappe.throw(_("Metric {0} has no date field for a time interval").format(metric.label))

	def left_out(self) -> list[dict]:
		"""The rows a number over a new column leaves out because the column has no value there: two
		of its amounts are in different currencies (`calculated.Column.currency_gap`, critic 5 C-6).
		`[{"metric", "label", "doctype", "rows", "unset"?}]`, `unset` the rows of those on which an amount
		says no currency, for the result to say, as it says what a
		permission narrows. A number never leaves rows out without a word."""
		out = []
		for metric in self.metrics.values():
			if not isinstance(metric, AggregateMetric) or metric.step or not metric.field:
				continue
			made = self.derived.get(metric.field)
			if not is_calculated(made):
				continue
			read = self.doctype_read(metric)
			terms = read.new_terms()
			column = Column(made, terms.links, self.derived)
			gap = column.currency_gap()
			if gap is None:
				continue
			rows = read.query([fn.Count("*")], terms=terms).where(gap).run()[0][0]
			if not rows:
				continue
			left = {"metric": metric.key, "label": metric.label, "doctype": read.doctype, "rows": rows}
			# of those, the rows on which an amount says no currency: told apart, as a reason of its own
			unset = column.currency_gap(unset_only=True)
			if unset_rows := read.query([fn.Count("*")], terms=terms).where(unset).run()[0][0]:
				left["unset"] = unset_rows
				# which amount says none, and the field that would say it, for the screen to name
				# (critic 6 #2)
				# `first`: the amount the column is said in (its first), which needs its currency even
				# where it is 0: the screen says to put another first (critic 6 #2)
				home = column.amounts_path()
				left["unset_by"] = [
					{
						"field": column.label(name),
						"currency_field": terms.links.column(path)["path_label"],
						**({"first": True} if path == home else {}),
					}
					for name, path, gap in column.unset_parts()
					if read.query([fn.Count("*")], terms=terms).where(gap).run()[0][0]
				]
			out.append(left)
		return out

	def in_each_currency(self) -> dict:
		"""The filters and the groupings in ranges that compare amounts of more than one currency,
		each row in its own currency (critic 5 A-2): `{"filters": [field], "groups": [key]}`, for
		a screen, Flow and a saved chart to say "in each currency" beside the condition. Empty when
		every amount compared is in one currency. An earlier step's are said too: the words follow
		the condition, not the step shown (critic 6 #5)."""
		filters, groups = {}, {}
		ranges = [g for g in self.group_by if isinstance(g, RangeGroup)]
		for metric in self.metrics.values():
			if not isinstance(metric, AggregateMetric):
				continue
			if metric.step:
				source, on_result = self.step_plan(metric)

				def apart(name, source=source):
					if name in source.columns:
						source.ensure_currencies([name])
					return step_column_apart(source.columns.get(name))

				names = filter_fields_of(*on_result)
				# an earlier step's groups in ranges are its own: only its filters are said here
				filters.update(
					dict.fromkeys((source.result.get("in_each_currency") or {}).get("filters", ()), True)
				)
			else:
				read = self.doctype_read(metric)

				def apart(name, read=read):
					return amounts_apart(read, name, self.derived)

				names = [n for n in filter_fields_of(*read.filters) if read.has_field(n)]
			for name in names:
				if name not in filters and apart(name):
					filters[name] = True
			for g in ranges:
				if g.key not in groups and apart(g.field):
					groups[g.key] = True
		return {k: list(v) for k, v in (("filters", filters), ("groups", groups)) if v}

	def doctype_read(self, metric) -> "DocTypeRead":
		"""How a metric reads its DocType: the source, and every filter it takes (its own first).
		Made once per metric, so a skipped filter is said once."""
		if metric.key in self._doctype_reads:
			return self._doctype_reads[metric.key]
		doctype = metric.doctype
		if not frappe.db.exists("DocType", doctype, cache=True):
			frappe.throw(_("Metric {0} reads {1}, which is not a DocType").format(metric.label, doctype))
		meta = frappe.get_meta(doctype)
		# a child table is read through its parent, as frappe.get_list reads it
		parent_doctype = self.parent_of(metric)
		need_read(doctype, parent_doctype)
		links = Links(doctype, parent_doctype)
		read = DocTypeRead(
			doctype=doctype,
			meta=meta,
			parent_doctype=parent_doctype,
			links=links,
			terms=doctype_terms(self.derived, links),
			derived=self.derived,
		)

		def field_of(fieldname):
			return meta.get_field(fieldname) if "." not in fieldname else None

		for name in filter_fields_of(*metric.filters):
			if not read.has_field(name):
				frappe.throw(
					self.missing(
						metric,
						name,
						_("{0} has no field {1} for {2}").format(doctype, frappe.bold(name), metric.label),
					)
				)
		self.check_made(metric, links)
		self.check_parent_value(metric, links)
		self.check_each(metric)
		filters = list(metric.filters)
		for f in leaves(metric.filters):
			self.check_permitted(metric, f, field_of(f[0]), doctype)
		filters += self.spec_filters_for(
			metric,
			read.has_field,
			field_of,
			doctype,
			tree_of=lambda name: links.link_target_of(name, self.derived),
		)
		self.time_filter(metric, filters, read.has_field)
		self.check_relative_days(metric, filters, links)
		read.own, read.filters = len(metric.filters), filters
		# what every query of the read takes, a number's own filters aside: a summary reads no more
		links.reach = [
			list(f)
			for f in filters[read.own :]
			if not is_condition(f, self.derived) and not links.title_path(f)
		]
		self._doctype_reads[metric.key] = read
		return read

	def doctype_groups(self, metric, read, terms, by_period: bool = True):
		"""The period and the groups a DocType metric is read by: the terms to select, and the
		fields and terms to group by, made by `terms` for the query they go in. Without `by_period`,
		the groups alone (a balance's opening)."""
		doctype, meta, links = read.doctype, read.meta, terms.links
		fields = []
		group_by = []
		extra_groups = []
		if self.interval and by_period:
			self.need_date_field(metric)
			if is_term(metric.date_field, self.derived):
				period = DateTrunc(self.interval, terms(metric.date_field))
				fields.append(period.as_("_period"))
				extra_groups.append(period)
			else:
				fields.append({"DATE_TRUNC": [f"'{self.interval}'", metric.date_field], "as": "_period"})
				group_by.append("_period")
		skip = self.read_without(metric)
		for i, g in enumerate(self.group_by):
			name = g.key
			if i in skip:
				# a group that keeps other values' currencies apart: not read by, the same key shape
				fields.append(NullValue().as_(f"_g{i}"))
				continue
			if isinstance(g, EachGroup):
				check_list_column(doctype, g.field)
				# the framework's own column, not a field of the DocType: checked as `get_list` does
				links.check_field(doctype, g.field)
				# the whole value, split into its members after it is read (`split_members`)
				fields.append(f"{g.field} as _g{i}")
				group_by.append(g.field)
				self.columns_meta.setdefault(name, each_column(g))
				continue
			if isinstance(g, FieldGroup) and not read.has_field(g.field):
				if whose := self.related_elsewhere(metric, g.field, doctype):
					frappe.throw(
						_("{0} cannot be used with {1}: {2}").format(
							frappe.bold(whose[0]), frappe.bold(metric.label), whose[1]
						)
					)
				frappe.throw(_("{0} has no field {1} to group {2} by").format(doctype, g.field, metric.label))
			if is_term(name, self.derived):
				term = terms(name)
				fields.append(term.as_(f"_g{i}"))
				extra_groups.append(term)
				self.columns_meta.setdefault(
					name,
					derived_group_column(self.derived[name], links, self.derived)
					if name in self.derived
					else links.column(name),
				)
				self.keep_range_order(g)
				continue
			# the engine would leave out a field the user may not read and still group by it
			links.check(name)
			fields.append(f"{name} as _g{i}")
			group_by.append(name)
			self.columns_meta.setdefault(name, group_column(meta, name))
		return fields, group_by, extra_groups

	def run_doctype_metric(self, metric) -> dict:
		read = self.doctype_read(metric)
		doctype, terms = read.doctype, read.new_terms()
		links = terms.links
		fields, group_by, extra_groups = self.doctype_groups(metric, read, terms)

		if metric.field:
			self.keep_value_type(metric, links.fieldtype_of(metric.field, self.derived))
		fields += self.value_fields(metric, read, terms)
		from_rows = metric.key in self.amounts.from_rows
		opening_at = self.opening_at(metric)
		filters = None
		if opening_at:
			# the periods' own rows; the rows before the first period are the opening, read below
			filters = [*read.filters, Filter(metric.date_field, ">=", str(opening_at))]
		q = read.query(fields, filters, terms=terms, group_by=group_by, extra_groups=extra_groups)
		if (direction := self.sql_order(metric)) is not None:
			# the database applies the spec's sort and limit: the groups beyond it are never read
			q = q.orderby(Field("_value"), order=direction)
			q = q.orderby(*(Field(f"_g{i}") for i in range(len(self.group_by)))).limit(self.limit)
		else:
			q = q.limit(datasets.read_limits().rows + 1)
		rows = (q.limit(0) if only_columns() else q).run(as_dict=True)
		values = self.split_members(self.collect(rows), metric.aggregate)
		if opening_at:
			terms = read.new_terms()
			fields, group_by, extra_groups = self.doctype_groups(metric, read, terms, by_period=False)
			fields += self.value_fields(metric, read, terms)
			q = read.query(
				fields,
				[*read.filters, Filter(metric.date_field, "<", str(opening_at))],
				terms=terms,
				group_by=group_by,
				extra_groups=extra_groups,
			)
			opening_rows = q.limit(0 if only_columns() else datasets.read_limits().rows + 1).run(as_dict=True)
			opening = self.split_members(self.collect(opening_rows, by_period=False), metric.aggregate)
			# a group whose rows are all before the range still says its currency
			rows = [*rows, *opening_rows]
			values = self.balances(values, opening)
		elif self.is_balance(metric):
			values = self.balances(values, {})
		if from_rows:
			head = (
				f"_g{self.group_keys.index(keeps_apart(self.amounts.from_rows[metric.key], self.group_keys))}"
			)
			self.amounts.read_from_rows(
				metric,
				[r[head] for r in rows if r[head] and r["_amounts"]],
				read.links,
				every=[r[head] for r in rows if r[head]],
			)
		if self.keeps_empty_groups(metric):
			# the groups without the number's own filters, in a query of their own
			terms = read.new_terms()
			fields, group_by, extra_groups = self.doctype_groups(metric, read, terms)
			keys = read.query(
				fields, read.filters[read.own :], terms=terms, group_by=group_by, extra_groups=extra_groups
			)
			for key in self.split_members(
				self.collect(
					keys.limit(0 if only_columns() else datasets.read_limits().rows + 1).run(as_dict=True)
				)
			):
				values.setdefault(key, None)

		plain, conditions = read.split(read.filters)
		self.drill[metric.key] = {"doctype": doctype, "filters": plain, "date_field": metric.date_field}
		if conditions:
			# the list view cannot show a condition on a derived or linked field, nor an any of
			# conditions: `rows` can
			self.drill[metric.key]["derived_filters"] = [
				dump_filter(f)
				for f in read.filters
				if is_condition(f, self.derived) or read.links.title_path(f)
			]
		return values

	def value_fields(self, metric, read, terms) -> list:
		"""What a DocType metric selects beside its groups: its value, and each row's currency when
		it is read from the rows."""
		# an average is cast first (`aggregate_term`), which the framework's aggregate does not
		if metric.field and (is_term(metric.field, self.derived) or metric.aggregate == "avg"):
			fields = [aggregate_term(metric.aggregate, terms(metric.field)).as_("_value")]
		else:
			fields = [{AGGREGATES[metric.aggregate]: metric.field or "*", "as": "_value"}]
		if metric.key in self.amounts.from_rows:
			fields.append(amounts_term(metric, read.doctype).as_("_amounts"))
		return fields

	def step_source(self, name: str, pushed: list):
		"""The rows a metric on an earlier step reads, in DuckDB: the step with the filters pushed
		down into it, and the dashboard's filters on a record on its own sources."""
		return load_step(name, self.steps, self.options.record_filters, pushed)

	def load_step(self, name: str) -> StepSource:
		"""An earlier step's result with the dashboard's filters on a record, once per request. A
		DocType's rows are read with the filters pushed into them (`step_plan`): here, only their
		columns."""
		if isinstance(self.steps.get(name), DocTypeStep):
			return doctype_source(name, self.steps[name], columns_only=True)
		return load_step(name, self.steps, self.options.record_filters)

	def step_plan(self, metric, time_filters=None):
		"""For a metric on an earlier step: the source to query and the filters to apply there. A
		filter on a field that is not a column of the step's result but is a field of the step's
		sources is pushed down into the step. Made once per metric, so a skipped filter is said
		once."""
		if time_filters is None and metric.key in self._step_plans:
			return self._step_plans[metric.key]
		step = self.load_step(metric.step)
		columns = step.columns
		pushable = inner_has_field(self.steps[metric.step], self.steps, self.options.record_filters)

		def linkable(fieldname):
			# a field of a Link column's record, looked up on the result itself
			head = fieldname.split(".", 1)[0]
			return "." in fieldname and head in columns and columns[head].fieldtype == "Link"

		def local(fieldname):
			return fieldname in columns or fieldname in self.derived or linkable(fieldname)

		def has_field(fieldname):
			return local(fieldname) or pushable(fieldname)

		def link_of(fieldname):
			c = columns.get(fieldname)
			return c.options if c and c.fieldtype == "Link" else None

		filters = list(metric.filters)
		for name in filter_fields_of(*filters):
			# the number's own condition: one it cannot apply is refused, never skipped
			if not local(name):
				frappe.throw(_("{0} has no column {1}").format(step.label, frappe.bold(name)))
		# a field of the step's DocType, pushed down, is read there
		filters += self.spec_filters_for(
			metric,
			has_field,
			columns.get,
			tree_of=lambda name: (link_of(name) or "") if local(name) else None,
			records=False,
		)
		if metric.dataset:
			# a Dataset's rows hold the record in their Link column to its DocType
			held, missed = dataset_record_filters(
				self.options.record_filters, columns, metric.dataset, metric.key
			)
			for f in held:
				self.check_permitted(metric, f, columns.get(f.field), None)
			filters += held
			for entry in missed:
				if entry not in self.skipped_filters:
					self.skipped_filters.append(entry)
		if time_filters is None:
			self.time_filter(metric, filters, has_field)
		else:
			filters += time_filters(has_field)
		on_result, pushed = [], []
		# a DocType's rows read as a step's take every filter they can, the number's own too, where
		# they are read: a draft left out is neither counted to the cap nor asked for a rate (212's review)
		rows_step = isinstance(self.steps.get(metric.step), DocTypeStep)
		for f in filters:
			if rows_step and all(map(pushable, filter_fields(f))):
				pushed.append(f if isinstance(f, AnyOf | AllOf) else Filter(*f))
				continue
			where = {local(name) for name in filter_fields(f)}
			if where == {True, False}:
				frappe.throw(
					_(
						"Any of these on {0} reads its columns and the fields of its sources together: keep to one of them"
					).format(step.label)
				)
			if True in where:
				on_result.append(f)
			else:
				pushed.append(f if isinstance(f, AnyOf | AllOf) else Filter(*f))

		source = self.step_source(metric.step, pushed)
		for skipped in source.skipped_filters:
			entry = {"metric": metric.key, **skipped}
			if entry not in self.skipped_filters:
				self.skipped_filters.append(entry)
		if time_filters is None:
			self._step_plans[metric.key] = source, on_result
		return source, on_result

	def run_step_metric(self, metric) -> dict:
		self.check_each(metric)
		self.reaches_groups(metric)
		source, on_result = self.step_plan(metric)
		query = StepQuery(source, self.derived, metric)
		if metric.date_field:
			self.check_date_field(metric, query.fieldtype_of(metric.date_field))
		if metric.field:
			self.keep_value_type(metric, query.fieldtype_of(metric.field))
		if self.interval:
			self.need_date_field(metric)
		if opening_at := self.opening_at(metric):
			since = Filter(metric.date_field, ">=", str(opening_at))
			values = self.collect(query.aggregate([*on_result, since], self.interval, self.group_by))
			before = Filter(metric.date_field, "<", str(opening_at))
			opening = self.collect(
				query.aggregate([*on_result, before], None, self.group_by), by_period=False
			)
			values = self.balances(values, opening)
		groups = None
		if not opening_at:
			own = len(metric.filters)
			if self.keeps_empty_groups(metric) and getattr(source, "pushed", False):
				# a far query each costs a read of the far table: the groups and the value in one
				rows = query.aggregate(on_result[own:], self.interval, self.group_by, only=on_result[:own])
				values = self.collect([r for r in rows if r["_n"]])
				groups = self.collect(rows)
			else:
				values = self.collect(query.aggregate(on_result, self.interval, self.group_by))
			if self.is_balance(metric):
				values = self.balances(values, {})
		for g in self.group_by:
			meta = query.column_meta(g.key)
			self.meets(metric, g, meta)
			self.columns_meta.setdefault(g.key, meta)
			self.keep_range_order(g)
		if self.keeps_empty_groups(metric):
			# the step's own filters come first in `on_result`
			if groups is None:
				groups = self.collect(
					query.aggregate(on_result[len(metric.filters) :], self.interval, self.group_by)
				)
			for key in groups:
				values.setdefault(key, 0)
		return values

	def filter_elsewhere(self, metric, name: str) -> bool:
		"""Whether a chart's filter on `name` is about its first Dataset's rows and not this value's:
		the value reads a Dataset of another source, where a column of that name only shares it
		(Tickets' Status and Sales Invoice (ERP)'s). A column both reach through a Link to one
		Dataset (`customer.customer_group`) is one thing on both, and filters both (ticket 238)."""
		home = self.other_source(metric)
		if not home:
			return False
		mine, theirs = column_dataset(metric.dataset, name), column_dataset(home.dataset, name)
		if mine and mine == theirs and "." in name:
			return False
		column = lambda d: next((c for c in datasets.declared(d) if c.fieldname == name), None)  # noqa: E731
		a, b = column(metric.dataset), column(home.dataset)
		return not (a and b and a.fieldtype == b.fieldtype == "Link" and a.options == b.options)

	def skipped_elsewhere(self, metric, f) -> dict:
		"""A filter a value of another source did not take, with the label of its column and the
		Dataset that has it, so the chart says which value reads every row (ticket 239)."""
		home = self.other_source(metric)
		name = filter_fields(f)[0]
		column = next((c for c in datasets.declared(home.dataset) if c.fieldname == name), None)
		return {
			"metric": metric.key,
			"filter": dump_filter(f),
			"reason": "other_source",
			"label": _(column.label) if column and column.label else frappe.unscrub(name.split(".")[-1]),
			"of": home.dataset,
		}

	def other_source(self, metric):
		"""The chart's first value, when `metric` reads a Dataset of another Data Source than it."""
		if not getattr(metric, "dataset", None):
			return None
		home = next(
			(m for m in self.requested if isinstance(m, AggregateMetric) and (m.dataset or m.doctype)),
			None,
		)
		if not home or home is metric or not home.dataset or home.dataset == metric.dataset:
			return None
		source_of = lambda d: frappe.db.get_value("Dataset", d, "data_source", cache=True)  # noqa: E731
		return home if source_of(home.dataset) != source_of(metric.dataset) else None

	def reaches_groups(self, metric):
		"""A value of one Dataset beside another's is grouped by a field both reach: one only the
		other has (Tickets' Customer Email beside Sales Invoice (ERP)) is refused naming both, and
		the link that would make it reached (ticket 238)."""
		if not metric.dataset:
			return
		mine = {c.fieldname: c for c in datasets.declared(metric.dataset)}
		for g in self.group_by:
			if isinstance(g, EachGroup) or dataset_has(mine, g.field, self.derived):
				continue
			for other in self.requested:
				dataset = getattr(other, "dataset", None)
				if not dataset or dataset == metric.dataset:
					continue
				theirs = {c.fieldname: c for c in datasets.declared(dataset)}
				if not dataset_has(theirs, g.field, self.derived):
					continue
				column = theirs.get(g.field)
				frappe.throw(
					_("{0} does not reach {1} of {2}: group by a field both reach, or link them").format(
						frappe.bold(metric.dataset),
						frappe.bold(column.label if column and column.label else g.field),
						frappe.bold(dataset),
					),
					title=_("Group By"),
				)

	def meets(self, metric, g, meta: dict):
		"""Two values of Datasets of two sources meet on a group only where its values are of one
		thing: a Link to the same Dataset (`customer.customer_group` on both), or a period. A text
		column of each (two `status`) names two things that only share a name: refused, with words
		(`mvp/frappe-site-source-design.md` part 3)."""
		if not metric.dataset or meta.get("kind") == "time" or meta.get("fieldtype") in ("Date", "Datetime"):
			return
		of = (
			("Link", meta.get("options"))
			if meta.get("fieldtype") == "Link"
			else ("column", column_dataset(metric.dataset, g.key))
		)
		source = frappe.db.get_value("Dataset", metric.dataset, "data_source")
		first = self._group_domains.setdefault(g.key, (of, source, metric, meta))
		if first[0] == of or first[1] == source:
			return
		other, other_meta = first[2], first[3]
		label = meta.get("label") or other_meta.get("label") or g.key
		links = {
			m.dataset: c.get("options")
			for m, c in ((other, other_meta), (metric, meta))
			if c.get("fieldtype") == "Link"
		}
		if len(links) == 1:
			# one side's column names the other's linked record without being a link to it
			((linked, target),) = links.items()
			plain = metric.dataset if linked == other.dataset else other.dataset
			words = _("{0} of {1} is no link to {2}: link it first").format(
				frappe.bold(label), frappe.bold(plain), frappe.bold(target)
			)
		elif links:
			words = _("{0} links {1} to {2} and {3} to {4}: group by a field both reach").format(
				frappe.bold(label),
				frappe.bold(other.dataset),
				frappe.bold(links[other.dataset]),
				frappe.bold(metric.dataset),
				frappe.bold(links[metric.dataset]),
			)
		else:
			words = _(
				"{0} of {1} and of {2} are not linked: group by a field both reach through a link"
			).format(frappe.bold(label), frappe.bold(other.dataset), frappe.bold(metric.dataset))
		frappe.throw(words, title=_("Group By"))

	def keeps_empty_groups(self, metric) -> bool:
		"""Whether a group with rows but none that match the number's own filters is kept, as 0: the
		number's conditions act on the number, not on the rows. An average of no rows is no value,
		so a group without one stays out."""
		return (
			bool(metric.filters)
			and bool(self.interval or self.group_by)
			and metric.aggregate in ZERO_WHEN_EMPTY
			# a balance over time reads rows before its periods: their periods are not the result's
			and not (self.is_balance(metric) and self.interval)
			# a snapshot reads the grains with its own rows: a grain of other rows is not its last
			and not self.is_snapshot(metric)
		)

	def keep_value_type(self, metric, fieldtype: str | None):
		"""A value that is its field's type: a first or last date, or a sum, least or most of whole
		numbers (a later step's Count, read again), which has no decimals."""
		if fieldtype in ("Date", "Datetime") and metric.aggregate in ("min", "max"):
			self.value_types[metric.key] = fieldtype
		elif fieldtype == "Int" and metric.aggregate in ("sum", "min", "max"):
			self.value_types[metric.key] = fieldtype
		elif fieldtype and fieldtype not in TIME_OR_NUMBER and metric.aggregate in ("min", "max"):
			# the first or last of text is text: a Stored copy keeps it as text, not a number
			self.value_types[metric.key] = "Data"

	def keep_range_order(self, group):
		if isinstance(group, RangeGroup):
			order = {r.label: i for i, r in enumerate(group.ranges)}
			# a value in no range: below them first, above them and between two after them
			below, above, between = outside_ranges(group.ranges)
			if below:
				order.setdefault(below[1], -1)
			for label in (above and above[1], between):
				if label:
					order.setdefault(label, len(order))
			self.group_orders.setdefault(group.key, order)

	def check_made(self, metric, links, names=()):
		"""The new columns a metric reads, checked where they are made (`calculated.Column.check`),
		and what it reads of them: a number to add up, a date to put on the time axis."""
		for name in dict.fromkeys((metric.field, metric.date_field, *names)):
			if is_calculated(self.derived.get(name)):
				links.field_term(name, self.derived, for_filtering=True)
		made = self.derived.get(metric.field)
		if metric.aggregate in ("sum", "avg") and is_calculated(made):
			if kind_of(links.fieldtype_of(metric.field, self.derived)) != "number":
				frappe.throw(
					_("{0} adds up {1}, which is not a number").format(
						frappe.bold(metric.label), frappe.bold(made.label or made.key)
					),
					title=_("New column"),
				)
		if not metric.date_field or not links.can_make(metric.date_field, self.derived):
			# a missing date field is refused, or its range skipped, by `time_filter`
			return
		fieldtype = links.fieldtype_of(metric.date_field, self.derived)
		made = self.derived.get(metric.date_field)
		if is_calculated(made) and kind_of(fieldtype) != "date":
			frappe.throw(
				_("{0} reads its dates from {1}, which is not a date").format(
					frappe.bold(metric.label), frappe.bold(made.label or made.key)
				),
				title=_("New column"),
			)
		self.check_date_field(metric, fieldtype)

	def check_parent_value(self, metric, links):
		"""A child table's rows hold their parent's values once for each row: a sum, an average or a
		count of one would count each parent as many times as it has rows, so it is refused, never
		answered. A minimum, a maximum and a unique count read it as the parent holds it, and a
		parent's field still groups and filters the rows."""
		if metric.aggregate not in ONCE_A_ROW or not metric.field:
			return
		if not links.of_parent(metric.field, self.derived):
			return
		made = self.derived.get(metric.field)
		if made is not None:
			label = made.label or made.key
		elif metric.field == "parent":
			label = _("The {0} it belongs to").format(_(links.parent_doctype))
		else:
			label = links.column(metric.field)["label"]
		frappe.throw(
			parent_value_words(label, links.parent_doctype, metric.doctype),
			ParentValueError,
			title=_("Value of each {0}").format(_(links.parent_doctype)),
		)

	def check_each(self, metric):
		"""A group by each member of a list column puts a record with two members in two groups, so
		only numbers that add up from the SQL groups are read by it."""
		if not self.each:
			return
		lists = ", ".join(str(EACH_FIELDS[g.field]) for g in self.each.values())
		if metric.step:
			frappe.throw(
				_("{0} is read from a DocType's own records, not from a step's: {1}").format(
					lists, frappe.bold(metric.label)
				),
				title=_("Each value"),
			)
		if metric.aggregate in NOT_BY_EACH:
			frappe.throw(
				_(
					"{0} cannot be read by each of {1}: a record with several is in several groups. Count or sum them."
				).format(frappe.bold(metric.label), lists),
				title=_("Each value"),
			)

	def check_each_shares(self):
		for m in self.requested:
			if self.each and m.show_as == "share_of_total":
				frappe.throw(
					_(
						"{0} cannot be a share of the total by each of {1}: a record with several is counted in each."
					).format(
						frappe.bold(m.label), ", ".join(str(EACH_FIELDS[g.field]) for g in self.each.values())
					),
					title=_("Each value"),
				)

	def split_members(self, values: dict, aggregate: str | None = None) -> dict:
		"""The SQL groups of whole list values as groups of each member they hold: a record with two
		assignees adds to both. A value with no member is in the one empty group, None."""
		offset = 1 if self.interval else 0
		at = [(offset + i, g.field) for i, g in enumerate(self.group_by) if isinstance(g, EachGroup)]
		if not at:
			return values
		out = {}
		for key, value in values.items():
			for chosen in itertools.product(*(members_of(field, key[i]) for i, field in at)):
				k = list(key)
				for (i, _field), member in zip(at, chosen, strict=True):
					k[i] = member
				k = tuple(k)
				out[k] = merge(aggregate, out[k], value) if k in out else value
		return out

	def sql_order(self, metric):
		"""The order the database reads `metric`'s groups in when it can apply the spec's limit
		itself: the spec's one metric, a count (never empty, so no database's order of NULLs
		matters), sorted by its value, with nothing that needs every group (a time axis, `show_as`,
		or the groups a number's own filters keep at 0). None otherwise."""
		if not self.limit or len(self.rank_by) != 1 or self.requested != [metric] or self.interval:
			return None
		if self.spec.other:
			# the rest is read only when there is one: every group is needed to know it
			return None
		if self.each:
			# a SQL group is a whole list: a limit would cut it before it is split into members
			return None
		if metric.aggregate not in ("count", "count_distinct") or metric.show_as:
			return None
		if metric.filters and self.group_by:
			return None
		order = self.rank_by[0]
		if order.by != metric.key:
			return None
		return Order.desc if order.order == "desc" else Order.asc

	def collect(self, rows, by_period: bool = True) -> dict:
		# a view's limit, or a Stored Dataset's refresh's (R483)
		cap = datasets.read_limits().rows
		if len(rows) > cap:
			frappe.throw(
				_("{0} gives more than {1} rows. Group by fewer fields or add filters.").format(
					self.label, frappe.format(cap, "Int")
				),
				title=_("Too many rows"),
			)
		result = {}
		for r in rows:
			key = []
			if self.interval and by_period:
				key.append(period_key(r.get("_period"), self.interval))
			for i in range(len(self.group_by)):
				key.append(as_json_value(r.get(f"_g{i}")))
			value = r.get("_value")
			result[tuple(key)] = float(value) if isinstance(value, Decimal) else value
		return result

	# result shape

	def result_columns(self):
		columns = []
		if self.interval:
			column = {
				"name": PERIOD,
				"label": str(INTERVAL_LABELS[self.interval]),
				"kind": "time",
				"fieldtype": "Date",
				"interval": self.interval,
			}
			if self.interval == "hour":
				# hours as the database stores them: in the system's time zone, which a chart says
				column.update(fieldtype="Datetime", time_zone=get_system_timezone())
			columns.append(column)
		for key in self.group_keys:
			column = self.columns_meta.get(key) or {
				"name": key,
				"label": key,
				"kind": "group",
				"fieldtype": "Data",
			}
			if key in self.amounts.currency_groups:
				column = {**column, "currency_group": True}
			if key in self.amounts.apart_groups:
				column = {**column, "currency_apart": True}
			columns.append(column)
		for metric in self.requested:
			column = metric_column(metric, self)
			if skip := self.read_without(metric):
				# the same value on every row of these groups: a card takes it once
				column["read_without"] = [self.group_by[i].key for i in skip]
			# said only where it is needed: a 0 the card would otherwise read as nothing
			if self.read_rows(metric) and not any(self.read_values(metric)):
				column["read_rows"] = True
			columns.append(column)
		return columns

	def sort(self, rows, columns, orders=None):
		def sort_key(index, reverse=False):
			def key(row):
				v = row[index]
				# None last, either direction
				return (v is None) != reverse, v if v is not None else 0

			return key

		dims = len(columns) - len(self.requested)
		for i in reversed(range(dims)):
			order = self.group_orders.get(columns[i]["name"])
			if order:
				# a grouping in ranges keeps the order its ranges were given in
				rows.sort(key=lambda row, i=i, order=order: order.get(str(row[i]), len(order)))
				continue
			rows.sort(
				key=lambda row, i=i: (
					row[i] is None,
					str(row[i]) if not isinstance(row[i], int | float) else row[i],
				)
			)

		orders = self.order_by if orders is None else orders
		names = [c["name"] for c in columns]
		for order in reversed(orders):
			index = names.index(order.by)
			reverse = order.order == "desc"
			rows.sort(key=sort_key(index, reverse), reverse=reverse)
			if order.values is not None:
				# the values a person arranged first, in their order; the others stay as sorted above
				same = order_value(columns[index].get("fieldtype"))
				place = {same(v): i for i, v in enumerate(order.values)}
				rows.sort(key=lambda row, i=index, place=place: place.get(same(row[i]), len(place)))
		if self.amounts.currency_groups and any(o.by in self.given for o in orders):
			# amounts of two currencies do not rank against each other: each is ranked within its group
			rows.sort(
				key=lambda row: tuple(
					(c is None, str(c or "")) for c in self.amounts.currency_of_row(row, self.ranked_apart())
				)
			)
		return rows


# the fieldtypes whose least or most is not text
TIME_OR_NUMBER = frozenset({"Date", "Datetime", "Time", "Duration", *NUMERIC_TYPES})


def order_value(fieldtype: str | None):
	"""How a group's value is matched with a value of a person's order: a number as a number (the
	database's 1000.0 is JSON's 1000), anything else as text (a date is given as text)."""

	def same(v):
		if fieldtype in NUMERIC_TYPES and v not in (None, ""):
			try:
				return float(v)
			except (TypeError, ValueError):
				pass
		return str(v)

	return same


# metrics


def narrowed(metric, filters):
	"""A metric with `filters` holding as well as its own: an aggregate's rows, a saved Metric's (a
	variant), or each part of a formula."""
	return replace(metric, filters=(*metric.filters, *filters)) if filters else metric


def load_metric(name: str) -> AggregateMetric | FormulaMetric:
	"""A Metric document the user may read, as the metric it computes: the one reader of its spec
	for a query."""
	if not isinstance(name, str) or not frappe.db.exists("Metric", name, cache=True):
		frappe.throw(_("Metric {0} not found").format(name), frappe.DoesNotExistError)
	doc = frappe.get_cached_doc("Metric", name)
	if not frappe.has_permission("Metric", "read", doc):
		frappe.throw(_("Not permitted to read Metric {0}").format(name), frappe.PermissionError)
	return parse_stored_metric(doc.spec, doc.name)


def read_metric(name: str) -> AggregateMetric | FormulaMetric | None:
	"""A Metric as the metric it computes, whoever asks: what names what and what it reads, which
	the callers filter by the user's permissions. None for a name that is no Metric, or a spec this
	version cannot read."""
	if not isinstance(name, str):
		return None
	try:
		doc = frappe.get_cached_doc("Metric", name)
		return parse_stored_metric(doc.spec, doc.name)
	except (frappe.DoesNotExistError, frappe.ValidationError):
		frappe.clear_last_message()
		return None


def metric_parts(name: str) -> list[str]:
	"""The Metrics a formula Metric names; none for an aggregate."""
	metric = read_metric(name)
	return [p.metric for p in saved_parts(metric)]


def counts_less_counts(metric) -> bool:
	"""A formula that adds and takes away counts it holds inline as balances (open at each period's
	end) is a whole number. Any other formula stays as it reads."""
	return (
		inline_balances(metric)
		and all(p.aggregate in ("count", "count_distinct") for p in metric.parts)
		and not re.search(r"[*/]", re.sub(r"\{[^}]*\}", "", metric.formula))
	)


# the readings over time of a value read at a point in time
LEVELS = ("to_date", "last", "snapshot")


def is_level(metric, depth: int = 0) -> bool:
	"""Whether a value is read at a point in time, not added up over a period: a balance
	(`to_date`), each record's last row (`last`), a snapshot, or a formula whose every part is one,
	as open at each period's end is. A saved Metric is read as it is stored. The one question every
	screen asks (`mvp/remaining-gaps-design.md` part 1)."""
	if depth > MAX_FORMULA_DEPTH:
		return False
	if isinstance(metric, SavedMetric):
		stored = read_metric(metric.metric)
		return stored is not None and is_level(stored, depth + 1)
	if isinstance(metric, FormulaMetric):
		return bool(metric.parts) and all(is_level(p, depth + 1) for p in metric.parts)
	return isinstance(metric, AggregateMetric) and metric.over_time in LEVELS


def level_reading(metric, depth: int = 0) -> dict | None:
	"""How a level reads over time (`is_level`), as screens say it: `{"over_time"}`, with a
	snapshot's `grain` (a formula's longest). None for a value that adds up each period."""
	if not is_level(metric):
		return None
	leaves, todo = [], [metric]
	while todo and len(leaves) <= MAX_FORMULA_DEPTH:
		m = todo.pop()
		if isinstance(m, SavedMetric):
			todo.append(read_metric(m.metric))
		elif isinstance(m, FormulaMetric):
			todo += m.parts
		elif m is not None:
			leaves.append(m)
	grains = [m.grain for m in leaves if m.over_time == "snapshot"]
	if not grains:
		return {
			"over_time": "to_date" if all(m.over_time == "to_date" for m in leaves) else leaves[0].over_time
		}
	return {"over_time": "snapshot", "grain": max(grains, key=GRAIN_ORDER.index)}


def inline_balances(metric) -> bool:
	"""A formula of balances it holds inline (open at each period's end) is read at each period's
	end too. One of saved Metrics stays as it reads."""
	parts = getattr(metric, "parts", ())
	return (
		isinstance(metric, FormulaMetric)
		and bool(parts)
		and all(isinstance(p, AggregateMetric) and p.over_time == "to_date" for p in parts)
	)


def adds_amounts(metric, query) -> bool:
	"""Whether a formula with no format of its own adds and subtracts amounts alone ({revenue} -
	{credits}): it is an amount, in their currency, as an arithmetic column of amounts is (ticket
	220, L4). A product or a ratio of amounts is a number."""
	if not isinstance(metric, FormulaMetric) or metric.format != "number" or metric.show_as:
		return False
	if re.sub(r"\{[^}]+\}|[\s()+-]", "", metric.formula or ""):
		return False
	parts = query.parts_of(metric)
	return bool(parts) and all(metric_column(p, query)["fieldtype"] == "Currency" for p in parts)


def metric_column(metric, query):
	fmt = "Currency" if adds_amounts(metric, query) else FORMAT_FIELDTYPES[metric.format]
	aggregate = metric.aggregate if isinstance(metric, AggregateMetric) else None
	if (own := query.value_types.get(metric.key)) and (own != "Int" or fmt not in ("Currency", "Percent")):
		# the first or last date of the rows is a date, whatever the number's format says; whole
		# numbers stay whole
		fieldtype = own
	elif fmt in ("Currency", "Percent"):
		fieldtype = fmt
	elif aggregate in ("count", "count_distinct") or counts_less_counts(metric):
		fieldtype = "Int"
	else:
		fieldtype = "Float"
	precision = metric.precision
	if precision is None:
		precision = 0 if fieldtype == "Int" else 2
	column = {
		"name": metric.key,
		"label": metric.label,
		"kind": "metric",
		"fieldtype": fieldtype,
		"format": fmt,
		"precision": int(precision),
		# what made the number: a table adds up a column only when its numbers add up
		"aggregate": aggregate,
	}
	if query.each:
		# a record with several members is in several rows: the rows add up to more than the records
		column["aggregate"] = None
	if metric.name:
		column["metric"] = metric.name
	if metric.good_direction:
		# which way a change reads as good; without it a change is only a change
		column["good_direction"] = metric.good_direction
	open_span = inline_balances(metric)
	if open_span or query.is_balance(metric):
		column["over_time"] = "to_date" if open_span else metric.over_time
		if query.interval:
			# a balance at each period's end does not add up across periods: its total is its last
			column.update(aggregate=None, total="last")
	elif query.reads_level(metric):
		column.update(query.level_said(metric))
		if query.interval:
			column.update(aggregate=None, total="last")
	if metric.offset:
		column["offset"] = dump_period_kind(metric.offset)
	if metric.compare and metric.show_as:
		column["compare"] = dump_period_kind(metric.compare)
	if isinstance(metric, FormulaMetric):
		column["formula"] = metric.formula
	if how := metric.show_as:
		column["show_as"] = how
		if metric.key in query.shows_how:
			column["label"] = str(SHOW_AS_LABELS[how]).format(metric.label)
		# a change or a share does not add up; a running total's total is its last value
		column["aggregate"] = None
		column["total"] = "last" if how == "running_total" else None
		if how in ("percent_change", "share_of_total"):
			column.update(fieldtype="Percent", format="Percent", precision=1)
			return column
	if fieldtype == "Currency" and query.amounts.currency_unknown(metric):
		# amounts in a currency the user may not read print as plain numbers, never in another's
		column.update(fieldtype="Float", format="Number", currency_unread=True)
	elif fieldtype == "Currency":
		currencies = query.amounts.currencies_of(metric)
		if currencies and len(currencies) > 1:
			# each row is in one currency, kept apart by a group: what says which
			column.update(query.amounts.currency_source(metric))
			column["currencies"] = sorted(currencies)
		elif currencies:
			column["currency"] = next(iter(currencies))
			# kept apart by a group though the reader's rows are in one currency: a step over this
			# result keeps them apart by it too, as for a reader who reads several
			column.update(query.amounts.currency_source(metric))
		elif currencies is not None:
			# its currency is read, but no row adds an amount (none, or only 0): none is said
			pass
		elif query.amounts.in_site_currency(metric):
			# a Currency field whose options say nothing is in the site's currency, as Desk prints it
			if currency := frappe.db.get_default("currency"):
				column["currency"] = currency
		else:
			# no field or spec says its currency: a plain number, never the site's (ticket 154's rule)
			column.update(fieldtype="Float", format="Number")
	return column


def record_filters_for(
	key: str, record_filters, source: str | None, has_field, field_of, skipped: list, not_permitted: list
) -> list[Filter]:
	"""The filters a dashboard's record filters put on `source`, through the dashboard's map. A
	source the map has no field for, or a field it no longer has, skips the filter, and `skipped`
	says so. A record the user may not see goes to `not_permitted`, unless the field ignores User
	Permissions. The record's DocType is the filter's own: a Dynamic Link names none."""
	applied = []
	for r in record_filters:
		filters = r.filters_for(source)
		if filters is None or not all(has_field(f.field) for f in filters):
			entry = {"filter": r.as_list(), "doctype": source, "reason": "record"}
			skipped.append({"metric": key, **entry} if key else entry)
			continue
		applied += filters
		df = field_of(filters[0].field)
		if not (df and df.get("ignore_user_permissions")):
			say_not_permitted(not_permitted, key, filters[0], r.doctype, source)
	return applied


def check_rows(rows) -> None:
	"""What a rows query's own shape cannot say: its DocType, and every field it names, exist, and its
	date is a date. Reads no rows."""
	if rows.source.dataset:
		declared = {c.fieldname: c for c in datasets.declared(rows.source.dataset)}
		derived = saved_columns.rows_derived(rows)
		named = [*rows.columns, *filter_fields_of(*rows.filters), *(o.by for o in rows.order_by)]
		named += [n for c in rows.calculated for n in c.names()]
		for name in filter(None, (*named, rows.date_field)):
			if not dataset_has(declared, name, derived):
				frappe.throw(
					_("Dataset {0} has no column {1}").format(rows.source.dataset, frappe.bold(name)),
					title=_("Invalid List"),
				)
		rows = as_steps(rows)
	if rows.source.step:
		step = rows.source.step
		check(Spec(metrics=(AggregateMetric("rows", "rows", "count", step=step),), steps=rows.steps))
		return
	doctype = rows.source.doctype
	if not frappe.db.exists("DocType", doctype, cache=True):
		frappe.throw(
			_("DocType {0} not found").format(doctype), frappe.DoesNotExistError, title=_("Invalid List")
		)
	links = Links(doctype, rows.source.parent_doctype)
	derived = saved_columns.rows_derived(rows)
	named = [*rows.columns, *filter_fields_of(*rows.filters), *(o.by for o in rows.order_by)]
	for name in filter(None, (*named, rows.date_field)):
		if not links.can_make(name, derived):
			frappe.throw(
				_("{0} has no field {1}").format(doctype, frappe.bold(name)), title=_("Invalid List")
			)
	for c in rows.calculated:
		# made as the list makes it, so a kind that cannot read its fields says so
		links.field_term(c.key, derived, for_filtering=c.key not in rows.columns)
	if rows.date_field and kind_of(links.fieldtype_of(rows.date_field, derived)) != "date":
		frappe.throw(
			_("The list's period is read on {0}, which is not a date").format(frappe.bold(rows.date_field)),
			title=_("Invalid List"),
		)


# formulas

_ARITHMETIC = {
	"Add": operator.add,
	"Sub": operator.sub,
	"Mult": operator.mul,
	"Div": operator.truediv,
	"Pow": operator.pow,
}


def evaluate(node, values: dict):
	kind = node[0]
	if kind == "num":
		return node[1]
	if kind == "ref":
		return values.get(node[1])
	if kind in ("neg", "pos"):
		v = evaluate(node[1], values)
		return None if v is None else (-v if kind == "neg" else v)
	_, op, left, right = node
	a, b = evaluate(left, values), evaluate(right, values)
	if a is None or b is None:
		return None
	if op.__name__ == "Div" and not b:
		return None
	if op.__name__ == "Pow":
		# a root of a negative number, 0 to a negative power and a power too large to hold are no value
		try:
			out = operator.pow(float(a), float(b))
		except (ZeroDivisionError, OverflowError):
			return None
		return out if isinstance(out, float) and math.isfinite(out) else None
	return _ARITHMETIC[op.__name__](a, b)


# groups


def group_column(meta, g):
	"""A group on a field of the DocType itself, as `terms.column_of` reads the field; a linked
	field's path is `Links.column`'s. A standard field with no DocField (`owner`, `creation`) groups
	as text, its value as stored."""
	if not (df := meta.get_field(g)):
		return {
			"name": g,
			"label": _(meta.get_label(g)),
			"kind": "group",
			"fieldtype": "Data",
			"options": None,
		}
	out = {**column_of(meta, g), "kind": "group"}
	if df.ignore_user_permissions:
		# a step's filter on it is not limited by User Permissions either
		out["ignore_user_permissions"] = 1
	return out


def each_column(g: EachGroup) -> dict:
	return {
		"name": g.key,
		"label": g.label or str(EACH_FIELDS[g.field]),
		"kind": "group",
		"fieldtype": "Link" if g.field == "_assign" else "Data",
		"options": "User" if g.field == "_assign" else None,
		"each": g.field,
		# a record with several members is in several groups: the groups add up to more than it
		"multiplies": True,
		"empty_label": _("Not assigned") if g.field == "_assign" else _("No tags"),
	}


def check_list_column(doctype: str, field: str):
	"""A child table has no list columns: its rows are neither assigned nor tagged."""
	if frappe.get_meta(doctype).istable or not frappe.db.has_column(doctype, field):
		frappe.throw(
			_("{0} has no {1}").format(_(doctype), _(str(EACH_FIELDS[field]))), title=_("Each value")
		)


def members_of(field: str, value) -> list:
	"""The members a list column's value holds: `_assign` is a JSON list of users, `_user_tags`
	comma text. None stands for a value with none (NULL, `''`, `'[]'`)."""
	if field == "_assign":
		try:
			members = json.loads(value) if value else []
		except ValueError:
			members = []
		if not isinstance(members, list):
			members = []
	else:
		members = str(value or "").split(",")
	members = sorted({str(m).strip() for m in members if m is not None and str(m).strip()})
	return members or [None]


def merge(aggregate: str | None, a, b):
	"""Two SQL groups' values of one aggregate, as the value of the group they both fall in."""
	if a is None or b is None:
		return b if a is None else a
	if aggregate == "min":
		return min(a, b)
	if aggregate == "max":
		return max(a, b)
	return a + b


# earlier steps: the spec's `steps` maps a name to the spec of a step before, and a metric with
# `step: name` reads that step's result


def run_step(name: str, steps: dict, pushed: list | None = None, record_filters=()) -> StepSource:
	"""An earlier step's result, computed as the session user, with `pushed` filters (the later
	step's, on the step's own sources) and a dashboard's filters on a record taken where they
	apply."""
	spec = steps[name]
	if isinstance(spec, DatasetStep):
		return dataset_source(name, spec)
	if isinstance(spec, DocTypeStep):
		return doctype_source(name, spec, pushed or (), record_filters)
	depth = getattr(frappe.local, "analytics_step_depth", 0)
	if depth >= MAX_STEP_DEPTH:
		frappe.throw(_("Steps nest too deep at {0}").format(name))
	frappe.local.analytics_step_depth = depth + 1
	# an earlier step's rows are read whole when only the columns are asked: its amounts' currencies
	# are read from them. The first step is the result itself (`datasets.spec_step`)
	only = getattr(frappe.local, "analytics_columns_only", False)
	if depth:
		frappe.local.analytics_columns_only = False
	try:
		inner = Query(
			spec,
			steps=steps,
			options=RunOptions(filters=tuple(pushed or ()), record_filters=tuple(record_filters)),
			label=name,
			fill_empty_periods=False,
		)
		result = inner.run()
	finally:
		frappe.local.analytics_step_depth = depth
		frappe.local.analytics_columns_only = only
	unread_mixed = {m.key for m in inner.requested if len(inner.amounts.unread_currencies_of(m)) > 1}
	return StepSource(name, spec, result, unread_mixed, inner.amounts.ways)


def load_step(name: str, steps: dict, record_filters=(), pushed=()) -> StepSource:
	"""An earlier step's result, computed once per request for each user, set of steps, set of a
	dashboard's filters on a record and set of filters pushed down into it."""
	if name not in steps:
		frappe.throw(_("{0} is not a step of this query").format(frappe.bold(name)))
	if isinstance(steps[name], DatasetStep):
		# its rows are the Dataset's alone, whatever the other steps and filters
		return dataset_source(name, steps[name])
	if isinstance(steps[name], DocTypeStep):
		return doctype_source(name, steps[name], pushed, record_filters)
	cache = local_dict("analytics_step_sources")
	everything = json.dumps(
		[
			{n: dump_step(s) for n, s in steps.items()},
			[(r.as_list(), r.doctype, r.fields) for r in record_filters],
			[dump_filter(f) for f in pushed],
		],
		sort_keys=True,
		default=str,
	)
	key = (frappe.session.user, name, everything)
	if key not in cache:
		cache[key] = run_step(name, steps, list(pushed), record_filters=record_filters)
	return cache[key]


def filtered_days(date_field: str, filters) -> tuple[str | None, str | None]:
	"""The first and last day plain filters on `date_field` let through, as days, each None when
	they set none; a bound that is not a plain day (a relative one) sets none."""
	low = high = None

	def as_day(value):
		try:
			return str(frappe.utils.getdate(value)) if value else None
		except Exception:
			return None

	for f in filters:
		if isinstance(f, AnyOf | AllOf) or f[0] != date_field:
			continue
		op, value = f[1], f[2]
		if op in (">=", ">", "=") and (d := as_day(value)):
			low = max(low or d, d)
		if op in ("<=", "<", "=") and (d := as_day(value)):
			high = min(high or d, d)
		if op == "between" and isinstance(value, list | tuple) and len(value) == 2:
			if d := as_day(value[0]):
				low = max(low or d, d)
			if d := as_day(value[1]):
				high = min(high or d, d)
	return low, high


def dataset_step(
	steps: dict, dataset: str, metric: AggregateMetric | None = None, within: tuple | None = None
) -> str:
	"""The name of the step that reads `dataset` in `steps`, added when it is not there: one no step
	a person named has. A metric that converts its amounts reads a step of its own, its field in one
	currency, a rate looked for on each row in the days `within`."""
	step = DatasetStep(dataset)
	if metric is not None and metric.convert:
		step = DatasetStep(dataset, metric.convert, metric.field, metric.date_field, within)
	name = f"dataset:{dataset}"
	while name in steps and steps[name] != step:
		name += ":"
	steps[name] = step
	return name


def dataset_source(name: str, step: DatasetStep) -> StepSource:
	"""A Dataset's step's rows: the Dataset's, or with its amounts in one currency."""
	if step.convert:
		return datasets.converted(name, step)
	return datasets.source(name, step.dataset)


def doctype_step(
	steps: dict,
	metric: AggregateMetric,
	fields: tuple,
	within: tuple | None = None,
	summed: str | None = None,
) -> str:
	"""The name of the step that reads `metric`'s DocType's rows in `steps` (`DocTypeStep`), added
	when it is not there; summed per day, currency and group by the database with `summed`."""
	step = DocTypeStep(metric.doctype, fields)
	if metric.convert:
		step = DocTypeStep(
			metric.doctype, fields, metric.convert, metric.field, metric.date_field, within, summed
		)
	name = f"doctype:{metric.doctype}"
	while name in steps and steps[name] != step:
		name += ":"
	steps[name] = step
	return name


# a summed DocType step's column: how many of a group's rows hold an amount (not null, not 0)
HELD = datasets.HELD


def doctype_sums(step: DocTypeStep, columns: list, terms) -> tuple[list, list]:
	"""What the database selects and groups by for a summed step (R251): `step.field` by
	`step.summed`, the date as its day, every other column as it is, and how many rows of each group
	hold an amount, so a day whose amounts add up to 0 still asks for its rate."""
	select, groups = [], []
	for i, c in enumerate(columns):
		term = terms(c["name"])
		if c["name"] == step.field:
			select.append(aggregate_term(step.summed, term).as_(f"_c{i}"))
			held = fn.Sum(Case().when(term.isnotnull() & (term != 0), 1).else_(0))
			continue
		if c["name"] == step.date_field:
			term = DateTrunc("day", term)
		select.append(term.as_(f"_c{i}"))
		groups.append(term)
	select.append(held.as_(f"_c{len(columns)}"))
	return select, groups


def doctype_source(
	name: str, step: DocTypeStep, pushed=(), record_filters=(), columns_only: bool = False
) -> StepSource:
	"""A DocType's rows as a step's (`DocTypeStep`): its `fields` and the field each Currency field's
	currency is read from, read as the session user with `pushed` filters and a dashboard's filters
	on a record, at most `MAX_ROWS` of them (R227). Read once per request and user; in one currency
	when the step converts (`datasets.converted_rows`). With `columns_only`, no row is read: what a
	query asks of its columns before it pushes its filters down."""
	cache = local_dict("analytics_doctype_sources")
	key = (
		frappe.session.user,
		name,
		repr(step),
		columns_only,
		json.dumps(
			[[dump_filter(f) for f in pushed], [(r.as_list(), r.doctype, r.fields) for r in record_filters]],
			sort_keys=True,
			default=str,
		),
	)
	if key in cache:
		return cache[key]
	doctype = step.doctype
	need_read(doctype)
	links = Links(doctype)
	columns = [{**links.column(f), "kind": "group"} for f in step.fields]
	extra = currency_columns(links, columns, step.fields)
	columns += [{**links.column(p), "kind": "group"} for p in extra]
	filters, skipped, not_permitted = list(pushed), [], []
	# a dashboard's record filters, as on a DocType read: a record the user may not see is said
	# (`not_permitted`), never read as zero (212's review)
	meta = frappe.get_meta(doctype)
	filters += record_filters_for(
		None,
		record_filters,
		doctype,
		lambda field: field == "name" or bool(meta.get_field(field)),
		meta.get_field,
		skipped,
		not_permitted,
	)
	read = DocTypeRead(
		doctype=doctype,
		meta=frappe.get_meta(doctype),
		parent_doctype=None,
		links=links,
		terms=doctype_terms({}, links),
		derived={},
		filters=filters,
	)
	terms = read.new_terms()
	if step.summed:
		select, groups = doctype_sums(step, columns, terms)
		columns.append({"name": HELD, "label": HELD, "fieldtype": "Int", "kind": "group"})
		q = read.query(select, terms=terms, extra_groups=groups)
	else:
		q = read.query([terms(c["name"]).as_(f"_c{i}") for i, c in enumerate(columns)], terms=terms)
	rows = q.limit(0 if columns_only else MAX_ROWS + 1).run()
	if len(rows) > MAX_ROWS:
		frappe.throw(
			_("{0} has more than {1} rows here: narrow the range or the filters").format(
				_(doctype), frappe.format(MAX_ROWS, "Int")
			),
			title=_("Too many rows"),
		)
	source = StepSource(
		name,
		None,
		{
			"columns": columns,
			"rows": [list(r) for r in rows],
			"skipped_filters": skipped,
			**({"not_permitted": not_permitted} if not_permitted else {}),
		},
		names=[c["name"] for c in columns],
	)
	source.label = _(doctype)
	# what a related value's rows point at when it names no Link column: each record itself
	source.anchor = ("name", doctype)
	for column, c in source.result_columns.items():
		# the currencies of the rows that hold an amount, as a step's own amount column lists them
		if holder := source.columns[column].get("currency_field"):
			own, of = quoted(column), quoted(holder)
			# a day's sum of rows that hold amounts may be 0: its rows held one
			held = (
				f"{HELD} > 0" if step.summed and column == step.field else f"{own} IS NOT NULL AND {own} <> 0"
			)
			found = source.con.execute(
				f"SELECT DISTINCT {of} FROM ds WHERE {held} AND {of} IS NOT NULL"
			).fetchall()
			c["currencies"] = source.columns[column]["currencies"] = sorted(r[0] for r in found if r[0])
	if step.convert and not columns_only:
		source = datasets.converted_rows(name, source, step)
	cache[key] = source
	return source


def as_steps(rows: Rows) -> Rows:
	"""A list of a Dataset's rows as a list of a step's: how the engine reads it."""
	if not rows.source.dataset:
		return rows
	steps = dict(rows.steps)
	return replace(rows, source=Source(step=dataset_step(steps, rows.source.dataset)), steps=steps)


def dataset_has(columns: dict, name: str, derived: dict) -> bool:
	"""Whether a Dataset with these declared columns has `name`: a column, a value the spec makes,
	or a field of the DocType one of its Link columns reaches (`customer.territory`), read as a
	step's Link column is."""
	if name in columns or name in derived:
		return True
	head, dot, rest = name.partition(".")
	c = columns.get(head)
	if not (dot and c and c.fieldtype == "Link" and c.options):
		return False
	if c.get("link_to") == "Dataset":
		# a Dataset it links to: its own columns, its saved columns as a path reads them (R481,
		# `steps.saved_column`), and on through its Links (`datasets.link_source`)
		target = {t.fieldname: t for t in datasets.declared(c.options)}
		return dataset_has(target, rest, datasets.path_saved_columns(c.options))
	return Links(c.options).has(rest)


def amounts_term(metric, doctype: str):
	"""How many of a group's rows hold an amount of `metric`: a sum's zero amount adds none, so it
	is in no currency."""
	field = frappe.qb.DocType(doctype)[metric.field]
	if metric.aggregate != "sum":
		return fn.Count("*")
	return fn.Sum(Case().when(field != 0, 1).else_(0))


def capped_count(query, bound: int = COUNT_UPPER_BOUND) -> int:
	"""The rows `query` selects, counted up to `bound`: the database stops there, and `bound`
	means "at least this many"."""
	return frappe.qb.from_(query.limit(bound).as_("_rows")).select(fn.Count("*")).run()[0][0]


def is_term(fieldname: str, derived: dict) -> bool:
	"""A field the engine cannot name by itself: a related value, a group in ranges, a linked
	field's path."""
	return fieldname in derived or "." in fieldname


def amounts_apart(read, name: str, derived: dict) -> bool:
	"""Whether `name`, an amount of a DocType's rows, is in more than one currency on the rows the
	read keeps, its own filters on it aside: a condition on it compares each row in its own. The
	other filters stay: without them the read would scan every row the user may read on each run,
	and where they keep one currency no condition compares two (critic 6 #5, ticket 154 review)."""
	links = read.links
	if not read.has_field(name) or links.fieldtype_of(name, derived) != "Currency":
		return False
	path = links.currency_path_of(name, derived)
	if not path or is_currency_code(path) or not links.can_read(path):
		return False
	terms = read.new_terms()
	others = [f for f in read.filters if name not in filter_fields(f)]
	q = read.query([terms(path).as_("currency")], others, terms=terms, distinct=True).limit(2)
	return len({r[0] for r in q.run() if r[0]}) > 1


def step_column_apart(column) -> bool:
	"""Whether a step's column is an amount whose rows are in more than one currency."""
	if not column:
		return False
	if by := column.get("currency_by"):
		return len(set(by.get("currencies", {}).values())) > 1
	return bool(column.get("currency_field")) and len(column.get("currencies") or ()) > 1


def doctype_terms(derived: dict, links: Links):
	"""A function that gives the pypika term of a derived value or a linked field's path on a
	DocType's query, after checking that the user may use every field it names. Its joins are
	kept on `links` (`term.links`), which the caller applies to the query it builds."""

	def term(fieldname, *, for_filtering=False):
		# a term is checked as a value that is returned, unless the caller only filters or sorts by it
		return links.field_term(fieldname, derived, for_filtering=for_filtering)

	term.links = links
	return term


def split_derived(filters: list, derived: dict, terms) -> tuple[list, list]:
	"""Filters the framework's engine applies, and conditions on derived values and linked fields
	as pypika criteria."""
	plain, conditions = [], []
	for f in filters:
		if is_condition(f, derived) or terms.links.title_path(f):
			conditions.append(terms.links.condition(f, derived))
		else:
			plain.append(list(f))
	return plain, conditions


def column_dataset(dataset: str, path: str) -> str | None:
	"""The Dataset whose column a path of a Dataset's rows ends at: `customer.customer_group` of
	Tickets is Customer's, through Tickets' Link to Customer."""
	*hops, _field = path.split(".")
	for hop in hops:
		column = next((c for c in datasets.declared(dataset) if c.fieldname == hop), None)
		if not column or column.fieldtype != "Link" or column.link_to != "Dataset":
			return None
		dataset = column.options
	return dataset


def reads_tree(f, tree_of) -> bool:
	"""Whether a request's filter can be read on a source: one on a group of a tree needs a Link to
	a tree there (`tree_of(field)`: the DocType it links to, "" for none, None when it cannot tell)."""
	if isinstance(f, AnyOf | AllOf) or str(f[1]).lower() != DESCENDANTS or tree_of is None:
		return True
	target = tree_of(f[0])
	return target is None or is_tree(target)


def is_tree_filter(f, derived: dict) -> bool:
	"""A filter on a group of a tree, on a field of the source DocType itself."""
	return (
		not isinstance(f, AnyOf | AllOf) and str(f[1]).lower() == DESCENDANTS and not is_term(f[0], derived)
	)


def is_condition(f, derived: dict) -> bool:
	"""A filter the framework's engine cannot apply alone: an any of filters, or one on a derived
	value or a linked field."""
	return isinstance(f, AnyOf | AllOf) or is_term(f[0], derived) or str(f[1]).lower() in (DESCENDANTS, REST)


def filter_fields_of(*filters) -> list[str]:
	return [name for f in filters for name in filter_fields(f)]


@dataclass(slots=True)
class DocTypeRead:
	"""How one metric reads a DocType as the session user: its source and the filters it takes,
	its own first (`own` of them)."""

	doctype: str
	meta: object
	parent_doctype: str | None
	links: Links
	terms: object
	derived: dict
	own: int = 0
	filters: list = dataclasses.field(default_factory=list)

	def has_field(self, fieldname: str) -> bool:
		return self.links.can_make(fieldname, self.derived)

	def new_terms(self):
		"""The terms of one more query on the source: its own joins (`Links.fork`)."""
		return doctype_terms(self.derived, self.links.fork())

	def split(self, filters: list, terms=None) -> tuple[list, list]:
		"""Filters the framework's engine applies, and the conditions it cannot (on derived values
		and linked fields), made by `terms` (the read's own by default)."""
		plain, conditions = split_derived(filters, self.derived, terms or self.terms)
		if self.parent_doctype:
			plain.append(["parenttype", "=", self.parent_doctype])
		return plain, conditions

	def query(
		self,
		select: list,
		filters: list | None = None,
		*,
		terms,
		group_by=(),
		extra_groups=(),
		distinct=False,
	):
		"""A query of `select`, made by `terms` (`new_terms`), over the rows `filters` keep (all of
		the metric's by default). It joins what its terms and its conditions ask for."""
		plain, conditions = self.split(self.filters if filters is None else filters, terms)
		q = select_terms(
			self.doctype,
			select,
			filters=plain,
			group_by=", ".join(group_by) or None,
			distinct=distinct,
			ignore_permissions=False,
			parent_doctype=self.parent_doctype,
		)
		q = terms.links.apply(q)
		for condition in conditions:
			q = q.where(condition)
		if extra_groups:
			q = q.groupby(*extra_groups)
		return q


def metric_date_field(metric: AggregateMetric | FormulaMetric, depth=0) -> str | None:
	"""The date field a saved metric reads over time: an aggregate's own, a formula's that of the
	first part that has one, as Explore offers its period."""
	if isinstance(metric, AggregateMetric):
		return metric.date_field
	if depth > MAX_FORMULA_DEPTH:
		return None
	for p in metric.parts:
		part = read_metric(p.metric) if isinstance(p, SavedMetric) else p
		if part and (field := metric_date_field(part, depth + 1)):
			return field
	return None


def metric_doctypes(m, depth=0) -> set[str]:
	"""The DocTypes a Metric document reads, through formulas; a name that is no Metric reads none."""
	metric = read_metric(m) if depth <= MAX_FORMULA_DEPTH else None
	if isinstance(metric, FormulaMetric):
		inline = {p.doctype for p in metric.parts if isinstance(p, AggregateMetric)}
		return (inline - {None}).union(*(metric_doctypes(p.metric, depth + 1) for p in saved_parts(metric)))
	return {metric.doctype} - {None} if metric else set()


def metric_datasets(m, depth=0) -> set[str]:
	"""The Datasets a Metric document reads, through formulas."""
	metric = read_metric(m) if depth <= MAX_FORMULA_DEPTH else None
	if isinstance(metric, FormulaMetric):
		inline = {p.dataset for p in metric.parts if isinstance(p, AggregateMetric)}
		return (inline - {None}).union(*(metric_datasets(p.metric, depth + 1) for p in saved_parts(metric)))
	return {metric.dataset} - {None} if metric else set()


def spec_doctypes(spec: Spec | Rows) -> set[str]:
	"""The DocTypes a spec's metrics, or a rows query, read, through saved metrics, formulas and
	steps: the ones a dashboard's filter by fieldname or on a record reaches."""
	out = {spec.source.doctype} - {None} if isinstance(spec, Rows) else set()
	# a Dataset's step reads no DocType
	steps = (s for s in spec.steps.values() if not isinstance(s, DatasetStep | DocTypeStep))
	for s in (*(() if isinstance(spec, Rows) else (spec,)), *steps):
		for m in s.metrics:
			for part in (m, *getattr(m, "parts", ())):
				if isinstance(part, SavedMetric):
					out |= metric_doctypes(part.metric)
				elif isinstance(part, AggregateMetric) and part.doctype:
					out.add(part.doctype)
	return out


def spec_datasets(spec: Spec | Rows) -> set[str]:
	"""The Datasets a spec's metrics, or a rows query, read, through saved metrics, formulas and
	steps."""
	out = {s.dataset for s in spec.steps.values() if isinstance(s, DatasetStep)}
	if isinstance(spec, Rows) and spec.source.dataset:
		out.add(spec.source.dataset)
	steps = (s for s in spec.steps.values() if not isinstance(s, DatasetStep | DocTypeStep))
	for s in (*(() if isinstance(spec, Rows) else (spec,)), *steps):
		for m in s.metrics:
			for part in (m, *getattr(m, "parts", ())):
				if isinstance(part, SavedMetric):
					out |= metric_datasets(part.metric)
				elif isinstance(part, AggregateMetric) and part.dataset:
					out.add(part.dataset)
	return out


def limits_of(spec: Spec | Rows) -> list[dict]:
	"""What the user's permissions limit a spec's rows to: through its DocTypes
	(`user_permissions.limited_by`) and its Datasets' Link columns (`datasets.limited_by`)."""
	return limited_by(spec_doctypes(spec)) + datasets.limited_by(spec_datasets(spec))


# the steps before a metric on a step


def inner_has_field(spec: Spec, steps: dict, record_filters=()):
	"""A function that tells whether a field exists on a source of a step's spec, so a filter on it
	can be pushed down into the step. A step it reads is the one the request runs, with the
	dashboard's filters on a record. A Dataset has nothing below its rows."""
	if isinstance(spec, DatasetStep):
		return lambda fieldname: False
	if isinstance(spec, DocTypeStep):
		# a field of the DocType's own: read there, as the user
		meta = frappe.get_meta(spec.doctype)
		return lambda fieldname: "." not in fieldname and source_has_field(meta, fieldname)
	q = Query(spec, steps=steps)
	derived = set(q.derived)
	sources = []
	for metric in q.metrics.values():
		if not isinstance(metric, AggregateMetric):
			continue
		if metric.step:
			# `q.steps`: the steps with the Datasets this spec reads
			names = set(load_step(metric.step, q.steps, record_filters).columns)
			sources.append(lambda f, names=names: f in names or f in derived)
		else:
			meta = frappe.get_meta(metric.doctype)
			sources.append(lambda f, meta=meta: f in derived or source_has_field(meta, f))

	def has_field(fieldname):
		return any(s(fieldname) for s in sources)

	return has_field
