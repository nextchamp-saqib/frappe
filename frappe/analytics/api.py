# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The public whitelisted API of Insights: `query` runs a spec and `get_chart_data` a saved Chart,
as the session user. Their paths and arguments are stable; the result's shape is not versioned yet,
and may gain keys. The Insights page's own methods are in `frappe.analytics.page.insights.api`.

Each method checks that Insights is on first. Reads are `@frappe.read_only()`. A query's spec, a
rows query and a source are the JSON of `frappe.analytics.spec`, parsed there. Charts, Metrics and
Dashboards are written through the standard document API (`frappe.client`), whose `validate`
checks them; `Dashboard.add_chart` adds a chart to a dashboard.
"""

import dataclasses
import re
from contextlib import contextmanager
from dataclasses import replace

import frappe
from frappe import _
from frappe.analytics import OFTEN_GROUPED, check_enabled, datasets, engine, links
from frappe.analytics import columns as saved_columns
from frappe.analytics.calculated import is_calculated, kind_of
from frappe.analytics.currency import currency_columns, currency_head, currency_symbols, head_term
from frappe.analytics.doctype.custom_dashboard import custom_dashboard
from frappe.analytics.doctype.custom_dashboard.custom_dashboard import read as read_dashboard
from frappe.analytics.engine import COUNT_UPPER_BOUND, RunOptions, capped_count, spec_doctypes
from frappe.analytics.frappe_sites import no_column_words
from frappe.analytics.links import Links
from frappe.analytics.periods import period_last, range_bounds, range_filters
from frappe.analytics.result import public
from frappe.analytics.spec import (
	ANY_TIME,
	EACH_FIELDS,
	AggregateMetric,
	DatasetStep,
	DateRange,
	Filter,
	FormulaMetric,
	RelativeDate,
	Rows,
	SavedMetric,
	Source,
	Spec,
	SpecError,
	filter_fields,
	leaves,
	loads,
	loads_options,
	parse,
	parse_compare,
	parse_dashboard_filters,
	parse_filters,
	parse_interval,
	parse_options,
	parse_period,
	parse_stored,
	refuse,
)
from frappe.analytics.steps import CURRENCY_KEYS, StepQuery, StepSource
from frappe.analytics.terms import (
	DATE_TYPES,
	DESCENDANTS,
	MAX_FORMULA_DEPTH,
	NUMERIC_TYPES,
	as_json_value,
	column_of,
	currency_path,
	holds_groups,
)
from frappe.analytics.user_permissions import say_not_permitted_on
from frappe.model import no_value_fields, table_fields
from frappe.utils import getdate, strip_html

GROUPABLE_TYPES = {
	"Link",
	"Select",
	"Data",
	"Check",
	"Date",
	"Int",
	"Dynamic Link",
	"Autocomplete",
	"Rating",
	"Phone",
}
STANDARD_FIELDS = [
	{"fieldname": "name", "label": "ID", "fieldtype": "Link"},
	{"fieldname": "owner", "label": "Created By", "fieldtype": "Link", "options": "User"},
	{"fieldname": "creation", "label": "Created On", "fieldtype": "Datetime"},
	{"fieldname": "modified", "label": "Last Updated On", "fieldtype": "Datetime"},
	# a status stored as a number: grouped and filtered, never added up
	{"fieldname": "docstatus", "label": "Document Status", "fieldtype": "Int", "can_aggregate": False},
]
STATUS_FIELD = STANDARD_FIELDS[-1]
# the status of a child row's document, the one a child row is counted by (`describe`)
PARENT_STATUS = "parent.docstatus"
# a page of a source's rows holds at most this many
MAX_PAGE = 500


def chart_compare(doc) -> str | int | None:
	"""What a saved Number card's change is against, as its options say (`options.Number.compare`);
	None for the period before."""
	if doc.chart_type != "Number":
		return None
	try:
		return parse_compare((parse_options(doc.options, doc.chart_type) or {}).get("compare"))
	except SpecError:
		frappe.clear_last_message()
		return None


def dashboard_compare(dashboard: str | None) -> str | None:
	"""What a dashboard has every Number card compare with, while it is set."""
	if not dashboard:
		return None
	try:
		return custom_dashboard.compare_of(
			dashboard, frappe.db.get_value("Dashboard", dashboard, "filters_json")
		)
	except SpecError:
		frappe.clear_last_message()
		return None


def number_compare(doc, compare=None, dashboard=None) -> str | int | None:
	"""What a Number card's change is against: the request's, else its dashboard's while one is set,
	else the card's own. `own` asks for the card's own over a dashboard's (a visit's "Each card's
	own"). N periods before is of the card's interval: a card with none keeps its own."""
	if doc.chart_type != "Number":
		return None
	if compare == "own":
		return chart_compare(doc)
	chosen = parse_compare(compare) or dashboard_compare(dashboard)
	if isinstance(chosen, int) and not getattr(_parsed(doc.spec, doc.chart_type), "interval", None):
		# N periods of an interval the card is not read by: it keeps its own
		chosen = None
	return chosen or chart_compare(doc)


def run_options(
	filters=None,
	time_range=None,
	compare_to_date=False,
	interval=None,
	record_filters=(),
	number=False,
	compare=None,
) -> RunOptions:
	"""What a request adds to a spec: a dashboard's filter values (`{fieldname: value}` or a list
	of `[field, operator, value]`), its time range (a range of the spec, or `"any"`), the Number
	card's comparison (`compare`: `year` for a year before, as `options.Number.compare` says), and
	the dashboard's interval."""
	filters = loads(filters)
	if isinstance(filters, dict):
		filters = value_filters(filters)
	period = parse_period(time_range)
	return RunOptions(
		filters=parse_filters(filters or [], "filters"),
		time_range=None if period == ANY_TIME else period,
		any_time=period == ANY_TIME,
		compare_to_date=bool(frappe.utils.cint(compare_to_date)),
		interval=parse_interval(interval),
		record_filters=tuple(record_filters),
		number=bool(frappe.utils.cint(number)),
		compare=parse_compare(compare),
	)


# queries


@frappe.whitelist()
@frappe.read_only()
def query(
	spec: str | dict,
	filters: str | dict | list | None = None,
	time_range: str | dict | None = None,
	compare_to_date: bool | int = False,
	interval: str | None = None,
	totals: bool | int = False,
	draft_filters: str | list | None = None,
	number: bool | int = False,
	apart: bool | int = False,
	as_dict: bool | int = False,
	compare: str | None = None,
) -> dict:
	"""A spec's result, as the session user, in the public shape (`frappe.analytics.result`, version
	1). `interval` replaces the spec's, where it has one. `number`: drawn as a Number card, a value
	with no currency is one figure (`RunOptions.number`). `totals`: with a Table's total row, the spec
	run without its groups (`engine.totals`). `draft_filters`: a dashboard's filters as Edit holds
	them, for a card not saved yet. `apart`: a number refused for adding amounts of several
	currencies is read apart (`read_apart`). `as_dict`: rows as dicts by column name. `compare`:
	`year`, a Number's change against a year before (`compare` in the result). A refused number
	raises (`frappe.analytics.Refused`, `frappe.PermissionError`)."""
	check_enabled()
	result = query_result(
		spec,
		filters,
		time_range,
		compare_to_date,
		interval,
		totals,
		draft_filters,
		number,
		apart,
		compare=compare,
	)
	return public(result, as_dict=frappe.utils.cint(as_dict))


@datasets.one_deadline
def query_result(
	spec,
	filters=None,
	time_range=None,
	compare_to_date=False,
	interval=None,
	totals=False,
	draft_filters=None,
	number=False,
	apart=False,
	why_empty=False,
	compare=None,
) -> dict:
	"""The engine's whole result of `query`, as the Insights page reads it, with why it is empty
	(`why_empty`)."""
	parsed = parse(spec)
	record_filters = ()
	if draft_filters is not None:
		entries = draft_entries(draft_filters, doctypes=spec_doctypes(parsed))
		filters, record_filters = split_filters(entries, None, loads(filters), engine.spec_datasets(parsed))
	options = run_options(
		filters,
		time_range,
		compare_to_date,
		interval=interval,
		record_filters=record_filters,
		number=number,
		compare=compare,
	)
	result = engine.run(parsed, options)
	if frappe.utils.cint(apart):
		parsed, result = read_apart(parsed, result, options)
	if why_empty:
		result = with_why_empty(result, parsed, options)
	if frappe.utils.cint(totals):
		# asked, always answered: an ungrouped result's one row is its own total
		result["totals"] = (
			engine.totals(parsed, options, result["columns"]) if parsed.group_by or parsed.interval else {}
		)
	return with_dataset_reads(result, parsed)


def with_dataset_reads(result: dict, spec: Spec | Rows | None = None) -> dict:
	"""A result read from a Dataset says so: its rows were read from its query now, in so long, or
	are its stored rows as of a time. With `spec`, only the Datasets it reads, of those this request
	read."""
	reads = datasets.reads_in_request()
	if reads and spec is not None:
		named = engine.spec_datasets(spec)
		reads = [r for r in reads if r["name"] in named]
	if reads:
		result["dataset_reads"] = reads
	return result


def chart_of(doc) -> dict:
	return {
		"name": doc.name,
		"title": doc.chart_name,
		"chart_type": doc.chart_type,
		"description": doc.description,
		"options": loads(doc.options) or {},
		"spec": loads(doc.spec) or {},
		# what a save sends back, so it cannot overwrite a change made since this read (`save_as_read`)
		"modified": str(doc.modified),
	}


def read_chart(doc) -> tuple[Spec | Rows | None, str | None]:
	"""A stored Chart's spec (a rows query for a List), or why this version cannot show it: its type,
	its spec or its options are not ones it reads, such as a chart made by a newer version of Frappe
	or a standard chart an app update imported as it is. Read on every read, so it opens once the
	site reads it."""
	try:
		spec = parse_stored(doc.spec, doc.chart_type)
		parse_options(doc.options, doc.chart_type)
	except SpecError as e:
		frappe.clear_last_message()
		return None, strip_html(str(e))
	return spec, None


@frappe.whitelist()
@frappe.read_only()
def get_chart_data(
	chart: str,
	filters: str | dict | list | None = None,
	time_range: str | dict | None = None,
	dashboard: str | None = None,
	interval: str | None = None,
	start: int = 0,
	page_length: int = 20,
	way: str | None = None,
	draft_filters: str | list | None = None,
	apart: bool | int = False,
	as_dict: bool | int = False,
) -> dict:
	"""A saved Chart's result in the public shape (`frappe.analytics.result`, version 1); a List
	chart's is a page of its rows from `start`, with `total`. The arguments are `chart_result`'s;
	`as_dict` gives rows as dicts by column name. A chart the user may not read a source of raises
	`frappe.PermissionError`; one this version cannot read, `frappe.ValidationError`; a refused
	number, `frappe.analytics.Refused`."""
	check_enabled()
	out = chart_result(
		chart, filters, time_range, dashboard, interval, start, page_length, way, draft_filters, apart
	)
	if locked := out.get("locked"):
		# locked for what the user may not read, or for a spec this version cannot read
		unreadable = read_chart(frappe.get_cached_doc("Chart", chart))[1]
		frappe.throw(
			locked,
			frappe.ValidationError if unreadable else frappe.PermissionError,
			title=_("Chart {0}").format(out["chart"]["title"]),
		)
	return public(out["result"], as_dict=frappe.utils.cint(as_dict))


@datasets.one_deadline
def chart_result(
	chart: str,
	filters=None,
	time_range=None,
	dashboard=None,
	interval=None,
	start=0,
	page_length=20,
	way=None,
	draft_filters=None,
	apart=False,
	why_empty=False,
	compare=None,
) -> dict:
	"""A saved Chart and its result. A dashboard's time range, when it has one, replaces the chart's
	own, and `any` reads every date; its `interval` replaces the chart's, where the chart has one.
	With `dashboard`, a filter that does not apply to this chart is left out, and a filter on a
	record reaches each source by the field the dashboard names for it. A Number chart compares its
	last period with the same days of the one before. A List chart answers a page of its rows from
	`start`. A user who cannot read a source gets the lock, which the dashboard shows in place of
	the chart. A chart refused for adding amounts of several currencies answers, with `way`, that
	way's result for this request only: as the user, with the chart's request, nothing saved; with
	`apart`, the first way it offers (`read_apart`). `draft_filters`, a dashboard's filters as Edit
	holds them, are read in place of the saved ones. `why_empty`: with why it is empty, for the
	Insights page, which reads this whole answer. `compare`, a dashboard's comparison (`year`,
	`previous`, or `own` for each card's own), is every Number card's in place of its own; a
	dashboard's saved one is read when none is sent (`number_compare`)."""
	filters = loads(filters)
	record_filters = ()
	if draft_filters is not None:
		filters, record_filters = split_filters(
			draft_entries(draft_filters, [chart]), chart, filters, chart_datasets(chart)
		)
	elif dashboard:
		filters, record_filters = filters_for_chart(dashboard, chart, filters)
	doc = frappe.read_doc("Chart", chart)
	options = run_options(
		filters,
		time_range,
		compare_to_date=doc.chart_type == "Number",
		interval=interval,
		record_filters=record_filters,
		number=doc.chart_type == "Number",
		compare=number_compare(doc, compare, dashboard),
	)
	out = {
		"chart": chart_of(doc),
		# what the rows behind a point are asked with (`get_point_rows` takes the same keys)
		"run": {
			"filters": [list(f) for f in options.filters],
			"time_range": time_range or None,
			"interval": options.interval,
			# for `get_point_rows`, with `dashboard` and `chart`: the spec cannot hold them as filters
			"record_filters": [r.as_list() for r in record_filters],
		},
	}
	spec, refused = read_chart(doc)
	# a locked chart is an answer, not a failed request: the card shows the lock and no error
	if refused:
		return {**out, "locked": refused}
	if denied := chart_access(spec):
		return {**out, "locked": _locked_message(denied)}
	try:
		if isinstance(spec, Rows):
			result = list_rows(spec, options, start, page_length)
		else:
			result = engine.run(spec, options)
			if way and (taken := way_of(result, way)):
				spec = parse(taken["spec"])
				result = {**engine.run(spec, options), "way": way}
			elif frappe.utils.cint(apart):
				spec, result = read_apart(spec, result, options)
			if doc.chart_type == "Table" and (spec.group_by or spec.interval) and _shows_totals(doc):
				result["totals"] = engine.totals(spec, options, result.get("columns", ()))
	except frappe.PermissionError:
		denied = _denied_sources(spec)
		if not denied:
			raise
		frappe.clear_messages()
		return {**out, "locked": _locked_message(denied)}
	if why_empty and not start:
		with_why_empty(result, spec, options)
	out["chart"]["filter_fields"] = filter_fields_of(spec)
	if record_filters:
		out["run"]["record_as_filters"] = record_as_filters(
			spec, record_filters, result.get("skipped_filters", ())
		)
	return {**out, "result": with_dataset_reads(result, spec)}


def filter_fields_of(spec: Spec | Rows) -> dict[str, dict]:
	"""The label and type of each field the spec's own filters name, for a card to say them as the
	panel does ("Is Return is Yes", critic 5 A-4). Only for a spec over one DocType, or one Dataset
	(its declared columns, ticket 215)."""
	# a column of the spec's own (a related value, a made column) by its label, never its key:
	# "Plan Moves: First Moved On, To Paid is Yes is set" (ticket 221)
	own, made = {}, {c.key: c for c in (*getattr(spec, "related", ()), *getattr(spec, "calculated", ()))}
	for f in leaves(getattr(spec, "filters", ()) or ()):
		if (c := made.get(f[0])) is not None and getattr(c, "label", None):
			own[f[0]] = {"fieldname": f[0], "label": c.label, "fieldtype": None}
	return {**_source_filter_fields(spec), **own}


def _source_filter_fields(spec: Spec | Rows) -> dict[str, dict]:
	doctypes = spec_doctypes(spec)
	if not doctypes and not isinstance(spec, Rows):
		try:
			read = engine.spec_datasets(spec)
		except frappe.PermissionError:
			frappe.clear_last_message()
			read = set()
		if len(read) == 1:
			dataset = next(iter(read))
			out = {}
			for f in leaves(spec.filters):
				if (column := dataset_named_field(dataset, f[0])) and column.get("can_read"):
					out[f[0]] = {
						"fieldname": f[0],
						"label": column["label"],
						"fieldtype": column["fieldtype"],
					}
			return out
	if len(doctypes) != 1 or getattr(spec, "steps", None):
		return {}
	meta = frappe.get_meta(next(iter(doctypes)))
	out = {}
	for f in leaves(spec.filters):
		if df := meta.get_field(f[0]):
			out[f[0]] = {"fieldname": f[0], "label": _(df.label), "fieldtype": df.fieldtype}
	return out


def record_as_filters(spec: Spec | Rows, record_filters, skipped) -> dict[str, list | None]:
	"""Each of a card's filters on a record as the spec filters it ran as on the chart's source, so
	Explore opens the card with them under Filters. None when a spec's filters cannot hold it: a
	chart or a list over steps (the filter is in a step), or sources filtered by different fields. A
	filter the card skipped did not run, and is not here; the card says it was skipped."""
	ran_not = {s["filter"][0] for s in skipped if s.get("reason") == "record"}
	over_steps = not spec.source.doctype if isinstance(spec, Rows) else spec.steps
	sources = () if over_steps else spec_doctypes(spec)
	out = {}
	for r in record_filters:
		if r.fieldname in ran_not and len(sources) == 1:
			continue
		each = [r.filters_for(source) for source in sources]
		held = r.fieldname not in ran_not and each and all(e == each[0] for e in each) and each[0]
		if not held:
			out[r.fieldname] = None
		else:
			# held, but nothing to add where the card's own filter already keeps only its records
			out[r.fieldname] = [] if _implied(held, spec.filters, r.doctype) else [list(f) for f in held]
	return out


def _implied(held: list, own: tuple, doctype: str) -> bool:
	"""Whether the spec's own filter on the field already keeps only records the dashboard's filter
	on a record keeps ("Company is Kaveri Traders" under the bar's Kaveri Traders, or under it): then
	Explore opens with the card's own filter alone, and says the company once."""
	if len(held) != 1:
		return False
	field, operator, value = held[0]
	kept = [value] if isinstance(value, str) else list(value or ())
	for f in own:
		if not isinstance(f, Filter) or f.field != field or str(f.operator).lower() not in ("=", "in"):
			continue
		values = [f.value] if isinstance(f.value, str) else list(f.value or ())
		if values and all(_within(v, kept, operator, doctype) for v in values):
			return True
	return False


def _within(value: str, kept: list, operator: str, doctype: str) -> bool:
	if value in kept:
		return True
	if str(operator).lower() != DESCENDANTS or not frappe.get_meta(doctype).is_nested_set():
		return False
	at = frappe.db.get_value(doctype, value, ["lft", "rgt"])
	if not at:
		return False
	return any(
		(bounds := frappe.db.get_value(doctype, k, ["lft", "rgt"]))
		and bounds[0] < at[0]
		and at[1] < bounds[1]
		for k in kept
	)


def _shows_totals(doc) -> bool:
	"""A Table shows its total row unless its options turn it off."""
	return loads_options(doc.options or "").get("totals") is not False


def way_of(result: dict, way: str) -> dict | None:
	"""A refused result's way by its name, or None when the result is not refused."""
	for w in (result.get("refused") or {}).get("ways", ()):
		if w["way"] == way:
			return w
	if result.get("refused"):
		refuse(_("{0} is not a way this chart offers").format(way))
	return None


def read_apart(spec: Spec, result: dict, options: RunOptions) -> tuple[Spec, dict]:
	"""A result refused for adding amounts of several currencies, read the first way the engine
	offers instead: one number per currency, else each in its company's currency where the reader
	may not read the currencies (S1). The result names the way it took (`way`). With no way, the
	refusal stays. Nothing is saved: the spec itself is still refused unsplit."""
	ways = (result.get("refused") or {}).get("ways") or ()
	if not ways:
		return spec, result
	taken = parse(ways[0]["spec"])
	return taken, {**engine.run(taken, options), "way": ways[0]["way"]}


def list_rows(query: Rows, options: RunOptions, start=0, page_length=20) -> dict:
	"""A page of a List chart's rows, as `get_rows` reads them, with a dashboard's request on them:
	its filters where the source has the field, its record filters through the dashboard's map,
	and its time range on the list's date field in place of the list's own. A list of a step's rows
	takes them as a number on a step does: a filter on a column of the result there, one on a field
	of the step's sources and the record filters in the step. What does not reach the list is in
	`skipped_filters`. The list's `limit` caps every page."""
	start = max(0, int(start or 0))
	page_length = max(1, min(int(page_length or 20), MAX_PAGE))
	skipped, not_permitted = [], []
	query = engine.as_steps(query)
	source, step = query.source.doctype, None
	if source:
		links_ = Links(source, query.source.parent_doctype)
		derived = saved_columns.rows_derived(query)

		def has_field(name):
			return links_.can_make(name, derived)

		def field_of(name):
			return frappe.get_meta(source).get_field(name) if "." not in name else None
	else:
		name, steps = query.source.step, query.steps
		columns = engine.load_step(name, steps, options.record_filters).columns
		related = saved_columns.rows_derived(query)
		# only a dashboard's filter asks it, and it builds the step's query
		in_step = options.filters and engine.inner_has_field(steps[name], steps, options.record_filters)

		def has_field(name):
			return name in columns or name in related

		field_of = columns.get

	filters, pushed = list(query.filters), []
	for f in options.filters:
		names = engine.filter_fields_of(f)
		if all(has_field(name) for name in names):
			filters.append(f)
		elif not source and all(in_step(name) for name in names):
			pushed.append(f)
		else:
			skipped.append({"filter": list(f)})
	# inside an `any` too: a filter on a record the user may not see is said, not answered
	for f in leaves(filters):
		say_not_permitted_on(not_permitted, None, f, field_of(f[0]), source)
	if source:
		filters += engine.record_filters_for(
			None, options.record_filters, source, has_field, field_of, skipped, not_permitted
		)
	else:
		step = engine.load_step(name, steps, options.record_filters, pushed)
		if isinstance(steps[name], DatasetStep):
			# a Dataset's rows hold the record in their Link column to its DocType
			held, missed = engine.dataset_record_filters(options.record_filters, columns, steps[name].dataset)
			for f in held:
				say_not_permitted_on(not_permitted, None, f, field_of(f[0]), None)
			filters += held
			skipped += missed
		skipped += step.skipped_filters
		not_permitted += step.result.get("not_permitted") or ()
	time_range = None if options.any_time else options.time_range or query.range
	if time_range:
		if query.date_field:
			bounds = range_bounds(time_range, filters)
			filters += range_filters(query.date_field, *bounds)
		else:
			skipped.append({"filter": ["(date)", "range"]})
	if options.interval:
		# a list has no time axis to show by
		skipped.append({"interval": options.interval, "reason": "list"})
	query = replace(query, filters=tuple(filters))
	limit = page_length
	if query.limit:
		limit = max(0, min(page_length, query.limit - start))
	if not_permitted or not limit:
		out = list_page(query, start, 1, step)
		out.update(rows=[], limit=page_length)
		if not_permitted:
			out["total"] = 0
	else:
		out = list_page(query, start, limit, step)
		out["limit"] = page_length
	if query.limit and out["total"] >= query.limit:
		out.update(total=query.limit, total_capped=False)
	out["skipped_filters"] = skipped
	if not_permitted:
		out["not_permitted"] = not_permitted
	elif limits := engine.limits_of(query):
		out["limited_by"] = limits
	return out


def why_empty(spec: Spec | Rows, options: RunOptions | None = None) -> dict | None:
	"""Why a result shows nothing, as narrowly as a few more reads can say (grammar T3):
	`{"doctype", "cause"}`, where `cause` is `none` (no row of the DocType the user may read, with
	`limited` when their User Permissions narrow it), `bar` (rows, but none under the request's
	filters and period) or `own` (rows under those, but none under the spec's own filters, period or
	value). Over one DocType it says which did it (`causes_alone`): `by`, the filters ("period", a
	fieldname) whose removal alone would leave rows, the only ones a screen names and offers to
	change; and, for `own`, `value`, the values whose own conditions leave nothing by themselves (a
	saved metric's filter), in words. Over several DocTypes each is read by its own date field,
	`doctypes` names them, and a cause holds for all of them: `none` when none has a row, `bar` when
	none has one under the request's (critic 6 #5). None for a spec over steps. Each read asks for
	one row: a page of one and a count capped at `COUNT_UPPER_BOUND`, one more per filter named."""
	if spec.steps or (isinstance(spec, Rows) and not spec.source.doctype):
		return None
	doctypes = spec_doctypes(spec)
	if not doctypes:
		return None
	values = []
	if isinstance(spec, Rows):
		dated = {spec.source.doctype: spec.date_field}
	else:
		dated = {}
		metrics = engine.Query(spec).metrics.values()
		values = [m for m in metrics if isinstance(m, AggregateMetric)]
		for m in metrics:
			if getattr(m, "doctype", None) in doctypes:
				dated.setdefault(m.doctype, getattr(m, "date_field", None))
		for doctype in sorted(doctypes - dated.keys()):
			dated[doctype] = None
		if len(dated) == 1 and not next(iter(dated.values())):
			# one DocType read through another's metric (a child table's parent): its date field
			fields = [m.date_field for m in metrics if getattr(m, "date_field", None)]
			dated = {next(iter(dated)): fields[0] if fields else None}
	out = {"doctype": next(iter(dated))}
	if len(dated) > 1:
		out["doctypes"] = list(dated)

	def read(doctype, options):
		return list_rows(
			Rows(source=Source(doctype=doctype), columns=("name",), date_field=dated[doctype]), options, 0, 1
		)

	firsts = [read(d, RunOptions()) for d in dated]
	if not any(f["rows"] for f in firsts):
		return {**out, "cause": "none", "limited": any(bool(f.get("limited_by")) for f in firsts)}
	options = options or RunOptions()
	bar = RunOptions(
		filters=options.filters, time_range=options.time_range, record_filters=options.record_filters
	)
	cause = "own"
	if options.filters or options.record_filters or options.time_range:
		if not any(read(d, bar)["rows"] for d, first in zip(dated, firsts, strict=True) if first["rows"]):
			cause = "bar"
	out["cause"] = cause
	# over several DocTypes, of those with rows: a filter is named when one of them would show
	readable = [d for d, first in zip(dated, firsts, strict=True) if first["rows"]]
	out.update(causes_alone(spec, dated, readable, values, bar, cause, options))
	return out


def causes_alone(
	spec: Spec | Rows,
	dated: dict,
	readable: list,
	values: list,
	bar: RunOptions,
	cause: str,
	options,
) -> dict:
	"""What of a result's filters emptied it (`why_empty`). A filter is named only when removing it
	alone leaves rows; when none does, those that leave nothing by themselves are (each must
	change); when none of these either, they left nothing together, and `by` is empty. The period
	(the request's, else the spec's own) is one of them. A read per filter, two when none frees it
	alone, none when there is one: it is the cause; a read asked twice is asked once. A filter the
	reader may not use here is said by the result already: then nothing is told, and the refusal
	is logged. Over several DocTypes (`dated`: each of the spec's by its date field) only those
	with rows (`readable`) are read, a filter on each that can make its field, and a part is named
	when any of them would show rows; a value of a DocType with no rows is not a cause."""
	own_range = None if options.time_range or options.any_time else spec.range
	own = {}
	for f in spec.filters:
		own.setdefault(filter_fields(f)[0], []).append(f)
	one = len(dated) == 1

	def of(m, d):
		# a value read on this DocType: its own, or one through a child table of the spec's one DocType
		return m.doctype == d or (one and m.doctype not in dated)

	# each readable DocType's values' own conditions, as sets: a count of every row has none
	sets = {d: list(dict.fromkeys(tuple(m.filters) for m in values if of(m, d))) or [()] for d in readable}
	parents = {
		d: next((m.parent_doctype for m in values if of(m, d) and m.parent_doctype), None) for d in readable
	}
	derived = {**spec.related_by_key(), **spec.calculated_by_key()}
	if isinstance(spec, Spec):
		derived.update(spec.range_groups())
	nothing = RunOptions()
	read = {}
	links_ = {}

	def has(doctype, f):
		# over several DocTypes a filter reaches those that can make its field, as the engine reads it
		if one:
			return True
		if doctype not in links_:
			links_[doctype] = Links(doctype, parents[doctype])
		return all(links_[doctype].can_make(n, derived) for n in filter_fields(f))

	def rows_in(doctype, filters, time_range, request):
		query = Rows(
			source=Source(doctype=doctype, parent_doctype=parents[doctype]),
			columns=("name",),
			filters=tuple(f for f in filters if has(doctype, f)),
			related=spec.related,
			calculated=spec.calculated,
			date_field=dated[doctype],
			range=time_range,
		)
		key = repr((query, request))
		if key not in read:
			read[key] = bool(list_rows(query, request, 0, 1)["rows"])
		return read[key]

	def rows(filters, time_range, request=bar):
		return any(rows_in(d, filters, time_range, request) for d in readable)

	def any_value(filters, time_range, request=bar):
		return any(rows_in(d, (*filters, *s), time_range, request) for d in readable for s in sets[d])

	try:
		# the period alone, before any filter: nothing in it at all, so no filter would change it
		# (critic 7 #4; ticket 162's #11). A Number reads its last period, not its whole range
		if (period := period_read(spec, options)) and not rows((), period, nothing):
			return {"by": ["period"]}
		if cause == "bar":
			parts = (["period"] if bar.time_range else []) + [
				*dict.fromkeys(filter_fields(f)[0] for f in bar.filters),
				*(r.fieldname for r in bar.record_filters),
			]
			if len(parts) < 2:
				return {"by": parts}

			def without(part):
				return replace(
					bar,
					time_range=None if part == "period" else bar.time_range,
					filters=tuple(f for f in bar.filters if filter_fields(f)[0] != part),
					record_filters=tuple(r for r in bar.record_filters if r.fieldname != part),
				)

			return {"by": [p for p in parts if rows((), None, without(p))]}
		# a value whose own conditions leave nothing, whatever the period and filters: the cause
		if all(s for d in readable for s in sets[d]) and not any_value((), None, nothing):
			# the values read on a DocType with rows, each with the DocType it is read on
			on = {}
			for m in values:
				if m.filters and (d := next((d for d in readable if of(m, d)), None)):
					on.setdefault(m.name or m.label, (m, d))

			def emptied(m, d):
				# of a value's conditions, those whose removal alone leaves rows; else all of them
				filters = m.filters
				alone = [f for f in filters if rows_in(d, [g for g in filters if g is not f], None, nothing)]
				return alone if len(filters) > 1 and alone else filters

			return {
				"by": [],
				"value": [
					{
						"label": m.name or m.label,
						"conditions": [
							condition_in_words(f, m.doctype) for f in emptied(m, d) if isinstance(f, Filter)
						],
					}
					for m, d in on.values()
				],
			}
		# the period is the request's when it has one, else the spec's own
		period = bar.time_range or own_range
		parts = (["period"] if period else []) + list(own)
		if len(parts) < 2:
			return {"by": parts}
		# the request without its period, and the spec's range: what a part is read under
		free = replace(bar, time_range=None)

		def under(part_is_period, filters):
			if bar.time_range:
				return any_value(filters, None, free if part_is_period else bar)
			return any_value(filters, None if part_is_period else own_range)

		by = [
			part
			for part in parts
			if under(part == "period", [f for key, fs in own.items() if key != part for f in fs])
		]
		if not by:
			# none frees it alone: those that leave nothing by themselves (this month, and a status
			# no invoice has), each to change; none of these either, they left nothing together
			by = [
				part
				for part in parts
				if not (any_value((), own_range) if part == "period" else any_value(own[part], None, free))
			]
		return {"by": by}
	except (frappe.ValidationError, frappe.PermissionError):
		# said by the result already; logged, so a shape that cannot be told is found
		frappe.clear_last_message()
		frappe.log_error(title="Analytics: an empty result's cause could not be told")
		return {}


def period_read(spec: Spec | Rows, options: RunOptions):
	"""The days a result reads, as a range: the request's period or the spec's own, and for a
	Number over time its last period (`Query.last_period_read`). None for any time, or an hour."""
	if isinstance(spec, Spec) and options.compare_to_date:
		number = engine.number_for_period(spec, options)
		if number.interval and number.interval != "hour":
			last = engine.Query(number, options=options).last_period_read()
			if not last:
				return None
			start = next(iter(last))[0]
			return DateRange(str(start), str(period_last(number.interval, getdate(start))))
	if options.any_time:
		return None
	return options.time_range or spec.range


def shows_nothing(result: dict) -> bool:
	"""Whether a result has no value to show, as the island's `has_values` reads it: no rows, or
	every value empty or nought (a count of 0, a sum of nothing, a series of empty periods). A
	nought the engine read from records (`read_rows`) is an answer."""
	columns = result.get("columns") or ()
	at = [k for k, c in enumerate(columns) if c.get("kind") == "metric"]
	rows = result.get("rows") or ()
	if not at:
		return not rows
	return not any(
		(v := (row[k] if isinstance(row, list | tuple) else row.get(columns[k]["name"]))) not in (None, "")
		and (v != 0 or columns[k].get("read_rows"))
		for row in rows
		for k in at
	)


def with_why_empty(result: dict, spec: Spec | Rows, options: RunOptions | None = None) -> dict:
	"""The result, with `empty` (`why_empty`) when it shows nothing and nothing refused it."""
	if result.get("refused") or result.get("not_permitted") or not shows_nothing(result):
		return result
	if left_out := result.get("left_out"):
		# rows were read and left out for their currencies: that is why, not the filters
		result["empty"] = {"cause": "left_out", "left_out": left_out}
		return result
	if why := why_empty(spec, options):
		result["empty"] = why
	return result


def list_page(query: Rows, start: int, limit: int, step: StepSource | None = None) -> dict:
	if query.source.step:
		return step_rows(query, start, limit, step)
	out = doctype_rows(query, start, limit, with_name=True)
	out["doctype"] = query.source.doctype
	return out


def chart_access(spec: Spec | Rows) -> list[str]:
	"""What the user lacks to compute a chart's spec: the DocTypes behind its metrics (through
	formulas and earlier steps), or behind a List's rows, they may not read. Empty when they can
	compute it. The one rule home's counts, the dashboard page and each chart's data follow."""
	try:
		return _denied_sources(spec)
	except (frappe.DoesNotExistError, frappe.ValidationError):
		frappe.clear_last_message()
		return []


def _denied_sources(spec: Spec | Rows, seen: tuple = ()) -> list[str]:
	"""The DocTypes behind the spec's metrics, through formulas and earlier steps, or behind a rows
	query's source, that the user cannot read. `seen` holds the saved Metrics being visited. Each
	source is asked apart, as `list_conditions` asks it: one that cannot be read (a DocType or a
	Metric gone) is refused when the chart is computed, and does not hide one the user may not read."""
	denied = []
	for kind, name, parent in spec_sources(spec):
		try:
			denied += source_denied(kind, name, parent, seen)
		except (frappe.DoesNotExistError, frappe.ValidationError):
			frappe.clear_last_message()
	return list(dict.fromkeys(d for d in denied if d))


def source_denied(kind: str, name: str, parent: str | None = None, seen: tuple = ()) -> list[str]:
	"""What the user lacks to read one of `spec_sources`: the DocType, the Dataset, or what a saved
	Metric reads (or the Metric, when they may not read it). Empty when they may."""
	if kind == "Dataset":
		if datasets.can_read(name):
			return []
		# a Dataset read as each reader is locked as a chart on its sources (R1)
		return (datasets.live_spec(name) and datasets.denied_by_steps(name)) or [dataset_words(name)]
	if kind == "Analytics Column":
		# what the column reads besides its source, as it is now: an edit re-locks every chart
		if name in seen:
			return []
		rows = frappe.get_all(
			"Analytics Source",
			filters={"parenttype": "Analytics Column", "parent": name, "parentfield": "sources"},
			fields=["source_type", "source", "parent_doctype"],
		)
		return [
			d for r in rows for d in source_denied(r.source_type, r.source, r.parent_doctype, (*seen, name))
		]
	if kind == "DocType":
		if parent is None and frappe.db.exists("DocType", name, cache=True) and frappe.get_meta(name).istable:
			# a related value's child table: read through the parent the user reads it through
			parent = links.parent_of(name)
		return [] if links.can_read(name, parent) else [name]
	if name in seen:
		return []
	try:
		metric = engine.load_metric(name)
	except frappe.PermissionError:
		frappe.clear_last_message()
		return [name]
	return _denied_sources(Spec(metrics=(metric,)), (*seen, name))


def spec_sources(spec: Spec | Rows) -> list[tuple[str, str, str | None]]:
	"""What a spec reads, each as `source_denied` asks it: ("DocType", doctype, parent DocType),
	("Dataset", name, None), or ("Metric", name, None) for a saved Metric, whose own sources are
	read when it is asked. In order, once each. A Chart and a Metric keep them (`set_sources`). A
	Dataset a path follows a Link into is read too: a chart that groups Bills by the account's region
	is locked for one who may not read Accounts."""
	sources = list(dict.fromkeys(_sources(spec)))
	read = [name for kind, name, _parent in sources if kind == "Dataset"]
	try:
		# a saved Metric's Dataset too: its path is followed from there
		read += sorted(engine.spec_datasets(spec) - set(read))
	except frappe.PermissionError:
		# a Metric the user may not read is locked as itself
		frappe.clear_last_message()
	sources += [("Dataset", name, None) for name in datasets.followed(read, spec_paths(spec))]
	sources += [("Analytics Column", name, None) for name in columns_used(spec)]
	return list(dict.fromkeys(sources))


def columns_used(spec: Spec | Rows) -> list[str]:
	"""The Analytics Columns a spec names, on the sources its values or its list read and on those
	of its related values (a related filter on a column of the related rows), each a source of its
	own: an edit to one that reads a new source locks the charts that use it, unsaved."""
	own = {*spec.related_by_key(), *spec.calculated_by_key()}
	if isinstance(spec, Rows):
		sources = saved_columns.rows_sources(spec)
	else:
		sources = saved_columns.spec_sources(spec)
	try:
		used = saved_columns.used(sources, spec, own)
	except frappe.ValidationError:
		frappe.clear_last_message()
		used = []
	for r in spec.related:
		kind, name = ("Dataset", r.dataset) if r.dataset else ("DocType", r.doctype)
		used += saved_columns.used([(kind, name)], r.filters)
	return list(dict.fromkeys(used))


def spec_paths(value, out: set | None = None) -> set[str]:
	"""Every dotted name a spec holds (`account.partner.tier`), wherever it sits: a group, a filter,
	a metric's field, a related value's `via`, a column of a list."""
	out = set() if out is None else out
	if isinstance(value, str):
		if "." in value and links.PATH.fullmatch(value):
			out.add(value)
	elif dataclasses.is_dataclass(value):
		for f in dataclasses.fields(value):
			spec_paths(getattr(value, f.name), out)
	elif isinstance(value, tuple | list):
		for v in value:
			spec_paths(v, out)
	elif isinstance(value, dict):
		for v in value.values():
			spec_paths(v, out)
	return out


def _sources(spec: Spec | Rows, within: tuple = ()):
	"""`spec_sources`; `within` holds the steps being visited."""
	if isinstance(spec, Rows):
		if spec.source.dataset:
			yield ("Dataset", spec.source.dataset, None)
		elif spec.source.step:
			step = AggregateMetric("rows", "rows", "count", step=spec.source.step)
			yield from _sources(Spec(metrics=(step,), steps=spec.steps))
		else:
			yield ("DocType", spec.source.doctype, spec.source.parent_doctype)
		yield from _related_sources(spec.related)
		return
	yield from _related_sources(spec.related)

	def visit(m, depth=0):
		if depth > MAX_FORMULA_DEPTH:
			return
		if isinstance(m, SavedMetric):
			yield ("Metric", m.metric, None)
		elif isinstance(m, FormulaMetric):
			for p in m.parts:
				yield from visit(p, depth + 1)
		elif m.dataset:
			yield ("Dataset", m.dataset, None)
		elif m.step:
			if m.step not in within and m.step in spec.steps:
				inner = Spec(**{**_fields(spec.steps[m.step]), "steps": spec.steps})
				yield from _sources(inner, (*within, m.step))
		elif m.doctype:
			yield ("DocType", m.doctype, m.parent_doctype)

	for m in spec.metrics:
		yield from visit(m)


def _related_sources(related):
	"""The DocTypes whose rows a spec's related values add up. A child table's rows of their own
	parent (`link_field` "parent") are the source's, asked with it."""
	for r in related:
		if r.dataset:
			yield ("Dataset", r.dataset, None)
		elif r.link_field != links.PARENT and frappe.db.exists("DocType", r.doctype, cache=True):
			yield ("DocType", r.doctype, r.parent_doctype)


def dataset_words(name: str) -> str:
	"""A Dataset as a lock names what the user cannot read: "You cannot read Dataset Online Orders"."""
	return _("Dataset {0}").format(name)


def set_sources(doc, spec: Spec | Rows | None) -> None:
	"""Keep what a Chart or a Metric reads beside its spec, for `list_conditions`."""
	doc.set(
		"sources",
		[
			{"source_type": kind, "source": name, "parent_doctype": parent}
			for kind, name, parent in (spec_sources(spec) if spec is not None else ())
		],
	)


def refuse_share(title: str, docshare, denied) -> None:
	"""`validate_share` of Chart and Metric. The framework lists a document shared with a person
	whatever `list_conditions` says, with its values, so one is shared only with a person who may
	compute it: `denied()`, asked as them, is empty. Everyone cannot be asked, so a share with
	everyone is refused. A person who loses a read after the share keeps it, and a change of a share
	that keeps its read (write taken away) is not asked again."""
	if not docshare.read:
		return
	before = docshare.get_doc_before_save()
	if before and before.read and (before.user, before.everyone) == (docshare.user, docshare.everyone):
		return
	if docshare.everyone:
		frappe.throw(
			_(
				"{0} cannot be shared with everyone: share it with each person who can read what it reads"
			).format(frappe.bold(title)),
			title=_("Not Shared"),
		)
	with _as_user(docshare.user):
		missing = denied()
	if missing:
		frappe.throw(
			_("{0} cannot be shared with {1}: they cannot read {2}").format(
				frappe.bold(title),
				frappe.bold(frappe.utils.get_fullname(docshare.user)),
				", ".join(_(d) for d in missing),
			),
			title=_("Not Shared"),
		)


@contextmanager
def locked_listed():
	"""Lists of Charts and Metrics read in here keep the ones the user may not compute: for a caller
	that marks each locked itself and shows none of its values (the page's lists)."""
	before = frappe.local.flags.get("analytics_locked_listed")
	frappe.local.flags.analytics_locked_listed = True
	try:
		yield
	finally:
		frappe.local.flags.analytics_locked_listed = before


def list_conditions(user: str | None = None, doctype: str | None = None) -> str:
	"""The `permission_query_conditions` of Chart and Metric: a Chart or Metric the user may not
	compute is not a row of their lists (`frappe.get_list`, Desk's list and report, link search, the
	REST API), as its stored values name records of sources they may not read. A single read opens
	it locked instead (`Chart.apply_fieldlevel_read_permissions`)."""
	user = user or frappe.session.user
	if user == "Administrator" or frappe.local.flags.get("analytics_locked_listed"):
		return ""
	rows = frappe.get_all(
		"Analytics Source",
		filters={"parenttype": ("in", list({doctype, "Metric"})), "parentfield": "sources"},
		fields=["parenttype", "parent", "source_type", "source", "parent_doctype"],
	)
	# a saved Metric is asked by what it keeps it reads, not by reading its spec again
	of_metric = {}
	for r in rows:
		if r.parenttype == "Metric":
			of_metric.setdefault(r.parent, []).append(r)
	answers = {}

	def is_denied(s, seen=()) -> bool:
		key = (s.source_type, s.source, s.parent_doctype or "")
		if key not in answers:
			try:
				if s.source_type != "Metric":
					answers[key] = bool(source_denied(s.source_type, s.source, s.parent_doctype or None))
				elif s.source in seen:
					return False
				else:
					metric = frappe.get_cached_doc("Metric", s.source)
					answers[key] = not frappe.has_permission("Metric", "read", metric) or any(
						is_denied(p, (*seen, s.source)) for p in of_metric.get(metric.name, ())
					)
			except (frappe.DoesNotExistError, frappe.ValidationError):
				# as `chart_access`: one that cannot be read is refused when it is computed
				frappe.clear_last_message()
				answers[key] = False
		return answers[key]

	with _as_user(user):
		denied = list(
			{
				(r.source_type, r.source, r.parent_doctype or ""): r
				for r in rows
				if r.parenttype == doctype and is_denied(r)
			}.values()
		)
	if not denied:
		return ""
	esc = frappe.db.escape
	matches = " or ".join(
		f"(s.source_type = {esc(s.source_type)} and s.source = {esc(s.source)}"
		f" and coalesce(s.parent_doctype, '') = {esc(s.parent_doctype or '')})"
		for s in denied
	)
	return (
		f"not exists (select 1 from `tabAnalytics Source` s where s.parent = `tab{doctype}`.name"
		f" and s.parenttype = {esc(doctype)} and s.parentfield = 'sources' and ({matches}))"
	)


@contextmanager
def _as_user(user: str):
	"""The checks above ask for the session user; a list read for another user asks for them."""
	session = frappe.local.session
	if session.user == user:
		yield
		return
	before = session.user
	session.user = user
	try:
		yield
	finally:
		session.user = before


def _fields(spec: Spec) -> dict:
	return {f: getattr(spec, f) for f in spec.__dataclass_fields__}


def _locked_message(denied: list[str]) -> str:
	"""What a chart, a metric or a dashboard is refused for, in one sentence (critic 6 #9): "You
	cannot read Sales Invoice and the Datasets Workspaces and Billing Accounts" (ticket 221)."""
	prefix = _("Dataset {0}").format("")
	sets = [d[len(prefix) :] for d in denied if prefix and d.startswith(prefix)]
	others = [_(d) for d in denied if not (prefix and d.startswith(prefix))]
	parts = []
	if others:
		parts.append(_and(others))
	if len(sets) == 1:
		parts.append(_("Dataset {0}").format(sets[0]))
	elif sets:
		parts.append(_("the Datasets {0}").format(_and(sets)))
	return _("You cannot read {0}").format(_(" and ").join(parts))


def _and(names: list[str]) -> str:
	"""A, B and C."""
	if len(names) < 2:
		return "".join(names)
	return _("{0} and {1}").format(", ".join(names[:-1]), names[-1])


# what a dashboard filter keeps; anything else is the editor's own state. `applies_to` names the
# dashboard's charts the filter reaches; without it, it reaches every chart whose source has the field.
# `match: "record"` filters each chart on the record its rows link to, by the field `fields` names
# for its DocType (`Dashboard.validate` resolves them); without it, on the field named `fieldname`,
# or in a chart on a Dataset, on the Dataset's column `columns` names for it. `link_to: "Dataset"`:
# its values are the keys of the Dataset `options`. `values_of` and `values_column`: a text column's
# values are those of that Dataset's column, which its list offers.
FILTER_KEYS = (
	*("label", "fieldname", "fieldtype", "options", "default", "note", "applies_to"),
	*("match", "fields", "columns", "link_to", "values_of", "values_column"),
)


def rename_dataset_in_dashboards(old: str, new: str) -> None:
	"""R224 for dashboards (ticket 211): a filter on a Link to a renamed Dataset searches its keys by
	its new name, one on its key column is keyed by the new name, and each reaches its cards by the
	column `columns` names under the new name."""
	for name, raw in frappe.get_all(
		"Dashboard", filters={"filters_json": ["is", "set"]}, fields=["name", "filters_json"], as_list=True
	):
		value = loads(raw)
		changed = False
		for f in value.get("filters") or [] if isinstance(value, dict) else []:
			if not isinstance(f, dict):
				continue
			if f.get("link_to") == "Dataset" and f.get("options") == old:
				f["options"] = new
				# a filter on its key column is keyed by its name (`add_dataset_columns`)
				if f.get("fieldname") == frappe.scrub(old):
					f["fieldname"] = frappe.scrub(new)
				changed = True
			columns = f.get("columns")
			if isinstance(columns, dict) and old in columns:
				f["columns"] = {(new if k == old else k): v for k, v in columns.items()}
				changed = True
		if changed:
			frappe.db.set_value(
				"Dashboard", name, "filters_json", frappe.as_json(value, indent=None), update_modified=False
			)
			frappe.clear_document_cache("Dashboard", name)


def clean_filters(filters: list) -> list[dict]:
	"""The filters with only their FILTER_KEYS, and no key that holds no value. An empty list of
	values is no default, but an empty `applies_to` reaches no chart."""
	return [
		{k: f[k] for k in FILTER_KEYS if f.get(k) not in (None, "") and not (k == "default" and f[k] == [])}
		for f in filters or []
		if isinstance(f, dict) and f.get("fieldname")
	]


def filters_for_chart(
	dashboard: str, chart: str, filters: dict | list | None
) -> tuple[dict | list | None, tuple[engine.RecordFilter, ...]]:
	"""The dashboard filter values a chart of the dashboard takes, and its filters on a record: a
	filter whose `applies_to` does not name the chart is left out, and a filter on a record is read
	with the dashboard's map of the field each DocType links it by. `filters` is
	`{fieldname: value}` or a filter list."""
	doc = read_dashboard(dashboard)
	return split_filters(
		clean_filters(parse_dashboard_filters(doc.get("filters_json"))),
		chart,
		filters,
		chart_datasets(chart),
	)


def chart_datasets(chart: str | None) -> set[str]:
	"""The Datasets a saved chart reads, for a dashboard filter's `columns`."""
	row = frappe.db.get_value("Chart", chart, ["spec", "chart_type"], as_dict=True) if chart else None
	spec = _parsed(row.spec, row.chart_type) if row else None
	return engine.spec_datasets(spec) if spec else set()


def value_filters(values: dict) -> list[list]:
	"""A dashboard's `{fieldname: value}` as filters: one value is `=`, a list of several is `in`."""
	return [
		[k, "in", v] if isinstance(v, list) else [k, "=", v]
		for k, v in values.items()
		if v not in (None, "", [])
	]


def draft_entries(draft: str | list, charts=(), doctypes: set[str] | None = None) -> list[dict]:
	"""Edit's draft of a dashboard's filters, its map resolved as Save resolves it, so the preview
	filters each source by its own field, as the saved dashboard will."""
	return resolve_record_filters(clean_filters(loads(draft) or []), list(charts), doctypes)


def split_filters(
	entries: list[dict], chart: str | None, filters: dict | list | None, datasets_read=()
) -> tuple[dict | list | None, tuple[engine.RecordFilter, ...]]:
	"""`filters_for_chart` on a dashboard's filters `entries`. A card not saved yet (no `chart`)
	takes every filter until Save. A filter that names a column of a Dataset the chart reads
	(`datasets_read`) by another name than its own filters on that column."""
	left_out = {
		f["fieldname"]
		for f in entries
		if chart and isinstance(f.get("applies_to"), list) and chart not in f["applies_to"]
	}
	records = {f["fieldname"]: f for f in entries if f.get("match") == "record"}
	if not filters:
		return filters, ()
	if isinstance(filters, dict):
		items = value_filters(filters)
	else:
		items = [list(f) for f in filters if isinstance(f, list | tuple) and len(f) == 3]
	plain, record_filters = [], []
	by_field = {f["fieldname"]: f for f in entries}
	for field, op, value in items:
		if field in left_out:
			continue
		entry = by_field.get(field, {})
		target = entry.get("options")
		if columns := entry.get("columns"):
			# the chart's Dataset that names its own column; two that name different ones, none
			named = {columns[d] for d in datasets_read if d in columns}
			if len(named) == 1:
				field = named.pop()
		if op in ("=", "in") and entry.get("fieldtype") == "Link" and holds_groups(target):
			# a group holds the records under it, matched in the query: no name is read or sent back;
			# several groups, the records under any of them
			op = DESCENDANTS
		if field not in records:
			plain.append([field, op, value])
			continue
		entry = records[field]
		parse_filters([[field, op, value]], "filters")
		# a map imported unchecked (a standard dashboard skips validate): what it cannot say, it skips
		fields = entry.get("fields") if entry.get("options") else None
		record_filters.append(
			engine.RecordFilter(
				field,
				entry.get("options"),
				op,
				value,
				tuple(
					(doctype, f, None) if isinstance(f, str) else (doctype, f["field"], f["type_field"])
					for doctype, f in (fields if isinstance(fields, dict) else {}).items()
					if isinstance(f, str) or (isinstance(f, dict) and f.get("field") and f.get("type_field"))
				),
			)
		)
	return plain, tuple(record_filters)


def resolve_record_filters(filters: list, charts: list[str], doctypes: set[str] | None = None) -> list:
	"""The dashboard's filters with each filter on a record (`match: "record"`) given its `fields`:
	for each DocType the charts read, the field that links its rows to the filter's record. A field
	stored there is kept when it still links them; else the DocType itself is matched by `name`,
	and one Link field to the record's DocType is taken. Two such fields, or a Dynamic Link, are a
	person's pick, which the editor stores; until then that DocType has no entry, and its charts
	skip the filter and say so. `doctypes`, when given, are read in place of the charts'."""
	doctypes = set(doctypes or ())
	for name in charts:
		row = frappe.db.get_value("Chart", name, ["spec", "chart_type"], as_dict=True)
		if row and (spec := _parsed(row.spec, row.chart_type)):
			# a chart on a DocType deleted since skips the filter
			doctypes |= {d for d in spec_doctypes(spec) if frappe.db.exists("DocType", d, cache=True)}
	title = _("Invalid Filter")
	for f in filters:
		if not isinstance(f, dict) or f.get("match") in (None, "", "fieldname"):
			if isinstance(f, dict) and f.get("fields"):
				frappe.throw(
					_("The filter {0} names fields only when it is on a record").format(f.get("label")),
					title=title,
				)
			continue
		label = f.get("label") or f.get("fieldname")
		if f["match"] != "record":
			frappe.throw(
				_("The filter {0} matches by fieldname or record, not {1}").format(label, f["match"]),
				title=title,
			)
		target = f.get("options")
		if f.get("fieldtype") != "Link" or not target or not frappe.db.exists("DocType", target):
			frappe.throw(
				_("The filter {0} is on a record: it needs a Link to a DocType").format(label), title=title
			)
		stored = f.get("fields") or {}
		if not isinstance(stored, dict):
			frappe.throw(
				_("The filter {0}: fields must map a DocType to its field").format(label), title=title
			)
		fields = {}
		for doctype in sorted(doctypes):
			if doctype in stored:
				fields[doctype] = _record_field(doctype, target, stored[doctype], label)
			elif (found := _linking_field(doctype, target)) is not None:
				fields[doctype] = found
		f["fields"] = fields
	return filters


# the field a DocType holds a record by, with no pick: the same rule when saved and when read
_linking_field = engine.linking_field


def _record_field(doctype: str, target: str, value, label: str):
	"""A stored field of the map, checked: `name` of the DocType itself, a Link to `target`, or a
	Dynamic Link with its type field."""
	title = _("Invalid Filter")
	meta = frappe.get_meta(doctype)
	if isinstance(value, str):
		df = meta.get_field(value)
		if (value == "name" and doctype == target) or (
			df and df.fieldtype == "Link" and df.options == target
		):
			return value
		frappe.throw(
			_("The filter {0}: {1} of {2} is not a Link to {3}").format(
				label, frappe.bold(value), _(doctype), _(target)
			),
			title=title,
		)
	if isinstance(value, dict) and set(value) == {"field", "type_field"}:
		df = meta.get_field(value["field"]) if isinstance(value["field"], str) else None
		type_df = meta.get_field(value["type_field"]) if isinstance(value["type_field"], str) else None
		if df and type_df and df.fieldtype == "Dynamic Link" and df.options == value["type_field"]:
			return {"field": value["field"], "type_field": value["type_field"]}
		frappe.throw(
			_("The filter {0}: {1} of {2} is not a Dynamic Link whose type is {3}").format(
				label, frappe.bold(value.get("field")), _(doctype), frappe.bold(value.get("type_field"))
			),
			title=title,
		)
	frappe.throw(
		_('The filter {0}: the field of {1} is a fieldname or {{"field", "type_field"}}').format(
			label, _(doctype)
		),
		title=title,
	)


def describe(source, steps: dict) -> dict:
	if source.dataset:
		return describe_dataset(source.dataset)
	if source.step:
		if source.step not in steps:
			refuse(_("{0} is not a step of this query").format(source.step))
		step = engine.load_step(source.step, steps)
		fields = [
			_describe(
				{
					"fieldname": c.column_name,
					"label": c.label or c.column_name,
					"fieldtype": c.fieldtype,
					"options": c.options,
					"link_to": c.get("link_to"),
				}
			)
			for c in step.columns.values()
		]
		return {"source": {"step": source.step}, "fields": fields}

	doctype = source.doctype
	if not frappe.db.exists("DocType", doctype):
		frappe.throw(_("DocType {0} not found").format(doctype), frappe.DoesNotExistError)
	parent = links.parent_of(doctype, source.parent_doctype) if frappe.get_meta(doctype).istable else None
	links.need_read(doctype, parent)

	fields = [_describe(f) for f in _permitted_fields(doctype, parent_doctype=parent)]
	if parent:
		# a child row's document, followed as a Link: `parent.customer`, `parent.customer.territory`
		fields.insert(
			0, _describe({"fieldname": "parent", "label": _(parent), "fieldtype": "Link", "options": parent})
		)
		if frappe.get_meta(parent).is_submittable:
			# a row is as submitted or cancelled as its document: its status is the document's,
			# read from the document, since a row's own copy can differ (`Document.discard` sets the
			# document's alone, a row inserted after submit keeps 0) (critic 7 #3)
			fields = [f for f in fields if f["fieldname"] != "docstatus"]
			# listed as the row's own field, as the row's own status was, so the pickers show it
			# without a search and Flow's field list names it; said with whose status it is
			label = " \u203a ".join((_(parent), _(STATUS_FIELD["label"])))
			fields.insert(1, {**_describe({**STATUS_FIELD, "label": label}), "fieldname": PARENT_STATUS})
	read = Links(doctype, parent)
	for f in list(fields):
		if (
			f["fieldtype"] != "Link"
			or not f.get("options")
			or f["fieldname"] in ("name", "owner", "modified_by")
		):
			continue
		if parent and f["fieldname"] == "parent":
			f["over_rows"] = over_rows(parent, doctype)
		for d in linked_fields(read, f["fieldname"], f["options"]):
			if "over_rows" in f and d["can_aggregate"] and not d.get("filter_only"):
				f["over_rows"]["fields"].append(
					{
						"fieldname": f"parent.{d['fieldname']}",
						"label": d["label"],
						"fieldtype": d["fieldtype"],
					}
				)
			if not d["can_group"]:
				continue
			d["fieldname"] = f"{f['fieldname']}.{d['fieldname']}"
			d["label"] = f"{f['label']}: {d['label']}"
			d["via"] = f["fieldname"]
			fields.append(d)
	if not parent:
		fields += list_columns(doctype)
	fields += saved_fields("DocType", doctype, parent)
	add_currencies(doctype, fields, parent)
	out = {
		"source": {"doctype": doctype},
		"fields": fields,
		"often_grouped": [] if parent else often_grouped(doctype, {f["fieldname"] for f in fields}),
		"related": [] if parent else [*links.related_doctypes(doctype), *datasets_pointing_at(doctype)],
		"calculated": calculated_inputs(fields),
	}
	if parent:
		out["source"]["parent_doctype"] = parent
		out["parent_doctypes"] = links.parents_of(doctype)
	return out


def describe_dataset(name: str) -> dict:
	"""A Dataset's declared columns, as a DocType's fields are described, and through each Link
	column the fields of the DocType or the Dataset it reaches, one level, as `column.field`. A
	Dataset the user may not read is not followed. `related` lists the Datasets whose Link columns
	point at this one, as a DocType's related lists. Its rows are not read: describing it runs no
	SQL."""
	fields = []
	key = frappe.get_cached_doc("Dataset", name).key_column
	for c in datasets.declared(name):
		fields.append(_describe(c))
		if key and c.fieldname == key:
			# its filter searches the Dataset's keys, as a Link to the Dataset does (ticket 211)
			fields[-1]["key_of"] = name
		elif c.fieldtype == "Data":
			# its filter lists the values its rows hold, as a Select's (ticket 215)
			fields[-1]["values_of"] = name
		if c.fieldtype != "Link" or not c.options:
			continue
		if c.link_to == "Dataset":
			if not datasets.can_read(c.options):
				fields[-1]["locked"] = True
				continue
			reached = [_describe(t) for t in datasets.declared(c.options)]
			# its saved columns a path reads (R525): as a column of it, not a saved column of this one
			path = datasets.path_saved_columns(c.options)
			reached += [
				{k: v for k, v in f.items() if k not in ("saved_column", "column")}
				for f in saved_fields("Dataset", c.options)
				if f["fieldname"] in path
			]
		else:
			reached = linked_fields(Links(c.options), None, c.options)
		for d in reached:
			if not d["can_group"]:
				continue
			d["fieldname"] = f"{c.fieldname}.{d['fieldname']}"
			d["label"] = f"{c.label}: {d['label']}"
			d["via"] = c.fieldname
			fields.append(d)
	fields += saved_fields("Dataset", name)
	doc = frappe.get_cached_doc("Dataset", name)
	return {
		"source": {"dataset": name},
		"description": doc.description,
		"fields": fields,
		"related": related_datasets(doc),
		"calculated": {},
	}


def dataset_named_field(dataset: str, name: str) -> dict | None:
	"""A column of `dataset` named by its path, `link.column` through Link columns to any depth, as
	`describe_dataset` lists the first level: what a saved item names that the pickers do not list
	(ticket 211: a chart by Account > Partner > Tier, opened again, said its grouping was gone). A
	path into a DocType reads one field of it. None when the path names no column; `can_read` false
	when it passes a Dataset the user may not read."""
	parts = name.split(".")
	labels = []
	current = dataset
	for i, part in enumerate(parts):
		if not datasets.can_read(current):
			return {
				"fieldname": name,
				"label": " \u203a ".join([*labels, part]),
				"fieldtype": "Data",
				"can_read": False,
			}
		column = next((c for c in datasets.declared(current) if c.fieldname == part), None)
		if not column:
			if i and i == len(parts) - 1 and part in datasets.path_saved_columns(current):
				# a linked Dataset's saved column, as `describe_dataset` lists it (R525)
				saved = next((f for f in saved_fields("Dataset", current) if f["fieldname"] == part), None)
				if saved:
					keep = {k: v for k, v in saved.items() if k not in ("saved_column", "column")}
					return {
						**keep,
						"fieldname": name,
						"label": " \u203a ".join([*labels, saved["label"]]),
						"can_read": True,
					}
			return None
		labels.append(column.label)
		rest = parts[i + 1 :]
		if not rest:
			return {
				**_describe(column),
				"fieldname": name,
				"label": " \u203a ".join(labels),
				"can_read": True,
			}
		if column.fieldtype != "Link" or not column.options:
			return None
		if column.link_to == "Dataset":
			current = column.options
			continue
		if len(rest) > 1 or not frappe.db.exists("DocType", column.options):
			return None
		from frappe.analytics.page.insights.api import _named_field

		inner = _named_field(column.options, rest[0])
		return inner and {**inner, "fieldname": name, "label": " \u203a ".join([*labels, inner["label"]])}
	return None


def datasets_pointing_at(doctype: str) -> list[dict]:
	"""The Datasets whose rows point at a record of `doctype` through a Link column, that the user
	may read, after the DocTypes `links.related_doctypes` lists and in their shape: a value of their
	rows on each record is read in DuckDB (L4)."""
	rows = frappe.get_all(
		"Dataset Column",
		filters={"parenttype": "Dataset", "fieldtype": "Link", "options": doctype},
		fields=["parent", "fieldname", "label", "link_to"],
		order_by="parent asc, idx asc",
	)
	return [
		{
			"dataset": r.parent,
			"label": r.parent,
			"link_field": r.fieldname,
			"link_label": r.label or r.fieldname,
			"kind": "link",
		}
		for r in rows
		if (r.link_to or "DocType") == "DocType" and datasets.can_read(r.parent)
	]


def related_datasets(doc) -> list[dict]:
	"""The Datasets whose rows point at the Dataset `doc` through a Link column, that the user may
	read, in the shape of `links.related_doctypes`: one entry per (Dataset, column). None when it
	has no key column to point at."""
	if not doc.key_column:
		return []
	rows = frappe.get_all(
		"Dataset Column",
		filters={"parenttype": "Dataset", "fieldtype": "Link", "link_to": "Dataset", "options": doc.name},
		fields=["parent", "fieldname", "label"],
		order_by="parent asc, idx asc",
	)
	return [
		{
			"dataset": r.parent,
			"label": r.parent,
			"link_field": r.fieldname,
			"link_label": r.label or r.fieldname,
			"kind": "link",
		}
		for r in rows
		if datasets.can_read(r.parent)
	]


def over_rows(parent: str, doctype: str) -> dict:
	"""The document's number fields a child table's rows hold, which the engine does not add up over
	the rows (`Query.check_parent_value`), and why in its words, `{0}` a field's label: for the value
	picker to show them without offering them."""
	return {"words": strip_html(engine.parent_value_words("{0}", parent, doctype)), "fields": []}


def linked_fields(read: Links, path: str | None, target: str) -> list[dict]:
	"""The fields of `target`, the DocType the Link `path` of `read`'s source leads to (or the
	source itself, read as a linked record, when there is no `path`), that the
	user may use there, as the engine answers for `path.field` (`Links.can_read`, which asks the
	framework's own checks for a selected and for a filtered field): one the user may only filter
	by is `filter_only`, as `frappe.get_list` lets a user with select alone filter by every
	permlevel-0 field and return only the search and title fields (critic 7 #2)."""
	if not frappe.has_permission(target, "select"):
		return []
	out = []
	for t in _value_fields(target):
		at = f"{path}.{t['fieldname']}" if path else t["fieldname"]
		if not read.can_read(at, for_filtering=True):
			continue
		d = _describe(t)
		if not read.can_read(at):
			d["filter_only"] = True
		out.append(d)
	return out


def add_currencies(doctype: str, fields: list[dict], parent: str | None) -> None:
	"""Each of the source's own Currency fields with the currencies its rows that the user reads
	hold it in (`currencies`, code and symbol), one query per currency path. None when the user may
	not read the field that says the currency; `says_currency` false when no field says it."""
	meta, parent_meta = frappe.get_meta(doctype), frappe.get_meta(parent) if parent else None
	by_path = {}
	for f in fields:
		if f["fieldtype"] == "Currency" and "." not in f["fieldname"]:
			if path := currency_path(meta, f["fieldname"], parent_meta):
				by_path.setdefault(path, []).append(f)
			else:
				# its options say no currency: a value of it says one with `currency`
				f["says_currency"] = False
	for path, of_path in by_path.items():
		read = Links(doctype, parent)
		head = currency_head(path)
		if not read.can_read(path):
			continue
		heads = read.apply(
			links.select_terms(
				doctype,
				[head_term(read, head)],
				distinct=True,
				ignore_permissions=False,
				parent_doctype=parent,
			)
		)
		heads = [h for h in heads.limit(engine.MAX_ROWS + 1).run(pluck=True) if h]
		if "." in path and heads:
			target = frappe.qb.DocType(read.link_target(head))
			field = path.rsplit(".", 1)[1]
			heads = (
				frappe.qb.from_(target).select(target[field]).distinct().where(target.name.isin(heads))
			).run(pluck=True)
		symbols = currency_symbols({c for c in heads if c})
		for f in of_path:
			f["currencies"] = [{"currency": c, "symbol": symbols[c]} for c in sorted(symbols)]


# the saved charts a source's "often" lists read, newest first
CHARTS_READ = 200


def often_grouped(doctype: str, fieldnames: set[str]) -> list[dict]:
	"""The fields of `doctype` that the user's saved charts on it alone group by, with how many
	charts group by each, most first: Group By's "Often used"."""
	counts = frappe.cache.hget(OFTEN_GROUPED, frappe.session.user, generator=charts_group_by)
	counts = {name: n for name, n in counts.get(doctype, {}).items() if name in fieldnames}
	return [
		{"fieldname": name, "charts": n} for name, n in sorted(counts.items(), key=lambda c: (-c[1], c[0]))
	]


def charts_group_by() -> dict[str, dict[str, int]]:
	"""For each DocType, how many of the user's last saved charts on it alone group by each field."""
	counts = {}
	with locked_listed():
		charts = frappe.get_list(
			"Chart", fields=["spec", "chart_type"], order_by="modified desc", limit=CHARTS_READ
		)
	for chart in charts:
		spec = _parsed(chart.spec, chart.chart_type)
		if not isinstance(spec, Spec) or spec.steps or len(doctypes := spec_doctypes(spec)) != 1:
			continue
		of_doctype = counts.setdefault(doctypes.pop(), {})
		for name in {g.field for g in spec.group_by}:
			of_doctype[name] = of_doctype.get(name, 0) + 1
	return counts


def calculated_inputs(fields: list[dict]) -> dict:
	"""The new columns a source can make, and the fields each kind can read: dates for days
	between and a period, numbers for arithmetic, text for a word of it, fields of one kind for a
	first set, and any field for the conditions of an if. A list's own columns are none of these."""
	own = [f for f in fields if not f.get("each")]
	by_kind = {}
	for f in own:
		by_kind.setdefault(f["kind"], []).append(f["fieldname"])
	return {
		"if": [f["fieldname"] for f in own],
		"days_between": by_kind.get("date", []),
		"first_set": by_kind,
		"arithmetic": by_kind.get("number", []),
		"text": by_kind.get("text", []),
		"period": by_kind.get("date", []),
	}


# a tree's bookkeeping, nothing a reader groups or counts by
TREE_FIELDS = {"lft", "rgt", "old_parent"}


def list_columns(doctype: str) -> list[dict]:
	"""Assigned To and Tags, the framework's list columns of a DocType's records: grouped by each
	member they hold (`each`), never as one value."""
	out = []
	for fieldname, label in EACH_FIELDS.items():
		if frappe.db.has_column(doctype, fieldname):
			d = _describe({"fieldname": fieldname, "label": _(str(label)), "fieldtype": "Data"})
			out.append({**d, "can_group": True, "each": True})
	return out


def _permitted_fields(doctype, standard=True, parent_doctype=None):
	"""A source's own fields the user reads: the source needs read (`links.need_read`)."""
	meta = frappe.get_meta(doctype)
	permitted = set(meta.get_permitted_fieldnames(parenttype=parent_doctype, permission_type="read") or [])
	out = [dict(f) for f in STANDARD_FIELDS] if standard else []
	return out + [f for f in _value_fields(doctype) if f["fieldname"] in permitted]


def _value_fields(doctype) -> list[dict]:
	"""A DocType's fields with a value a reader can name, whoever reads them: a layout field, a
	virtual one (no column) and one Desk keeps out of reports are the form's, and a tree's
	bookkeeping is no one's."""
	return [
		{
			"fieldname": df.fieldname,
			"label": _(df.label or df.fieldname),
			"fieldtype": df.fieldtype,
			"options": df.options,
		}
		for df in frappe.get_meta(doctype).fields
		if df.fieldtype not in no_value_fields
		and df.fieldtype not in table_fields
		and not df.is_virtual
		and not df.report_hide
		and df.fieldname not in TREE_FIELDS
	]


def saved_fields(source_type: str, source: str, parent: str | None = None) -> list[dict]:
	"""The columns saved on a DocType or a Dataset (Analytics Column), as its fields are described,
	with `saved_column`, the document, and `column`, what it does as a spec's own column holds it.
	One the reader may not compute is not offered: it reads a field or a source they may not read."""
	saved = saved_columns.of_source(source_type, source)
	if not saved:
		return []
	derived = {k: c for k, (_n, c) in saved.items()}
	reader = Links(source, parent) if source_type == "DocType" else saved_columns.DatasetFields(source)
	out = []
	for fieldname, (name, c) in saved.items():
		try:
			if source_denied("Analytics Column", name):
				continue
			if source_type == "DocType":
				reader.field_term(fieldname, derived)
			fieldtype = reader.fieldtype_of(fieldname, derived)
		except (frappe.ValidationError, frappe.PermissionError):
			frappe.clear_last_message()
			continue
		f = _describe({"fieldname": fieldname, "label": c.label or fieldname, "fieldtype": fieldtype})
		f |= {"saved_column": name, "column": saved_columns.dump(c)}
		out.append(f)
	return out


def _describe(f: dict) -> dict:
	fieldtype = f.get("fieldtype")
	return {
		"fieldname": f["fieldname"],
		"label": f.get("label") or f["fieldname"],
		"fieldtype": fieldtype,
		"options": f.get("options") if fieldtype in ("Link", "Select", "Dynamic Link") else None,
		**({"link_to": "Dataset"} if fieldtype == "Link" and f.get("link_to") == "Dataset" else {}),
		"can_group": fieldtype in GROUPABLE_TYPES,
		"can_aggregate": fieldtype in NUMERIC_TYPES and f.get("can_aggregate", True),
		"is_date": fieldtype in DATE_TYPES,
		# what a new column reads it as (`calculated.kind_of`): number, text, date or time
		"kind": kind_of(fieldtype),
		# a Link to a tree of groups: a group holds the records under it
		**({"tree": True} if fieldtype == "Link" and holds_groups(f.get("options")) else {}),
	}


def rows_in_each_currency(query: Rows, meta, parent_doctype, derived: dict) -> dict:
	"""`{"in_each_currency": {"filters": [field]}}` when a filter of a DocType's rows compares
	amounts of more than one currency, each row in its own (critic 5 A-2, `engine.in_each_currency`)."""
	if not query.filters:
		return {}
	links_ = Links(query.source.doctype, query.source.parent_doctype)
	read = engine.DocTypeRead(
		doctype=query.source.doctype,
		meta=meta,
		parent_doctype=parent_doctype,
		links=links_,
		terms=engine.doctype_terms(derived, links_),
		derived=derived,
		filters=list(query.filters),
	)
	apart = [
		n
		for n in dict.fromkeys(engine.filter_fields_of(*query.filters))
		if engine.amounts_apart(read, n, derived)
	]
	return {"in_each_currency": {"filters": apart}} if apart else {}


def doctype_rows(query: Rows, start: int, limit: int, with_name: bool = False) -> dict:
	"""A page of a DocType's rows. `with_name`: each row holds its document's name, a column or not,
	so it can open it."""
	from pypika import Order

	doctype = query.source.doctype
	if not frappe.db.exists("DocType", doctype):
		frappe.throw(_("DocType {0} not found").format(doctype), frappe.DoesNotExistError)
	meta = frappe.get_meta(doctype)
	links_ = Links(doctype, query.source.parent_doctype)
	parent_doctype = links_.parent_doctype
	links.need_read(doctype, parent_doctype)
	derived = saved_columns.rows_derived(query)
	terms = engine.doctype_terms(derived, links_)
	columns = list(query.columns) or ["name"]

	fields, out_columns = [], []
	for i, c in enumerate(columns):
		alias = f"_c{i}"
		if is_calculated(derived.get(c)):
			fields.append(terms(c).as_(alias))
			column = links_.derived_column(derived[c], derived)
			column.pop("kind", None)
			out_columns.append(column)
		elif c in derived:
			fields.append(terms(c).as_(alias))
			out_columns.append(
				{
					"name": c,
					"label": derived[c].label or c,
					"fieldtype": links.related_fieldtype(derived[c]),
					"options": None,
					"related": True,
				}
			)
		elif "." in c:
			# a field the user may not read through the path is refused, not left out
			fields.append(terms(c).as_(alias))
			column = links_.column(c)
			out_columns.append(
				{
					"name": c,
					"label": column["path_label"],
					"fieldtype": column["fieldtype"],
					"options": column["options"],
				}
			)
		else:
			if not links_.has(c):
				frappe.throw(_("{0} has no field {1}").format(doctype, c))
			# refused, not left out by the engine as an empty column
			links_.check(c)
			fields.append(f"{c} as {alias}")
			out_columns.append(column_of(meta, c))

	currencies = currency_columns(links_, out_columns, columns, derived)
	fields += [links_.field_term(path, {}).as_(f"_x{j}") for j, path in enumerate(currencies)]
	with_name = with_name and "name" not in columns
	if with_name:
		fields.append(frappe.qb.DocType(doctype).name.as_("_name"))

	for name in engine.filter_fields_of(*query.filters):
		if not links_.can_make(name, derived):
			frappe.throw(_("{0} has no field {1}").format(doctype, frappe.bold(name)))
	plain, conditions = engine.split_derived(list(query.filters), derived, terms)
	if parent_doctype:
		plain.append(["parenttype", "=", parent_doctype])
	# the count joins only what its conditions need, not the page's columns
	count_terms = engine.doctype_terms(derived, links_.fork())
	count_conditions = engine.split_derived(list(query.filters), derived, count_terms)[1]

	def build(select, terms=terms, conditions=conditions):
		q = links.select_terms(
			doctype, select, filters=plain, ignore_permissions=False, parent_doctype=parent_doctype
		)
		q = terms.links.apply(q)
		for condition in conditions:
			q = q.where(condition)
		return q

	# a sort is checked as `frappe.get_list` checks its `order_by`: as a filter. Its terms are made
	# before the query is built, so their joins are applied with the columns' joins
	sorts = []
	for o in query.order_by:
		if o.by in columns:
			term = frappe.qb.Field(f"_c{columns.index(o.by)}")
		elif o.by in derived or links_.has(o.by):
			term = terms(o.by, for_filtering=True)
		else:
			frappe.throw(_("{0} has no field {1}").format(doctype, frappe.bold(o.by)))
		sorts.append((term, Order[o.order]))

	q = build(fields)
	table = frappe.qb.DocType(doctype)
	if sorts:
		for term, order in sorts:
			q = q.orderby(term, order=order)
		direction = sorts[-1][1]
	else:
		# Desk's list order, so a page holds what the list's page holds
		direction = Order.asc if str(meta.sort_order).lower() == "asc" else Order.desc
		q = q.orderby(table[meta.sort_field or "creation"], order=direction)
	# the name breaks ties, so pages neither repeat nor skip a row
	q = q.orderby(table.name, order=direction)
	q = q.limit(limit).offset(start)
	data = q.run(as_dict=True)
	# counted as Desk's list counts, and always past this page, so a reader can page on
	bound = max(COUNT_UPPER_BOUND, start + limit + 1)
	total = capped_count(build(["name"], count_terms, count_conditions), bound)
	return {
		"columns": out_columns,
		"rows": [
			{
				**{c: as_json_value(r.get(f"_c{i}")) for i, c in enumerate(columns)},
				**{path: r.get(f"_x{j}") for j, path in enumerate(currencies)},
				**({"name": r.get("_name")} if with_name else {}),
			}
			for r in data
		],
		"total": total,
		# the count stopped at `total`: there are at least that many rows
		"total_capped": total >= bound,
		"start": start,
		"limit": limit,
		**rows_in_each_currency(query, meta, parent_doctype, derived),
	}


def step_rows(query: Rows, start: int, limit: int, source: StepSource | None = None) -> dict:
	"""A page of a step's rows: of `source` when the request ran the step with its own filters."""
	source = source or engine.load_step(query.source.step, query.steps)
	derived = saved_columns.rows_derived(query)
	dq = StepQuery(source, derived)
	columns = list(query.columns) or list(source.columns)
	for name in engine.filter_fields_of(*query.filters):
		if name not in source.columns and name not in derived and "." not in name:
			frappe.throw(no_column_words(source.label, name))
	# a far source lists an amount's currencies when asked: a shown amount's are said (`currencies`)
	source.ensure_currencies([c for c in columns if c in source.columns])
	out_columns = []
	for c in columns:
		meta = dq.column_meta(c)
		meta.pop("kind", None)
		# each amount in its own currency, and the groups that keep them apart (critic 5 A-2)
		if c in source.columns:
			meta |= {k: v for k, v in source.columns[c].items() if k in CURRENCY_KEYS and v}
		out_columns.append(meta)
	# the column that says an amount's currency is read beside it, shown or not, as `doctype_rows`
	# reads it, so no amount loses its sign
	if refused := source.result.get("refused"):
		# a step refused for adding amounts of several currencies has no rows to show: its refusal and
		# its ways, never an empty page that reads as "nothing matches" (critic 6 #1)
		return {
			"columns": out_columns,
			"rows": [],
			"total": 0,
			"start": start,
			"limit": limit,
			"refused": {**refused, "step": source.name},
			**({"in_each_currency": a} if (a := source.result.get("in_each_currency")) else {}),
		}
	said = [m.get("currency_field") or (m.get("currency_by") or {}).get("field") for m in out_columns]
	extra = [f for f in dict.fromkeys(said) if f and f not in columns and f in source.columns]
	data, total = dq.rows(
		list(query.filters),
		[*columns, *extra],
		start=start,
		limit=limit,
		order_by=[(o.by, o.order) for o in query.order_by],
	)
	# a filter on an amount of several currencies compares each row in its own (critic 5 A-2)
	filtered = [n for n in engine.filter_fields_of(*query.filters) if n in source.columns]
	source.ensure_currencies(filtered)
	apart = [n for n in filtered if engine.step_column_apart(source.columns.get(n))]
	# the step's own filters say it too, whichever step is shown (critic 6 #5)
	apart += [n for n in (source.result.get("in_each_currency") or {}).get("filters", ()) if n not in apart]
	return {
		**({"in_each_currency": {"filters": apart}} if apart else {}),
		"columns": out_columns,
		"rows": [{c: as_json_value(r.get(c)) for c in (*columns, *extra)} for r in data],
		"total": total,
		"start": start,
		"limit": limit,
	}


def condition_in_words(f, doctype=None, parent_doctype: str | None = None) -> str:
	"""A metric's filter as its description says it: the field's label, then `condition_words`. A
	child table's rows are read through `parent_doctype` (default: `links.parent_of`'s)."""
	field, op, value = f
	label, kind, check = field, None, False
	if doctype and field in ("docstatus", PARENT_STATUS):
		label, kind = _("Document Status"), "list"
		if field == PARENT_STATUS:
			# a child row's document's status, said with whose it is, as Explore's panel says it
			label = " \u203a ".join((_(links.parent_of(doctype, parent_doctype)), label))
		words = {0: _("Draft"), 1: _("Submitted"), 2: _("Cancelled")}
		value = (
			[words.get(frappe.utils.cint(v), v) for v in value]
			if isinstance(value, list | tuple)
			else words.get(frappe.utils.cint(value), value)
		)
	elif doctype and frappe.db.exists("DocType", doctype, cache=True):
		meta = frappe.get_meta(doctype)
		label = _(meta.get_label(field))
		if df := meta.get_field(field):
			check = df.fieldtype == "Check"
			# a Check is listed as Yes or No, though its empty value is 0 as a number's is
			if df.fieldtype in ("Select", "Check", "Link"):
				kind = "list"
			elif df.fieldtype in DATE_TYPES:
				kind = "date"
			elif df.fieldtype in NUMERIC_TYPES:
				kind = "number"
			else:
				kind = "text"
	return condition_words(label, [field, op, value], kind, check)


def ago_words(value: dict, op: str = "<=") -> str:
	"""`periods.js` `ago_words`: "At least 30 days ago", or more than, less than or at most, as the
	filter compares."""
	n, unit = value.get("ago"), value.get("unit")
	one, many = {
		"day": (_("1 day"), _("{0} days")),
		"week": (_("1 week"), _("{0} weeks")),
		"month": (_("1 month"), _("{0} months")),
		"year": (_("1 year"), _("{0} years")),
	}.get(unit, ("{0}", "{0}"))
	span = one.format(n) if n == 1 else many.format(n)
	return {
		"<": _("More than {0} ago"),
		">": _("Less than {0} ago"),
		">=": _("At most {0} ago"),
	}.get(op, _("At least {0} ago")).format(span)


def condition_words(
	label: str, f, kind: str | None = None, check: bool = False, each_currency: bool = False
) -> str:
	"""A condition in the words every screen says it (`conditions.js` `condition_said`; the cases
	in `builder_shell/conditions.cases.json` hold both to one sentence, critic 5 A-4): "Status is
	Unpaid, Overdue", "Grand Total more than 3,00,000", "Is Return is Yes", "Created On This
	month". `kind` is how the field is matched (list, number, text, date), else read from the value;
	`check`: a Check's 1 and 0 read Yes and No; `each_currency`: an amount of several currencies,
	compared in each row's own (a result's `in_each_currency`, critic 5 A-2)."""
	if each_currency:
		return _("{0} in each currency").format(condition_words(label, f, kind, check))
	_field, op, value = f
	if isinstance(value, RelativeDate):
		op, value = value.op, value.said()
	op = str(op).lower()
	if isinstance(value, dict) and "ago" in value:
		words = ago_words(value, op)
		return f"{label} {words[:1].lower()}{words[1:]}"
	one = value[0] if isinstance(value, list | tuple) and value else value
	if kind is None:
		if op == "timespan" or (isinstance(one, str) and re.match(r"\d{4}-\d{2}-\d{2}", one)):
			kind = "date"
		elif op in ("like", "not like"):
			kind = "text"
		elif op == "is":
			kind = "list"
		elif (isinstance(one, int | float) and not isinstance(one, bool) and op not in ("in", "not in")) or (
			op in (">", ">=", "<", "<=", "between") and re.fullmatch(r"-?\d+(\.\d+)?", str(one))
		):
			kind = "number"
		else:
			kind = "list"
	if kind == "number" and op in ("in", "not in"):
		kind = "list"

	def said(v):
		if v in (None, ""):
			return _("not set")
		if check and str(v) in ("0", "1"):
			return _("Yes") if str(v) == "1" else _("No")
		if kind == "date" and isinstance(v, str) and re.match(r"\d{4}-\d{2}-\d{2}", v):
			return frappe.utils.formatdate(v)
		if kind == "number":
			try:
				n = float(v)
			except (TypeError, ValueError):
				return str(v)
			return frappe.utils.fmt_money(n, precision=0 if n.is_integer() else None)
		return _(str(v))

	if op == "is":
		text = _("is set") if str(value).lower() == "set" else _("is not set")
		return f"{label} {text}"
	if op in ("like", "not like"):
		word = _("contains {0}") if op == "like" else _("does not contain {0}")
		return f"{label} " + word.format(str(value or "").strip("%"))
	if kind == "date":
		if op == "timespan":
			words = str(value or "")
			return f"{label} " + _(words[:1].upper() + words[1:])
		if op == "between" and isinstance(value, list | tuple) and len(value) == 2:
			return f"{label} " + _("{0} to {1}").format(said(value[0]), said(value[1]))
		word = {
			"=": _("on {0}"),
			"!=": _("not on {0}"),
			">": _("After {0}"),
			">=": _("From {0}"),
			"<": _("Before {0}"),
			"<=": _("Up to {0}"),
		}.get(op, op + " {0}")
		return f"{label} " + word.format(said(value))
	if kind == "number" and value in (None, "") and op in ("=", "!="):
		return f"{label} " + (_("is not set") if op == "=" else _("is set"))
	if kind == "number":
		if op == "between" and isinstance(value, list | tuple) and len(value) == 2:
			return f"{label} " + _("{0} to {1}").format(said(value[0]), said(value[1]))
		word = {
			"=": _("equals"),
			"!=": _("is not"),
			">": _("more than"),
			">=": _("at least"),
			"<": _("less than"),
			"<=": _("at most"),
		}.get(op, op)
		return f"{label} {word} {said(value)}"
	# a list (or a text matched whole): "is", the values, "not" before them
	values = list(value) if isinstance(value, list | tuple) else [value]
	if op == DESCENDANTS:
		# a group takes in what is under it, as the bar's value does: said by its name (critic 7 #15)
		return f"{label} " + _("is") + " " + ", ".join(said(v) for v in values)
	if len(values) == 1 and values[0] in (None, "") and op in ("=", "!="):
		return f"{label} " + (_("is not set") if op == "=" else _("is set"))
	named = [said(v) for v in values if v not in (None, "")]
	# an empty value among others reads as a person says it: "Open, Replied or empty"
	if len(named) < len(values):
		shown = _("{0} or empty").format(", ".join(named)) if named else _("empty")
	else:
		shown = ", ".join(named)
	if op in ("!=", "not in"):
		shown = _("not {0}").format(shown)
	return f"{label} " + _("is") + f" {shown}"


def _parsed(text, chart_type: str) -> Spec | Rows | None:
	"""A stored Chart's spec, or None when it is not one this version reads (shown as nothing, not
	an error, on pages that list many)."""
	try:
		return parse_stored(text, chart_type)
	except frappe.ValidationError:
		frappe.clear_last_message()
		return None
