# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The whitelisted API of Insights: the only module of `frappe.analytics` a request reaches.

Each method checks that Insights is on first. Reads are `@frappe.read_only()`. A query's spec, a
rows query and a source are the JSON of `frappe.analytics.spec`, parsed there. Charts, Metrics and
Dashboards are written through the standard document API (`frappe.client`), whose `validate`
checks them; `Dashboard.add_chart` adds a chart to a dashboard.
"""

import itertools
import re
from dataclasses import replace

import frappe
from frappe import _, _lt
from frappe.analytics import OFTEN_GROUPED, check_enabled, datasets, engine, links
from frappe.analytics import rows as point_rows
from frappe.analytics.calculated import kind_of
from frappe.analytics.currency import currency_columns, currency_head, currency_symbols, head_term
from frappe.analytics.engine import COUNT_UPPER_BOUND, RunOptions, capped_count, spec_doctypes
from frappe.analytics.links import Links
from frappe.analytics.periods import period_last, range_bounds, range_filters
from frappe.analytics.rows import readable_formula
from frappe.analytics.spec import (
	ANY_TIME,
	EACH_FIELDS,
	AggregateMetric,
	AllOf,
	AnyOf,
	Arithmetic,
	DateRange,
	Filter,
	FormulaMetric,
	Rows,
	SavedMetric,
	Source,
	Spec,
	SpecError,
	dump,
	dump_period,
	dump_rows,
	dump_stored_metric,
	filter_fields,
	key_of,
	leaves,
	loads,
	loads_options,
	parse,
	parse_dashboard_filters,
	parse_filters,
	parse_interval,
	parse_options,
	parse_period,
	parse_range,
	parse_rows,
	parse_source,
	parse_steps,
	parse_stored,
	refuse,
	steps_read,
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
	like_text,
	search_likes,
)
from frappe.analytics.usage import dataset_users, metric_users
from frappe.analytics.user_permissions import limited_by, restricting_doctype, say_not_permitted
from frappe.core.doctype.user_permission.user_permission import get_user_permissions
from frappe.model import no_value_fields, table_fields
from frappe.permissions import get_doctypes_with_read, validate_desk_user
from frappe.rate_limiter import rate_limit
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
# a search answers at most this many metrics
SEARCH_LIMIT = 100


def run_options(
	filters=None, time_range=None, compare_to_date=False, interval=None, record_filters=(), number=False
) -> RunOptions:
	"""What a request adds to a spec: a dashboard's filter values (`{fieldname: value}` or a list
	of `[field, operator, value]`), its time range (a range of the spec, or `"any"`), the Number
	card's comparison, and the dashboard's interval."""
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
) -> dict:
	"""A spec's result, as the session user. `interval` replaces the spec's, where it has one.
	`number`: drawn as a Number card, a value with no currency is one figure (`RunOptions.number`).
	`totals`: with a Table's total row, the spec run without its groups (`engine.totals`).
	`draft_filters`: a dashboard's filters as Edit holds them, for a card not saved yet.
	`apart`: a number refused for adding amounts of several currencies is read apart (`read_apart`)."""
	check_enabled()
	parsed = parse(spec)
	record_filters = ()
	if draft_filters is not None:
		entries = draft_entries(draft_filters, doctypes=spec_doctypes(parsed))
		filters, record_filters = split_filters(entries, None, loads(filters))
	options = run_options(
		filters, time_range, compare_to_date, interval=interval, record_filters=record_filters, number=number
	)
	result = engine.run(parsed, options)
	if frappe.utils.cint(apart):
		parsed, result = read_apart(parsed, result, options)
	result = with_why_empty(result, parsed, options)
	if frappe.utils.cint(totals):
		# asked, always answered: an ungrouped result's one row is its own total
		result["totals"] = (
			engine.totals(parsed, options, result["columns"]) if parsed.group_by or parsed.interval else {}
		)
	return with_dataset_reads(result)


def with_dataset_reads(result: dict) -> dict:
	"""A result read from a Dataset says so: its rows were read from its query now, in so long."""
	if reads := datasets.reads_in_request():
		result["dataset_reads"] = reads
	return result


@frappe.whitelist()
@frappe.read_only()
def get_point_rows(
	spec: str | dict,
	metric: str | None = None,
	point: str | dict | None = None,
	start: int = 0,
	limit: int = 50,
	filters: str | dict | list | None = None,
	time_range: str | dict | None = None,
	interval: str | None = None,
	dashboard: str | None = None,
	chart: str | None = None,
	record_filters: str | list | None = None,
) -> dict:
	"""The rows behind a point of a chart (see `frappe.analytics.rows`). `metric` is a key. A card's
	`record_filters` (its `run`'s) reach each source as on the card, by the map of `dashboard`."""
	check_enabled()
	records = ()
	if dashboard and chart and record_filters:
		_plain, records = filters_for_chart(dashboard, chart, loads(record_filters))
	return point_rows.rows(
		parse(spec),
		loads(point),
		metric,
		start=start,
		limit=limit,
		options=run_options(filters, time_range, interval=interval, record_filters=records),
	)


# charts


@frappe.whitelist()
@frappe.read_only()
def get_chart(name: str) -> dict:
	"""A saved Chart as Explore opens it, without its result."""
	check_enabled()
	doc = frappe.read_doc("Chart", name)
	out = {**chart_of(doc), "can_write": frappe.has_permission("Chart", "write", doc)}
	spec, refused = read_chart(doc)
	if refused:
		out["locked"] = refused
	elif denied := chart_access(spec):
		out["locked"] = _locked_message(denied)
	return out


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
	holds them, are read in place of the saved ones."""
	check_enabled()
	filters = loads(filters)
	record_filters = ()
	if draft_filters is not None:
		filters, record_filters = split_filters(draft_entries(draft_filters, [chart]), chart, filters)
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
	if not start:
		with_why_empty(result, spec, options)
	out["chart"]["filter_fields"] = filter_fields_of(spec)
	if record_filters:
		out["run"]["record_as_filters"] = record_as_filters(
			spec, record_filters, result.get("skipped_filters", ())
		)
	return {**out, "result": result}


def filter_fields_of(spec: Spec | Rows) -> dict[str, dict]:
	"""The label and type of each field the spec's own filters name, for a card to say them as the
	panel does ("Is Return is Yes", critic 5 A-4). Only for a spec over one DocType."""
	doctypes = spec_doctypes(spec)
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


SAVED_AS_READ = ("Chart", "Dashboard", "Metric")


@frappe.whitelist(methods=["POST"])
def save_as_read(doctype: str, name: str, values: str | dict, modified: str | None = None) -> dict:
	"""Save `values` over a Chart, Dashboard or Metric that the screen read at `modified`. A document
	changed since is not overwritten: the save raises `frappe.TimestampMismatchError`, as a form's
	does, and so does one sent without `modified`. Only the DocType's own fields are set. Returns
	the saved document, with its new `modified` for the next save."""
	check_enabled()
	title = _("Not saved")
	if doctype not in SAVED_AS_READ:
		frappe.throw(_("{0} is not saved from the Insights page").format(_(doctype)), title=title)
	values = loads(values)
	if not isinstance(values, dict):
		frappe.throw(_("The values to save must be a JSON object"), title=title)
	# saved, not read: `save` checks write, and a doc read for reading cannot be saved
	doc = frappe.get_doc(doctype, name)
	fields = {k: v for k, v in values.items() if doc.meta.has_field(k)}
	for table in doc.meta.get_table_fields():
		if table.fieldname in fields:
			fields[table.fieldname] = _own_rows(doc, table, fields[table.fieldname] or [])
	doc.update(fields)
	doc.modified = modified
	doc.save()
	return doc.copy_with_fieldlevel_read_permissions().as_dict()


def _own_rows(doc, table, rows: list) -> list[dict]:
	"""A child table's rows as sent, with only the row's own fields; a row keeps its `name` only when
	it is one of this document's, so no other document's row is moved here."""
	meta = frappe.get_meta(table.options)
	ours = {row.name for row in doc.get(table.fieldname)}
	return [
		{k: v for k, v in row.items() if meta.has_field(k) or (k == "name" and v in ours)} for row in rows
	]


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
		derived = {**query.related_by_key(), **query.calculated_by_key()}

		def has_field(name):
			return links_.can_make(name, derived)

		def field_of(name):
			return frappe.get_meta(source).get_field(name) if "." not in name else None
	else:
		name, steps = query.source.step, query.steps
		columns = engine.load_step(name, steps, options.record_filters).columns
		related = query.related_by_key()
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
		say_not_permitted(not_permitted, None, f, restricting_doctype(field_of(f[0])), source)
	if source:
		filters += engine.record_filters_for(
			None, options.record_filters, source, has_field, field_of, skipped, not_permitted
		)
	else:
		step = engine.load_step(name, steps, options.record_filters, pushed)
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
	elif limits := limited_by(spec_doctypes(query)):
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


def _denied_sources(spec: Spec | Rows, within: tuple = ()) -> list[str]:
	"""The DocTypes behind the spec's metrics, through formulas and earlier steps, or behind a rows
	query's source, that the user cannot read. `within` holds the steps being visited."""
	related = _denied_related(spec.related)
	if isinstance(spec, Rows):
		if spec.source.dataset:
			denied = [] if datasets.can_read(spec.source.dataset) else [dataset_words(spec.source.dataset)]
			return list(dict.fromkeys(denied + related))
		if spec.source.step:
			step = AggregateMetric("rows", "rows", "count", step=spec.source.step)
			return list(dict.fromkeys(_denied_sources(Spec(metrics=(step,), steps=spec.steps)) + related))
		if links.can_read(spec.source.doctype, spec.source.parent_doctype):
			return related
		return list(dict.fromkeys([spec.source.doctype, *related]))
	denied = related

	def visit(m, depth=0):
		if depth > MAX_FORMULA_DEPTH:
			return
		if isinstance(m, SavedMetric):
			try:
				m = engine.load_metric(m.metric)
			except frappe.PermissionError:
				frappe.clear_last_message()
				denied.append(m.metric)
				return
		if isinstance(m, FormulaMetric):
			for p in m.parts:
				visit(p, depth + 1)
		elif m.dataset:
			if not datasets.can_read(m.dataset):
				denied.append(dataset_words(m.dataset))
		elif m.step:
			if m.step not in within and m.step in spec.steps:
				inner = Spec(**{**_fields(spec.steps[m.step]), "steps": spec.steps})
				denied.extend(_denied_sources(inner, (*within, m.step)))
		elif m.doctype and not links.can_read(m.doctype, m.parent_doctype):
			denied.append(m.doctype)

	for m in spec.metrics:
		visit(m)
	return list(dict.fromkeys(d for d in denied if d))


def dataset_words(name: str) -> str:
	"""A Dataset as a lock names what the user cannot read: "You cannot read Dataset Online Orders"."""
	return _("Dataset {0}").format(name)


def _denied_related(related) -> list[str]:
	"""The DocTypes whose rows a spec's related values add up that the user cannot read. A child
	table's rows of their own parent (`link_field` "parent") are the source's, asked with it."""
	denied = []
	for r in related:
		if r.link_field == links.PARENT or not frappe.db.exists("DocType", r.doctype, cache=True):
			continue
		parent = links.parent_of(r.doctype, r.parent_doctype) if frappe.get_meta(r.doctype).istable else None
		if not links.can_read(r.doctype, parent):
			denied.append(r.doctype)
	return denied


def _fields(spec: Spec) -> dict:
	return {f: getattr(spec, f) for f in spec.__dataclass_fields__}


def _locked_message(denied: list[str]) -> str:
	"""What a chart, a metric or a dashboard is refused for: one sentence for each (critic 6 #9)."""
	return _("You cannot read {0}").format(", ".join(_(d) for d in denied))


# dashboards


@frappe.whitelist()
@frappe.read_only()
def get_dashboard(name: str) -> dict:
	check_enabled()
	doc = frappe.read_doc("Dashboard", name)
	items = []
	denied_everywhere = []
	charts = locked = refused = 0
	for item in doc.get("items") or []:
		row = {
			"name": item.name,
			"item_type": item.item_type,
			"width": item.width,
			"text": item.text,
			"chart": item.chart,
			"idx": item.idx,
		}
		if item.item_type == "Chart" and item.chart:
			charts += 1
			if frappe.has_permission("Chart", "read", item.chart):
				chart = frappe.get_cached_doc("Chart", item.chart)
				row["chart_doc"] = chart_of(chart)
				spec, why = read_chart(chart)
				denied = chart_access(spec) if spec else []
			else:
				why, denied = None, [_("the chart {0}").format(item.chart)]
			if why or denied:
				# the same rule as home's counts, computed here, not learnt from a failed request
				locked += 1
				refused += bool(why)
				row["locked"] = why or _locked_message(denied)
				denied_everywhere += denied
		items.append(row)
	out = {
		"name": doc.name,
		"dashboard_name": doc.dashboard_name,
		"filters": _filters_for_user(parse_dashboard_filters(doc.get("filters_json"))),
		# the interval the bar's "Show by" starts on; none shows no "Show by"
		"time_interval": (doc.get("time_interval") or "").lower() or None,
		# the period the bar opens on (a spec range, "any" or none); the address overrides it for one visit
		"time_range": dump_period(parse_period(doc.get("time_range"))),
		"items": items,
		"can_write": frappe.has_permission("Dashboard", "write", doc),
		"can_delete": frappe.has_permission("Dashboard", "delete", doc),
		# who made it: one who may change another's dashboard is told whose it is (std 8)
		"owner": doc.owner,
		"owner_name": frappe.utils.get_fullname(doc.owner),
		# what Edit's Save sends back (`save_as_read`)
		"modified": str(doc.modified),
		"charts": charts,
		"usable": charts - locked,
	}
	# the dashboard's own lock names what to ask for, which a chart this version cannot read is not
	if charts and locked == charts and not refused:
		out["locked"] = _locked_message(list(dict.fromkeys(denied_everywhere)))
	if not items and (desk := desk_widgets([doc.name]).get(doc.name)):
		# Desk's own view draws it (critic 5 #11); when nothing on it opens for the user, the page
		# refuses it as it refuses any other, not by Desk's page (critic 6 #9)
		out["desk_view"] = True
		if not desk[1]:
			out["locked"] = _locked_message(_desk_denied(doc) or [_("anything on this dashboard")])
	return out


def _desk_denied(doc) -> list[str]:
	"""The DocTypes of a Desk dashboard's charts and number cards that the user may not read; a
	chart of a report reads its report's DocType."""
	doctypes = []
	for row in doc.get("charts") or []:
		chart = frappe.db.get_value(
			"Dashboard Chart", row.chart, ["document_type", "chart_type", "report_name"], as_dict=True
		)
		if chart and chart.chart_type == "Report" and chart.report_name:
			doctypes.append(frappe.db.get_value("Report", chart.report_name, "ref_doctype"))
		elif chart:
			doctypes.append(chart.document_type)
	doctypes += [
		frappe.db.get_value("Number Card", row.card, "document_type") for row in doc.get("cards") or []
	]
	return sorted({d for d in doctypes if d and not frappe.has_permission(d, "read")})


@frappe.whitelist()
@frappe.read_only()
def get_dashboards() -> dict:
	"""The dashboards the user may add a chart to, and whether they may make one. One drawn by Desk's
	own view (`desk_widgets`) is not one: Insights cannot draw it (critic 6 #10); nor is one whose
	page refuses the user, which offers no Edit either (critic 7 #3, #4)."""
	check_enabled()
	names = [
		d.name
		for d in frappe.get_list("Dashboard", fields=["name"], order_by="modified desc", limit=100)
		if frappe.has_permission("Dashboard", "write", d.name)
	]
	counts = _chart_counts(names, _spec_checker())
	names = [
		n for n in names if not ((c := counts.get(n)) and (not c["new"] or (c["charts"] and not c["opens"])))
	]
	return {"dashboards": names, "can_create": frappe.has_permission("Dashboard", "create")}


# what a dashboard filter keeps; anything else is the editor's own state. `applies_to` names the
# dashboard's charts the filter reaches; without it, it reaches every chart whose source has the field.
# `match: "record"` filters each chart on the record its rows link to, by the field `fields` names
# for its DocType (`Dashboard.validate` resolves them); without it, on the field named `fieldname`.
FILTER_KEYS = (
	*("label", "fieldname", "fieldtype", "options", "default", "note", "applies_to"),
	*("match", "fields"),
)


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
	doc = frappe.read_doc("Dashboard", dashboard)
	return split_filters(clean_filters(parse_dashboard_filters(doc.get("filters_json"))), chart, filters)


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
	entries: list[dict], chart: str | None, filters: dict | list | None
) -> tuple[dict | list | None, tuple[engine.RecordFilter, ...]]:
	"""`filters_for_chart` on a dashboard's filters `entries`. A card not saved yet (no `chart`)
	takes every filter until Save."""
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
		target = by_field.get(field, {}).get("options")
		if op in ("=", "in") and by_field.get(field, {}).get("fieldtype") == "Link" and holds_groups(target):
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


def _linking_field(doctype: str, target: str) -> str | None:
	"""The one field of `doctype` that holds a record of `target`, or None when it has none or two."""
	if doctype == target:
		return "name"
	found = [df.fieldname for df in frappe.get_meta(doctype).get_link_fields() if df.options == target]
	return found[0] if len(found) == 1 else None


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


def _filters_for_user(filters: list) -> list[dict]:
	"""The dashboard's filters with each Link default the user may use, and a filter's note (such
	as a note on what the filter changes) only for users who can pick more than one value of it."""
	permissions = get_user_permissions(frappe.session.user)
	out = []
	for f in _defaults_for_user(clean_filters(filters)):
		if f.get("note") and f.get("fieldtype") == "Link" and f.get("options"):
			allowed = [e for e in permissions.get(f["options"]) or [] if not e.get("applicable_for")]
			if len(allowed) == 1:
				f.pop("note")
		out.append(f)
	return out


def _defaults_for_user(filters: list[dict]) -> list[dict]:
	"""A Link filter's default that the user's User Permissions forbid becomes the value they are
	allowed (their default one, or the only one), else no value. Without this a user restricted to
	Harbor Supply opens a dashboard set to Kaveri Traders and reads zeros."""
	permissions = get_user_permissions(frappe.session.user)
	if not permissions:
		return filters
	out = []
	for f in filters:
		f = dict(f)
		doctype = f.get("options") if f.get("fieldtype") == "Link" else None
		entries = [e for e in permissions.get(doctype) or [] if not e.get("applicable_for")]
		allowed = [e.get("doc") for e in entries]
		default = f.get("default")
		if isinstance(default, list) and allowed:
			# several values: the ones the user may use, else as for one value
			kept = [v for v in default if v in allowed]
			default = kept if len(kept) > 1 else kept[0] if kept else default[0]
			f["default"] = default
		if isinstance(default, str) and default and allowed and default not in allowed:
			preferred = [e.get("doc") for e in entries if e.get("is_default")]
			f["default"] = preferred[0] if preferred else allowed[0] if len(allowed) == 1 else ""
		out.append(f)
	return out


@frappe.whitelist()
@frappe.read_only()
def get_dashboard_filter_fields(charts: str | list, specs: str | list | None = None) -> list[dict]:
	"""Fields a dashboard filter can use: the Link, Select and Date fields of the DocTypes the given
	charts' metrics read, by label, each with how many of the charts take it. The ones every chart
	takes come first. `specs` are cards not saved yet, counted as charts: a filter is added in the
	same Edit as its first card. A Link to one of Desk's setup records that no card groups or
	filters by is marked `setup`, and so is a Select Desk keeps for itself (`_desk_own_option`):
	+ Filter offers them to a search only."""
	check_enabled()
	fields = {}
	described = {}
	parsed = []
	for chart in loads(charts) or []:
		if frappe.has_permission("Chart", "read", chart):
			parsed.append(_parsed(*frappe.db.get_value("Chart", chart, ["spec", "chart_type"])))
	for spec in loads(specs) or []:
		try:
			parsed.append(parse(spec))
		except frappe.ValidationError:
			frappe.clear_last_message()
	used = {name for spec in parsed if spec for name in _grouped_or_filtered(spec)}
	for spec in parsed:
		if not spec:
			continue
		seen = set()
		for doctype in spec_doctypes(spec):
			if doctype not in described:
				try:
					described[doctype] = describe(parse_source({"doctype": doctype}), {})["fields"]
				except (frappe.PermissionError, frappe.DoesNotExistError, frappe.ValidationError):
					frappe.clear_last_message()
					described[doctype] = []
			for f in described[doctype]:
				if f.get("via") or f["fieldname"] in ("name", "owner"):
					continue
				if f["fieldtype"] not in ("Link", "Select", "Date") or f["fieldname"] in seen:
					continue
				seen.add(f["fieldname"])
				entry = fields.setdefault(
					f["fieldname"],
					{
						"fieldname": f["fieldname"],
						"label": f["label"],
						"fieldtype": f["fieldtype"],
						"options": f.get("options"),
						"charts": 0,
					},
				)
				if (
					f["fieldtype"] == "Link"
					and f["fieldname"] not in used
					and is_setup_record(f.get("options"))
				):
					entry["setup"] = True
				if f["fieldtype"] == "Select":
					entry["setup"] = entry.get("setup", True) and _desk_own_option(
						doctype, f["fieldname"], used
					)
				entry["charts"] += 1
	# a Select without options has nothing to pick from
	usable = [f for f in fields.values() if f["fieldtype"] != "Select" or f.get("options")]
	return sorted(usable, key=lambda f: (-f["charts"], f["label"]))


def is_setup_record(doctype: str | None) -> bool:
	"""Whether a DocType's records are Desk's setup (Letter Head, Language, Coupon Code, Auto
	Repeat), not a party, a place, an item or a person: it is not a tree (Territory, Warehouse,
	Sales Person), has no image (Customer, Item, User, Contact) and no address block (Supplier,
	Sales Partner). A guess from the DocType's form, so such a record is still found by a search."""
	if not doctype or not frappe.db.exists("DocType", doctype, cache=True):
		return False
	meta = frappe.get_meta(doctype)
	return not (meta.is_tree or meta.image_field or meta.has_field("address_html"))


def _desk_own_option(doctype: str, fieldname: str, used: set[str]) -> bool:
	"""Whether a Select of `doctype` is one Desk keeps for itself or that nobody filters by, when no
	card groups or filters by it: the naming Series, or one in neither the list view nor the
	standard filters (Is Opening Entry, Apply Additional Discount On; critic 6 #26)."""
	if fieldname in used:
		return False
	if fieldname == "naming_series":
		return True
	df = frappe.get_meta(doctype).get_field(fieldname)
	return not (df and (df.in_list_view or df.in_standard_filter))


def _grouped_or_filtered(spec) -> set[str]:
	"""The fields a card's spec, its steps included, groups or filters by: the first link of a path."""
	out = set()

	def filters(items):
		for f in items:
			if isinstance(f, Filter):
				out.add(f.field)
			else:
				filters(getattr(f, "items", ()))

	for s in (spec, *spec.steps.values()):
		out.update(g.field for g in getattr(s, "group_by", ()))
		filters(s.filters)
	return {name.split(".")[0] for name in out}


# sources


@frappe.whitelist()
@frappe.read_only()
def get_sources() -> dict:
	"""What Explore can open: the DocTypes the user may read, the ones they visit most first, and
	the certified Metrics they can compute, which its first landing offers beside them."""
	check_enabled()
	# a Data Source is a connection, not data: its Datasets are what is read
	readable = set(get_doctypes_with_read()) - {"Data Source"}
	rows = frappe.get_all(
		"DocType",
		filters={"name": ["in", list(readable)], "istable": 0, "issingle": 0, "is_virtual": 0},
		fields=["name", "module", "description"],
	)
	used = visits(frappe.session.user)
	reports = _report_names()
	doctypes = []
	for r in rows:
		d = {"name": r.name, "label": _(r.name), "module": r.module, "visits": used.get(r.name, 0)}
		# the words a search finds it by beside its name (critic 5 C-9: "bill", "general ledger")
		if r.description:
			d["description"] = _first_sentence(_(r.description))
		if r.name in reports:
			d["reports"] = reports[r.name]
		doctypes.append(d)
	doctypes.sort(key=lambda d: (-d["visits"], d["label"]))
	worked_with = _worked_with(certified_by_use(_uses()), limit=None)
	return {
		"doctypes": doctypes,
		# home's Explore tiles, which the lists of DocTypes show first as "Often explored"
		"often": worked_with[:DOCTYPES_SHOWN],
		# every DocType the user works with, most first: a search offers these first
		"used": worked_with,
		"metrics": [
			{"name": m.name, "label": m.metric_name or m.name, "document_type": m.doctype, "certified": 1}
			for m in search_metrics(None)
			# Explore opens a metric on its one DocType: a formula over several has none
			if m.certified and m.doctype
		],
		"fiscal_year": bool(frappe.get_hooks("analytics_fiscal_year")),
		# the Datasets the user may read, a source beside the DocTypes
		"datasets": [
			{"name": d.name, "label": d.name, "description": d.description} for d in datasets.readable()
		],
	}


def _report_names() -> dict[str, list[str]]:
	"""The standard reports' names by the DocType each reports on: other names a DocType is known by
	("General Ledger" for GL Entry), which a search finds it by (critic 5 C-9)."""
	out = {}
	for r in frappe.get_all(
		"Report",
		filters={"disabled": 0, "is_standard": "Yes"},
		fields=["name", "ref_doctype"],
		order_by="name asc",
	):
		names = out.setdefault(r.ref_doctype, [])
		names += {r.name, _(r.name)} - set(names)
	return out


def _first_sentence(text: str) -> str:
	"""A description's first sentence, what it says the DocType is: "A bill from a supplier for what
	you bought." The rest explains how it works, which a search should not find it by."""
	text = strip_html(text).strip()
	return text.split(". ", 1)[0][:160]


def visits(user: str) -> dict:
	"""How often the user opened each DocType's list or forms, from Desk's route history."""
	counts = {}
	for route in frappe.get_all(
		"Route History", filters={"user": user}, pluck="route", order_by="creation desc", limit=2000
	):
		parts = (route or "").split("/")
		if len(parts) > 1 and parts[0] in ("List", "Form", "Report"):
			counts[parts[1]] = counts.get(parts[1], 0) + 1
	return counts


@frappe.whitelist()
@frappe.read_only()
def describe_source(source: str | dict, steps: str | dict | None = None) -> dict:
	"""The fields of a DocType, or the columns of an earlier step, the user can use: as a group,
	an aggregate's argument and a date field. A DocType's Link fields add their target's fields, one
	level, as `link_field.target_field`. `related` lists the DocTypes whose records point at this
	one. A child DocType is read through `parent_doctype` (default: its first parent by name) and
	links to it as `parent`."""
	check_enabled()
	return describe(parse_source(loads(source)), parse_steps(steps) if steps else {})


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
	add_currencies(doctype, fields, parent)
	out = {
		"source": {"doctype": doctype},
		"fields": fields,
		"often_grouped": [] if parent else often_grouped(doctype, {f["fieldname"] for f in fields}),
		"related": [] if parent else links.related_doctypes(doctype),
		"calculated": calculated_inputs(fields),
	}
	if parent:
		out["source"]["parent_doctype"] = parent
		out["parent_doctypes"] = links.parents_of(doctype)
	return out


@frappe.whitelist()
@frappe.read_only()
def get_dataset(name: str) -> dict:
	"""A Dataset as its page shows it. A System Manager gets the document, its SQL included, and the
	DocTypes its query reads; a reader with the role only its name, description and columns."""
	check_enabled()
	datasets.need_read(name)
	doc = frappe.get_cached_doc("Dataset", name)
	out = {
		"name": doc.name,
		"description": doc.description,
		"columns": datasets.declared(name),
		"modified": doc.modified,
		# its source's title only: never its host, the table or the SQL
		"data_source": doc.data_source,
		"can_write": "System Manager" in frappe.get_roles(),
	}
	if out["can_write"]:
		out["doc"] = frappe.get_doc("Dataset", name).as_dict()
		# another database's tables are no DocType's
		out["reads"] = [] if doc.data_source else datasets.doctypes_read(doc.query)
	return out


@frappe.whitelist()
@frappe.read_only()
def get_datasets() -> list[dict]:
	"""The Datasets the user may read, for their list: a writer also sees what each reads and who."""
	check_enabled()
	writer = "System Manager" in frappe.get_roles()
	names = [d.name for d in datasets.readable()]
	if not names:
		return []
	rows = frappe.get_all(
		"Dataset",
		filters={"name": ["in", names]},
		fields=["name", "description", "query", "data_source", "modified", "modified_by"],
	)
	roles = {}
	if writer:
		for r in frappe.get_all(
			"Has Role", filters={"parenttype": "Dataset", "parent": ["in", names]}, fields=["parent", "role"]
		):
			roles.setdefault(r.parent, []).append(r.role)
	out = []
	for r in rows:
		d = {
			"name": r.name,
			"description": r.description,
			"modified": r.modified,
			"modified_by": r.modified_by,
			"modified_by_name": frappe.utils.get_fullname(r.modified_by),
			"data_source": r.data_source,
		}
		if writer:
			d["reads"] = [] if r.data_source else datasets.doctypes_read(r.query)
			d["roles"] = sorted(roles.get(r.name, []))
		out.append(d)
	return out


@frappe.whitelist()
@frappe.read_only()
def get_reader_roles() -> list[dict]:
	"""The roles a Dataset's writer may add as its readers, each with how many enabled users hold it:
	the roles Desk users are given, not the automatic ones."""
	check_enabled()
	datasets.only_writers()
	users = frappe.qb.DocType("User")
	has_role = frappe.qb.DocType("Has Role")
	counts = dict(
		frappe.qb.from_(has_role)
		.join(users)
		.on(users.name == has_role.parent)
		.where((has_role.parenttype == "User") & (users.enabled == 1) & (users.user_type == "System User"))
		.groupby(has_role.role)
		.select(has_role.role, frappe.query_builder.functions.Count(has_role.parent))
		.run()
	)
	# a System Manager reads every Dataset; the automatic roles are no choice
	skip = {"System Manager", "Administrator", "Guest", "All"}
	return [
		{"name": r, "people": counts.get(r, 0)}
		for r in frappe.get_all(
			"Role", filters={"disabled": 0, "desk_access": 1}, pluck="name", order_by="name"
		)
		if r not in skip
	]


@frappe.whitelist()
@frappe.read_only()
def dataset_used_in(name: str) -> dict:
	"""The Charts and Metrics that read the Dataset, for its Delete confirm: those the writer may
	read, and how many more they may not (`unread`)."""
	check_enabled()
	datasets.only_writers()
	users = dataset_users(name)
	charts = [c for c in users["charts"] if frappe.has_permission("Chart", "read", c["name"])]
	metrics = [m for m in users["metrics"] if frappe.has_permission("Metric", "read", m)]
	unread = len(users["charts"]) - len(charts) + len(users["metrics"]) - len(metrics)
	return {"charts": charts, "metrics": metrics, "unread": unread}


# its Data Sources: a System Manager's alone (`datasets.only_writers`), and never their secret

SOURCE_FIELDS = (
	"title",
	"enabled",
	"database_type",
	"host",
	"port",
	"database_name",
	"schema",
	"username",
	"ssl_mode",
)


@frappe.whitelist()
@frappe.read_only()
def get_data_sources() -> list[dict]:
	"""Every Data Source, for its list: where it is, its last test, and how many Datasets read it."""
	check_enabled()
	datasets.only_writers()
	used = {}
	for name in frappe.get_all("Dataset", filters={"data_source": ["is", "set"]}, pluck="data_source"):
		used[name] = used.get(name, 0) + 1
	rows = frappe.get_all(
		"Data Source",
		fields=[
			"name",
			"enabled",
			"database_type",
			"host",
			"database_name",
			"last_checked",
			"last_error",
			"modified",
		],
		order_by="name",
	)
	return [{**r, "datasets": used.get(r.name, 0)} for r in rows]


@frappe.whitelist()
@frappe.read_only()
def get_data_source(name: str) -> dict:
	"""A Data Source as its page shows it: its settings, whether a password is kept (never the
	password), its last test, and the Datasets that read it."""
	check_enabled()
	datasets.only_writers()
	from frappe.utils.password import Auth

	doc = frappe.get_doc("Data Source", name)
	kept = (
		frappe.qb.from_(Auth)
		.select(Auth.name)
		.where((Auth.doctype == "Data Source") & (Auth.name == name) & (Auth.fieldname == "password"))
		.limit(1)
		.run()
	)
	return {
		"name": doc.name,
		**{f: doc.get(f) for f in SOURCE_FIELDS},
		"password_kept": bool(kept),
		# True, False, or None while its last test could not tell
		"account_can_write": bool(doc.account_can_write) if doc.account_rights_known else None,
		"last_checked": doc.last_checked,
		"last_error": doc.last_error,
		"modified": doc.modified,
		"datasets": frappe.get_all("Dataset", filters={"data_source": name}, pluck="name", order_by="name"),
	}


@frappe.whitelist(methods=["POST"])
def save_data_source(source: str | dict, password: str | None = None, name: str | None = None) -> dict:
	"""Save a Data Source from its page: a new one when `name` is not given. Its password changes
	only when one is given, so the page never holds the kept one."""
	check_enabled()
	datasets.only_writers()
	if isinstance(source, str):
		source = frappe.parse_json(source)
	values = {f: source.get(f) for f in SOURCE_FIELDS if f in source}
	if name:
		doc = frappe.get_doc("Data Source", name)
		doc.update({k: v for k, v in values.items() if k != "title"})
		if source.get("modified"):
			# a page that read it before someone else saved it is told so (`check_if_latest`)
			doc.modified = source["modified"]
	else:
		doc = frappe.get_doc({"doctype": "Data Source", **values})
	if password:
		doc.password = password
	else:
		# the kept password stays as it is
		doc.flags.ignore_save_passwords = ["password"]
	doc.save() if name else doc.insert()
	return get_data_source(doc.name)


@frappe.whitelist()
@frappe.read_only()
def get_source_tables(name: str) -> list[dict]:
	"""A Data Source's tables, each with about how many rows it has, for the Dataset page's table
	picker."""
	check_enabled()
	datasets.only_writers()
	return frappe.get_doc("Data Source", name).get_tables_with_rows()


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=10, seconds=60, user_based=True)
def test_data_source(source: str | dict, password: str | None = None, name: str | None = None) -> dict:
	"""A connection test of a Data Source as its page holds it, saved or not: with a typed password,
	or else the kept one of `name`. When nothing differs from the saved one, its answer is kept as
	the source's last test (`DataSource.test_connection`)."""
	check_enabled()
	datasets.only_writers()
	from frappe.analytics.doctype.data_source.data_source import test

	if isinstance(source, str):
		source = frappe.parse_json(source)
	settings = frappe._dict({f: source.get(f) for f in SOURCE_FIELDS})
	settings.port = frappe.utils.cint(settings.port) or datasets.DEFAULT_PORTS.get(settings.database_type)
	if settings.database_type not in datasets.DB_TYPES:
		frappe.throw(_("Pick its database type"), title=_("Data Source"))
	if name:
		saved = datasets.source_settings(name)
		if not saved:
			frappe.throw(_("Data Source {0} not found").format(frappe.bold(name)), frappe.DoesNotExistError)
		if not password and all(
			(settings.get(f) or None) == (saved.get(f) or None) for f in SOURCE_FIELDS if f != "title"
		):
			return frappe.get_doc("Data Source", name).run_test()
		settings.name = name
	return test(settings, password)


@frappe.whitelist(methods=["POST"])
def run_dataset_query(
	query: str | None = None, data_source: str | None = None, kind: str = "SQL", table: str | None = None
) -> dict:
	"""What an unsaved Dataset's query, or table, gives, for its writer (`datasets.preview`)."""
	check_enabled()
	return datasets.preview(query or "", data_source or None, kind, table)


def describe_dataset(name: str) -> dict:
	"""A Dataset's declared columns, as a DocType's fields are described, and through each Link
	column the fields of the DocType it reaches, one level, as `column.field`. Its rows are not read:
	describing it runs no SQL."""
	fields = []
	for c in datasets.declared(name):
		fields.append(_describe(c))
		if c.fieldtype != "Link" or not c.options:
			continue
		for d in linked_fields(Links(c.options), None, c.options):
			if not d["can_group"]:
				continue
			d["fieldname"] = f"{c.fieldname}.{d['fieldname']}"
			d["label"] = f"{c.label}: {d['label']}"
			d["via"] = c.fieldname
			fields.append(d)
	doc = frappe.get_cached_doc("Dataset", name)
	return {
		"source": {"dataset": name},
		"description": doc.description,
		"fields": fields,
		"calculated": {},
	}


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


@frappe.whitelist()
@frappe.read_only()
def describe_link(doctype: str, path: str | None = None, parent_doctype: str | None = None) -> dict:
	"""The fields a picker offers of a linked record: of the DocType the Link `path` of `doctype`
	leads to (at any depth, `project.customer`), or of `doctype` itself, followed from a step's
	result, each as `linked_fields` says the user may use it, and its Links' fields one level more
	(`via`), as `describe_source` gives a source's. It needs select on that DocType, not read: a
	linked record's fields are what `frappe.get_list` gives as `link.field`."""
	check_enabled()
	if not frappe.db.exists("DocType", doctype):
		frappe.throw(_("DocType {0} not found").format(doctype), frappe.DoesNotExistError)
	if path:
		parent = links.parent_of(doctype, parent_doctype) if frappe.get_meta(doctype).istable else None
		links.need_read(doctype, parent)
		read = Links(doctype, parent)
		target = read.link_target(path)
		if not target:
			links.refuse(_("{0} is not a Link of {1}").format(path, _(doctype)))
	else:
		read, target = Links(doctype), doctype
	if not frappe.has_permission(target, "select"):
		frappe.throw(
			_("Insufficient Permission for {0}").format(frappe.bold(_(target))), frappe.PermissionError
		)
	prefix = f"{path}." if path else ""
	fields = linked_fields(read, path, target)
	if not path:
		# a step's result reads a linked field's value into its table to filter by it
		# (`StepSource.linked_column`): only what the user reads is offered
		fields = [f for f in fields if not f.get("filter_only")]
	for f in list(fields):
		if f["fieldtype"] != "Link" or not f.get("options") or f["fieldname"] in ("owner", "modified_by"):
			continue
		for d in linked_fields(read, f"{prefix}{f['fieldname']}", f["options"]):
			if d["can_group"]:
				d.update(
					fieldname=f"{f['fieldname']}.{d['fieldname']}",
					label=f"{f['label']}: {d['label']}",
					via=f["fieldname"],
				)
				if path or not d.get("filter_only"):
					fields.append(d)
	return {"doctype": target, "fields": fields}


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
	for chart in frappe.get_list(
		"Chart", fields=["spec", "chart_type"], order_by="modified desc", limit=CHARTS_READ
	):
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


def _describe(f: dict) -> dict:
	fieldtype = f.get("fieldtype")
	return {
		"fieldname": f["fieldname"],
		"label": f.get("label") or f["fieldname"],
		"fieldtype": fieldtype,
		"options": f.get("options") if fieldtype in ("Link", "Select", "Dynamic Link") else None,
		"can_group": fieldtype in GROUPABLE_TYPES,
		"can_aggregate": fieldtype in NUMERIC_TYPES and f.get("can_aggregate", True),
		"is_date": fieldtype in DATE_TYPES,
		# what a new column reads it as (`calculated.kind_of`): number, text, date or time
		"kind": kind_of(fieldtype),
		# a Link to a tree of groups: a group holds the records under it
		**({"tree": True} if fieldtype == "Link" and holds_groups(f.get("options")) else {}),
	}


# rows of a source


@frappe.whitelist()
@frappe.read_only()
def get_rows(
	rows: str | dict,
	start: int = 0,
	limit: int = 20,
	time_range: str | dict | None = None,
	date_field: str | None = None,
) -> dict:
	"""The rows of a source as the session user, as Report View shows them: the picked columns
	(fields, a linked record's field by its path at any depth, related values), the filters, a
	sort, a page, and a count of the matching rows. `time_range` on `date_field` is a period only
	the server can bound (a fiscal year, the last hours), as a request adds it to a query."""
	check_enabled()
	query = engine.as_steps(parse_rows(rows))
	time_range = parse_range(loads(time_range), "time_range") if time_range else query.range
	date_field = date_field or query.date_field
	if time_range and date_field:
		bounds = range_bounds(time_range, query.filters)
		# the period is a filter of the rows' own, checked as each of them is
		period = range_filters(date_field, *bounds)
		query = replace(query, filters=(*query.filters, *period))
	start = max(0, int(start or 0))
	limit = max(1, min(int(limit or 20), MAX_PAGE))
	out = step_rows(query, start, limit) if query.source.step else doctype_rows(query, start, limit)
	# a list a permission narrows says so, as a number or a chart of the same rows does (critic 5 C-8)
	if not out.get("not_permitted") and (limits := limited_by(spec_doctypes(query))):
		out["limited_by"] = limits
	return with_dataset_reads(with_why_empty(out, query) if not start and not query.source.step else out)


@frappe.whitelist()
@frappe.read_only()
def preview_column(
	source: str | dict,
	column: str | dict,
	calculated: str | list | None = None,
	filters: str | list | None = None,
	limit: int = 5,
) -> dict:
	"""A new column on a few rows of its source, before it is saved, as the session user: each row's
	name, the fields the column reads and its value. `calculated` are the columns before it, which
	it may read. A column this source cannot make comes back as `reason`, in words a person reads,
	not as an error."""
	check_enabled()
	value = {
		"version": 1,
		"source": loads(source),
		"calculated": [*(loads(calculated) or []), loads(column)],
		"filters": loads(filters) or [],
	}
	try:
		query = parse_rows(value)
		made = query.calculated[-1]
		reads = [n for n in made.names() if n != "name"]
		query = replace(query, columns=tuple(dict.fromkeys(("name", *reads, made.key))))
		if query.source.step or query.source.dataset:
			refuse(_("Make {0} in the first step: a new column is made on a DocType's rows").format(made.key))
		out = doctype_rows(query, 0, max(1, min(int(limit or 5), 20)))
		if isinstance(made, Arithmetic) and any(r.get(made.key) is None for r in out["rows"]):
			# a row it gives no value says why, as a number over it does (ticket 149)
			out["left_out"] = column_left_out(value, query.source.doctype, made.key)
		return out
	except (frappe.ValidationError, frappe.PermissionError) as e:
		frappe.clear_last_message()
		return {"reason": strip_html(str(e))}


def column_left_out(value: dict, doctype: str, key: str) -> list[dict]:
	"""The rows a new column gives no value, and why, as a number over it says them
	(`engine.Query.left_out`): the same words before it is added as after."""
	label = next((c.get("label") for c in value["calculated"] if c.get("key") == key), None) or key
	spec = {
		"version": 1,
		"calculated": value["calculated"],
		"metrics": [
			{"key": f"sum_of_{key}", "label": label, "doctype": doctype, "aggregate": "sum", "field": key}
		],
		"filters": value["filters"],
	}
	return engine.run(parse(spec)).get("left_out") or []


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
	derived = {**query.related_by_key(), **query.calculated_by_key()}
	terms = engine.doctype_terms(derived, links_)
	columns = list(query.columns) or ["name"]

	fields, out_columns = [], []
	for i, c in enumerate(columns):
		alias = f"_c{i}"
		if c in query.calculated_by_key():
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
	derived = query.related_by_key()
	dq = StepQuery(source, derived)
	columns = list(query.columns) or list(source.columns)
	if query.calculated:
		refuse(
			_("Make {0} in the first step: a new column is made on a DocType's rows").format(
				query.calculated[0].label or query.calculated[0].key
			)
		)
	for name in engine.filter_fields_of(*query.filters):
		if name not in source.columns and name not in derived and "." not in name:
			frappe.throw(_("{0} has no column {1}").format(source.label, frappe.bold(name)))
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
	apart = [
		n for n in engine.filter_fields_of(*query.filters) if engine.step_column_apart(source.columns.get(n))
	]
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


# metrics


@frappe.whitelist()
@frappe.read_only()
def get_metric_lock(name: str) -> str | None:
	"""Why the user cannot compute the saved Metric `name` ("You cannot read Issue"), or None: its
	page says it once, as a chart's lock, rather than asking for numbers and fields it is refused."""
	check_enabled()
	frappe.read_doc("Metric", name)
	denied = metric_access(name)
	return _locked_message(denied) if denied else None


def metric_access(name: str) -> list[str]:
	"""What the user lacks to compute the saved Metric `name`, by the rule a chart that holds it
	follows (`chart_access`): a child table is read through its parent, a formula through its parts."""
	return chart_access(Spec(metrics=(SavedMetric(name, key_of(name)),)))


@frappe.whitelist()
@frappe.read_only()
def get_metric_named_fields(name: str) -> list[dict]:
	"""The fields a saved Metric names (its value's, its date's, its filters'), as
	`get_field_labels` gives them: what its page needs to say its filters in words ("Published is
	Yes") to a reader refused its DocType's rows, never their stored values (critic 5 #20)."""
	check_enabled()
	frappe.read_doc("Metric", name)
	metric = engine.read_metric(name)
	if not isinstance(metric, AggregateMetric):
		return []
	named = [metric.field, metric.date_field, *(f.field for f in leaves(metric.filters))]
	if metric.dataset:
		return dataset_named_fields(metric.dataset, named)
	out = []
	seen = set()
	for fieldname in named:
		if not fieldname or "." in fieldname or fieldname in seen:
			continue
		if not (field := _named_field(metric.doctype, fieldname, metric.parent_doctype)):
			continue
		seen.add(fieldname)
		out.append({**field, "is_date": field["fieldtype"] in ("Date", "Datetime")})
	return out


def dataset_named_fields(name: str, named: list) -> list[dict]:
	"""The columns of a Dataset a saved Metric names, as `get_field_labels` gives fields, to a user
	who may read the Dataset; none to another."""
	if not datasets.can_read(name):
		return []
	columns = {c.fieldname: c for c in datasets.declared(name)}
	out = []
	for fieldname in dict.fromkeys(filter(None, named)):
		if c := columns.get(fieldname):
			out.append(
				{
					"fieldname": fieldname,
					"label": c.label,
					"fieldtype": c.fieldtype,
					"options": c.options if c.fieldtype in ("Select", "Link") else None,
					"can_read": True,
					"can_filter": True,
					"is_date": c.fieldtype in ("Date", "Datetime"),
				}
			)
	return out


@frappe.whitelist()
@frappe.read_only()
def get_field_labels(doctype: str, fieldnames: str | list, parent_doctype: str | None = None) -> list[dict]:
	"""Each named field of `doctype` by its label, type, a Select's or Link's options, and whether
	the user may read it (`can_read`); a name that is no field of it is left out. What a saved
	filter or grouping says of a field the pickers do not list, rather than calling it gone (critic
	6 #6): one Desk keeps out of reports (`report_hide`, as Stock Ledger Entry's Is Cancelled), or
	one the user may not read (its permission level, or a DocType they may only select). A label
	is not data: Desk sends a DocType's fields, with their labels, to any Desk user
	(`frappe.desk.form.load.getdoctype`). `link.field` is a field of the Link's DocType. A child
	DocType is read through `parent_doctype`, as the step reads it (default: its first parent)."""
	check_enabled()
	validate_desk_user()
	if not isinstance(doctype, str) or not frappe.db.exists("DocType", doctype):
		return []
	out = []
	for name in dict.fromkeys(loads(fieldnames) or []):
		if not isinstance(name, str) or not name:
			continue
		head, _dot, tail = name.partition(".")
		field = _named_field(doctype, head, parent_doctype)
		if field and tail:
			inner = None
			if "." not in tail and field["fieldtype"] == "Link" and field["options"]:
				inner = _named_field(field["options"], tail)
			field = inner and {**inner, "label": f"{field['label']}: {inner['label']}"}
		if field:
			out.append({**field, "fieldname": name, **_field_rights(doctype, name, parent_doctype)})
	return out


def _field_rights(doctype: str, name: str, parent_doctype: str | None = None) -> dict:
	"""Whether the user may read the field or path `name` of `doctype` (`can_read`: shown, grouped,
	counted) and filter by it (`can_filter`), as the engine answers (`Links.can_read`, the rule of
	`linked_fields`): a field of a linked record the user may only select is filtered by, not read."""
	meta = frappe.get_meta(doctype)
	parent = links.parent_of(doctype, parent_doctype) if meta.istable and links.parents_of(doctype) else None
	if not links.can_read(doctype, parent):
		return {"can_read": False, "can_filter": False}
	read = Links(doctype, parent)
	return {"can_read": read.can_read(name), "can_filter": read.can_read(name, for_filtering=True)}


def _named_field(doctype: str, fieldname: str, parent_doctype: str | None = None) -> dict | None:
	"""A field of `doctype` in words, and whether the user may read it (`_field_rights`), as
	`describe_source` would list it: a standard field, a child row's `parent`, or a field with a
	value. A child DocType is read through `parent_doctype`, else its first parent, as
	`describe_source` reads it."""
	meta = frappe.get_meta(doctype)
	parent = links.parent_of(doctype, parent_doctype) if meta.istable and links.parents_of(doctype) else None
	standard = next((f for f in STANDARD_FIELDS if f["fieldname"] == fieldname), None)
	df = meta.get_field(fieldname)
	if fieldname == "parent" and parent:
		field = {"label": _(parent), "fieldtype": "Link", "options": parent}
	elif standard:
		field = {"label": _(standard["label"]), "fieldtype": standard["fieldtype"], "options": None}
		if standard.get("options"):
			field["options"] = standard["options"]
	elif (
		df and df.fieldtype not in no_value_fields and df.fieldtype not in table_fields and not df.is_virtual
	):
		field = {
			"label": _(df.label or fieldname),
			"fieldtype": df.fieldtype,
			"options": df.options if df.fieldtype in ("Select", "Link") else None,
		}
	else:
		return None
	return {"fieldname": fieldname, **field, **_field_rights(doctype, fieldname, parent)}


@frappe.whitelist()
@frappe.read_only()
def search_metrics(
	text: str | None = None,
	doctype: str | None = None,
	names: str | list | None = None,
	filters: str | list | None = None,
) -> list[dict]:
	"""The saved Metrics the user can compute, certified first. Each says the one DocType it reads
	(`doctype`; none for a formula over several), all it reads (`doctypes`), its date field and,
	in words, what it counts.
	`doctype` keeps those that read only it; `names` those of these names; `filters` (a step's)
	those every one of these filters applies to, as a value beside the step's. `text` is tried as
	typed, then by its stem only when that finds none (terms.search_likes)."""
	check_enabled()
	under = parse_filters(loads(filters) or [], "filters")
	for like in search_likes(text) if text else [None]:
		if found := _search_metrics(like, doctype, names, under):
			return found
	return []


def _takes_filters(name: str, filters: list) -> bool:
	"""Whether the saved Metric can be read under these filters: the engine's own check, no rows."""
	try:
		engine.check(Spec(metrics=(SavedMetric(name, "m"),), filters=tuple(filters)))
	except frappe.ValidationError:
		frappe.clear_last_message()
		return False
	return True


def _search_metrics(like: str | None, doctype: str | None, names, under=()) -> list[dict]:
	filters = []
	if names := loads(names):
		filters.append(["name", "in", list(names)])
	if doctype:
		# a formula reads the DocTypes of its parts, known only once it is read below
		of_doctype = [["document_type", "=", doctype], "or", ["type", "=", "Formula"]]
		filters = [of_doctype, "and", *filters] if filters else of_doctype
	or_filters = None
	if like:
		or_filters = [
			["metric_name", "like", like],
			["description", "like", like],
			["document_type", "like", like],
		]
	out = []
	# a page can hold metrics the user cannot compute or formulas over other DocTypes: read on
	for start in itertools.count(0, SEARCH_LIMIT):
		rows = frappe.get_list(
			"Metric",
			filters=filters,
			or_filters=or_filters,
			fields=["name", "metric_name", "description", "type", "document_type", "certified"],
			order_by="certified desc, metric_name asc, name asc",
			limit=SEARCH_LIMIT,
			limit_start=start,
		)
		for m in rows:
			metric = engine.read_metric(m.name)
			doctypes = engine.metric_doctypes(m.name)
			on_datasets = engine.metric_datasets(m.name)
			if not metric or not (doctypes or on_datasets) or metric_access(m.name):
				continue
			m["doctype"] = next(iter(doctypes)) if len(doctypes) == 1 and not on_datasets else None
			m["doctypes"] = sorted(doctypes)
			if on_datasets:
				m["dataset"] = next(iter(on_datasets)) if len(on_datasets) == 1 and not doctypes else None
				m["datasets"] = sorted(on_datasets)
			if doctype and m["doctype"] != doctype:
				continue
			if under and not _takes_filters(m.name, under):
				continue
			# what the Metric stores, and what is read of it: its date and its words
			m["spec"] = dump_stored_metric(metric)
			if isinstance(metric, AggregateMetric) and metric.parent_doctype:
				m["parent_doctype"] = metric.parent_doctype
			m["date_field"] = engine.metric_date_field(metric)
			m["field_label"] = _field_label(metric)
			m["words"] = in_words(metric, m["field_label"])
			m["key"] = key_of(m.name)
			out.append(m)
			if len(out) == SEARCH_LIMIT:
				return out
		if len(rows) < SEARCH_LIMIT:
			return out


def _field_label(metric) -> str | None:
	"""The label a person reads for the aggregated field ("Grand Total"), not its fieldname."""
	if not isinstance(metric, AggregateMetric) or not metric.field:
		return None
	if metric.dataset:
		columns = {c.fieldname: c.label for c in datasets.declared(metric.dataset)}
		return columns.get(metric.field, metric.field)
	try:
		return frappe.get_meta(metric.doctype).get_label(metric.field)
	except frappe.DoesNotExistError:
		frappe.clear_last_message()
		return metric.field


AGGREGATE_WORDS = {
	"sum": _lt("Sum of {0}"),
	"avg": _lt("Average of {0}"),
	"min": _lt("Minimum of {0}"),
	"max": _lt("Maximum of {0}"),
	"count_distinct": _lt("Unique count of {0}"),
}


def in_words(metric: AggregateMetric | FormulaMetric, field_label: str | None = None) -> str:
	"""What a saved metric computes, as its description in a list says it."""
	if isinstance(metric, FormulaMetric):
		names = {p.key: p.metric for p in metric.parts}
		return _("Computed as {0}").format(readable_formula(metric.formula, names))
	of = _("{0} rows").format(metric.dataset or _(metric.doctype))
	if metric.aggregate == "count":
		text = _("Count of {0}").format(of)
	else:
		word = str(AGGREGATE_WORDS[metric.aggregate])
		text = _("{0} of {1}").format(word.format(field_label or metric.field), of)
	if metric.filters and metric.dataset:
		text += " " + _("where {0}").format(_(" and ").join(dataset_condition(f) for f in metric.filters))
	elif metric.filters:
		said = [_condition_said(f, metric.doctype, metric.parent_doctype) for f in metric.filters]
		text += " " + _("where {0}").format(_(" and ").join(said))
	return text


def dataset_condition(f) -> str:
	"""A condition on a Dataset's column, as it is written: its column, operator and value."""
	if isinstance(f, AnyOf | AllOf):
		joined = _(" or ") if isinstance(f, AnyOf) else _(" and ")
		return "(" + joined.join(dataset_condition(x) for x in f.items) + ")"
	return f"{f.field} {f.operator} {f.value}"


def _condition_said(f, doctype: str, parent_doctype: str | None) -> str:
	"""A filter in words; one of several, in brackets, its parts joined by "or" or "and"."""
	if isinstance(f, Filter):
		return condition_in_words(f, doctype, parent_doctype)
	joined = _(" or ") if isinstance(f, AnyOf) else _(" and ")
	return "(" + joined.join(_condition_said(x, doctype, parent_doctype) for x in f.items) + ")"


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
	op = str(op).lower()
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


@frappe.whitelist()
@frappe.read_only()
def where_used(metric: str) -> dict:
	"""The Charts that read the Metric (as a metric, a formula's part or in a step), each with its
	owner and the Dashboards it is on, those Dashboards, and the formula Metrics that name it: those
	the user may read, and how many more they may not (`unread`, when any). A chart's row tells two
	charts of one title apart."""
	check_enabled()
	if not frappe.has_permission("Metric", "read", metric):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	users = metric_users(metric)
	# one whose page would refuse the user is one they may not read: it is counted, not offered
	# (critic 7 #3)
	can_use_spec = _spec_checker()
	specs = {
		c.name: _parsed(c.spec, c.chart_type)
		for c in frappe.get_all(
			"Chart",
			filters={"name": ["in", [c["name"] for c in users["charts"]] or [""]]},
			fields=["name", "spec", "chart_type"],
		)
	}
	charts = [
		c
		for c in users["charts"]
		if frappe.has_permission("Chart", "read", c["name"])
		and (specs.get(c["name"]) is None or can_use_spec(specs[c["name"]]))
	]
	names = [c["name"] for c in charts]
	owners = (
		dict(frappe.get_all("Chart", {"name": ["in", names]}, ["name", "owner"], as_list=True))
		if names
		else {}
	)
	on = {}
	if names:
		items = frappe.get_all(
			"Dashboard Item",
			filters={"parenttype": "Dashboard", "chart": ["in", names]},
			fields=["parent", "chart"],
			distinct=True,
		)
		readable = {d for d in {i.parent for i in items} if frappe.has_permission("Dashboard", "read", d)}
		for i in items:
			if i.parent in readable:
				on.setdefault(i.chart, set()).add(i.parent)
	metrics = [
		m for m in users["metrics"] if frappe.has_permission("Metric", "read", m) and not metric_access(m)
	]
	# what uses it that the user may not read: the Metric cannot be deleted for those too, so its
	# Delete confirm says so before Delete is offered (critic 6 #28)
	unread = len(users["charts"]) - len(charts) + len(users["metrics"]) - len(metrics)
	return {
		**({"unread": unread} if unread else {}),
		"metrics": metrics,
		"charts": [
			{
				**c,
				"owner": owners.get(c["name"]),
				"owner_name": frappe.utils.get_fullname(owners.get(c["name"])),
				"dashboards": sorted(on.get(c["name"], ())),
			}
			for c in charts
		],
		"dashboards": [{"name": d} for d in sorted(set().union(*on.values()))],
	}


# the Insights home page


DOCTYPES_SHOWN = 6
# DocTypes of the framework's own machinery are not data a person explores; Contacts is
MACHINERY_APP = "frappe"
KEPT_MODULES = {"Contacts"}


LISTED = ("Chart", "Dashboard", "Metric")


@frappe.whitelist()
@frappe.read_only()
def get_list(
	doctype: str,
	fields: list | None = None,
	filters: list | dict | None = None,
	order_by: str | None = None,
	limit_page_length: int = 20,
	leave_out_locked: bool = False,
) -> list[dict]:
	"""The charts', dashboards' and metrics' lists: `frappe.client.get_list`'s rows, each with
	`modified_by_name`, the full name of who changed it last, as home says it, and `owner_name`,
	who made it, when `owner` is asked for. Each row says whether its page would refuse the user
	(`locked`: by `chart_access` and `links.can_read`, the rule Desk's search, home and Add Chart
	follow). A dashboard says whether Desk's own view draws it (`desk_view`); one of those that opens
	nothing for the user is left out. With `leave_out_locked`, every locked row is left out and the
	page is read on until it is full, so a list's count is the count of what it shows (critic 7 #3)."""
	check_enabled()
	if doctype not in LISTED:
		frappe.throw(_("Insights lists only Charts, Dashboards and Metrics"), frappe.PermissionError)
	limit = frappe.utils.cint(limit_page_length)
	if not frappe.utils.cint(leave_out_locked):
		# one drawn by Desk's own view is listed only when something on it opens (critic 5 #11)
		rows = _list_page(doctype, fields, filters, order_by, 0, limit)
		return [r for r in rows if not (r.get("desk_view") and r.get("locked"))]
	if fields and "name" not in fields:
		fields = ["name", *fields]
	out = []
	step = max(limit, LIST_READ) if limit else 0
	for start in itertools.count(0, step or 1):
		rows = _list_page(doctype, fields, filters, order_by, start, step)
		out += [r for r in rows if not r.get("locked")]
		# the last page is the one the database gives short, whatever was left out of it
		if not step or len(rows) < step or len(out) >= limit:
			return out[:limit] if limit else out


# rows read at a time for a list that leaves out what refuses the reader
LIST_READ = 100


def _list_page(doctype, fields, filters, order_by, start: int, limit: int) -> list[dict]:
	rows = frappe.get_list(
		doctype,
		fields=fields,
		filters=filters,
		order_by=order_by,
		limit_start=start,
		limit=limit,
	)
	names = [r.name for r in rows if r.get("name")]
	if doctype == "Dashboard":
		counts = _chart_counts(names, _spec_checker())
		for row in rows:
			c = counts.get(row.get("name"))
			row["desk_view"] = bool(c) and not c["new"]
			# nothing on it opens for the user: its page refuses it, and home leaves it out
			row["locked"] = bool(c and c["charts"] and not c["opens"])
	if doctype == "Chart":
		# a chart that would refuse the user says so, so a picker leaves it out (critic 6 #7)
		can_use_spec = _spec_checker()
		stored = {
			c.name: c
			for c in frappe.get_all(
				"Chart",
				filters={"name": ["in", names or [""]]},
				fields=["name", "spec", "chart_type"],
			)
		}
		for row in rows:
			if c := stored.get(row.get("name")):
				row["locked"] = not can_use_spec(_parsed(c.spec, c.chart_type))
	if doctype == "Metric":
		# as its page's lock (`get_metric_lock`)
		for row in rows:
			if row.get("name"):
				row["locked"] = bool(metric_access(row.name))
	for row in rows:
		if row.get("modified_by"):
			row["modified_by_name"] = frappe.utils.get_fullname(row["modified_by"])
		if row.get("owner"):
			row["owner_name"] = frappe.utils.get_fullname(row["owner"])
	return rows


@frappe.whitelist()
@frappe.read_only()
def get_home(text: str | None = None) -> dict:
	"""What the home page lists for the session user: DocTypes they work with (with no `text`, each
	with its row count), Dashboards with a chart they can compute, Charts they can compute, newest
	first, and Metrics they can compute (certified ones, most used first). With `text`, only the
	ones whose name matches, certified or not."""
	check_enabled()
	text = (text or "").strip()
	# each list tries the words as typed, then their stem only when that finds none
	likes = search_likes(text) if text else [None]
	can_use_spec = _spec_checker()

	def first_found(read):
		for like in likes:
			if rows := read(like):
				return rows
		return []

	dashboards = first_found(
		lambda like: frappe.get_list(
			"Dashboard",
			filters={"dashboard_name": ["like", like]} if like else None,
			fields=["name", "dashboard_name", "modified"],
			order_by="modified desc",
			limit=50,
		)
	)
	counts = _chart_counts([d.name for d in dashboards], can_use_spec)
	for d in dashboards:
		d.update(counts.get(d.name, {"charts": 0, "usable": 0, "new": False}))
		# Desk's own view draws it: its door is Desk's address
		d["desk_view"] = bool(d["charts"]) and not d["new"]
	# a dashboard of charts the user can compute none of would only show locks
	dashboards = [d for d in dashboards if d["usable"] or not d["charts"]]
	# analytics dashboards first; a dashboard of only Desk's old widgets after them
	dashboards.sort(key=lambda d: not d["new"])

	charts = []
	uses = {}
	for chart in first_found(
		lambda like: frappe.get_list(
			"Chart",
			filters={"chart_name": ["like", like]} if like else None,
			fields=["name", "chart_name", "chart_type", "spec", "options", "modified_by", "modified"],
			order_by="modified desc",
			limit=CHARTS_READ,
		)
	):
		spec = read_chart(chart)[0]
		count_uses(uses, spec)
		if len(charts) < 8 and can_use_spec(spec):
			charts.append(
				{
					"name": chart.name,
					"title": chart.chart_name,
					"chart_type": chart.chart_type,
					"modified": chart.modified,
					"modified_by": frappe.utils.get_fullname(chart.modified_by),
				}
			)

	metrics = certified_by_use(uses) if not text else search_metrics(text)
	for m in metrics:
		m["charts"] = uses.get(m.name, 0)

	home = {
		"dashboards": dashboards,
		"charts": charts,
		"metrics": metrics,
		"can_create_dashboard": frappe.has_permission("Dashboard", "create"),
		"can_create_chart": frappe.has_permission("Chart", "create"),
	}
	# a search's DocTypes are Explore's own list (get_sources), found as every picker finds them
	if not text:
		home["doctypes"] = _with_counts(_worked_with(metrics))
		# a Dataset sits among them, without a count: counting would run its query (choice 25 A)
		home["datasets"] = [{"name": d.name, "description": d.description} for d in datasets.readable()]
	return home


def count_uses(uses: dict, spec: Spec | Rows | None) -> None:
	"""Adds one to `uses` for each saved Metric the spec reads."""
	metrics = spec.metrics if isinstance(spec, Spec) else ()
	for name in {m.metric for m in metrics if isinstance(m, SavedMetric)}:
		uses[name] = uses.get(name, 0) + 1


def certified_by_use(uses: dict) -> list:
	"""The certified Metrics, the most used first, each with its count of charts."""
	metrics = [m for m in search_metrics(None) if m.certified]
	metrics.sort(key=lambda m: -uses.get(m.name, 0))
	for m in metrics:
		m["charts"] = uses.get(m.name, 0)
	return metrics


def often_explored() -> list[str]:
	"""The DocTypes home's Explore tiles show, in their order, without their counts."""
	return _worked_with(certified_by_use(_uses()))


def _uses() -> dict:
	"""How many of the user's charts use each metric."""
	uses = {}
	for chart in frappe.get_list(
		"Chart", fields=["spec", "options", "chart_type"], order_by="modified desc", limit=CHARTS_READ
	):
		count_uses(uses, read_chart(chart)[0])
	return uses


def _parsed(text, chart_type: str) -> Spec | Rows | None:
	"""A stored Chart's spec, or None when it is not one this version reads (shown as nothing, not
	an error, on pages that list many)."""
	try:
		return parse_stored(text, chart_type)
	except frappe.ValidationError:
		frappe.clear_last_message()
		return None


def _spec_checker():
	"""A function that tells whether the user can compute every metric of a spec, by the rule the
	dashboard page follows (`chart_access`), with each answer kept for the request."""
	usable = {}

	def can_use_spec(spec: Spec | Rows | None):
		if not spec:
			return False
		key = frappe.as_json(dump_rows(spec) if isinstance(spec, Rows) else dump(spec))
		if key not in usable:
			usable[key] = not chart_access(spec)
		return usable[key]

	return can_use_spec


def _chart_counts(dashboards: list[str], can_use_spec) -> dict:
	"""Charts on each dashboard (its analytics items, else its old charts and number cards), and how
	many of them the user can compute; an old widget as Desk's own view checks it (`desk_widgets`)."""
	if not dashboards:
		return {}
	counts = {}
	items = frappe.get_all(
		"Dashboard Item",
		filters={"parent": ["in", dashboards], "parenttype": "Dashboard"},
		fields=["parent", "item_type", "chart"],
	)
	names = {i.chart for i in items if i.item_type == "Chart" and i.chart}
	specs = {
		c.name: read_chart(c)[0]
		for c in frappe.get_all(
			"Chart", filters={"name": ["in", list(names)]}, fields=["name", "spec", "options", "chart_type"]
		)
	}
	for item in items:
		entry = counts.setdefault(item.parent, {"charts": 0, "usable": 0, "opens": 0, "new": True})
		if item.item_type == "Chart" and item.chart:
			entry["charts"] += 1
			entry["usable"] += bool(can_use_spec(specs.get(item.chart)))
			# one whose spec this version cannot read is not usable (home counts it so), but it fails
			# on its card: the page refuses for it not, so a list that leaves out refused pages keeps it
			entry["opens"] += item.chart in specs and (
				specs[item.chart] is None or can_use_spec(specs[item.chart])
			)
	for name, (widgets, usable) in desk_widgets([d for d in dashboards if d not in counts]).items():
		counts[name] = {"charts": widgets, "usable": usable, "opens": usable, "new": False}
	return counts


def desk_widgets(dashboards: list[str]) -> dict[str, tuple[int, int]]:
	"""Of the dashboards drawn by Desk's own view (Desk's charts and number cards, no items), how
	many widgets each holds and how many of them open for the user, by Desk's own check (its
	`get_permitted_charts` and `get_permitted_cards`, which its view calls)."""
	from frappe.desk.doctype.dashboard.dashboard import get_permitted_cards, get_permitted_charts

	return {
		name: (n, len(get_permitted_charts(name)) + len(get_permitted_cards(name)))
		for name, n in desk_only(dashboards).items()
	}


def desk_only(dashboards: list[str]) -> dict[str, int]:
	"""Of the dashboards, those drawn by Desk's own view (Desk's charts and number cards, no items),
	each with how many widgets it holds."""
	if not dashboards:
		return {}
	widgets = {}
	for doctype in ("Dashboard Chart Link", "Number Card Link"):
		for row in frappe.get_all(
			doctype,
			filters={"parent": ["in", dashboards], "parenttype": "Dashboard"},
			fields=["parent", {"COUNT": "*", "as": "n"}],
			group_by="parent",
		):
			widgets[row.parent] = widgets.get(row.parent, 0) + row.n
	with_items = set(
		frappe.get_all(
			"Dashboard Item",
			filters={"parent": ["in", list(widgets)], "parenttype": "Dashboard"},
			pluck="parent",
		)
	)
	return {name: n for name, n in widgets.items() if name not in with_items}


def _worked_with(metrics: list[dict], limit: int | None = DOCTYPES_SHOWN) -> list[str]:
	"""The DocTypes the user opened most in the last 90 days (Route History): a list or form counts
	for its DocType, a dashboard for each DocType its charts read. Then those the team's metrics
	count, most used first, so a new user with no history still gets a list."""
	scores = {}
	dashboards = {}
	for row in frappe.get_all(
		"Route History",
		fields=["route", {"COUNT": "name", "as": "count"}],
		filters={"user": frappe.session.user, "creation": [">", frappe.utils.add_days(None, -90)]},
		group_by="route",
		order_by="count desc",
		limit=200,
	):
		parts = (row.route or "").split("/")
		if len(parts) >= 2 and parts[0] in ("List", "Form"):
			scores[parts[1]] = scores.get(parts[1], 0) + row.count
		elif len(parts) == 2 and parts[0] == "dashboard-view":
			dashboards[parts[1]] = row.count
	for name, count in dashboards.items():
		for doctype in _dashboard_doctypes(name):
			scores[doctype] = scores.get(doctype, 0) + count

	ordered = most_first(scores)
	by_use = sorted((m for m in metrics if m.get("doctype")), key=lambda m: -(m.get("charts") or 0))
	for m in by_use:
		if m["doctype"] not in ordered:
			ordered.append(m["doctype"])
	return _explorable(ordered)[:limit]


def most_first(scores: dict) -> list[str]:
	"""The names by score, most first, and a tie by name: the database returns tied routes in no set
	order, and home and the Source picker read this list in two requests (critic 7 #23)."""
	return sorted(scores, key=lambda d: (-scores[d], d))


def _dashboard_doctypes(dashboard: str) -> set[str]:
	"""The DocTypes a dashboard's charts count rows of."""
	charts = frappe.get_all(
		"Dashboard Item",
		filters={"parent": dashboard, "parenttype": "Dashboard", "item_type": "Chart"},
		pluck="chart",
	)
	doctypes = set()
	for c in frappe.get_all("Chart", filters={"name": ["in", charts or [""]]}, fields=["spec", "chart_type"]):
		if spec := _parsed(c.spec, c.chart_type):
			doctypes |= spec_doctypes(spec)
	return doctypes


def _explorable(names: list[str]) -> list[str]:
	"""Those of `names` that are data tables the user may read, in the order given."""
	if not names:
		return []
	meta = {
		d.name: d
		for d in frappe.get_all(
			"DocType",
			filters={"name": ["in", names]},
			fields=["name", "module", "istable", "issingle", "is_virtual"],
		)
	}
	modules = {
		m.name: m.app_name
		for m in frappe.get_all(
			"Module Def",
			filters={"name": ["in", {d.module for d in meta.values()}]},
			fields=["name", "app_name"],
		)
	}
	kept = []
	for name in names:
		d = meta.get(name)
		if not d or d.istable or d.issingle or d.is_virtual:
			continue
		if modules.get(d.module) == MACHINERY_APP and d.module not in KEPT_MODULES:
			continue
		if frappe.has_permission(name, "read"):
			kept.append(name)
	return kept


def _with_counts(names: list[str]) -> list[dict]:
	"""Each DocType with the number of rows the user can see in it, as its list view counts them: up
	to `COUNT_UPPER_BOUND`, which reads as more than one fewer."""
	doctypes = []
	for name in names:
		try:
			q = frappe.qb.get_query(name, fields=["name"], ignore_permissions=False)
		except frappe.PermissionError:
			continue
		count = capped_count(q)
		# `capped`: the count stopped there, as Desk's list view counts
		doctypes.append({"name": name, "count": count, "capped": count >= COUNT_UPPER_BOUND})
	return doctypes
