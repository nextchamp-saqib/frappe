# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The Insights page's own whitelisted methods: what its screens call. Not an API: any of them may
change in any release. A script or an app calls `frappe.analytics.run`, `run_metric` and `run_chart`,
or the whitelisted `frappe.analytics.api.query` and `get_chart_data`.

Each method checks that Insights is on first. Reads are `@frappe.read_only()`.
"""

import itertools
import json
import re
from dataclasses import replace

import frappe
from frappe import _, _lt
from frappe.analytics import (
	breakdown,
	check_enabled,
	datasets,
	engine,
	frappe_sites,
	links,
	standard,
	steps,
)
from frappe.analytics import columns as saved_columns
from frappe.analytics import rows as point_rows
from frappe.analytics.api import (
	CHARTS_READ,
	MAX_PAGE,
	STANDARD_FIELDS,
	_denied_sources,
	_locked_message,
	_parsed,
	chart_access,
	chart_of,
	chart_result,
	clean_filters,
	condition_in_words,
	condition_words,
	dataset_named_field,
	describe,
	describe_dataset,
	doctype_rows,
	filters_for_chart,
	linked_fields,
	locked_listed,
	query_result,
	read_apart,
	read_chart,
	run_options,
	saved_fields,
	step_rows,
	with_dataset_reads,
	with_why_empty,
)
from frappe.analytics.doctype.chart.chart import hide_values
from frappe.analytics.doctype.custom_dashboard import custom_dashboard
from frappe.analytics.engine import COUNT_UPPER_BOUND, capped_count, spec_doctypes
from frappe.analytics.links import Links
from frappe.analytics.periods import range_bounds, range_filters
from frappe.analytics.rows import readable_formula
from frappe.analytics.spec import (
	AggregateMetric,
	AllOf,
	AnyOf,
	Arithmetic,
	Convert,
	Filter,
	FormulaMetric,
	Rows,
	SavedMetric,
	Spec,
	dump,
	dump_dashboard_filters,
	dump_period,
	dump_rows,
	dump_stored_metric,
	key_of,
	leaves,
	loads,
	parse,
	parse_dashboard_compare,
	parse_dashboard_filters,
	parse_filters,
	parse_period,
	parse_range,
	parse_rows,
	parse_source,
	parse_steps,
	parse_stored_metric,
	periods_back,
	refuse,
	saved_parts,
	variant_of,
	without_values,
)
from frappe.analytics.terms import (
	DATE_TYPES,
	MAX_FORMULA_DEPTH,
	NUMERIC_TYPES,
	local_dict,
	search_likes,
)
from frappe.analytics.usage import dataset_users, metric_users
from frappe.core.doctype.user_permission.user_permission import get_user_permissions
from frappe.model import no_value_fields, table_fields
from frappe.permissions import get_doctypes_with_read, validate_desk_user
from frappe.rate_limiter import rate_limit
from frappe.utils import strip_html

# a search answers at most this many metrics
SEARCH_LIMIT = 100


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
	compare: str | None = None,
) -> dict:
	"""A spec's whole result, as the page draws it, with why it is empty: `frappe.analytics.api.query`'s
	arguments, the engine's dict. A refused number is an answer here (`refused`, `not_permitted`), for
	the page to say."""
	check_enabled()
	return query_result(
		spec,
		filters,
		time_range,
		compare_to_date,
		interval,
		totals,
		draft_filters,
		number,
		apart,
		True,
		compare=compare,
	)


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
	compare: str | None = None,
	fresh: bool | int = False,
) -> dict:
	"""A saved Chart and its whole result, as a card draws it (`frappe.analytics.api.chart_result`):
	`chart`, `run`, and `result`, or `locked` with the reason. `fresh`: its card's Refresh, so
	nothing a far source keeps is shown (`far_cache`)."""
	check_enabled()
	frappe.local.analytics_fresh = bool(frappe.utils.cint(fresh))
	try:
		return chart_result(
			chart,
			filters,
			time_range,
			dashboard,
			interval,
			start,
			page_length,
			way,
			draft_filters,
			apart,
			True,
			compare=compare,
		)
	finally:
		frappe.local.analytics_fresh = False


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
	spec, point = parse(spec), loads(point)
	options = run_options(filters, time_range, interval=interval, record_filters=records)
	if set((point or {}).get("group") or {}) - {g.key for g in spec.group_by}:
		# a point of a group the spec has not: the card read the chart apart, one number per
		# currency (`read_apart`), and its rows are those of the way it took
		spec, _result = read_apart(spec, engine.run(spec, options), options)
	return point_rows.rows(spec, point, metric, start=start, limit=limit, options=options)


@frappe.whitelist()
@frappe.read_only()
def get_breakdown_columns(spec: str | dict, metric: str | None = None) -> list[dict]:
	"""The columns a reader may open a figure of the chart by (`frappe.analytics.breakdown`)."""
	check_enabled()
	return breakdown.columns(parse(spec), metric)


@frappe.whitelist()
@frappe.read_only()
def get_point_breakdown(
	spec: str | dict,
	by: str,
	metric: str | None = None,
	point: str | dict | None = None,
	filters: str | dict | list | None = None,
	time_range: str | dict | None = None,
	interval: str | None = None,
	dashboard: str | None = None,
	chart: str | None = None,
	record_filters: str | list | None = None,
) -> dict:
	"""The figure at a point of a chart by another column, as `get_point_rows` reads its rows: a
	card's `record_filters` reach each source by the map of `dashboard`. Its `spec` opens a row of
	it a level deeper (its rows, or another column)."""
	check_enabled()
	records = ()
	if dashboard and chart and record_filters:
		_plain, records = filters_for_chart(dashboard, chart, loads(record_filters))
	spec, point = parse(spec), loads(point) or {}
	options = run_options(filters, time_range, interval=interval, record_filters=records)
	if set(point.get("group") or {}) - {g.key for g in spec.group_by}:
		# a point of a group the spec has not: the card read the chart apart (`get_point_rows`)
		spec, _result = read_apart(spec, engine.run(spec, options), options)
	out = breakdown.breakdown(spec, point, by, metric, options=options)
	return {**out, "spec": dump(out["spec"])}


# charts


@frappe.whitelist()
@frappe.read_only()
def get_chart(name: str) -> dict:
	"""A saved Chart as Explore opens it, without its result."""
	check_enabled()
	doc = frappe.read_doc("Chart", name)
	# `standard`: an app's, which no role changes here
	out = {**chart_of(doc), "can_write": can_change(doc), "standard": standard.is_locked(doc)}
	spec, refused = read_chart(doc)
	if refused:
		out["locked"] = refused
	elif denied := chart_access(spec):
		out["locked"] = _locked_message(denied)
	return out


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


def can_change(doc, ptype: str = "write") -> bool:
	"""Whether the user may change `doc`: its permission, and never a standard one outside developer
	mode, Administrator included, whom permissions do not stop."""
	return frappe.has_permission(doc.doctype, ptype, doc) and not standard.is_locked(doc)


def readable_doc(doctype: str, name: str):
	"""`name`, for one who may read it as its page does, else the refusal. A Dataset has a gate of its
	own beside its DocType's (`datasets.need_read`: its role list, or its steps): its readers by role
	read it on its page, not as a document."""
	if doctype == "Dataset" and not frappe.has_permission(doctype, "read", name):
		datasets.need_read(name)
		return frappe.get_doc(doctype, name)
	return frappe.read_doc(doctype, name)


@frappe.whitelist()
@frappe.read_only()
def get_permissions(doctype: str, name: str) -> dict:
	"""What the user may do to a Metric, Chart, Dataset or Dashboard, for its menus: a standard one is
	neither changed nor deleted outside developer mode, Administrator's included, as the server
	refuses. `make_standard`: whether they may ship it with an app."""
	check_enabled()
	if doctype not in standard.LOCKED:
		frappe.throw(_("Not a DocType of Insights: {0}").format(doctype), frappe.PermissionError)
	doc = readable_doc(doctype, name)
	return {
		"read": True,
		"write": can_change(doc),
		"delete": can_change(doc, "delete"),
		"create": bool(frappe.has_permission(doctype, "create")),
		"make_standard": standard.can_make_standard(doc),
	}


@frappe.whitelist(methods=["POST"])
def make_standard(doctype: str, name: str, module: str) -> dict:
	"""Ship the site's own Metric, Chart, Dataset or Dashboard with the app of `module`, in developer
	mode: it becomes standard, and its save writes its file. A Chart first takes its title as its name,
	as a standard Chart is named; the Dashboards that hold it follow. Returns its name."""
	check_enabled()
	if doctype not in standard.LOCKED:
		frappe.throw(_("Not a DocType of Insights: {0}").format(doctype), frappe.PermissionError)
	doc = frappe.get_doc(doctype, name)
	if not standard.can_make_standard(doc):
		frappe.throw(
			_("In developer mode, a System Manager ships a {0} with an app").format(_(doctype)),
			frappe.PermissionError,
			title=_("Not Standard"),
		)
	if doctype == "Chart" and (doc.chart_name or "").strip() != doc.name:
		title = doc.chart_name.strip()
		if frappe.db.exists("Chart", title):
			frappe.throw(
				_("Another Chart is named {0}: give this one another title first").format(frappe.bold(title)),
				frappe.DuplicateEntryError,
				title=_("Title Taken"),
			)
		frappe.rename_doc("Chart", doc.name, title, force=True)
		doc = frappe.get_doc("Chart", title)
	doc.is_standard = 1
	doc.module = module
	doc.save()
	return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def duplicate(doctype: str, name: str) -> dict:
	"""A copy of a Metric, Chart, Dataset or Dashboard the user may read, as the site's own: what
	changes a standard one. It is named "<title> (copy)", and is never standard, nor certified."""
	check_enabled()
	if doctype not in standard.LOCKED:
		frappe.throw(_("Not a DocType of Insights: {0}").format(doctype), frappe.PermissionError)
	doc = frappe.read_doc(doctype, name)
	if doctype == "Chart" and (spec := read_chart(doc)[0]) and (denied := chart_access(spec)):
		# a copy of a chart the user may not compute would be theirs, and locked to them all the same
		frappe.throw(_locked_message(denied), frappe.PermissionError, title=_("Not Duplicated"))
	copy = frappe.copy_doc(doc)
	copy.is_standard = 0
	copy.module = None
	if doctype == "Metric":
		copy.certified = 0
	if doctype == "Dashboard":
		copy.is_default = 0
	title = doc.meta.title_field
	# the title is cut so the mark fits the 140 characters of a name
	original = (doc.get(title) or doc.name)[:120]
	wanted = _("{0} (copy)").format(original)
	# a Chart's name is a hash: only the others take their title as their name
	n = 2
	while doctype != "Chart" and frappe.db.exists(doctype, wanted):
		wanted = _("{0} (copy {1})").format(original, n)
		n += 1
	copy.set(title, wanted)
	copy.insert()
	return {"name": copy.name}


# dashboards


@frappe.whitelist()
@frappe.read_only()
def get_dashboard(name: str) -> dict:
	check_enabled()
	# with the site's layer over a shipped one: a reader sees the one dashboard, and nothing of it
	doc = custom_dashboard.read(name)
	customize = custom_dashboard.may_customize(doc)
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
		if customize:
			# the site's own card, and a shipped one it changed: Reset this card
			row["added"] = item.flags.added or False
			row["customized"] = item.flags.customized or False
			row["fixed"] = not row["added"]
		if item.item_type == "Chart" and item.chart:
			charts += 1
			if not frappe.db.exists("Chart", item.chart):
				# a chart deleted under the dashboard (an app's update, a delete that skipped the
				# check): its card says so, and Edit takes it off; the other cards still load
				why, denied = None, []
				locked, refused = locked + 1, refused + 1
				row["locked"] = _("Its chart {0} was deleted. Remove this card from the dashboard.").format(
					item.chart
				)
			elif frappe.has_permission("Chart", "read", item.chart):
				# as its reader sees it: a locked chart without its values (`Chart.apply_fieldlevel_read_permissions`)
				chart = frappe.read_doc("Chart", item.chart)
				row["chart_doc"] = chart_of(chart)
				if customize:
					# a card whose chart Customize may change: the site's own, on its own chart
					row["fixed"] = not (row["added"] and can_change(chart))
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
		# what every Number card compares with while it is set: "year"; none is each card's own
		"compare": parse_dashboard_compare(doc.get("filters_json")),
		# the interval the bar's "Show by" starts on; none shows no "Show by"
		"time_interval": (doc.get("time_interval") or "").lower() or None,
		# the period the bar opens on (a spec range, "any" or none); the address overrides it for one visit
		"time_range": dump_period(parse_period(doc.get("time_range"))),
		"items": items,
		"can_write": can_change(doc),
		"can_delete": can_change(doc, "delete"),
		# who made it: one who may change another's dashboard is told whose it is (std 8)
		"owner": doc.owner,
		"owner_name": frappe.utils.get_fullname(doc.owner),
		# what Edit's Save sends back (`save_as_read`)
		"modified": str(doc.modified),
		"charts": charts,
		"usable": charts - locked,
	}
	if customize:
		# Edit reads Customize and saves to the site's layer (`save_customization`)
		layer = doc.flags.layer
		out["customize"] = {
			"customized": bool(layer),
			# what Save sends back, as `modified` is for the dashboard itself, and who changed it last
			"modified": str(layer.modified) if layer else None,
			"modified_by": layer.modified_by if layer else None,
			"modified_by_name": frappe.utils.get_fullname(layer.modified_by) if layer else None,
			# the app's cards, for Reset this card and a hidden card brought back
			"shipped": doc.flags.shipped
			if layer
			else [custom_dashboard._card(i) for i in doc.get("items") or []],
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


@frappe.whitelist(methods=["POST"])
def save_customization(dashboard: str, values: str | dict, modified: str | None = None) -> dict:
	"""Keep Customize's dashboard as the site's layer over the shipped `dashboard`: only what differs
	from the app's (`custom_dashboard.save`). A layer changed since `modified` is not overwritten."""
	check_enabled()
	values = loads(values)
	if not isinstance(values, dict):
		frappe.throw(_("The values to save must be a JSON object"), title=_("Not saved"))
	layer = custom_dashboard.save(dashboard, values, modified)
	return {"customized": bool(layer)}


@frappe.whitelist(methods=["POST"])
def reset_customization(dashboard: str) -> None:
	"""Delete the site's layer over the shipped `dashboard`: it is the app's again."""
	check_enabled()
	# before anything is read, so a reader learns nothing of a layer
	frappe.has_permission("Custom Dashboard", "delete", throw=True)
	frappe.has_permission("Dashboard", "read", dashboard, throw=True)
	custom_dashboard.reset(dashboard)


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
		for d in frappe.get_list(
			"Dashboard", fields=["name", "is_standard"], order_by="modified desc", limit=100
		)
		if frappe.has_permission("Dashboard", "write", d.name)
		and not (d.is_standard and not standard.changes_allowed())
	]
	counts = _chart_counts(names, _spec_checker())
	names = [
		n for n in names if not ((c := counts.get(n)) and (not c["new"] or (c["charts"] and not c["opens"])))
	]
	return {"dashboards": names, "can_create": frappe.has_permission("Dashboard", "create")}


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


def filters_json_for_user(filters_json: str | None) -> str | None:
	"""`Dashboard.filters_json` as the user reads it in the form and the REST API: each default as the
	page shows it (`_defaults_for_user`), so a single read names no record their User Permissions
	forbid. A save of it keeps the stored one (`keep_shown_defaults`). Text this version cannot read,
	such as Desk's own, is left as it is."""
	try:
		filters = parse_dashboard_filters(filters_json)
		compare = parse_dashboard_compare(filters_json)
	except (ValueError, frappe.ValidationError):
		frappe.clear_last_message()
		return filters_json
	shown = [_default_for_user(f) for f in filters]
	if shown == filters:
		return filters_json
	return json.dumps(dump_dashboard_filters(shown, compare), indent=1, ensure_ascii=False)


def filter_defaults_for_user(defaults: dict, filters: list[dict]) -> dict:
	"""A site's defaults over a shipped dashboard's `filters` (`Custom Dashboard.filter_defaults`, by
	fieldname), each as the page shows it (`_defaults_for_user`)."""
	of = {f.get("fieldname"): f for f in filters}
	return {
		k: _default_for_user({**of[k], "default": v}).get("default") if k in of else v
		for k, v in defaults.items()
	}


def _default_for_user(f: dict) -> dict:
	"""One stored filter by `_defaults_for_user`, which reads filters as `clean_filters` leaves them:
	one with no default is left as it is."""
	return _defaults_for_user([f])[0] if f.get("default") not in (None, "", []) else f


def keep_shown_defaults(filters: list[dict], stored: list[dict]) -> list[dict]:
	"""The filters a person saves, where a default left as `get_dashboard` showed it to them keeps the
	stored one: one their User Permissions forbid was shown as one they may use, and is not theirs
	to drop for everyone (`_defaults_for_user`)."""
	shown = {f.get("fieldname"): f.get("default") for f in _defaults_for_user(clean_filters(stored))}
	kept = {f.get("fieldname"): f.get("default") for f in stored}
	plain = lambda v: frappe.as_json(None if v in (None, "", []) else v)  # noqa: E731
	return [
		{**f, "default": kept[f["fieldname"]]}
		if f.get("fieldname") in kept and plain(f.get("default")) == plain(shown.get(f["fieldname"]))
		else f
		for f in filters
	]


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
				if f["fieldname"] in ("name", "owner"):
					continue
				if f["fieldtype"] not in ("Link", "Select", "Date") or f["fieldname"] in seen:
					continue
				if f.get("via") and not _path_filter(doctype, f, used):
					continue
				seen.add(f["fieldname"])
				entry = fields.setdefault(
					f["fieldname"],
					{
						"fieldname": f["fieldname"],
						# a field one link away by its path, "Customer > Territory"
						"label": f["label"].replace(": ", " \u203a ", 1) if f.get("via") else f["label"],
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
	# a card's own columns before any path, so a filter is named by a column a card has (`partner`),
	# not by the path another card reaches it by (`account_partner`)
	counted, reached = set(), set()
	for paths in (False, True):
		for i, spec in enumerate(parsed):
			if spec:
				add_dataset_columns(
					spec, fields, paths=paths, counted=counted, reached=reached, card=i, used=used
				)
	for f in fields.values():
		f.pop("_columns_of", None)
	# a Select without options has nothing to pick from
	usable = [f for f in fields.values() if f["fieldtype"] != "Select" or f.get("options")]
	return sorted(usable, key=lambda f: (-f["charts"], f["label"]))


def _path_filter(doctype: str, f: dict, used: set[str]) -> bool:
	"""Whether a DocType card's field one link away (`customer.territory`) is a dashboard filter:
	a Link or a Select its record's list filters by (in its standard filters), through a Link the
	card's own list filters by or a card groups or filters by. Every field of every linked record
	would bury the few a person filters by."""
	hop, _dot, rest = f["fieldname"].partition(".")
	if "." in rest:
		return False
	meta = frappe.get_meta(doctype)
	link = meta.get_field(hop)
	if not link or link.fieldtype != "Link" or not (hop in used or link.in_standard_filter):
		return False
	target = frappe.get_meta(link.options).get_field(rest) if link.options else None
	return bool(target and target.in_standard_filter)


# a text column is a filter's list when its rows hold this many values or fewer (Product, Kind,
# Country), not when each row holds its own (a name, a note)
FEW_VALUES = 30


def few_values(dataset: str, column: str) -> bool:
	"""Whether a Dataset's text column holds few values (`FEW_VALUES`), as a Select's options are
	few: a dashboard filter lists them. Asked once per request."""
	answers = local_dict("analytics_few_values")
	if (dataset, column) not in answers:
		try:
			source = datasets.source(f"dataset:{dataset}", dataset)
			n = source.con.execute(
				f"SELECT count(DISTINCT {steps.quoted(column)}) FROM ds WHERE {steps.quoted(column)} IS NOT NULL"
			).fetchone()[0]
			answers[(dataset, column)] = 0 < n <= FEW_VALUES
		except Exception:
			# a Dataset that does not read now offers no list; its other filters stay
			frappe.clear_last_message()
			answers[(dataset, column)] = False
	return answers[(dataset, column)]


def add_dataset_columns(
	spec, fields: dict, paths: bool = False, counted=None, reached=None, card=None, used=()
) -> None:
	"""The Link, Select and Date columns of the Datasets a card reads, as a dashboard filter offers
	them (owner's call, ticket 209): a column of the same label and type in another card's Dataset is
	the same filter, and Links to one target are one filter, a Dataset's key column being a Link to
	itself. Each such filter keeps the column of each Dataset whose column is not its `fieldname`
	(`columns`), so it reaches every card that has one. A column whose fieldname a DocType card's
	field already offers joins that one, as a filter reaches a card by its fieldname."""
	counted = set() if counted is None else counted
	reached = set() if reached is None else reached
	card = id(spec) if card is None else card
	for name in sorted(engine.spec_datasets(spec)):
		if not datasets.can_read(name):
			continue
		doc = frappe.get_cached_doc("Dataset", name)
		# its saved columns too (Analytics Column), as its own: "First Paid" filters every card on it
		saved = [frappe._dict(f, link_to=None) for f in saved_fields("Dataset", name)]
		declared = datasets.declared(name)
		columns = (
			path_columns(declared, name, used) if paths else [(c, c.fieldname) for c in [*declared, *saved]]
		)
		# a DocType's Dataset offers what its DocType offers on its own site: its Links, Selects and
		# dates, and, through a Link, the fields the far list filters by (`_path_filter`)
		synced = frappe_sites.standard_filters(name) is not None
		for c, own in columns:
			if c.fieldtype == "Data" and synced:
				continue
			if c.fieldtype == "Data" and c.fieldname != doc.key_column:
				# a text column of few values, as a Select: its filter lists the values its rows hold
				# (`search_dataset_keys`), one filter with that column reached through a Link
				of = c.get("of_dataset") or name
				if c.get("is_key") or not few_values(of, c.get("own_column") or c.fieldname):
					continue
				c = frappe._dict(c, values_of=of, values_column=c.get("own_column") or c.fieldname)
			elif c.get("is_key"):
				continue
			if own == doc.key_column:
				# keyed by its Dataset, never `name`, which every DocType card has; named by its own
				# label ("Bill"), its Dataset said beside it (ticket 211)
				c = frappe._dict(
					c,
					fieldtype="Link",
					link_to="Dataset",
					options=name,
					fieldname=frappe.scrub(name),
				)
			if c.fieldtype not in ("Link", "Select", "Date") and not c.get("values_of"):
				continue
			if c.get("values_of"):
				group = ("values", c.values_of, c.values_column)
			elif c.fieldtype == "Link":
				group = ("Link", c.link_to or "DocType", c.options)
			else:
				group = (c.fieldtype, c.label)
			# the column of a Dataset this is: a Select reached by a path (Account > Kind) is the filter
			# a card's own Select of that column already is, not a second one (ticket 221, item 6)
			column_of = (c.get("of_dataset") or name, c.get("own_column") or c.fieldname)
			entry = next(
				(
					f
					for f in fields.values()
					if f.get("group") == group
					or (c.fieldtype == "Select" and column_of in f.get("_columns_of", ()))
					or (not f.get("group") and joins(f, c))
				),
				None,
			)
			if entry is None:
				# a DocType card's field of that name is another filter: this one is named apart
				fieldname = (
					c.fieldname if c.fieldname not in fields else f"{frappe.scrub(name)}_{c.fieldname}"
				)
				entry = fields.setdefault(
					fieldname,
					{
						"fieldname": fieldname,
						"label": c.label,
						"fieldtype": c.fieldtype,
						"options": c.options,
						"dataset": True,
						"group": group,
						"charts": 0,
					},
				)
				if c.link_to == "Dataset":
					entry["link_to"] = "Dataset"
					entry["of_dataset"] = c.options
				if c.get("values_of"):
					entry.update(values_of=c.values_of, values_column=c.values_column)
			if (id(entry), name, card) in reached:
				# a card's Dataset reaches a filter once: by its own column before a path (`account`,
				# not `workspace.account`)
				continue
			reached.add((id(entry), name, card))
			if c.fieldtype == "Select" and column_of not in entry.setdefault("_columns_of", []):
				entry["_columns_of"].append(column_of)
			if own != entry["fieldname"]:
				entry.setdefault("columns", {})[name] = own
			# the Datasets it is a column of, which + Filter lists it under (216's ux 6)
			if name not in entry.setdefault("datasets", []):
				entry["datasets"].append(name)
			if (id(entry), card) not in counted:
				counted.add((id(entry), card))
				entry["charts"] += 1


def path_columns(declared, name: str | None = None, used=()) -> list[tuple]:
	"""The columns one Link away of a Dataset with these columns, as a dashboard filter offers them:
	for a Link to a Dataset (Account), that Dataset's Links, Selects and text columns, named by the
	path ("Account > Country", fieldname `account_country`), each with its path as the column a card
	filters on (`account.country`). A Link's target's key column is the Link itself, so it is
	none. A DocType's Dataset (`name`) follows its far list's filters, as a DocType card's
	`_path_filter`: a Link it filters by or a card groups or filters by (`used`), to the fields its
	target's list filters by."""
	own_filters = frappe_sites.standard_filters(name) if name else None
	out = []
	for link in declared:
		if (
			link.fieldtype != "Link"
			or link.get("link_to") != "Dataset"
			or not datasets.can_read(link.options)
			or (own_filters is not None and link.fieldname not in own_filters and link.fieldname not in used)
		):
			continue
		key = frappe.get_cached_doc("Dataset", link.options).key_column
		target_filters = frappe_sites.standard_filters(link.options) if own_filters is not None else None
		for t in datasets.declared(link.options):
			if t.fieldtype not in ("Link", "Select", "Data"):
				continue
			if target_filters is not None and t.fieldname not in target_filters:
				continue
			c = frappe._dict(
				t,
				fieldname=frappe.scrub(f"{link.fieldname}_{t.fieldname}"),
				label=f"{link.label or link.fieldname} \u203a {t.label or t.fieldname}",
				of_dataset=link.options,
				own_column=t.fieldname,
				is_key=t.fieldname == key,
			)
			out.append((c, f"{link.fieldname}.{t.fieldname}"))
	return out


def joins(field: dict, c) -> bool:
	"""Whether a Dataset's column is a DocType card's field as a filter: the same name and type, and
	a Link to the same DocType."""
	if field["fieldname"] != c.fieldname or field["fieldtype"] != c.fieldtype:
		return False
	return c.fieldtype != "Link" or (c.link_to != "Dataset" and field.get("options") == c.options)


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
def sources_grouped_by(kind: str, names: str | list, fields: str | list, by_date: bool | int = False) -> list:
	"""Of the DocTypes or Datasets `names`, those a value can be read from beside a chart grouped by
	`fields`: each has every one of them, or a path to it through its Links, as the engine asks
	when it reads a value of another source (`Links.has`, `engine.dataset_has`). Grouped by a
	period, a Dataset needs a date column; a DocType has its creation date."""
	check_enabled()
	names = frappe.parse_json(names) if isinstance(names, str) else names
	fields = frappe.parse_json(fields) if isinstance(fields, str) else fields
	if len(names) > 2000:
		frappe.throw(_("Ask for at most 2000 at once"))
	out = []
	for name in names:
		try:
			if kind == "Dataset":
				columns = {c.fieldname: c for c in datasets.declared(name)}
				if frappe.utils.cint(by_date) and not any(
					c.fieldtype in ("Date", "Datetime") for c in columns.values()
				):
					continue
				if all(engine.dataset_has(columns, f, {}) for f in fields):
					out.append(name)
			elif kind == "DocType":
				own = Links(name)
				if all(own.has(f) for f in fields):
					out.append(name)
		except (frappe.PermissionError, frappe.DoesNotExistError, frappe.ValidationError):
			frappe.clear_last_message()
	return out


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


# a result saved as a Dataset (`mvp/remaining-gaps-design.md` part 4)


def result_dataset(spec: str | dict, name: str = "", refresh: str = "Live"):
	"""An unsaved Dataset defined in the steps `spec`, as "Save as Dataset" would save it."""
	return frappe.get_doc(
		{
			"doctype": "Dataset",
			"dataset_name": name or _("New Dataset"),
			"kind": "Query",
			"spec": spec if isinstance(spec, str) else json.dumps(spec),
			"refresh": refresh,
		}
	)


@frappe.whitelist()
@frappe.read_only()
def can_make_dataset() -> bool:
	"""Whether the user may write a Dataset's SQL, table or file (a System Manager). One who may
	save a Chart saves only a result as a Dataset, from Explore."""
	check_enabled()
	return "System Manager" in frappe.get_roles()


@frappe.whitelist()
@frappe.read_only()
def describe_result(spec: str | dict) -> dict:
	"""What "Save as Dataset" would make of a step's result, for its dialog: its columns, each with
	its meaning (a Link's target, an amount's currency, the Metric whose value it is), what it has a
	row for each of, the key it may have (the one field it is grouped by), and whether the user may
	store it for others."""
	check_enabled()
	frappe.has_permission("Dataset", "create", throw=True)
	doc = result_dataset(spec)
	parsed = datasets.parsed_spec(doc)
	# its columns without its values: a heavy result is read by its save and refresh, not here
	columns = datasets.spec_columns(doc, only_columns=True)
	for c in columns:
		if c.get("metric"):
			c["description"] = frappe.db.get_value("Metric", c["metric"], "description") or ""
	return {
		"columns": columns,
		"rows_for": datasets.grouped_words(parsed),
		"key": datasets.spec_key(parsed),
		"can_store": "System Manager" in frappe.get_roles(),
	}


@frappe.whitelist()
def save_as_dataset(
	name: str,
	spec: str | dict,
	description: str | None = None,
	refresh: str = "Live",
	key_column: str | None = None,
	roles: str | list | None = None,
) -> dict:
	"""A step's result saved as a Query Dataset defined in its steps: Live, read as each reader, or,
	for one who may make Datasets, Stored and read as the system for the roles listed."""
	check_enabled()
	doc = result_dataset(spec, (name or "").strip(), refresh)
	doc.description = description or None
	doc.key_column = key_column or None
	for role in loads(roles) if isinstance(roles, str) else roles or ():
		doc.append("roles", {"role": role})
	doc.insert()
	return {"name": doc.name}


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
		"key_column": doc.key_column,
		"modified": doc.modified,
		# its source's title only: never its host, the table or the SQL
		"data_source": doc.data_source,
		"can_write": datasets.may_write(doc) and not standard.is_locked(doc),
	}
	if doc.spec:
		out["refresh"] = doc.refresh
		# defined in a chart's steps, opened there: a Stored one's readers read its rows, not its steps
		if out["can_write"] or datasets.is_live_spec(doc):
			out["spec"] = json.loads(doc.spec)
	if standard.is_locked(doc):
		# whose it is, for its readers too: `who_can_change` reads the DocType, which they may not
		out["standard"] = standard.app_title(doc.module)
		# a copy holds its query: only for one who may read the document
		out["can_duplicate"] = bool(
			frappe.has_permission("Dataset", "create") and frappe.has_permission("Dataset", "read", doc)
		)
	if out["can_write"] or "System Manager" in frappe.get_roles():
		out["doc"] = frappe.get_doc("Dataset", name).as_dict()
		# another database's tables are no DocType's
		out["reads"] = [] if doc.data_source or doc.kind == "Query" else datasets.doctypes_read(doc.query)
		out["stored"] = stored_state(name)
		if doc.kind == "Query":
			out["wider_readers"] = datasets.wider_readers(doc)
	return out


def stored_state(name: str) -> dict:
	"""How a Dataset's rows are kept, for its page: Live or Stored, how often, and of its last
	refresh when, how long, how many rows and the file's size, or why it failed; whether one is
	queued or running now. A Query Dataset's rows are as of its oldest input's (`as_of`)."""
	doc = frappe.get_doc("Dataset", name)
	path = datasets.stored_file(doc)
	return {
		"as_of": datasets.stored_as_of(path) if path and doc.kind == "Query" else None,
		"refresh": doc.refresh,
		"refresh_every": doc.refresh_every,
		"last_refreshed": doc.last_refreshed,
		"refreshed_rows": doc.refreshed_rows,
		"refresh_seconds": doc.refresh_seconds,
		"last_error": doc.last_error,
		"size": datasets.stored_size(doc),
		"refreshing": doc.refresh == "Stored" and datasets.refreshing(name),
	}


@frappe.whitelist()
def refresh_dataset(name: str) -> dict:
	"""Refresh now: a System Manager asks for a Stored Dataset's refresh, on the `long` queue."""
	check_enabled()
	datasets.only_writers()
	if frappe.db.get_value("Dataset", name, "refresh") != "Stored":
		frappe.throw(_("Dataset {0} reads live: it has no stored rows to refresh").format(frappe.bold(name)))
	datasets.enqueue_refresh(name)
	return stored_state(name)


@frappe.whitelist()
@frappe.read_only()
def get_stored_state(name: str) -> dict:
	"""`stored_state`, for a System Manager waiting on a refresh."""
	check_enabled()
	datasets.only_writers()
	return stored_state(name)


@frappe.whitelist()
@frappe.read_only()
def get_rate_sources() -> list[dict]:
	"""Where a Metric's "in one currency" can read its rates, for this user: Currency Exchange where
	the site has it, then the Datasets that hold rates (`datasets.RATE_COLUMNS`). Each with the
	currencies its rates can convert to, which the "In" list offers: both sides of each rate, since
	a row converts at 1 over the rate the other way (USD to INR also reads INR to USD)."""
	check_enabled()
	out = []
	if frappe.db.exists("DocType", "Currency Exchange") and links.can_read("Currency Exchange"):
		convert = Convert("", "Currency Exchange", "DocType")
		out.append(
			{
				"kind": "DocType",
				"name": "Currency Exchange",
				"label": _("Currency Exchange"),
				"to": rate_currencies(datasets.rate_rows(convert)),
			}
		)
	having = {}
	for c in frappe.get_all(
		"Dataset Column",
		filters={"parenttype": "Dataset", "fieldname": ["in", [*datasets.RATE_COLUMNS, "period"]]},
		fields=["parent", "fieldname"],
	):
		having.setdefault(c.parent, set()).add(c.fieldname)
	for name in sorted(having):
		if datasets.missing_rate_columns(having[name]) or not datasets.can_read(name):
			continue
		try:
			to = rate_currencies(datasets.rate_rows(Convert("", name)))
		except frappe.ValidationError:
			# its rows cannot be read now: offered, with no currency to convert to
			frappe.clear_last_message()
			to = []
		out.append({"kind": "Dataset", "name": name, "label": name, "to": to})
	return out


def rate_currencies(rates) -> list[str]:
	"""The currencies on either side of `rates` (an Arrow table with `f` and `t`)."""
	return sorted({c for c in (*rates.column("f").to_pylist(), *rates.column("t").to_pylist()) if c})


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
		fields=["name", "description", "query", "data_source", "kind", "modified", "modified_by"],
	)
	roles = {}
	inputs = {}
	if writer:
		# a Query Dataset reads its inputs, other Datasets, not DocTypes (ticket 215)
		for r in frappe.get_all(
			"Dataset Input",
			filters={"parenttype": "Dataset", "parent": ["in", names]},
			fields=["parent", "dataset"],
			order_by="idx asc",
		):
			inputs.setdefault(r.parent, []).append(r.dataset)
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
			if r.kind == "Query":
				d["reads_datasets"] = inputs.get(r.name, [])
			else:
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
	# a desk user who owns one read as each reader deletes it, so is asked too
	if not datasets.may_write(frappe.get_doc("Dataset", name)):
		frappe.only_for("System Manager")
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
	"duckdb_file",
	"file_name",
)


@frappe.whitelist(methods=["POST"])
def get_uploads_folder() -> str:
	"""The folder a Data Source's or a File Dataset's upload goes to: one never saved is removed
	after a day."""
	check_enabled()
	datasets.only_writers()
	return datasets.uploads_folder()


@frappe.whitelist()
@frappe.read_only()
def get_source_kinds() -> list[dict]:
	"""Every kind of Data Source (`sources.kinds`), with the settings it takes, its port, and what it
	needs that this server lacks; and whether the site config names an analytics folder."""
	check_enabled()
	datasets.only_writers()
	from frappe.analytics import sources

	folder = bool(frappe.conf.get("analytics_duckdb_folder"))
	return [
		{**k.as_dict(), "folder": folder} if k.name == "DuckDB" else k.as_dict()
		for k in sources.kinds().values()
	]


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
			"duckdb_file",
			"file_name",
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
		# the setting the last error points at, which the form marks
		"error_field": datasets.failure_field(doc.last_error),
		"modified": doc.modified,
		"datasets": frappe.get_all("Dataset", filters={"data_source": name}, pluck="name", order_by="name"),
		# a Frappe site's: set by its test, and its last sync
		"frappe_site": bool(doc.frappe_site),
		"sync_every": doc.sync_every,
		"keep_results": doc.keep_results,
		"site_apps": doc.site_apps,
		"metadata_synced_on": doc.metadata_synced_on,
		"metadata_error": doc.metadata_error,
		**(site_state(doc) if doc.frappe_site else {}),
	}


def site_state(doc) -> dict:
	"""A Frappe site source's page beyond its settings: who reads its Datasets (System Manager
	always), what the last sync changed by Dataset, and the Charts a gone far field broke."""
	names = frappe.get_all("Dataset", filters={"data_source": doc.name}, pluck="name")
	roles = (
		frappe.get_all(
			"Has Role",
			filters={"parenttype": "Dataset", "parent": ["in", names]},
			pluck="role",
			distinct=True,
			order_by="role",
		)
		if names
		else []
	)
	counts = frappe_sites.last_rows(doc.name)
	return {
		"readers": ["System Manager", *[r for r in roles if r != "System Manager"]],
		# each Dataset's rows as the far site last counted them, for a page that cannot read it now
		"last_rows": {
			d.name: counts.get(d.source_doctype)
			for d in frappe.get_all(
				"Dataset", filters={"data_source": doc.name}, fields=["name", "source_doctype"]
			)
		},
		"sync_changes": frappe.parse_json(doc.sync_changes) if doc.sync_changes else {},
		"broken": frappe_sites.gone_readers(doc.name),
	}


@frappe.whitelist(methods=["POST"])
def add_source_readers(name: str, roles: str | list) -> dict:
	"""Give roles the reading of every Dataset of a Data Source: the step after making a Frappe
	site's Datasets, which only a System Manager reads until then. Roles already there stay."""
	check_enabled()
	datasets.only_writers()
	roles = frappe.parse_json(roles) if isinstance(roles, str) else roles
	for role in roles:
		if not frappe.db.exists("Role", role):
			frappe.throw(_("Role {0} not found").format(frappe.bold(role)), frappe.DoesNotExistError)
	give_readers(name, roles)
	return get_data_source(name)


def give_readers(source: str, roles: list) -> None:
	for dataset in frappe.get_all("Dataset", filters={"data_source": source}, pluck="name"):
		doc = frappe.get_doc("Dataset", dataset)
		have = {r.role for r in doc.roles}
		added = [r for r in roles if r not in have]
		for role in added:
			doc.append("roles", {"role": role})
		if added:
			doc.save()


@frappe.whitelist(methods=["POST"])
def save_data_source(
	source: str | dict, password: str | None = None, name: str | None = None, test: bool | int = False
) -> dict:
	"""Save a Data Source from its page: a new one when `name` is not given. Its password changes
	only when one is given, so the page never holds the kept one. With `test`, its connection is
	tested as saved, which keeps the answer and whether it is a Frappe site."""
	check_enabled()
	datasets.only_writers()
	if isinstance(source, str):
		source = frappe.parse_json(source)
	values = {f: source.get(f) for f in (*SOURCE_FIELDS, "sync_every", "keep_results") if f in source}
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
	if frappe.utils.cint(test):
		doc.run_test()
	return get_data_source(doc.name)


@frappe.whitelist()
def get_site_doctypes(name: str, fresh: bool | int = False) -> dict:
	"""A Frappe site Data Source's DocTypes by app and module, each with about how many rows it has,
	its child tables, and the Dataset made of it (`frappe_sites.doctype_list`)."""
	check_enabled()
	from frappe.analytics import frappe_sites

	return frappe_sites.doctype_list(name, fresh=frappe.utils.cint(fresh))


@frappe.whitelist(methods=["POST"])
def make_site_datasets(name: str, picks: str | list) -> dict:
	"""A Dataset of each picked DocType of a Frappe site Data Source (`[{doctype, parent?}]`),
	readable by System Manager only until roles are granted. One made later takes the readers the
	source's Datasets have, so the page's Readers stay true."""
	check_enabled()
	from frappe.analytics import frappe_sites

	doc = frappe.get_doc("Data Source", name)
	readers = site_state(doc)["readers"][1:] if doc.get("frappe_site") else []
	made = frappe_sites.make(name, frappe.parse_json(picks) if isinstance(picks, str) else picks)
	if readers:
		give_readers(name, readers)
	return {"made": made, **frappe_sites.doctype_list(name)}


@frappe.whitelist(methods=["POST"])
def sync_site(name: str) -> dict:
	"""Sync now: read a Frappe site Data Source's metadata again and bring its Datasets in step."""
	check_enabled()
	from frappe.analytics import far_cache, frappe_sites

	out = frappe_sites.sync(name, fresh=True)
	# a person's Sync now: what its charts read is read anew too
	far_cache.forget(name)
	return {**out, "source": get_data_source(name)}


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
	from frappe.analytics import sources

	kind = sources.kinds().get(settings.database_type)
	if not kind:
		frappe.throw(_("Pick its database type"), title=_("Data Source"))
	settings.port = frappe.utils.cint(settings.port) or kind.default_port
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
	query: str | None = None,
	data_source: str | None = None,
	kind: str = "SQL",
	table: str | None = None,
	inputs: str | list | None = None,
	file: str | None = None,
	dataset: str | None = None,
	columns: str | list | None = None,
) -> dict:
	"""What an unsaved Dataset's query, table or file gives, for its writer (`datasets.preview`). A
	Dataset of a Frappe site's DocType (`dataset`) reads its own columns, as `columns` names them."""
	check_enabled()
	if dataset and frappe.db.get_value("Dataset", dataset, "source_doctype"):
		from frappe.analytics import frappe_sites

		return frappe_sites.preview(
			dataset, frappe.parse_json(columns) if isinstance(columns, str) else columns
		)
	return datasets.preview(
		query or "", data_source or None, kind, table, frappe.parse_json(inputs or "[]"), file or None
	)


@frappe.whitelist()
@frappe.read_only()
def describe_link(
	doctype: str | None = None,
	path: str | None = None,
	parent_doctype: str | None = None,
	dataset: str | None = None,
) -> dict:
	"""The fields a picker offers of a linked record: of the DocType the Link `path` of `doctype`
	leads to (at any depth, `project.customer`), or of `doctype` itself, followed from a step's
	result, each as `linked_fields` says the user may use it, and its Links' fields one level more
	(`via`), as `describe_source` gives a source's. It needs select on that DocType, not read: a
	linked record's fields are what `frappe.get_list` gives as `link.field`. A Link to a Dataset
	gives that Dataset's columns, as `describe_source` gives them, to a user who may read it."""
	check_enabled()
	if dataset:
		return {"dataset": dataset, "fields": describe_dataset(dataset)["fields"]}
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


@frappe.whitelist()
@frappe.read_only()
def search_dataset_keys(
	dataset: str, txt: str = "", limit: int = 50, column: str | None = None
) -> list[dict]:
	"""The keys of the rows of `dataset` the user reads, that hold `txt`: the values a filter on a
	Link to it picks from, as `search_link` gives a DocType's names. With `column`, the values of
	that text column instead, so its filter lists them as a Select's (ticket 215)."""
	check_enabled()
	source = datasets.source(f"dataset:{dataset}", dataset)
	if column:
		declared = next((c for c in datasets.declared(dataset) if c.fieldname == column), None)
		if not declared or declared.fieldtype not in ("Data", "Select"):
			frappe.throw(_("{0} has no text column {1}").format(dataset, frappe.bold(column)))
	elif not source.key_column:
		frappe.throw(datasets.no_key_words(dataset))
	key = f"CAST({steps.quoted(column or source.key_column)} AS VARCHAR)"
	title_column = None if column else frappe.get_cached_doc("Dataset", dataset).get("title_column")
	if title_column:
		# a row by its title, its key beside it: found by either (`title_column`)
		title = f"CAST({steps.quoted(title_column)} AS VARCHAR)"
		rows = source.con.execute(
			f"SELECT DISTINCT {key} AS k, {title} AS t FROM ds WHERE {key} IS NOT NULL"
			f" AND (contains(lower({key}), ?) OR contains(lower(coalesce({title}, '')), ?))"
			" ORDER BY t, k LIMIT ?",
			[(txt or "").lower(), (txt or "").lower(), min(int(limit), 500)],
		).fetchall()
		return [{"value": k, "label": t} if t else {"value": k} for k, t in rows]
	rows = source.con.execute(
		f"SELECT DISTINCT {key} AS k FROM ds WHERE {key} IS NOT NULL AND contains(lower({key}), ?)"
		" ORDER BY k LIMIT ?",
		[(txt or "").lower(), min(int(limit), 500)],
	).fetchall()
	return [{"value": r[0]} for r in rows]


@frappe.whitelist()
@frappe.read_only()
def dataset_titles(dataset: str, keys: str | list) -> dict:
	"""The titles of the rows of `dataset` with these keys, by key (`datasets.titles_of`): a
	dashboard filter's chip on a Link to it says "Northwind", not "P01" (ticket 221, item 7). Empty
	when it has no title column or the user may not read it."""
	check_enabled()
	keys = loads(keys) if isinstance(keys, str) else keys
	return datasets.titles_of(dataset, [str(k) for k in (keys or [])][:500])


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
	parsed = parse_rows(rows)
	query = engine.as_steps(parsed)
	time_range = parse_range(loads(time_range), "time_range") if time_range else query.range
	date_field = date_field or query.date_field
	if time_range and date_field:
		# a saved result's month column is read by whole months, as a chart on it reads it
		bounds = range_bounds(
			time_range, query.filters, datasets.column_grain(parsed.source.dataset, date_field)
		)
		# the period is a filter of the rows' own, checked as each of them is
		period = range_filters(date_field, *bounds)
		query = replace(query, filters=(*query.filters, *period))
	start = max(0, int(start or 0))
	limit = max(1, min(int(limit or 20), MAX_PAGE))
	out = step_rows(query, start, limit) if query.source.step else doctype_rows(query, start, limit)
	# a list a permission narrows says so, as a number or a chart of the same rows does (critic 5 C-8)
	if not out.get("not_permitted") and (limits := engine.limits_of(query)):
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
	related: str | list | None = None,
	steps: str | dict | None = None,
) -> dict:
	"""A new column on a few rows of its source, before it is saved, as the session user: each row's
	name, the fields the column reads and its value. `calculated` are the columns before it, and
	`related` the values of related records the step brings, which it may read; `steps`, the steps
	a later step's rows are the result of. A column this source cannot make comes back as `reason`,
	in words a person reads, not as an error."""
	check_enabled()
	value = {
		"version": 1,
		"source": loads(source),
		**({"steps": loads(steps)} if steps else {}),
		"calculated": [*(loads(calculated) or []), loads(column)],
		"filters": loads(filters) or [],
		**({"related": loads(related)} if related else {}),
	}
	try:
		query = parse_rows(value)
		made = query.calculated[-1]
		reads = [n for n in made.names() if n != "name"]
		query = replace(query, columns=tuple(dict.fromkeys(("name", *reads, made.key))))
		limit = max(1, min(int(limit or 5), 20))
		if query.source.step or query.source.dataset:
			# a step's or a Dataset's rows have no name of their own to show beside it
			query = replace(query, columns=tuple(dict.fromkeys((*reads, made.key))))
			return step_rows(engine.as_steps(query), 0, limit)
		out = doctype_rows(query, 0, limit)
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
		**({"related": value["related"]} if value.get("related") else {}),
	}
	return engine.run(parse(spec)).get("left_out") or []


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
def get_field_labels(
	doctype: str | None = None,
	fieldnames: str | list | None = None,
	parent_doctype: str | None = None,
	dataset: str | None = None,
) -> list[dict]:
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
	if isinstance(dataset, str) and dataset:
		# a Dataset's column by its path (`dataset_named_field`); one the user may not read is
		# refused as `need_read` refuses it, whether it exists or not
		datasets.need_read(dataset)
		names = [n for n in dict.fromkeys(loads(fieldnames) or []) if isinstance(n, str) and n]
		return [f for f in (dataset_named_field(dataset, n) for n in names) if f]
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
def locked_metrics(names: str | list) -> list[str]:
	"""Of these names, the saved Metrics the user may open but not compute, as a formula's or a
	variant's part: it reads a source they may not read, so it is locked, not missing (R277)."""
	check_enabled()
	out = []
	for name in loads(names) or []:
		if not isinstance(name, str) or not frappe.db.exists("Metric", name):
			continue
		if frappe.has_permission("Metric", "read", name) and _denied_sources(
			Spec(metrics=(SavedMetric(name, "m"),))
		):
			out.append(name)
	return out


@frappe.whitelist()
@frappe.read_only()
def search_metrics(
	text: str | None = None,
	doctype: str | None = None,
	names: str | list | None = None,
	filters: str | list | None = None,
	dataset: str | None = None,
) -> list[dict]:
	"""The saved Metrics the user can compute, certified first. Each says the one DocType it reads
	(`doctype`; none for a formula over several), all it reads (`doctypes`), its date field and,
	in words, what it counts.
	`doctype` keeps those that read only it, `dataset` those that read only that Dataset; `names` those of these names; `filters` (a step's)
	those every one of these filters applies to, as a value beside the step's. `text` is tried as
	typed, then by its stem only when that finds none (terms.search_likes)."""
	check_enabled()
	under = parse_filters(loads(filters) or [], "filters", any_of=True)
	for like in search_likes(text) if text else [None]:
		if found := _search_metrics(like, doctype, names, under, dataset):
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


def _search_metrics(like: str | None, doctype: str | None, names, under=(), dataset=None) -> list[dict]:
	filters = []
	if names := loads(names):
		filters.append(["name", "in", list(names)])
	if doctype:
		# a formula reads the DocTypes of its parts, known only once it is read below
		of_doctype = [["document_type", "=", doctype], "or", ["type", "in", ["Formula", "Variant"]]]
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
			if dataset and m.get("dataset") != dataset:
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
			# the filters it holds, each in words, as Explore shows them greyed under its value
			m["filter_words"] = own_filter_words(metric)
			if base := variant_of(metric):
				m["variant_of"] = base
			m["key"] = key_of(m.name)
			if engine.reads_periods_back(metric):
				# a growth: already a change against then, so no value before nor change beside it
				m["reads_before"] = True
			if span := open_span(metric):
				# open at each period's end, a level too, read by two dates
				m["over_time"] = "to_date"
				m["end_date_field"] = span[1].date_field
			elif level := engine.level_reading(metric):
				# a balance or a snapshot, or a formula of them: every screen that names it says so
				m.update(level)
			out.append(m)
			if len(out) == SEARCH_LIMIT:
				return out
		if len(rows) < SEARCH_LIMIT:
			return out


def open_span(metric) -> tuple[AggregateMetric, AggregateMetric] | None:
	"""The two balances of a Metric that is open at each period's end, `{opened} - {closed}`: what
	started and what ended so far, of one source. None for any other metric."""
	if not isinstance(metric, FormulaMetric) or len(metric.parts) != 2:
		return None
	start, end = metric.parts
	if not all(isinstance(p, AggregateMetric) and p.over_time == "to_date" for p in metric.parts):
		return None
	if metric.formula.replace(" ", "") != f"{{{start.key}}}-{{{end.key}}}":
		return None
	return start, end


def _field_date_label(metric: AggregateMetric) -> str:
	if metric.dataset:
		columns = {c.fieldname: c.label for c in datasets.declared(metric.dataset)}
		return columns.get(metric.date_field, metric.date_field)
	try:
		return _(frappe.get_meta(metric.doctype).get_label(metric.date_field))
	except frappe.DoesNotExistError:
		frappe.clear_last_message()
		return metric.date_field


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
	if span := open_span(metric):
		start, end = (_field_date_label(p) for p in span)
		return _("Open at each period's end: from {0} to {1}").format(start, end)
	if base := variant_of(metric):
		part = metric.parts[0]
		what = base
		if part.aggregate:
			# the same rows, another value (ticket 220, C4)
			value = (
				_("Count")
				if part.aggregate == "count"
				else str(AGGREGATE_WORDS[part.aggregate]).format(_field_label_on(base, part.field))
			)
			what = _("{0}, read as {1}").format(base, value)
		if not metric.filters:
			return what
		return _("{0} where {1}").format(what, narrowed_words(metric.filters, base))
	if share := share_of(metric):
		base, where = share
		text = _("Share of {0} where {1}").format(base, narrowed_words(where, base))
		if metric.filters:
			text += ", " + _("counting only those where {0}").format(narrowed_words(metric.filters, base))
		return text
	if isinstance(metric, FormulaMetric):
		names = {p.key: part_words(p) for p in metric.parts}
		# its heading or its name says it is a formula: the words are the formula itself
		text = readable_formula(metric.formula, names)
		if metric.filters:
			first = next((p.metric for p in saved_parts(metric)), None)
			text += ", " + _("each part only where {0}").format(narrowed_words(metric.filters, first))
		return text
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
	if metric.over_time == "to_date":
		text += ", " + _("a balance: every row up to each period's end")
	elif metric.over_time == "snapshot":
		text += ", " + _("a level: each period reads its last {0} with rows").format(_(metric.grain))
	return text


def part_words(part) -> str:
	"""A formula's part by its Metric's name, and the period it reads when not its own: "Recurring
	Revenue 3 periods before" (ticket 220, C2)."""
	name = getattr(part, "metric", None) or part.label or part.key
	offset = getattr(part, "offset", None)
	if offset == "year":
		return _("{0} a year before").format(name)
	if n := periods_back(offset):
		return (
			_("{0} the period before").format(name) if n == 1 else _("{0} {1} periods before").format(name, n)
		)
	return name


@frappe.whitelist()
@frappe.read_only()
def metric_words(spec: str | dict, name: str | None = None) -> str:
	"""What a Metric's spec computes, in the words its page says it: a variant's base and filters, a
	share's base, condition and "only where" (`in_words`)."""
	check_enabled()
	validate_desk_user()
	metric = parse_stored_metric(spec, name or _("New Metric"))
	# it says the fields of the Metrics it names: only of those the user may read
	for part in saved_parts(metric):
		frappe.read_doc("Metric", part.metric)
	return in_words(metric)


def own_filter_words(metric, depth: int = 0) -> list[str]:
	"""The filters a saved Metric holds, each in words: an aggregate's, a variant's with its base's,
	a formula's "only where"."""
	if depth > MAX_FORMULA_DEPTH or metric is None:
		return []
	source = _metric_source(metric.name)
	own = [_narrow_said(f, source) for f in metric.filters]
	if base := variant_of(metric):
		return [*own_filter_words(engine.read_metric(base), depth + 1), *own]
	# a share's filters narrow both its sides: said as its page says them, not as a condition on it
	if own and share_of(metric):
		return [_("counting only those where {0}").format(_(" and ").join(own))]
	return own


def share_of(metric) -> tuple[str, tuple] | None:
	"""A share of a Metric, `{part} / {whole}` of one saved Metric whose part alone has filters: the
	Metric and the part's filters. None for any other metric."""
	if not isinstance(metric, FormulaMetric) or variant_of(metric) or len(metric.parts) != 2:
		return None
	part, whole = metric.parts
	if not all(isinstance(p, SavedMetric) for p in (part, whole)) or part.metric != whole.metric:
		return None
	if whole.filters or not part.filters:
		return None
	if metric.formula.replace(" ", "") != f"{{{part.key}}}/{{{whole.key}}}":
		return None
	return part.metric, part.filters


def narrowed_words(filters, metric: str | None) -> str:
	"""Filters on a saved Metric's rows in words, each field by its label on the source the Metric
	reads (through its variants and formulas), as a screen says a condition."""
	source = _metric_source(metric)
	return _(" and ").join(_narrow_said(f, source) for f in filters)


def _metric_source(name: str | None, depth: int = 0) -> AggregateMetric | None:
	"""The aggregate a saved Metric reads its rows by: its own, or its first part's."""
	metric = engine.read_metric(name) if name and depth <= MAX_FORMULA_DEPTH else None
	if isinstance(metric, FormulaMetric):
		first = metric.parts[0] if metric.parts else None
		if isinstance(first, SavedMetric):
			return _metric_source(first.metric, depth + 1)
		return first
	return metric


def _field_label_on(metric: str, field: str) -> str:
	"""A field's label on the source a saved Metric reads, a column saved there too; else the field."""
	source = _metric_source(metric)
	if source and source.doctype:
		named = _named_path(source.doctype, field, source.parent_doctype)
	elif source and source.dataset:
		named = dataset_named_field(source.dataset, field)
	else:
		return field
	if named and named.get("label"):
		return named["label"]
	saved = saved_columns.of_source(
		"DocType" if source.doctype else "Dataset", source.doctype or source.dataset
	).get(field)
	return saved[1].label if saved and saved[1].label else field


def _narrow_said(f, source: AggregateMetric | None) -> str:
	if not isinstance(f, Filter):
		joined = _(" or ") if isinstance(f, AnyOf) else _(" and ")
		return "(" + joined.join(_narrow_said(x, source) for x in f.items) + ")"
	# a document's status in its words ("Document Status is Submitted"), as Explore's filter says it
	if source and source.doctype and f.field in ("docstatus", "parent.docstatus"):
		return condition_in_words(f, source.doctype, source.parent_doctype)
	if source and source.doctype:
		named = _named_path(source.doctype, f.field, source.parent_doctype)
	elif source and source.dataset:
		named = dataset_named_field(source.dataset, f.field)
	else:
		named = None
	if not named and source and (source.doctype or source.dataset):
		# a column saved on the source (`columns.of_source`): named by its label
		saved = saved_columns.of_source(
			"DocType" if source.doctype else "Dataset", source.doctype or source.dataset
		).get(f.field)
		if saved and saved[1].label:
			return condition_words(saved[1].label, f)
	if not named:
		return condition_words(f.field, f)
	fieldtype = named.get("fieldtype")
	kind = (
		"list"
		if fieldtype in ("Select", "Check", "Link")
		else "date"
		if fieldtype in DATE_TYPES
		else "number"
		if fieldtype in NUMERIC_TYPES
		else "text"
	)
	return condition_words(named["label"], f, kind, check=fieldtype == "Check")


def _named_path(doctype: str, name: str, parent_doctype: str | None = None) -> dict | None:
	"""A field or a one-step path of a DocType in words, as `get_field_labels` names it."""
	head, _dot, tail = name.partition(".")
	field = _named_field(doctype, head, parent_doctype) if frappe.db.exists("DocType", doctype) else None
	if field and tail:
		inner = None
		if "." not in tail and field["fieldtype"] == "Link" and field["options"]:
			inner = _named_field(field["options"], tail)
		field = inner and {**inner, "label": f"{field['label']}: {inner['label']}"}
	return field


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
		items = custom_dashboard.merged_rows(
			frappe.get_all(
				"Dashboard Item",
				filters={"parenttype": "Dashboard", "chart": ["in", names]},
				fields=["parent", "chart"],
				distinct=True,
			),
			charts=names,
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
	if doctype in ("Chart", "Metric"):
		_check_values_unasked(fields, filters, order_by)
		if fields and "name" not in fields:
			# a row is known locked by its name
			fields = ["name", *fields]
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


# what names the records of a chart's or a metric's sources: a locked row is sent without it
VALUE_FIELDS = ("spec", "options", "sources")


def _check_values_unasked(fields, filters, order_by) -> None:
	"""The page's lists read every chart and metric the user may read, locked or not (`locked_listed`),
	and send a locked one's values stripped: so a field is asked by its plain name, and none is
	filtered or sorted by its values, which would tell them apart."""
	for f in fields or []:
		if not isinstance(f, str) or not re.fullmatch(r"[a-z_][a-z0-9_]*", f):
			frappe.throw(_("A list asks a field by its name: {0}").format(f), frappe.PermissionError)
	named = []
	for f in filters.items() if isinstance(filters, dict) else filters or []:
		if isinstance(f, (list, tuple)) and f:
			named.append(f[1] if len(f) == 4 else f[0])
	for part in (order_by or "").split(","):
		named.append(part.strip().split(" ")[0])
	for name in named:
		if str(name).strip("`").rsplit(".", 1)[-1].strip("`") in VALUE_FIELDS:
			frappe.throw(_("A list is not filtered or sorted by {0}").format(name), frappe.PermissionError)


# rows read at a time for a list that leaves out what refuses the reader
LIST_READ = 100


def _list_page(doctype, fields, filters, order_by, start: int, limit: int) -> list[dict]:
	# every row the user may read, each marked locked below and shown without its values
	with locked_listed():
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
				if row["locked"]:
					hide_values(row)
	if doctype == "Metric":
		# as its page's lock (`get_metric_lock`)
		for row in rows:
			if row.get("name"):
				row["locked"] = bool(metric_access(row.name))
				if row["locked"] and row.get("spec"):
					row["spec"] = frappe.as_json(without_values(json.loads(row["spec"])), indent=1)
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
	# a chart the user may not compute is counted for the metrics it uses, and not listed (below)
	with locked_listed():
		read = first_found(
			lambda like: frappe.get_list(
				"Chart",
				filters={"chart_name": ["like", like]} if like else None,
				fields=["name", "chart_name", "chart_type", "spec", "options", "modified_by", "modified"],
				order_by="modified desc",
				limit=CHARTS_READ,
			)
		)
	for chart in read:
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
		"can_create_metric": frappe.has_permission("Metric", "create"),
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
	with locked_listed():
		charts = frappe.get_list(
			"Chart", fields=["spec", "options", "chart_type"], order_by="modified desc", limit=CHARTS_READ
		)
	for chart in charts:
		count_uses(uses, read_chart(chart)[0])
	return uses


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
	items = custom_dashboard.merged_rows(
		frappe.get_all(
			"Dashboard Item",
			filters={"parent": ["in", dashboards], "parenttype": "Dashboard"},
			fields=["parent", "item_type", "chart"],
		),
		dashboards=dashboards,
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
	charts = [
		r.chart
		for r in custom_dashboard.merged_rows(
			frappe.get_all(
				"Dashboard Item",
				filters={"parent": dashboard, "parenttype": "Dashboard", "item_type": "Chart"},
				fields=["parent", "chart"],
			),
			dashboards=[dashboard],
		)
	]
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
