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
import operator
from collections.abc import Collection
from dataclasses import dataclass, replace
from decimal import Decimal

from pypika import Order
from pypika import functions as fn
from pypika.terms import Criterion, Field

import frappe
from frappe import _, _lt
from frappe.analytics.calculated import is_calculated, kind_of
from frappe.analytics.links import PARENT, Links, parent_of, related_fieldtype, select_terms
from frappe.analytics.spec import (
	EACH_FIELDS,
	FORMULA_REF,
	NEEDS_TIME,
	PERIOD,
	ZERO_WHEN_EMPTY,
	AggregateMetric,
	AllOf,
	AnyOf,
	CalendarRange,
	DateRange,
	EachGroup,
	FieldGroup,
	Filter,
	FormulaMetric,
	RangeGroup,
	Related,
	RollingRange,
	SavedMetric,
	Spec,
	Time,
	TimeRange,
	dump,
	dump_filter,
	dump_step,
	filter_fields,
	leaves,
	metric_of_doc,
	parse,
	parse_formula,
)
from frappe.analytics.steps import StepSource, column_name
from frappe.analytics.terms import (
	AGGREGATES,
	DESCENDANTS,
	DESK_INTERVALS,
	MAX_FORMULA_DEPTH,
	as_json_value,
	as_list,
	filter_criterion,
	is_tree,
	local_dict,
	range_case,
	source_has_field,
)
from frappe.core.doctype.user_permission.user_permission import get_user_permissions
from frappe.permissions import get_allowed_docs_for_doctype
from frappe.query_builder.custom import DateTrunc
from frappe.utils import (
	add_days,
	add_to_date,
	comma_and,
	get_datetime,
	get_system_timezone,
	getdate,
	now_datetime,
)
from frappe.utils.dateutils import get_period_beginning, get_period_ending, get_year_ending, get_year_start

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
# a metric's query reads at most this many groups; one with more is refused, not loaded into memory
MAX_ROWS = 100_000
# a time series is filled with empty periods only up to this many rows
MAX_FILLED_ROWS = 5000
HOUR = datetime.timedelta(hours=1)
# an hour's key in a result, as every database's hour is read back
HOUR_FORMAT = "%Y-%m-%d %H:00:00"
# the aggregates that add, average or compare amounts: a count of them is a count
AMOUNT_AGGREGATES = frozenset({"sum", "avg", "min", "max"})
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
# a count stops reading here, as Desk's list view counts (`count_upper_bound`): this many means more
COUNT_UPPER_BOUND = 1001
# why a number is refused (`Query.refuse`): it adds amounts of several currencies; the user may not
# read which currency some of them are in; it ranks such amounts against each other
READ, UNREAD, RANKS = "read", "unread", "ranks"
# a way's `leads_to` names at most this many records
MAX_NAMED = 3


@dataclass(frozen=True, slots=True)
class Way:
	"""One way to read a refused number's amounts apart: the query's spec read that way, and the
	steps it reads, with the groups it adds."""

	way: str
	label: str
	leads_to: str
	changes: str
	spec: Spec
	steps: dict
	groups: tuple[str, ...]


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
		"""The filters on `source`, or None when the map has no entry for it."""
		for doctype, fieldname, type_field in self.fields:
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
	# a dashboard's "Show by": the interval in place of the spec's, when it has one
	interval: str | None = None
	# a dashboard's filters on a record, each source by its own field
	record_filters: tuple[RecordFilter, ...] = ()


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
	share, or under an each group (a record in several groups), where one run is not the total, nor
	when the run gives no row, as when amounts in several currencies are refused. Nothing under a
	limit: its total is the sum of the rows shown, which the table adds itself."""
	if spec.each_groups() or spec.limit:
		return {}
	# a value shown as a change or a share goes, and so does a formula that names one gone
	metrics, gone = list(spec.metrics), set()
	while dropped := [
		m for m in metrics if m.show_as or set(FORMULA_REF.findall(getattr(m, "formula", None) or "")) & gone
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
	spec, options = bounded_by_rows(spec, options)
	out = {}
	if plain:
		out.update(_totals_of(spec, metrics, with_parts(plain), plain, (), options))
	if kept and apart:
		out.update(_totals_of(spec, metrics, with_parts(kept), kept, apart, options))
	return out


def bounded_by_rows(spec: Spec, options: RunOptions) -> tuple[Spec, RunOptions]:
	"""The spec and the request with their time range as the days the rows read: a rolling range
	starts at its interval's period, which a run without the interval would not."""
	rows = Query(number_for_period(spec, options), options=options)
	if not rows.range:
		return spec, options
	start, end = rows.date_bounds()
	if isinstance(start or end, datetime.datetime):
		# a range of hours reads the same hours with any interval
		return spec, options
	days = DateRange(moment(start), moment(end))
	if rows.range_at_run:
		return spec, replace(options, time_range=days)
	return replace(spec, time=replace(spec.time, range=days)), options


def _totals_of(spec: Spec, metrics: list, run_keys: set, keys: set, apart: set, options) -> dict:
	"""The totals of the values `keys`, run with `run_keys` and grouped by the groups `apart` (one
	total per currency of each), or by none (one total each)."""
	whole = replace(
		spec,
		metrics=tuple(m for m in metrics if m.key in run_keys),
		group_by=tuple(g for g in spec.group_by if g.key in apart),
		time=Time(None, spec.range) if spec.range else None,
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
	under any other range its interval goes, and it reads the whole range. A number shown as a
	change keeps its interval: a change needs one."""
	if not options.compare_to_date or not (options.time_range or options.any_time):
		return spec
	if not spec.interval or spec.group_by or any(m.show_as in NEEDS_TIME for m in spec.metrics):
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
		elif isinstance(metric, AggregateMetric):
			q.check_each(metric)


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
	):
		self.spec = spec
		# the spec as it is saved, before a request changes it: the ways of a refusal are made of it
		self.stored = stored or spec
		self.steps = spec.steps if steps is None else steps
		self.options = options = options or RunOptions()
		self.interval = spec.interval
		self.group_by = spec.group_by
		self.group_keys = [g.key for g in spec.group_by]
		# values the spec makes of a row: related values, groups in ranges and new columns, by key
		self.derived = {**spec.related_by_key(), **spec.range_groups(), **spec.calculated_by_key()}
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
		self.compare_to_date = options.compare_to_date
		# what a refusal of too many rows names: a step's name, or the query itself
		self.label = label or _("The query")
		# a step's rows are the data's own: no zero rows for empty periods
		self.fill_empty_periods = fill_empty_periods
		# set when the series would pass MAX_FILLED_ROWS: its empty periods are left out, and said so
		self.empty_periods_not_filled = False

		# every metric the query computes, resolved, by its id: a requested metric's id is its key,
		# a formula part's is the formula's id and the part's key
		self.metrics = {}
		self.refs = {}  # a formula's id -> {its reference: the id of the metric it names}
		self.trees = {}  # a formula's id -> its parsed tree
		self.shows_how = set()  # saved metrics shown another way: their column's label says how
		self.requested = [self.resolve(m, m.key) for m in spec.metrics]
		self.given = {m.key: m for m in spec.metrics}
		self.skipped_filters = []
		self.request_interval(options.interval)

		# a Currency amount's currencies, by its id
		self.currencies = {}
		# where each row of an amount says its currency (`terms.currency_path`), read or not; on an
		# earlier step, its column that says it, or that names the record whose currency it is
		self.amount_paths = {}
		# the amounts whose path on a step names a record, not a currency (`currency_by`)
		self.head_paths = set()
		# each value of an amount's path's head (`currency_head`) and the currency it says, when read
		self.head_currencies = {}
		# Currency metrics whose currency field the user may not read: no currency is said
		self.currency_unread = set()
		# the currencies of amounts the user may not read the currency of: only ever counted
		self._unread_currencies = {}
		# the spec's groups that keep apart the currencies of an amount that spans several: its path,
		# or the record that says it. Within each currency a number is ranked, limited and shared
		self.currency_groups = ()
		self.apart_groups = set()
		self.group_currencies = {}
		# a number would add amounts of several currencies: why, by the id of the metric refused
		self._refusals = {}
		self.ways = ()
		# filter values the user's User Permissions exclude: reported, never answered as zero
		self.not_permitted = []
		# set on the sub-queries this query runs itself, so they do not run their own
		self.is_sub_query = False
		self._step_sources = {}
		self._doctype_reads = {}  # an aggregate's id -> its DocTypeRead
		self._step_plans = {}  # an aggregate's id -> (its step's source, the filters on it)

		self.values = {}  # an aggregate's id -> {key: value}
		# a minimum or maximum of a date: the column holds dates, not numbers, by the aggregate's id
		self.date_values = {}
		self.columns_meta = {}  # group key -> column
		self.group_orders = {}  # a group in ranges: its label -> its place among the ranges
		self.drill = {}
		self._bounds = None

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
		if reason:
			self.skipped_filters.append({"interval": interval, "reason": reason})
			return
		self.interval = interval
		self.spec = replace(self.spec, time=replace(self.spec.time, interval=interval))

	def date_fieldtype(self, metric) -> str | None:
		if metric.step:
			column = load_step(metric.step, self.steps).columns.get(metric.date_field)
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
			saved = load_metric(m.metric)
			trail = (*trail, m.metric)
			if m.show_as and not m.label:
				self.shows_how.add(id)
			resolved = replace(saved, key=id, label=m.label or saved.label, show_as=m.show_as)
		else:
			resolved = replace(m, key=id)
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
					self.resolve(parts[ref], part_id, depth + 1, trail)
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
		return resolved

	def as_amount(self, metric, steps: bool = False):
		"""An aggregate of a Currency field reads amounts, whatever its `format` says: a sum, an
		average or a comparison of ₹ and $ is refused, and a spec that leaves `format` out (its
		default is "number") shows the field's currency. A percent is said on purpose and stays. An
		earlier step's column is read only with `steps`, when the query runs: building a query, as
		`check` does, runs no step."""
		if (
			not isinstance(metric, AggregateMetric)
			or metric.format in ("currency", "percent")
			or metric.aggregate not in AMOUNT_AGGREGATES
			or not metric.field
			or bool(metric.step) != steps
		):
			return metric
		if metric.step:
			if metric.step not in self.steps:
				return metric
			column = load_step(metric.step, self.steps).columns.get(metric.field)
			fieldtype = column.get("fieldtype") if column else None
		else:
			if not frappe.db.exists("DocType", metric.doctype, cache=True):
				return metric
			links = Links(metric.doctype, self.parent_of(metric))
			if not links.can_make(metric.field, self.derived):
				return metric
			fieldtype = links.fieldtype_of(metric.field, self.derived)
		return replace(metric, format="currency") if fieldtype == "Currency" else metric

	def part(self, formula, ref: str):
		return self.metrics[self.refs[formula.key][ref]]

	def parts_of(self, formula) -> list:
		return [self.metrics[i] for i in self.refs[formula.key].values()]

	def currencies_of(self, metric) -> set[str] | None:
		"""The currencies a Currency metric's rows are in; None when its source does not say (a
		formula: its parts')."""
		if isinstance(metric, FormulaMetric):
			out = None
			for part in self.parts_of(metric):
				part_currencies = self.currencies_of(part)
				if part_currencies is not None:
					out = (out or set()) | part_currencies
			return out
		return self.currencies.get(metric.key)

	def currency_unknown(self, metric) -> bool:
		"""Whether some of a metric's amounts are in a currency the user may not read."""
		if isinstance(metric, FormulaMetric):
			return any(self.currency_unknown(part) for part in self.parts_of(metric))
		return metric.key in self.currency_unread

	def refuse_unread_mix(self, formula):
		"""A formula adds no amounts in different currencies, also when the user may not read
		which currency some of them are in."""
		if not self.currency_unknown(formula):
			return
		seen, unknown = set(), False
		for part in self.leaf_parts(formula):
			if part.key in self._unread_currencies:
				seen |= self._unread_currencies[part.key]
			elif part.key in self.currency_unread:
				unknown = True
			else:
				seen |= self.currencies.get(part.key) or set()
		if len(seen) > 1 or (unknown and seen):
			self.refuse(formula, UNREAD)

	def unread_currencies_of(self, metric) -> set[str]:
		"""The currencies of a metric's amounts that the user may not read the currency of."""
		return set().union(*(self._unread_currencies.get(p.key, ()) for p in self.leaf_parts(metric)))

	def leaf_parts(self, metric) -> list:
		if isinstance(metric, FormulaMetric):
			return [leaf for part in self.parts_of(metric) for leaf in self.leaf_parts(part)]
		return [metric]

	def refuse(self, metric, why):
		"""Note that `metric` would add amounts of several currencies: the result is refused
		(`refusal`), and no number is computed."""
		self._refusals.setdefault(metric.key, why)

	def refuse_unread_across(self):
		"""Numbers each in one currency the user may not read, of several currencies, are not ranked
		against each other or added into a share's total, unless a group keeps them apart."""
		ranked = {o.by for o in self.order_by} if self.limit else set()
		for metric in self.requested:
			if len(self.unread_currencies_of(metric)) < 2 or self.kept_apart(metric):
				continue
			if metric.key in ranked:
				self.refuse(metric, RANKS)
			# a running total along time adds within each group; one along the rows adds across them
			elif metric.show_as == "share_of_total" or (
				metric.show_as == "running_total" and not self.interval
			):
				self.refuse(metric, UNREAD)

	def is_mixed(self, metric) -> bool:
		# whatever a formula prints as, a part of ₹ and a part of $ are not added, divided or compared
		currencies = self.currencies_of(metric)
		return bool(currencies and len(currencies) > 1)

	def currency_leaves(self, metric) -> list:
		"""A metric's amounts that say their currencies."""
		return [p for p in self.leaf_parts(metric) if p.format == "currency" and self.currencies.get(p.key)]

	def mixed_leaves(self, metric) -> list:
		"""The amounts of a metric that span currencies: each such amount, or every amount of a
		formula whose amounts are in different currencies."""
		leaves = self.currency_leaves(metric)
		if self.is_mixed(metric) and isinstance(metric, FormulaMetric):
			return leaves
		return [p for p in leaves if len(self.currencies[p.key]) > 1]

	def kept_apart(self, metric) -> bool:
		"""Whether the spec's groups keep apart the currencies of every amount of a metric."""
		return all(
			keeps_apart(self.amount_paths.get(p.key), self.group_keys)
			for p in self.leaf_parts(metric)
			if p.format == "currency"
		)

	def prepare(self):
		"""Whether a filter names a record the user may not see, then the currencies of every
		amount, before any number is computed, and whether a number would add amounts of several
		(`refusal`)."""
		for key, metric in list(self.metrics.items()):
			if (amount := self.as_amount(metric, steps=True)) is not metric:
				self.metrics[key] = amount
				self.requested = [amount if m is metric else m for m in self.requested]
		self.read_filters()
		if self.not_permitted:
			return
		for metric in self.metrics.values():
			if isinstance(metric, AggregateMetric):
				if metric.step and (source := self.step_plan(metric)[0]).result.get("refused"):
					self.refuse(metric, source)
				self.resolve_currency(metric)
		for metric in self.metrics.values():
			if isinstance(metric, FormulaMetric):
				self.refuse_unread_mix(metric)
		self.check_each_shares()
		found, apart = {}, set()
		for m in self.requested:
			for p in self.leaf_parts(m):
				if not (key := keeps_apart(self.amount_paths.get(p.key), self.group_keys)):
					continue
				apart.add(key)
				if len(self.currencies.get(p.key) or self._unread_currencies.get(p.key) or ()) > 1:
					found.setdefault(key, {}).update(self.head_currencies.get(p.key) or {})
		self.currency_groups = tuple(k for k in self.group_keys if k in found)
		# the groups the spec keeps an amount's currencies apart by, also where its rows hold one
		# currency: a screen leaves such a group out of a name when it holds one value
		self.apart_groups = apart
		# a group by the record that says the currency is ranked and shared by that currency
		self.group_currencies = found
		self.refuse_unread_across()
		for metric in self.requested:
			keys = {
				keeps_apart(self.amount_paths.get(p.key), self.group_keys) for p in self.mixed_leaves(metric)
			}
			# a formula's amounts are each in one currency on a row only when one group keeps them all apart
			if None in keys or (isinstance(metric, FormulaMetric) and len(keys) > 1):
				self.refuse(metric, READ)

	def run(self) -> dict:
		self.prepare()
		if self._refusals or self.not_permitted:
			return self.refused_result()
		for metric in self.requested:
			self.compute(metric)

		keys = set()
		for metric in self.requested:
			keys.update(self.keys_of(metric))
		self.fill_periods(keys)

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
		if self.limit:
			rows = self.first_rows(rows)

		result = {
			"columns": columns,
			"rows": rows,
			"skipped_filters": self.skipped_filters,
			"drill": self.drill,
		}
		if self.empty_periods_not_filled:
			result["empty_periods_not_filled"] = True
		if self.is_sub_query:
			return result
		if partial := self.partial_periods(keys):
			result["partial"] = partial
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
		q = Query(spec, steps=self.steps, options=replace(options, compare_to_date=False))
		q.is_sub_query = True
		return q.run()

	# amounts of several currencies: refused, with the ways to read them apart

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
		out["refused"] = self.refusal()
		return out

	def group_columns(self):
		"""The group columns a result would have, read without a row."""
		for metric in self.metrics.values():
			if not isinstance(metric, AggregateMetric):
				continue
			if not metric.step:
				self.doctype_groups(metric, self.doctype_read(metric))
				continue
			query = StepQuery(self, self.step_plan(metric)[0], self.derived, metric)
			for g in self.group_by:
				query.term(g.key)
				self.columns_meta.setdefault(g.key, query.column_meta(g.key))

	def refusal(self) -> dict:
		"""What a refused result says, and its ways: each a whole spec that reads the amounts apart,
		what it leads to and what it changes. A reader who may not read an amount's currency is
		told no currency, and offered only the ways their permissions allow."""
		metrics = [
			m
			for m in self.requested
			if m.key in self._refusals or any(p.key in self._refusals for p in self.leaf_parts(m))
		]
		whys = set(self._refusals.values())
		sources = {w for w in whys if isinstance(w, StepSource)}
		if sources:
			# an earlier step is refused: its ways, with each later step grouped by what they add
			source = next(iter(sources))
			one = len({s.name for s in sources}) == 1 and whys == sources
			self.ways = self.step_ways(source) if one else ()
			out = {**source.result["refused"], "metrics": [m.key for m in metrics]}
			out["ways"] = [self.dump_way(w) for w in self.ways]
			return out
		unread = bool(whys & {UNREAD, RANKS}) or any(self.currency_unknown(m) for m in metrics)
		self.ways = self.currency_ways(metrics, unread)
		label = metrics[0].label if len(metrics) == 1 else comma_and([m.label for m in metrics], False)
		out = {"reason": "several_currencies", "metrics": [m.key for m in metrics]}
		one = len(metrics) == 1
		if RANKS in whys:
			out["says"] = (
				_(
					"{0} ranks amounts in more than one currency, and you may not read the field that says which."
				)
				if one
				else _(
					"{0} rank amounts in more than one currency, and you may not read the field that says which."
				)
			).format(label)
		elif unread:
			out["says"] = (
				_(
					"{0} adds amounts in more than one currency, and you may not read the field that says which."
				)
				if one
				else _(
					"{0} add amounts in more than one currency, and you may not read the field that says which."
				)
			).format(label)
		else:
			currencies = sorted(set().union(*(self.currencies_of(m) or () for m in metrics)))
			symbols = currency_symbols(currencies)
			out["says"] = (_("{0} adds amounts in {1}.") if one else _("{0} add amounts in {1}.")).format(
				label, comma_and([symbols[c] for c in currencies], False)
			)
			out["currencies"] = currencies
			if not self.ways:
				out["says"] += " " + self.filter_hint(metrics)
		out["ways"] = [self.dump_way(w) for w in self.ways]
		return out

	def filter_hint(self, metrics) -> str:
		"""What to do when no way applies: filter to one record that says the currency, or to one."""
		for metric in metrics:
			for p in self.mixed_leaves(metric):
				if not p.step and (head := amount_head(self.fields_of(p), self.amount_paths.get(p.key))):
					label = self.doctype_read(p).links.column(head)["label"]
					return _("Filter to one {0} or one currency.").format(label.lower())
		return _("Filter to one currency.")

	def currency_ways(self, metrics, unread: bool) -> tuple:
		"""The ways to read the amounts of `metrics` apart: one number per currency (a group by
		each amount's path), and in each record's currency (a group by the Link on the path, with an
		amount in its document's own currency read as its twin `base_` field). A way is offered only
		when it applies to every amount, every metric can be grouped by it, and the user may read
		what it reads."""
		need = []
		for metric in metrics:
			for p in self.leaf_parts(metric):
				if p.format == "currency" and not keeps_apart(self.amount_paths.get(p.key), self.group_keys):
					if p not in need:
						need.append(p)
		if any(p.key not in self.amount_paths for p in need):
			# an amount whose rows do not say their currency cannot be read apart
			return ()
		ways = []
		paths = list(dict.fromkeys(self.amount_paths[p.key] for p in need))
		readable = not unread and all(
			p.key not in self.head_paths
			and (p.step or self.doctype_read(p).links.can_read(self.amount_paths[p.key]))
			for p in need
		)
		if readable and self.can_group_all(paths) and self.one_per_row(metrics, self.amount_paths):
			currencies = sorted(set().union(*(self.currencies.get(p.key) or () for p in need)))
			symbols = [currency_symbols(currencies)[c] for c in currencies]
			leads_to = (
				_("A number in {0} and a number in {1}").format(*symbols)
				if len(symbols) == 2
				else _("A number in each of {0}").format(comma_and(symbols, False))
			)
			ways.append(
				self.way(
					"per_currency",
					_("One number per currency"),
					leads_to,
					paths,
					{},
				)
			)
		heads = [self.head_way(p) for p in need]
		if need and all(heads):
			groups = list(dict.fromkeys(h["head"] for h in heads))
			swaps = {p.key: h["twin"] for p, h in zip(need, heads, strict=True) if h["twin"]}
			by = {p.key: h["head"] for p, h in zip(need, heads, strict=True)}
			if self.can_group_all(groups) and self.one_per_row(metrics, by):
				first = heads[0]
				# a reader who may not read the head's currency is not told it here either
				if unread or not (need[0].step or self.doctype_read(need[0]).links.can_read(first["path"])):
					leads_to = _("A number for each {0}").format(first["label"].lower())
				else:
					leads_to = self.head_leads_to(need[0], first)
				ways.append(
					self.way(
						"per_company",
						_("In each {0}'s currency").format(first["label"].lower()),
						leads_to,
						groups,
						swaps,
					)
				)
		return tuple(ways)

	def one_per_row(self, metrics, group_of: dict) -> bool:
		"""Whether a way's groups leave each row of every formula in one currency: all its amounts
		grouped by the same path or record (`group_of`, by amount id; kept apart by the spec else)."""
		for metric in metrics:
			if not isinstance(metric, FormulaMetric):
				continue
			keys = {
				group_of.get(p.key) or keeps_apart(self.amount_paths.get(p.key), self.group_keys)
				for p in self.currency_leaves(metric)
			}
			if len(keys) > 1:
				return False
		return True

	def head_way(self, metric) -> dict | None:
		"""How an amount is kept apart by the record that says its currency: the Link on its path to
		group by, and its twin `base_` field when its own document says its currency. None when it
		has neither, or the user may not read them."""
		path = self.amount_paths[metric.key]
		if metric.step:
			if metric.key not in self.head_paths:
				return None
			column = load_step(metric.step, self.steps).columns[path]
			return {"head": path, "twin": None, "label": column.label or path, "path": path}
		links = self.doctype_read(metric).links
		twin = None
		head = amount_head(self.fields_of(metric), path)
		if head is None:
			twin = self.twin_of(metric, links)
			if not twin:
				return None
			path = links.currency_path_of(twin, {})
			head = amount_head([twin], path)
			if head is None or not links.can_read(twin):
				return None
		if not links.can_read(head):
			return None
		return {"head": head, "twin": twin, "label": links.column(head)["label"], "path": path}

	def fields_of(self, metric) -> list[str]:
		"""The fields an aggregate's amount is read from: its field, or those of its new column."""
		made = self.derived.get(metric.field)
		return list(made.names()) if is_calculated(made) else [metric.field]

	def twin_of(self, metric, links) -> str | None:
		"""An amount's twin in its company's currency: `base_<field>` beside it, as the builder pairs
		them (`currency_twins`). Only an amount the spec itself holds can be swapped for it."""
		field = metric.field
		if not field or field in self.derived or metric.key not in self.editable_amounts():
			return None
		prefix, dot, last = field.rpartition(".")
		if last.startswith("base_"):
			return None
		twin = f"{prefix}{dot}base_{last}"
		if not links.has(twin) or links.fieldtype_of(twin, {}) != "Currency":
			return None
		return twin

	def editable_amounts(self) -> set[str]:
		"""The ids of the aggregates the spec holds itself, not through a saved Metric."""
		out = set()
		for m in self.stored.metrics:
			if isinstance(m, AggregateMetric):
				out.add(m.key)
			elif isinstance(m, FormulaMetric):
				out |= {p.key for p in m.parts if isinstance(p, AggregateMetric)}
		return out

	def head_leads_to(self, metric, head: dict) -> str:
		""" "Kaveri Traders in ₹, Harbor Supply in $": each record of the head and its currency."""
		of_head = self.head_currencies.get(metric.key)
		if of_head is None:
			read = self.doctype_read(metric)
			field = head["twin"] or metric.field
			amounts = [Filter(field, "!=", 0)] if metric.aggregate == "sum" else []
			keys = read.query([head_term(read.links, head["head"])], [*read.filters, *amounts], distinct=True)
			of_head = self.currency_by_key(head["path"], keys, read.links)
		symbols = currency_symbols(set(of_head.values()))
		named = [
			_("{0} in {1}").format(name, symbols[currency]) for name, currency in sorted(of_head.items())
		]
		if len(named) > MAX_NAMED:
			named = [*named[:MAX_NAMED], _("{0} more").format(len(named) - MAX_NAMED)]
		return ", ".join(named)

	def can_group_all(self, groups) -> bool:
		return all(
			self.source_has(m, g)
			for m in self.metrics.values()
			if isinstance(m, AggregateMetric)
			for g in groups
		)

	def way(self, way: str, label: str, leads_to: str, groups, swaps: dict) -> "Way":
		"""A way as a whole spec: the saved spec grouped also by `groups`, its amounts swapped."""
		spec = self.stored
		have = {g.key for g in spec.group_by}
		group_by = (*spec.group_by, *(FieldGroup(g) for g in groups if g not in have))
		metrics = tuple(swap_fields(m, swaps) for m in spec.metrics)
		labels = [self.group_label(g) for g in groups]
		changes = _("Groups by {0}").format(comma_and(labels, False))
		for key, twin in swaps.items():
			metric = self.metrics[key]
			links = self.doctype_read(metric).links
			twin_label, label = links.column(twin)["label"], links.column(metric.field)["label"]
			if twin_label == label:
				# ERPNext labels an amount and its twin alike: say the twin by what it is in
				changes = _("{0}, and reads {1} in the {2}'s currency").format(
					changes, label, labels[0].lower()
				)
			else:
				changes = _("{0}, and reads {1} in place of {2}").format(changes, twin_label, label)
		return Way(
			way,
			label,
			leads_to,
			changes,
			replace(spec, group_by=group_by, metrics=metrics),
			self.steps,
			tuple(groups),
		)

	def group_label(self, key: str) -> str:
		for metric in self.metrics.values():
			if not isinstance(metric, AggregateMetric) or not self.source_has(metric, key):
				continue
			if metric.step:
				column = load_step(metric.step, self.steps).columns[key]
				return column.label or key
			return self.doctype_read(metric).links.column(key)["path_label"]
		return key

	def step_ways(self, source) -> tuple:
		"""The ways of a refused earlier step, each one press for both steps: the earlier step read
		that way, and this one grouped also by the columns it adds."""
		out = []
		for w in source.ways:
			groups = tuple(column_name(g) for g in w.groups)
			others = [
				m for m in self.metrics.values() if isinstance(m, AggregateMetric) and m.step != source.name
			]
			if not all(self.source_has(m, g) for m in others for g in groups):
				continue
			have = {g.key for g in self.stored.group_by}
			group_by = (*self.stored.group_by, *(FieldGroup(g) for g in groups if g not in have))
			steps = {**w.steps, source.name: w.spec}
			out.append(replace(w, spec=replace(self.stored, group_by=group_by), steps=steps, groups=groups))
		return tuple(out)

	def dump_way(self, w) -> dict:
		return {
			"way": w.way,
			"label": w.label,
			"leads_to": w.leads_to,
			"changes": w.changes,
			"spec": dump(replace(w.spec, steps=w.steps)),
		}

	def currency_source(self, metric) -> dict:
		"""How each row of an amount kept apart by currency says its currency: the column that holds
		it (`currency_field`), or the column of the record whose currency it is (`currency_by`, each
		of its values and its currency). Empty when no one column says it."""
		out = {}
		for p in self.currency_leaves(metric):
			path = self.amount_paths.get(p.key)
			key = keeps_apart(path, self.group_keys)
			if key and key == path and p.key not in self.head_paths:
				mine = {"currency_field": key}
			elif key and key in (path, currency_head(path)) and p.key in self.head_currencies:
				mine = {"currency_by": {"field": key, "currencies": self.head_currencies[p.key]}}
			else:
				return {}
			if not out:
				out = mine
			elif "currency_by" in out and "currency_by" in mine and out["currency_by"]["field"] == key:
				out["currency_by"]["currencies"] = {
					**out["currency_by"]["currencies"],
					**mine["currency_by"]["currencies"],
				}
			elif out != mine:
				return {}
		return out

	def source_has(self, metric, path: str) -> bool:
		if metric.step:
			return path in load_step(metric.step, self.steps).columns
		return Links(metric.doctype, self.parent_of(metric)).has(path)

	def partial_periods(self, keys) -> dict | None:
		"""Buckets of a time series that hold fewer days than their period: the last one when the
		period runs on past today (in progress) or past the range's end, the first when the range
		starts inside it. With `compare_to_date`, the last bucket's metrics over the same days of
		the period before, for a like-for-like change."""
		if not self.interval:
			return None
		periods = sorted({k[0] for k in keys if k and k[0]})
		if not periods:
			return None
		if self.interval == "hour":
			return self.partial_hours(periods)
		desk = DESK_INTERVALS[self.interval]
		start, end = self.period_bounds()
		today = getdate()
		end = min(end, today) if end else today
		out = {}
		last = getdate(periods[-1])
		if last <= end < getdate(get_period_ending(last, desk)):
			# a range that starts inside the bucket (today, of this month) covers only its own days
			out["last"] = {"period": periods[-1], "from": str(max(last, start or last)), "to": str(end)}
			# an amount per currency has no one reading to compare
			if self.compare_to_date and not self.group_by:
				previous_start = getdate(get_period_beginning(add_days(last, -1), desk))
				previous_end = min(
					getdate(add_days(previous_start, (end - last).days)),
					getdate(get_period_ending(previous_start, desk)),
				)
				result = self.sub_query(
					replace(self.spec, time=None, group_by=()),
					replace(self.options, time_range=DateRange(str(previous_start), str(previous_end))),
				)
				if not result.get("not_permitted") and not result.get("refused"):
					row = result["rows"][0] if result["rows"] else [None] * len(self.requested)
					out["last"]["previous"] = {
						"from": str(previous_start),
						"to": str(previous_end),
						"values": {m.key: v for m, v in zip(self.requested, row, strict=False)},
					}
		first = getdate(periods[0])
		if start and first < start <= getdate(get_period_ending(first, desk)):
			out["first"] = {"period": periods[0], "from": str(start)}
		return out or None

	def partial_hours(self, periods) -> dict | None:
		"""The hour in progress, and a first hour the range starts inside. An hour's number is not
		compared to date: the Number card reads days."""
		start, end = self.date_bounds()
		now = now_datetime()
		end = min(get_datetime(end), now) if end and isinstance(end, datetime.datetime) else now
		out = {}
		last = get_datetime(periods[-1])
		if last <= end < last + HOUR:
			out["last"] = {"period": periods[-1], "from": periods[-1], "to": moment(end)}
		first = get_datetime(periods[0])
		if isinstance(start, datetime.datetime) and first < start < first + HOUR:
			out["first"] = {"period": periods[0], "from": moment(start)}
		return out or None

	# showing a number another way

	def show_as(self, rows, columns, ordered: bool):
		"""Replace each metric's values by its `show_as`, in place. A running total with no time
		axis adds up along the sort order, so it runs after the sort (`ordered`); the others do not
		depend on the order and run before it, so a sort on them sorts what is shown."""
		dims = len(columns) - len(self.requested)
		for j, metric in enumerate(self.requested):
			how = metric.show_as
			if not how or (how == "running_total" and not self.interval) != ordered:
				continue
			index = dims + j
			values = [row[index] for row in rows]
			if how in NEEDS_TIME:
				shown = self.changes(rows, dims, values, percent=how == "percent_change")
			elif how == "running_total":
				shown = self.running_totals(rows, dims, values)
			else:
				shown = self.shares(rows, values)
			for row, value in zip(rows, shown, strict=True):
				row[index] = value

	def first_rows(self, rows: list) -> list:
		"""The spec's limit: the first N rows, or the first N in each value of the groups that keep
		currencies apart, since amounts of two currencies do not rank against each other."""
		if not self.currency_groups:
			return rows[: self.limit]
		taken = {}
		out = []
		for row in rows:
			currency = self.currency_of_row(row)
			taken[currency] = taken.get(currency, 0) + 1
			if taken[currency] <= self.limit:
				out.append(row)
		return out

	def currency_of_row(self, row) -> tuple:
		"""The currencies of a row, by the groups that keep them apart: amounts add up only within one.
		A record whose currency is not known to the user stands for its own."""
		start = 1 if self.interval else 0
		return tuple(
			self.group_currencies[k].get(v, v)
			for k in self.currency_groups
			for v in [row[start + self.group_keys.index(k)]]
		)

	def previous_period(self, period: str) -> str:
		if self.interval == "hour":
			return period_key(get_datetime(period) - HOUR, "hour")
		day = getdate(period)
		if self.interval == "day":
			return add_days(day, -1).isoformat()
		if self.interval == "week":
			return add_days(day, -7).isoformat()
		return get_period_beginning(add_days(day, -1), DESK_INTERVALS[self.interval]).isoformat()

	def changes(self, rows, dims, values, percent=False) -> list:
		"""Each period against the one before, for the same group. No period before (the first, or
		one with no rows) gives no value, not 0."""
		by_key = {tuple(row[:dims]): v for row, v in zip(rows, values, strict=True)}
		out = []
		for row, value in zip(rows, values, strict=True):
			previous = by_key.get((self.previous_period(row[0]), *row[1:dims])) if row[0] else None
			if value is None or previous is None:
				out.append(None)
			elif percent:
				out.append((value - previous) * 100 / abs(previous) if previous else None)
			else:
				out.append(value - previous)
		return out

	def running_totals(self, rows, dims, values) -> list:
		"""Added up along the time axis for each group; with no time axis, along the rows' order."""
		order = range(len(rows))
		if self.interval:
			order = sorted(order, key=lambda i: (tuple(str(v) for v in rows[i][1:dims]), rows[i][0] or ""))
		out = [None] * len(rows)
		totals = {}
		for i in order:
			group = tuple(rows[i][1:dims]) if self.interval else self.currency_of_row(rows[i])
			totals[group] = totals.get(group, 0) + (values[i] or 0)
			out[i] = totals[group]
		return out

	def shares(self, rows, values) -> list:
		"""A value's share of the result's total, in percent; with a group beside the time axis, of
		its period's total."""
		per_period = bool(self.interval and len(self.group_by) > len(self.currency_groups))

		def key(row):
			return (row[0] if per_period else None, self.currency_of_row(row))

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
		if isinstance(metric, FormulaMetric):
			self.values[metric.key] = "formula"
			for part in self.parts_of(metric):
				self.compute(part)
			return
		if metric.step:
			self.values[metric.key] = self.run_step_metric(metric)
		else:
			self.values[metric.key] = self.run_doctype_metric(metric)

	def keys_of(self, metric):
		if isinstance(metric, FormulaMetric):
			keys = set()
			for part in self.parts_of(metric):
				keys.update(self.keys_of(part))
			return keys
		return set(self.values[metric.key])

	def value_of(self, metric, key):
		if isinstance(metric, FormulaMetric):
			parts = {ref: self.value_of(self.metrics[i], key) for ref, i in self.refs[metric.key].items()}
			return evaluate(self.trees[metric.key], parts)
		value = self.values[metric.key].get(key)
		if value is None and metric.aggregate in ZERO_WHEN_EMPTY:
			return 0
		return value

	def zero_when_empty(self, metric) -> bool:
		if isinstance(metric, FormulaMetric):
			return any(self.zero_when_empty(p) for p in self.parts_of(metric))
		return metric.aggregate in ZERO_WHEN_EMPTY

	def date_bounds(self) -> tuple[datetime.date | None, datetime.date | None]:
		"""The first and last day the time range covers (datetimes for a range of hours); an open end
		is None. Read once, so every part of a result reads one now and one fiscal year."""
		if self._bounds is None:
			# a Company filter every number holds names the fiscal year as one on the query does
			first, *rest = [getattr(m, "filters", ()) for m in self.requested] or [()]
			held = tuple(f for f in first if all(f in other for other in rest))
			self._bounds = range_bounds(
				self.range, self.interval, (*self.filters, *self.extra_filters, *held)
			)
		return self._bounds

	def hourly(self) -> bool:
		return self.interval == "hour" or (isinstance(self.range, RollingRange) and self.range.unit == "hour")

	def period_bounds(self):
		"""The time range's bounds in the interval's own terms: datetimes of hours for an hour (a
		day's end is its last hour), else days. An open end is None."""
		start, end = self.date_bounds()
		if self.interval != "hour":
			return (getdate(start) if start else None), (getdate(end) if end else None)
		if start is not None and not isinstance(start, datetime.datetime):
			start = get_datetime(start)
		if end is not None and not isinstance(end, datetime.datetime):
			end = get_datetime(end) + datetime.timedelta(hours=23)
		return (hour_of(start) if start else None), (hour_of(end) if end else None)

	def period_of(self, key):
		"""A result's period key as a date, or the datetime of its hour."""
		return get_datetime(key) if self.interval == "hour" else getdate(key)

	def now(self):
		"""Today, or this hour, in the interval's terms."""
		return hour_of(now_datetime()) if self.interval == "hour" else getdate()

	def period_start(self, value):
		if self.interval == "hour":
			return hour_of(value)
		return getdate(get_period_beginning(value, DESK_INTERVALS[self.interval]))

	def period_last(self, start):
		"""The last day (or the hour itself) of the period that starts at `start`."""
		if self.interval == "hour":
			return start
		if self.interval == "week":
			return add_days(start, 6)
		return getdate(get_period_ending(start, DESK_INTERVALS[self.interval]))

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
		"""Periods with no rows read 0 for counts and sums, as Desk's own charts do: every period of
		the time range (up to today), else every period between the first and the last with rows,
		for each group combination the result has."""
		if not self.fill_empty_periods:
			return
		if not self.interval or not any(self.zero_when_empty(m) for m in self.requested):
			return
		seen = sorted(self.period_of(k[0]) for k in keys if k and k[0])
		start, end = self.period_bounds()
		if end is not None or start is not None:
			# a range that runs on past today stops at today's period, or at the last period with
			# rows (a due date can be ahead): a period that has not come is not a period of nothing
			last = max(self.now(), seen[-1]) if seen else self.now()
			end = min(end, last) if end else last
		start = start or (seen[0] if seen else None)
		end = end or (seen[-1] if seen else None)
		if not start or not end:
			return
		groups = {k[1:] for k in keys} if self.group_by else {()}
		if not groups:
			return

		if self.interval == "hour":
			start = hour_of(start)
		elif self.interval == "week" and seen:
			# weeks start where the database's truncation started them
			start = getdate(start) - datetime.timedelta(days=(getdate(start) - seen[0]).days % 7)
		else:
			start = self.period_start(start)
		periods = []
		while start <= end:
			periods.append(period_key(start, self.interval))
			if len(periods) * len(groups) > MAX_FILLED_ROWS:
				self.empty_periods_not_filled = True
				return
			if self.interval == "hour":
				start += HOUR
			elif self.interval == "week" and seen:
				start = add_days(start, 7)
			else:
				start = add_days(self.period_last(start), 1)
		for period in periods:
			for group in groups:
				keys.add((period, *group))

	def time_filter(self, metric, filters: list, has_field):
		"""The time range on the metric's date field. A metric without one fails a stored range,
		and skips a request's, saying so."""
		if not self.range:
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

	def spec_filters_for(self, metric, has_field, field_of=None, source=None, tree_of=None) -> list:
		"""The spec's filters, each of which the metric must take, and the request's, which it takes
		where its source has the field. A request's filter on a group of a tree takes a field that
		links to a tree (`tree_of`, the DocType a field links to). `field_of` gives a filter's
		field (a DocField, or a step's column), so a filter on a record the user may not see is said."""
		applied = []
		for f in self.filters:
			for name in filter_fields(f):
				if not has_field(name):
					frappe.throw(
						_("The filter on {0} does not apply to {1}: its source has no such field").format(
							frappe.bold(name), frappe.bold(metric.label)
						)
					)
			applied.append(f)
		for f in self.extra_filters:
			if all(has_field(name) for name in filter_fields(f)) and reads_tree(f, tree_of):
				applied.append(f)
			else:
				self.skipped_filters.append({"metric": metric.key, "filter": dump_filter(f)})
		if field_of:
			# inside an `any` too: a filter on a record the user may not see is said, not answered
			for f in leaves(applied):
				self.check_permitted(metric, f, field_of(f[0]), source)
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

	def check_permitted(self, metric, f: Filter, df, source):
		"""A filter that names a record of a Link the user's User Permissions restrict, and not one
		of theirs: the answer would be an empty result that reads as zero."""
		say_not_permitted(self.not_permitted, metric.key, f, restricting_doctype(df), source)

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
		for name in filter(None, named):
			if not has_field(name):
				frappe.throw(
					_("{0} has no field {1} for {2}").format(metric.doctype, frappe.bold(name), metric.label)
				)
		self.check_each(metric)
		if self.range and not metric.date_field:
			frappe.throw(
				_("Metric {0} has no date field for the query's time range").format(frappe.bold(metric.label))
			)
		if self.interval and not metric.date_field:
			frappe.throw(_("Metric {0} has no date field for a time interval").format(metric.label))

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
					_("{0} has no field {1} for {2}").format(doctype, frappe.bold(name), metric.label)
				)
		self.check_made(metric, links)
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
		read.own, read.filters = len(metric.filters), filters
		self._doctype_reads[metric.key] = read
		return read

	def doctype_groups(self, metric, read):
		"""The period and the groups a DocType metric is read by: the terms to select, and the
		fields and terms to group by."""
		doctype, meta, links, terms = read.doctype, read.meta, read.links, read.terms
		fields = []
		group_by = []
		extra_groups = []
		if self.interval:
			if not metric.date_field:
				frappe.throw(_("Metric {0} has no date field for a time interval").format(metric.label))
			if is_term(metric.date_field, self.derived):
				period = DateTrunc(self.interval, terms(metric.date_field))
				fields.append(period.as_("_period"))
				extra_groups.append(period)
			else:
				fields.append({"DATE_TRUNC": [f"'{self.interval}'", metric.date_field], "as": "_period"})
				group_by.append("_period")
		for i, g in enumerate(self.group_by):
			name = g.key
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
				frappe.throw(_("{0} has no field {1} to group {2} by").format(doctype, g.field, metric.label))
			if is_term(name, self.derived):
				term = terms(name)
				fields.append(term.as_(f"_g{i}"))
				extra_groups.append(term)
				self.columns_meta.setdefault(
					name,
					self.derived_column(self.derived[name], links)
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
		doctype, links, terms = read.doctype, read.links, read.terms
		fields, group_by, extra_groups = self.doctype_groups(metric, read)

		if metric.aggregate in ("min", "max") and metric.field:
			self.keep_date_type(metric, links.fieldtype_of(metric.field, self.derived))
		if metric.field and is_term(metric.field, self.derived):
			fields.append(aggregate_term(metric.aggregate, terms(metric.field)).as_("_value"))
		else:
			fields.append({AGGREGATES[metric.aggregate]: metric.field or "*", "as": "_value"})

		q = read.query(fields, group_by=group_by, extra_groups=extra_groups)
		if (direction := self.sql_order(metric)) is not None:
			# the database applies the spec's sort and limit: the groups beyond it are never read
			q = q.orderby(Field("_value"), order=direction)
			q = q.orderby(*(Field(f"_g{i}") for i in range(len(self.group_by)))).limit(self.limit)
		else:
			q = q.limit(MAX_ROWS + 1)
		values = self.split_members(self.collect(q.run(as_dict=True)), metric.aggregate)
		if self.keeps_empty_groups(metric):
			keys = read.query(
				fields[:-1], read.filters[read.own :], group_by=group_by, extra_groups=extra_groups
			)
			for key in self.split_members(self.collect(keys.limit(MAX_ROWS + 1).run(as_dict=True))):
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

	def resolve_currency(self, metric):
		"""The currencies a Currency metric's rows are in, and where each row says its own, before any
		number is computed. Amounts in a currency field the user may not read are added only when
		they are all in one currency, and that currency is not said."""
		if metric.format != "currency" or metric.key in self.currencies or metric.key in self.currency_unread:
			return
		if metric.step:
			source, _on_result = self.step_plan(metric)
			if metric.field not in source.result_columns:
				return
			inner = source.result_columns[metric.field]
			if inner.get("currency_unread"):
				if metric.field in source.unread_mixed:
					# its rows are in several currencies no column says: a number of them adds them
					self.refuse(metric, UNREAD)
					return
				# the step's amounts are in a currency the user may not read: none is said here either
				self.currency_unread.add(metric.key)
				return
			self.currencies[metric.key] = set(
				inner.get("currencies") or ([inner["currency"]] if inner.get("currency") else [])
			)
			by_name = {c["name"]: name for name, c in source.result_columns.items()}
			if inner.get("currency_field"):
				# the step's rows are each in one currency: the column that says which
				self.amount_paths[metric.key] = by_name.get(inner["currency_field"])
			elif by := inner.get("currency_by"):
				# or the column of the record whose currency each row is in
				self.amount_paths[metric.key] = by_name.get(by["field"])
				self.head_paths.add(metric.key)
				self.head_currencies[metric.key] = by["currencies"]
			return
		read = self.doctype_read(metric)
		path = read.links.currency_path_of(metric.field, self.derived)
		if not path:
			return
		self.amount_paths[metric.key] = path
		head = currency_head(path)
		# a sum is in the currencies of the amounts it adds: a zero amount adds none
		amounts = [Filter(metric.field, "!=", 0)] if metric.aggregate == "sum" else []
		if read.links.can_read(head):
			keys = read.query([head_term(read.links, head)], [*read.filters, *amounts], distinct=True)
			if head != path and keeps_apart(path, self.group_keys) == head:
				# kept apart by the head: each row's currency is its head's (`currency_by`)
				of_head = self.currency_by_key(path, keys, read.links)
				currencies = set(of_head.values())
			else:
				of_head, currencies = None, self.doctype_currencies(path, keys, read.links)
			# amounts of several currencies are kept apart by the path, which the user must read
			if len(currencies) < 2 or read.links.can_read(path):
				self.currencies[metric.key] = currencies
				if of_head is not None:
					self.head_currencies[metric.key] = of_head
				return
		currencies = self.unread_currencies(metric, read, path, amounts)
		if currencies is None:
			self.refuse(metric, UNREAD)
			return
		# each number in one currency, which the user may not read: it stands, and no currency is said
		self.currency_unread.add(metric.key)
		self._unread_currencies[metric.key] = currencies

	def unread_currencies(self, metric, read, path, amounts) -> set[str] | None:
		"""The currencies of amounts whose currency field the user may not read, when each number
		the query gives adds amounts of one currency; None when one adds several. The field is
		selected as a term: it is counted here and never returned."""
		fields, group_by, extra_groups = self.doctype_groups(metric, read)
		field = head_term(read.links, currency_head(path))
		rows = (
			read.query(
				[*fields, field.as_("_head")],
				[*read.filters, *amounts],
				group_by=group_by,
				extra_groups=[*extra_groups, field],
			)
			.limit(MAX_ROWS + 1)
			.run(as_dict=True)
		)
		of_head = self.currency_by_key(path, [r["_head"] for r in rows if r["_head"]], read.links)
		by_number = {}
		for r in rows:
			if currency := of_head.get(r["_head"]):
				by_number.setdefault(tuple(v for k, v in r.items() if k != "_head"), set()).add(currency)
		if any(len(c) > 1 for c in by_number.values()):
			return None
		return set().union(*by_number.values())

	def currency_by_key(self, path: str, heads, links) -> dict:
		"""Each value of the path's head (`currency_head`), and the currency it says: `heads` is a
		list of them, or a query that selects them. The currency is read without the linked
		record's permissions, as `frappe.model.meta.get_field_currency` reads it to format an
		amount: it is a currency code of a record the user's own rows name."""
		if isinstance(heads, list) and not heads:
			return {}
		if "." not in path:
			return {h: h for h in heads}
		head, field = path.rsplit(".", 1)
		table = frappe.qb.DocType(links.link_target(head))
		pairs = frappe.qb.from_(table).select(table.name, table[field]).where(table.name.isin(heads))
		return {name: currency for name, currency in pairs.run() if currency}

	def step_source(self, name: str, pushed: list):
		"""The rows a metric on an earlier step reads, in DuckDB. The step runs once per set of
		filters pushed down into it."""
		if not pushed:
			return load_step(name, self.steps)
		key = (name, json.dumps([dump_filter(f) for f in pushed], default=str, sort_keys=True))
		if key not in self._step_sources:
			self._step_sources[key] = run_step(name, self.steps, pushed)
		return self._step_sources[key]

	def step_plan(self, metric, time_filters=None):
		"""For a metric on an earlier step: the source to query and the filters to apply there. A
		filter on a field that is not a column of the step's result but is a field of the step's
		sources is pushed down into the step. Made once per metric, so a skipped filter is said
		once."""
		if time_filters is None and metric.key in self._step_plans:
			return self._step_plans[metric.key]
		step = load_step(metric.step, self.steps)
		columns = step.columns
		pushable = inner_has_field(self.steps[metric.step], self.steps)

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
		)
		if time_filters is None:
			self.time_filter(metric, filters, has_field)
		else:
			filters += time_filters(has_field)
		on_result, pushed = [], []
		for f in filters:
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
		source, on_result = self.step_plan(metric)
		query = StepQuery(self, source, self.derived, metric)
		if metric.date_field:
			self.check_date_field(metric, query.fieldtype_of(metric.date_field))
		if metric.aggregate in ("min", "max") and metric.field:
			self.keep_date_type(metric, query.fieldtype_of(metric.field))
		values = self.collect(query.aggregate(on_result))
		if self.keeps_empty_groups(metric):
			# the step's own filters come first in `on_result`
			for key in self.collect(query.aggregate(on_result[len(metric.filters) :])):
				values.setdefault(key, None)
		return values

	def keeps_empty_groups(self, metric) -> bool:
		"""Whether a group with rows but none that match the number's own filters is kept, as 0: the
		number's conditions act on the number, not on the rows. An average of no rows is no value,
		so a group without one stays out."""
		return (
			bool(metric.filters)
			and bool(self.interval or self.group_by)
			and metric.aggregate in ZERO_WHEN_EMPTY
		)

	def keep_date_type(self, metric, fieldtype: str | None):
		if fieldtype in ("Date", "Datetime"):
			self.date_values[metric.key] = fieldtype

	def doctype_currencies(self, path: str, keys, links) -> set[str]:
		"""The currencies of the rows `keys` selects (the distinct values of the path's head): the
		field itself, or the currency field of the record it links to, read as the framework's
		formatter reads it, without the record's permissions (it shows only a currency code)."""
		if "." not in path:
			return {c for c in keys.limit(MAX_ROWS + 1).run(pluck=True) if c}
		head, field = path.rsplit(".", 1)
		table = frappe.qb.DocType(links.link_target(head))
		currencies = frappe.qb.from_(table).select(table[field]).distinct().where(table.name.isin(keys))
		return {c for c in currencies.run(pluck=True) if c}

	def keep_range_order(self, group):
		if isinstance(group, RangeGroup):
			self.group_orders.setdefault(group.key, {r.label: i for i, r in enumerate(group.ranges)})

	def derived_column(self, d, links=None) -> dict:
		if is_calculated(d):
			return links.derived_column(d, self.derived)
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
		if not self.limit or len(self.order_by) != 1 or self.requested != [metric] or self.interval:
			return None
		if self.each:
			# a SQL group is a whole list: a limit would cut it before it is split into members
			return None
		if metric.aggregate not in ("count", "count_distinct") or metric.show_as:
			return None
		if metric.filters and self.group_by:
			return None
		order = self.order_by[0]
		if order.by != metric.key:
			return None
		return Order.desc if order.order == "desc" else Order.asc

	def collect(self, rows) -> dict:
		if len(rows) > MAX_ROWS:
			frappe.throw(
				_("{0} gives more than {1} rows. Group by fewer fields or add filters.").format(
					self.label, frappe.format(MAX_ROWS, "Int")
				),
				title=_("Too many rows"),
			)
		result = {}
		for r in rows:
			key = []
			if self.interval:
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
			if key in self.currency_groups:
				column = {**column, "currency_group": True}
			if key in self.apart_groups:
				column = {**column, "currency_apart": True}
			columns.append(column)
		for metric in self.requested:
			columns.append(metric_column(metric, self))
		return columns

	def sort(self, rows, columns):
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

		names = [c["name"] for c in columns]
		for order in reversed(self.order_by):
			index = names.index(order.by)
			reverse = order.order == "desc"
			rows.sort(key=sort_key(index, reverse), reverse=reverse)
			if order.values is not None:
				# the values a person arranged first, in their order; the others stay as sorted above
				# read as text: a group's dates and numbers are given in JSON as text or numbers
				place = {str(v): i for i, v in enumerate(order.values)}
				rows.sort(key=lambda row, i=index, place=place: place.get(str(row[i]), len(place)))
		if self.currency_groups and any(o.by in self.given for o in self.order_by):
			# amounts of two currencies do not rank against each other: each is ranked within its group
			rows.sort(key=lambda row: tuple((c is None, str(c or "")) for c in self.currency_of_row(row)))
		return rows


# metrics


def load_metric(name: str):
	"""A Metric document the user may read, as the metric it computes."""
	if not isinstance(name, str) or not frappe.db.exists("Metric", name, cache=True):
		frappe.throw(_("Metric {0} not found").format(name), frappe.DoesNotExistError)
	doc = frappe.get_cached_doc("Metric", name)
	if not frappe.has_permission("Metric", "read", doc):
		frappe.throw(_("Not permitted to read Metric {0}").format(name), frappe.PermissionError)
	return metric_of_doc(doc)


def metric_column(metric, query):
	fmt = FORMAT_FIELDTYPES[metric.format]
	aggregate = metric.aggregate if isinstance(metric, AggregateMetric) else None
	if date_type := query.date_values.get(metric.key):
		# the first or last date of the rows is a date, whatever the number's format says
		fieldtype = date_type
	elif fmt in ("Currency", "Percent"):
		fieldtype = fmt
	elif aggregate in ("count", "count_distinct"):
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
	if fieldtype == "Currency" and query.currency_unknown(metric):
		# amounts in a currency the user may not read print as plain numbers, never in another's
		column.update(fieldtype="Float", format="Number", currency_unread=True)
	elif fieldtype == "Currency":
		currencies = query.currencies_of(metric)
		if currencies and len(currencies) > 1:
			# each row is in one currency, kept apart by a group: what says which
			column.update(query.currency_source(metric))
			column["currencies"] = sorted(currencies)
		elif currencies:
			column["currency"] = next(iter(currencies))
		elif currency := frappe.db.get_default("currency"):
			column["currency"] = currency
	return column


def currency_head(path: str) -> str:
	"""The part of a currency path a row holds: the currency itself (`currency`), or the record
	whose field says it (`company` of `company.default_currency`, `parent.company` of a child's)."""
	return path.rsplit(".", 1)[0] if "." in path else path


def head_term(links: Links, head: str):
	"""The term of a currency path's head on the query `links` joins, with no check of the field:
	its values are only ever counted, never returned (`Query.unread_currencies`)."""
	*hops, fieldname = head.split(".")
	table, _doctype = links.table_of(hops)
	return table[fieldname]


def keeps_apart(path: str | None, keys) -> str | None:
	"""The group among `keys` that keeps an amount's currencies apart: its path itself, or the
	record whose field says it (`company` of `company.default_currency`). None when no group does."""
	if not path:
		return None
	return next((k for k in (path, currency_head(path)) if k in keys), None)


def amount_head(fields, path: str | None) -> str | None:
	"""The Link on an amount's currency path whose record says its currency (`company`), which
	"in each company's currency" groups by. None when the document of the amount's `fields` says
	it: its own currency field, or its parent's."""
	if not path or "." not in path:
		return None
	head = currency_head(path)
	owns = {f.rpartition(".")[0] for f in fields}
	return None if head in {*owns, PARENT} | {f"{o}.{PARENT}" for o in owns} else head


def currency_symbols(currencies) -> dict:
	"""Each currency's symbol, as a person reads it; the codes when two share a symbol."""
	symbols = {c: frappe.db.get_value("Currency", c, "symbol", cache=True) or c for c in currencies}
	if len(set(symbols.values())) < len(symbols):
		return {c: c for c in currencies}
	return symbols


def swap_fields(metric, swaps: dict):
	"""A spec's metric with the field of each aggregate named in `swaps` (by id) swapped."""
	if isinstance(metric, AggregateMetric) and metric.key in swaps:
		return replace(metric, field=swaps[metric.key])
	if isinstance(metric, FormulaMetric) and swaps:
		return replace(metric, parts=tuple(swap_fields(p, swaps) for p in metric.parts))
	return metric


def currency_columns(
	links: Links, columns: list[dict], shown: Collection[str], derived: dict | None = None
) -> list[str]:
	"""Name on each Currency column of the source's own and linked fields, and of its new columns,
	the field its amounts' currency is read from, as `currency_field`, so a USD invoice prints "$" on an INR
	site. Returns those of the fields that are not in `shown`, for the caller to select beside the
	columns."""
	extra = []
	for column in columns:
		if column["fieldtype"] != "Currency" or column.get("related"):
			continue
		path = links.currency_path_of(column["name"], derived or {})
		if path and links.can_read(path):
			column["currency_field"] = path
			if path not in shown and path not in extra:
				extra.append(path)
		elif path:
			# each amount is in its own currency, which the user may not read: none adds up to another
			column["currency_unread"] = True
	return extra


# time ranges


def range_bounds(r: TimeRange | None, interval: str | None = None, filters=()):
	"""The first and last day a time range covers; an open end is None. A range of hours covers
	datetimes: from the start of its first hour to now. A rolling range starts at its interval's
	period when the query has one, as Desk's chart timespans do; with `periods: "to_date"`, at the
	start of its first period. A fiscal year is the one `fiscal_year` reads for the `filters`."""
	if r is None:
		return None, None
	today = getdate()
	if isinstance(r, DateRange):
		return (getdate(r.start) if r.start else None), (getdate(r.end) if r.end else None)
	if isinstance(r, RollingRange):
		to_date = r.periods == "to_date"
		if r.unit == "hour":
			now = now_datetime()
			return hour_of(now) - HOUR * (r.last - 1 if to_date else r.last), now
		if to_date:
			back = add_to_date(today, **span(r.unit, r.last - 1))
			return getdate(get_period_beginning(back, DESK_INTERVALS[r.unit])), today
		start = getdate(add_to_date(today, **span(r.unit, r.last)))
		if interval and interval != "hour":
			start = getdate(get_period_beginning(start, DESK_INTERVALS[interval]))
		return start, today
	if r.unit == "fiscal_year":
		start, end = fiscal_year(today, filters)
		if r.calendar == "previous":
			start, end = fiscal_year(add_days(start, -1), filters)
		return start, end
	desk = DESK_INTERVALS[r.unit]
	day = today if r.calendar == "current" else add_days(get_period_beginning(today, desk), -1)
	return getdate(get_period_beginning(day, desk)), getdate(get_period_ending(day, desk))


def span(unit: str, n: int) -> dict:
	"""`add_to_date`'s arguments for n units back."""
	if unit == "quarter":
		return {"months": -3 * n}
	return {f"{unit}s": -n}


def fiscal_year(day: datetime.date, filters=()) -> tuple[datetime.date, datetime.date]:
	"""The first and last day of the fiscal year `day` falls in. The framework keeps no fiscal year:
	an app answers through the hook `analytics_fiscal_year(date, filters)`, given the query's
	filters as `[field, operator, value]` (so it can read a Company filter); the last app that
	answers wins. With no answer, the calendar year."""
	# a plain filter names a Company; an any of filters names none for sure
	filters = [list(f) for f in filters if not isinstance(f, AnyOf | AllOf)]
	for method in reversed(frappe.get_hooks("analytics_fiscal_year")):
		answer = frappe.get_attr(method)(day, filters)
		if answer:
			start, end = (getdate(d) for d in answer)
			if not start <= getdate(day) <= end:
				frappe.throw(
					_("{0} gave a fiscal year that does not hold {1}").format(method, day),
					title=_("Not a fiscal year"),
				)
			return start, end
	return getdate(get_year_start(day)), getdate(get_year_ending(day))


def moment(value) -> str | None:
	"""A day, or a datetime to the second, as a result says it."""
	if isinstance(value, datetime.datetime):
		value = value.replace(microsecond=0)
	return None if value is None else str(value)


def hour_of(value) -> datetime.datetime:
	"""The start of the hour a datetime falls in."""
	return get_datetime(value).replace(minute=0, second=0, microsecond=0)


def period_key(value, interval: str | None):
	"""A period as a result holds it: a day as `YYYY-MM-DD`, an hour as `YYYY-MM-DD HH:00:00`,
	whatever type the database gave it in."""
	if interval == "hour" and value is not None:
		return hour_of(value).strftime(HOUR_FORMAT)
	return as_json_value(value)


def range_filters(date_field: str, start, end) -> list[Filter]:
	"""A time range's bounds as filters on a date field. A Datetime runs to the end of its last day;
	bounds in hours are datetimes."""
	if start and end:
		return [Filter(date_field, "between", [str(start), str(end)])]
	if start:
		return [Filter(date_field, ">=", str(start))]
	# up to and with the last day, on a Date and on a Datetime
	return [Filter(date_field, "<", str(add_days(end, 1)))]


def say_not_permitted(out: list, key: str, f: Filter, target: str | None, source: str | None):
	"""Add to `out` each record a filter names (`=`, `in`) of a Link the user's User Permissions
	restrict, and not one of theirs: the answer would be an empty result that reads as zero."""
	field, op, value = f
	if not target or op not in ("=", "in", DESCENDANTS):
		return
	values = as_list(value) if op == "in" or isinstance(value, list | tuple) else [value]
	for v in not_permitted_values(target, values, source, tree=op == DESCENDANTS):
		entry = {**({"metric": key} if key else {}), "field": field, "doctype": target, "value": v}
		if not any(e["field"] == field and e["value"] == v for e in out):
			out.append(entry)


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
	if rows.source.step:
		if rows.calculated:
			c = rows.calculated[0]
			frappe.throw(
				_("Make {0} in the first step: a new column is made on a DocType's rows").format(
					c.label or c.key
				),
				title=_("Invalid List"),
			)
		step = rows.source.step
		check(Spec(metrics=(AggregateMetric("rows", "rows", "count", step=step),), steps=rows.steps))
		return
	doctype = rows.source.doctype
	if not frappe.db.exists("DocType", doctype, cache=True):
		frappe.throw(
			_("DocType {0} not found").format(doctype), frappe.DoesNotExistError, title=_("Invalid List")
		)
	links = Links(doctype, rows.source.parent_doctype)
	derived = {**rows.related_by_key(), **rows.calculated_by_key()}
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
	return _ARITHMETIC[op.__name__](a, b)


# groups


def group_column(meta, g):
	"""A group on a field of the DocType itself: a linked field's path is `Links.column`'s."""
	df = meta.get_field(g)
	out = {
		"name": g,
		"label": _(meta.get_label(g)),
		"kind": "group",
		"fieldtype": df.fieldtype if df else "Data",
		"options": df.options if df and df.fieldtype in ("Link", "Select", "Dynamic Link") else None,
	}
	if df and df.ignore_user_permissions:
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


def can_select(doctype: str, parent_doctype: str | None = None) -> bool:
	"""`frappe.has_permission(doctype, "select")`, asked once per request: home and a dashboard ask
	it for every chart's sources, and for a DocType the user has no role on it reads their shares.
	A child table is asked through the parent it is read through."""
	answers = local_dict("analytics_can_select")
	key = (frappe.session.user, doctype, parent_doctype)
	if key not in answers:
		answers[key] = frappe.has_permission(doctype, "select", parent_doctype=parent_doctype)
	return answers[key]


# earlier steps: the spec's `steps` maps a name to the spec of a step before, and a metric with
# `step: name` reads that step's result


def run_step(name: str, steps: dict, pushed: list | None = None) -> StepSource:
	"""An earlier step's result, computed as the session user, with `pushed` filters (the later
	step's, on the step's own sources) taken where they apply."""
	spec = steps[name]
	depth = getattr(frappe.local, "analytics_step_depth", 0)
	if depth >= MAX_STEP_DEPTH:
		frappe.throw(_("Steps nest too deep at {0}").format(name))
	frappe.local.analytics_step_depth = depth + 1
	try:
		inner = Query(
			spec,
			steps=steps,
			options=RunOptions(filters=tuple(pushed or ())),
			label=name,
			fill_empty_periods=False,
		)
		result = inner.run()
	finally:
		frappe.local.analytics_step_depth = depth
	unread_mixed = {m.key for m in inner.requested if len(inner.unread_currencies_of(m)) > 1}
	return StepSource(name, spec, result, unread_mixed, inner.ways)


def load_step(name: str, steps: dict) -> StepSource:
	"""An earlier step's result, computed once per request for each user and set of steps."""
	if name not in steps:
		frappe.throw(_("{0} is not a step of this query").format(frappe.bold(name)))
	cache = local_dict("analytics_step_sources")
	everything = json.dumps({n: dump_step(s) for n, s in steps.items()}, sort_keys=True, default=str)
	key = (frappe.session.user, name, everything)
	if key not in cache:
		cache[key] = run_step(name, steps)
	return cache[key]


def capped_count(query, bound: int = COUNT_UPPER_BOUND) -> int:
	"""The rows `query` selects, counted up to `bound`: the database stops there, and `bound`
	means "at least this many"."""
	return frappe.qb.from_(query.limit(bound).as_("_rows")).select(fn.Count("*")).run()[0][0]


def is_term(fieldname: str, derived: dict) -> bool:
	"""A field the engine cannot name by itself: a related value, a group in ranges, a linked
	field's path."""
	return fieldname in derived or "." in fieldname


def doctype_terms(derived: dict, links: Links):
	"""A function that gives the pypika term of a derived value or a linked field's path on a
	DocType's query, after checking that the user may use every field it names. Its joins are
	kept on `links` (`term.links`), which the caller applies to the query it builds."""

	def term(fieldname, *, for_filtering=False):
		# a term is checked as a value that is returned, unless the caller only filters or sorts by it
		return links.field_term(fieldname, derived, for_filtering=for_filtering)

	term.links = links
	return term


def derived_fieldtype(d) -> str:
	return "Data" if isinstance(d, RangeGroup) else related_fieldtype(d)


def aggregate_term(aggregate: str, term):
	if aggregate == "count_distinct":
		return fn.Count(term).distinct()
	if aggregate == "count":
		return fn.Count(term if term is not None else "*")
	return {"sum": fn.Sum, "avg": fn.Avg, "min": fn.Min, "max": fn.Max}[aggregate](term)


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
	return isinstance(f, AnyOf | AllOf) or is_term(f[0], derived) or str(f[1]).lower() == DESCENDANTS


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

	def split(self, filters: list) -> tuple[list, list]:
		"""Filters the framework's engine applies, and the conditions it cannot (on derived values
		and linked fields)."""
		plain, conditions = split_derived(filters, self.derived, self.terms)
		if self.parent_doctype:
			plain.append(["parenttype", "=", self.parent_doctype])
		return plain, conditions

	def query(
		self, select: list, filters: list | None = None, *, group_by=(), extra_groups=(), distinct=False
	):
		"""A query of `select` over the rows `filters` keep (all of the metric's by default)."""
		plain, conditions = self.split(self.filters if filters is None else filters)
		q = select_terms(
			self.doctype,
			select,
			filters=plain,
			group_by=", ".join(group_by) or None,
			distinct=distinct,
			ignore_permissions=False,
			parent_doctype=self.parent_doctype,
		)
		q = self.links.apply(q)
		for condition in conditions:
			q = q.where(condition)
		if extra_groups:
			q = q.groupby(*extra_groups)
		return q


class StepQuery:
	"""Queries over an earlier step's result for one metric of a spec: its aggregate by time and
	group, and the rows behind a point."""

	def __init__(self, query, source, derived: dict, metric=None):
		self.query = query
		self.source = source
		self.derived = derived
		self.metric = metric

	def term(self, name):
		if name in self.derived:
			d = self.derived[name]
			if is_calculated(d):
				frappe.throw(
					_("Make {0} in the first step: a new column is made on a DocType's rows").format(
						frappe.bold(d.label or d.key)
					),
					title=_("New column"),
				)
			if isinstance(d, Related):
				return Field(self.source.related_column(d))
			if d.field in self.derived and isinstance(self.derived[d.field], RangeGroup):
				frappe.throw(_("A group in ranges cannot read another group in ranges: {0}").format(d.field))
			return range_case(self.term(d.field), d.ranges)
		if "." in name and name not in self.source.columns:
			return Field(self.source.linked_column(name))
		if name not in self.source.columns:
			frappe.throw(_("{0} has no column {1}").format(self.source.label, name))
		return Field(name)

	def conditions(self, filters):
		return [self.condition(f) for f in filters]

	def condition(self, f):
		if isinstance(f, AnyOf):
			return Criterion.any([self.condition(x) for x in f.items])
		if isinstance(f, AllOf):
			return Criterion.all([self.condition(x) for x in f.items])
		column = self.source.columns.get(f[0])
		target = column.options if column and column.fieldtype == "Link" else None
		# a step's rows are not in the site's database: its tree is read here
		return filter_criterion(self.term(f[0]), f[1], f[2], self.fieldtype_of(f[0]), target, names=True)

	def fieldtype_of(self, name) -> str | None:
		if name in self.derived:
			return derived_fieldtype(self.derived[name])
		column = self.source.columns.get(name)
		return column.fieldtype if column else None

	def column_meta(self, name):
		if name in self.derived:
			return self.query.derived_column(self.derived[name])
		c = self.source.columns[name]
		column = {
			"name": name,
			"label": c.label or name,
			"kind": "group",
			"fieldtype": c.fieldtype,
			"options": c.options,
		}
		if c.get("path_label"):
			column["path_label"] = c.path_label
		if c.get("ignore_user_permissions"):
			column["ignore_user_permissions"] = 1
		return column

	def select(self, *terms):
		return self.source.qb.from_(self.source.table).select(*terms)

	def aggregate(self, filters) -> list[dict]:
		metric, spec = self.metric, self.query
		select, groups = [], []
		if spec.interval:
			if not metric.date_field:
				frappe.throw(_("Metric {0} has no date field for a time interval").format(metric.label))
			period = self.source.period(spec.interval, self.term(metric.date_field))
			select.append(period.as_("_period"))
			groups.append(period)
		for i, g in enumerate(spec.group_by):
			term = self.term(g.key)
			select.append(term.as_(f"_g{i}"))
			groups.append(self.term(g.key))
			spec.columns_meta.setdefault(g.key, self.column_meta(g.key))
			spec.keep_range_order(g)
		arg = self.term(metric.field) if metric.field else None
		select.append(aggregate_term(metric.aggregate, arg).as_("_value"))
		q = self.select(*select)
		for condition in self.conditions(filters):
			q = q.where(condition)
		if groups:
			q = q.groupby(*groups)
		return self.source.run(q)

	def rows(
		self, filters, fields: list[str], start=0, limit=50, order_by=None, order="desc"
	) -> tuple[list, int]:
		terms = [self.term(f).as_(f) for f in fields]
		q = self.select(*terms)
		count = self.select(fn.Count("*").as_("_n"))
		for condition in self.conditions(filters):
			q = q.where(condition)
			count = count.where(condition)
		for by, direction in order_by or ():
			q = q.orderby(self.term(by), order=Order.asc if direction == "asc" else Order.desc)
		# every column breaks ties, so pages neither repeat nor skip a row
		sorted_by = {by for by, _d in order_by or ()}
		q = q.orderby(*(Field(f) for f in fields if f not in sorted_by))
		q = q.limit(limit).offset(start)
		total = self.source.run(count)[0]["_n"]
		return self.source.run(q), total


def restricting_doctype(df) -> str | None:
	"""The DocType whose User Permissions limit rows by a field, as `frappe.get_list` reads them: a
	Link's target, unless the field ignores User Permissions."""
	if df and df.get("fieldtype") == "Link" and not df.get("ignore_user_permissions"):
		return df.get("options")
	return None


def not_permitted_values(doctype: str, values: list, source: str | None = None, tree=False) -> list:
	"""The values among `values` that the user's User Permissions on `doctype` leave out (for a
	source DocType, the ones that apply to it). Empty when the user is not restricted on it. With
	`tree`, a value is a group of a tree, left out only when no record under it is one of theirs."""
	entries = get_user_permissions(frappe.session.user).get(doctype) or []
	allowed = set(get_allowed_docs_for_doctype(entries, source))
	if not allowed:
		return []
	out = [v for v in values if v not in (None, "") and v not in allowed]
	return [v for v in out if not has_under(doctype, v, allowed)] if tree else out


def has_under(doctype: str, value, names) -> bool:
	"""Whether one of `names` is `value` or under it in the tree of `doctype`."""
	tree = frappe.qb.DocType(doctype).as_("_tree")
	node = frappe.qb.DocType(doctype).as_("_node")
	return bool(
		frappe.qb.from_(tree)
		.join(node)
		.on((tree.lft >= node.lft) & (tree.rgt <= node.rgt))
		.where((node.name == value) & tree.name.isin(list(names)))
		.select(tree.name)
		.limit(1)
		.run()
	)


def metric_doctypes(m, depth=0) -> set[str]:
	"""The DocTypes a Metric document reads, through formulas; a name that is no Metric reads none."""
	if depth > MAX_FORMULA_DEPTH:
		return set()
	row = frappe.get_cached_value("Metric", m, ["type", "document_type", "formula"], as_dict=True)
	if not row:
		return set()
	if row.type == "Formula":
		out = set()
		for ref in FORMULA_REF.findall(row.formula or ""):
			out |= metric_doctypes(ref, depth + 1)
		return out
	return {row.document_type} if row.document_type else set()


# the steps before a metric on a step


def inner_has_field(spec: Spec, steps: dict):
	"""A function that tells whether a field exists on a source of a step's spec, so a filter on it
	can be pushed down into the step."""
	q = Query(spec, steps=steps)
	derived = set(q.derived)
	sources = []
	for metric in q.metrics.values():
		if not isinstance(metric, AggregateMetric):
			continue
		if metric.step:
			names = set(load_step(metric.step, steps).columns)
			sources.append(lambda f, names=names: f in names or f in derived)
		else:
			meta = frappe.get_meta(metric.doctype)
			sources.append(lambda f, meta=meta: f in derived or source_has_field(meta, f))

	def has_field(fieldname):
		return any(s(fieldname) for s in sources)

	return has_field
