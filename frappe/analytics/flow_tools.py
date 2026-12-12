# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Flow's tools for Insights: find what can be counted, run a spec, and keep the answer as a Chart,
a Metric or a Dashboard. Each runs as the session's user through the module's API and the document
API, and refuses while Insights is off. The skill `skills/insights` says how to use them."""

from __future__ import annotations

import json
from typing import Any, Literal
from urllib.parse import quote

import frappe
from frappe import _
from frappe.analytics import api, check_enabled, engine, is_enabled
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.result import Refused, public
from frappe.analytics.spec import (
	CURRENT_VERSION,
	dump,
	dump_stored,
	parse,
	parse_options,
	parse_source,
	parse_stored,
)
from frappe.flow.lib.tool import ToolContext, tool
from frappe.utils import strip_html

ChartType = Literal["Number", "Line", "Bar", "Row", "Donut", "Funnel", "Table", "List"]
Width = Literal["Full", "Half", "Third", "Quarter"]
Interval = Literal["Hour", "Day", "Week", "Month", "Quarter", "Year"]

# what the model reads of a result; the chart itself shows every row
MAX_ROWS = 100
MAX_DOCTYPES = 25
MAX_RELATED = 40
# the skill `skills/insights/SKILL.md`, as Flow names an app's skill
SKILL = "frappe/insights"
# Link fields every DocType has, which nobody groups numbers by
BOOKKEEPING_LINKS = frozenset({"name", "owner", "modified_by", "amended_from"})


def chart_href(name: str) -> str:
	return f"/desk/insights/charts/{quote(name, safe='')}"


def metric_href(name: str) -> str:
	return f"/desk/insights/metrics/{quote(name, safe='')}"


def dashboard_href(name: str) -> str:
	return f"/desk/insights/dashboards/{quote(name, safe='')}"


def explore_href(spec: dict, chart_type: str | None = None) -> str:
	"""Explore on `spec`. Explore opens every spec: one it cannot change it shows read only, saying
	why (`why_fixed` in `explore/made_from.js`), so the rule lives in one place, the screen."""
	href = "/desk/insights/explore?spec=" + quote(json.dumps(spec, separators=(",", ":")), safe="")
	return href + (f"&chart_type={quote(chart_type)}" if chart_type else "")


# finding what can be counted


@tool(display_template="Looking up data in Insights")
def insights_find(
	search: str | None = None, doctype: str | None = None, dataset: str | None = None, *, ctx: ToolContext
) -> dict:
	"""Find what Insights can count for this user.

	With `search` (a word or a few, such as "sales" or "invoice"): the saved Metrics that match any
	word, certified first, the DocTypes the user may read whose name matches one, and the Datasets
	(named tables a System Manager defined) the user may read whose name or description matches one.
	With neither: the certified Metrics, the DocTypes the user works with most, and the Datasets.
	With `doctype`: its fields (each marked group, number or date when it can be one of them), its
	Link fields with the DocType each reaches (look that DocType up for its fields, then use the path
	`link_field.field`), the DocTypes whose records point at it, and the saved Metrics that read it.
	With `dataset`: its columns, marked the same way. A spec reads it with `"dataset": "<name>"` in
	place of `doctype` on a metric (version 2), and a Link column's DocType fields as `column.field`.
	"""
	check_enabled()
	if doctype:
		return _describe(doctype)
	if dataset:
		return _describe_dataset(dataset)
	words = (search or "").lower().split()
	if words:
		# a metric matches on its name or description as one phrase: look for each word
		found = {m["name"]: m for word in words for m in page_api.search_metrics(text=word)}
		metrics = sorted(found.values(), key=lambda m: (not m["certified"], m["metric_name"]))
	else:
		metrics = [m for m in page_api.search_metrics() if m.certified]
	sources = page_api.get_sources()
	doctypes, on_datasets = sources["doctypes"], sources["datasets"]
	if words:
		doctypes = [d for d in doctypes if any(w in d["label"].lower() for w in words)]
		on_datasets = [
			d for d in on_datasets if any(w in f"{d['name']} {d['description'] or ''}".lower() for w in words)
		]
	out = {
		"metrics": [_metric(m) for m in metrics],
		"doctypes": [d["name"] for d in doctypes[:MAX_DOCTYPES]],
		"today": frappe.utils.today(),
	}
	if on_datasets:
		out["datasets"] = [d["name"] for d in on_datasets[:MAX_DOCTYPES]]
	return out


def _metric(m: dict) -> dict:
	out = {"name": m["name"], "means": m["words"], "doctype": m["doctype"], "date_field": m["date_field"]}
	if m.get("dataset"):
		out["dataset"] = m["dataset"]
	if m.get("description"):
		out["description"] = m["description"]
	if m.get("certified"):
		out["certified"] = True
	return out


def _describe(doctype: str) -> dict:
	described = api.describe(parse_source({"doctype": doctype}), {})
	fields, links = [], []
	for f in described["fields"]:
		if f.get("via"):
			continue
		uses = [
			word
			for word, yes in (
				("group", f["can_group"]),
				("number", f["can_aggregate"]),
				("date", f["is_date"]),
			)
			if yes
		]
		fields.append(f"{f['fieldname']}: {f['label']} ({', '.join([f['fieldtype'], *uses])})")
		if (
			f["fieldtype"] == "Link"
			and f.get("options")
			and f["fieldname"] not in BOOKKEEPING_LINKS
			and frappe.has_permission(f["options"], "select")
		):
			links.append({"field": f["fieldname"], "doctype": f["options"]})
	out = {
		"doctype": doctype,
		"fields": fields,
		"links": links,
		"metrics": [_metric(m) for m in page_api.search_metrics(doctype=doctype)],
	}
	if parent := described["source"].get("parent_doctype"):
		out["parent_doctype"] = parent
	if related := described.get("related"):
		out["pointed_at_by"] = [
			{"doctype": r["doctype"], "link_field": r["link_field"]} for r in related[:MAX_RELATED]
		]
	return out


def _describe_dataset(name: str) -> dict:
	try:
		described = api.describe_dataset(name)
	except (frappe.PermissionError, frappe.DoesNotExistError) as e:
		return _refused(e)
	columns = []
	for f in described["fields"]:
		uses = [
			word
			for word, yes in (
				("group", f["can_group"]),
				("number", f["can_aggregate"]),
				("date", f["is_date"]),
			)
			if yes
		]
		columns.append(f"{f['fieldname']}: {f['label']} ({', '.join([f['fieldtype'], *uses])})")
	out = {"dataset": name, "columns": columns}
	if described.get("description"):
		out["description"] = described["description"]
	return out


# running a spec


@tool(display_template="Running a query in Insights")
def insights_query(
	spec: dict[str, Any],
	chart_type: ChartType | None = None,
	compare_to_date: bool = False,
	compare: Literal["previous", "year"] | None = None,
	*,
	ctx: ToolContext,
) -> dict:
	"""Run a spec (version 1, as the insights skill describes it) as the user, and get its rows.

	`chart_type` is how the answer would be drawn; Explore's link opens it so.
	`List` runs a list of records (a rows query) instead: its first rows and how many there are.
	`compare_to_date` (with `time.interval` and no group) adds the same span of the period before:
	this year to today against last year to the same day. With `compare` "year" as well, the last
	period against the same days a year before, in `compare` (this month to date against the same
	days of this month last year).
	A refused spec comes back as `error`, with the engine's message; fix the spec and run it again.
	A number that would add amounts of several currencies comes back as `refused`, with its ways:
	run the first, one number per currency, as every screen shows it.
	Data the user may not read, or a filter on a record they may not see, comes back as `error`
	with `permission`.
	Columns and rows are those `frappe.analytics.run` gives (version 1).
	The answer has `explore`, the link that opens this spec in Explore.
	"""
	check_enabled()
	if chart_type == "List":
		return _list_query(spec)
	try:
		parsed = parse(spec)
		result = engine.run(parsed, api.run_options(compare_to_date=compare_to_date, compare=compare))
		shown = public(result)
	except Refused:
		frappe.clear_last_message()
		out = {"rows": [], "row_count": 0, "refused": result["refused"]}
		_add_in_each_currency(out, result)
		_add_explore(out, dump(parsed), chart_type)
		return out
	except (frappe.ValidationError, frappe.PermissionError, frappe.DoesNotExistError) as e:
		return _refused(e)
	# the public result, and what a model needs besides: whether a group's rows add up to more than
	# its records, and which group keeps the currencies apart
	own = {c["name"]: c for c in result["columns"]}
	columns = [
		{
			**c,
			**{
				k: own[c["name"]][k]
				for k in ("multiplies", "currency_group")
				if own.get(c["name"], {}).get(k)
			},
		}
		for c in shown["columns"]
	]
	out = {"columns": columns, "rows": shown["rows"][:MAX_ROWS], "row_count": len(shown["rows"])}
	for key in ("skipped_filters", "partial", "left_out", "compare"):
		if shown.get(key):
			out[key] = shown[key]
	if result.get("empty_periods_not_filled"):
		out["empty_periods_not_filled"] = True
	_add_limited_by(out, shown)
	_add_in_each_currency(out, shown)
	if len(shown["rows"]) > MAX_ROWS:
		out["note"] = _("Only the first {0} rows are shown here; a chart shows them all.").format(MAX_ROWS)
	_add_explore(out, dump(parsed), chart_type)
	return out


def _list_query(spec: dict) -> dict:
	try:
		parsed = parse_stored(spec, "List")
		result = api.list_rows(parsed, api.run_options(), 0, MAX_ROWS)
		shown = public(result, as_dict=True)
	except (frappe.ValidationError, frappe.PermissionError, frappe.DoesNotExistError) as e:
		return _refused(e)
	out = {"columns": shown["columns"], "rows": shown["rows"], "row_count": result["total"]}
	if result.get("total_capped"):
		out["note"] = _("There are more than {0} rows.").format(result["total"] - 1)
	_add_limited_by(out, shown)
	_add_in_each_currency(out, shown)
	_add_explore(out, dump_stored(parsed, "List"), "List")
	return out


def _add_limited_by(out: dict, result: dict) -> None:
	"""What the user's permissions limit the rows to, as the result says it under a chart
	(`user_permissions.limited_by`): the records their User Permissions name, with what that leaves
	in when strict User Permissions are off, and the DocTypes a rule narrows besides."""
	limits = result.get("limited_by")
	if not limits:
		return
	out["limited_by"] = limits
	notes = []
	if any("values" in l for l in limits) and not frappe.get_system_settings("apply_strict_user_permissions"):
		notes.append(_("Rows with no value in these fields are counted too."))
	if ruled := [l["doctype"] for l in limits if l.get("rule")]:
		notes.append(
			_(
				"Only the {0} records the user can read are counted: a permission rule leaves out the rest."
			).format(", ".join(_(d) for d in ruled))
		)
	if notes:
		out["limited_by_note"] = " ".join(notes)


def _add_in_each_currency(out: dict, result: dict) -> None:
	"""The conditions that compare amounts of several currencies, each row in its own, as the
	result says them on screen ("Grand Total more than 10,00,000 in each currency", critic 5 A-2)."""
	apart = result.get("in_each_currency")
	if not apart:
		return
	out["in_each_currency"] = apart
	names = [*apart.get("filters", []), *apart.get("groups", [])]
	out["in_each_currency_note"] = _(
		'The conditions on {0} compare each row\'s amount in its own currency: say "in each currency" with them.'
	).format(", ".join(names))


def _refused(e: Exception) -> dict:
	frappe.clear_last_message()
	message = strip_html(str(e)).strip() or type(e).__name__
	if isinstance(e, frappe.PermissionError):
		return {
			"error": message,
			"permission": True,
			"hint": "The user may not read this data. Tell them so; do not work around it.",
		}
	return {"error": message}


def _add_explore(out: dict, spec: dict, chart_type: str | None) -> None:
	out["explore"] = explore_href(spec, chart_type)


# keeping the answer


def _spec_words(args: dict) -> str:
	words = json.dumps(args.get("spec"), separators=(", ", ": "), default=str)
	if args.get("options"):
		words += "\n" + _("Drawn with: {0}").format(
			json.dumps(args["options"], separators=(", ", ": "), default=str)
		)
	return words


@tool(
	requires_confirmation=True,
	confirm_prompt=lambda args: _("Save the chart {0} ({1}) with this spec:\n{2}").format(
		args.get("title", "?"), args.get("chart_type", "?"), _spec_words(args)
	),
	display_template="Saving the chart {{ title }}",
)
def insights_save_chart(
	title: str,
	spec: dict[str, Any],
	chart_type: ChartType,
	description: str | None = None,
	options: dict[str, Any] | None = None,
	*,
	ctx: ToolContext,
) -> dict:
	"""Save a spec as a Chart the user owns. Run it with insights_query first.

	`options` is how the chart is drawn, as the Chart tab sets it, by type: `series` (a value's key
	to `{"type": "bar" | "line" | "area", "axis": "y" | "y2", "color"}`, Bar and Line; `color` is
	one of "blue", "green", "violet", "amber", "red", or "light_" before one of them; a series split
	by a group takes the palette's colours), `stacked` (true or
	"percent", Bar, Row and an area Line), `area` (Line), `reference_lines` (`[{"value", "label"}]`,
	1 to 5, Bar, Row, Line), `shape` ("full" or "half", Donut), `totals` (false hides a Table's total
	row), `color_scale` (a value's key to "sequential", or "diverging": red below zero, blue above,
	Table), `filter_row` (true: a row of filters under a Table's head, each reader's own), and
	`x_label`, `y_label`, `y_min`, `show_values`, and `compare` ("year": a Number's change against the same days a year before, not
	the period before). A key the type does not draw is refused.

	A Funnel draws the spec's values in order, each a stage, with no group or time interval: two
	values or more, of one unit. Each stage is the one before narrowed by one more condition, so
	write each in full: the same Metric, with the earlier stages' filters and its own.

	A refused spec or save comes back as `error`. Otherwise: the chart's name and its `link`, where
	it opens in Explore (read only, saying why, when Explore cannot change it).
	"""
	check_enabled()
	try:
		if options and "explore" in options:
			# Explore's steps reopen the chart in place of its spec: only Explore writes them
			frappe.throw(_("options.explore is Explore's own state: leave it out"))
		# read as this type draws them first: a new chart's save keeps only its type's options, and
		# an option left out in silence is a chart other than the one the user approved
		if options:
			parse_options(options, chart_type)
		doc = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": title,
				"chart_type": chart_type,
				"description": description,
				"spec": frappe.as_json(dump_stored(parse_stored(spec, chart_type), chart_type), indent=1),
				# Chart.validate reads them with the strict reader
				"options": json.dumps(options) if options else None,
			}
		).insert()
	except (frappe.ValidationError, frappe.PermissionError, frappe.DoesNotExistError) as e:
		return _refused(e)
	return {"chart": doc.name, "title": doc.chart_name, "link": chart_href(doc.name)}


def _metric_words(args: dict) -> str:
	metric = args.get("metric") if isinstance(args.get("metric"), dict) else {}
	what = metric.get("formula") or " ".join(
		str(metric.get(k)) for k in ("aggregate", "field", "doctype") if metric.get(k)
	)
	lines = [_("Save the metric {0}: {1}").format(args.get("name", "?"), what)]
	if metric.get("filters"):
		lines.append(_("Where: {0}").format(json.dumps(metric["filters"], default=str)))
	if metric.get("date_field"):
		lines.append(_("Dated by: {0}").format(metric["date_field"]))
	if metric.get("over_time") == "to_date":
		lines.append(_("Read as a balance: every row up to each period's end"))
	elif metric.get("over_time") == "snapshot":
		lines.append(
			_("Read as a level: each period reads its last {0} with rows").format(metric.get("grain"))
		)
	if metric.get("precision") is not None:
		lines.append(_("Decimal places: {0}").format(metric["precision"]))
	return "\n".join(lines)


@tool(
	requires_confirmation=True,
	confirm_prompt=lambda args: _metric_words(args),
	display_template="Saving the metric {{ name }}",
)
def insights_save_metric(name: str, description: str, metric: dict, *, ctx: ToolContext) -> dict:
	"""Save a Metric: a number people reuse by name, in charts and other metrics. Only some roles
	may; a refusal says so.

	`metric` is a metric as a spec holds one, without `key`, `label` and `show_as` (its name is its
	label; a chart that uses it says how it is shown): an aggregate (`doctype`, `parent_doctype` for
	a child table's rows, `aggregate`, `field` unless it counts, `filters`, `date_field` for periods,
	`format`, `currency`, `precision` for its decimal places, `over_time` "to_date" for a balance:
	a sum or a count of every row up to each period's end, such as stock on hand from a ledger's
	movements; `over_time` "snapshot" with a `grain` ("month") for a level each row states for its
	period, such as a bill for a month: a quarter reads its last month with rows, not their sum),
	or a `formula` whose `parts` are saved
	Metrics, such as {"formula": "{net} / {invoices}", "parts": [{"metric": "Net Sales", "key":
	"net"}, {"metric": "Sales Invoices", "key": "invoices"}]}. Either may say `good_direction`
	("higher" or "lower"). A spec then names it as {"metric": name}.
	"""
	check_enabled()
	_check_create("Metric")
	if not isinstance(metric, dict):
		frappe.throw(_("metric must be an object"))
	doc = frappe.get_doc(
		{
			"doctype": "Metric",
			"metric_name": name,
			"description": description,
			"spec": json.dumps({"version": CURRENT_VERSION, **metric}),
		}
	).insert()
	return {"metric": doc.name, "link": metric_href(doc.name), "use_as": {"metric": doc.name}}


@tool(
	requires_confirmation=True,
	confirm_prompt=lambda args: _dashboard_words(args),
	display_template="Adding charts to {{ dashboard }}",
)
def insights_add_to_dashboard(
	charts: list[str],
	dashboard: str,
	create: bool = False,
	width: Width = "Half",
	time_range: dict | str | None = None,
	time_interval: Interval | None = None,
	*,
	ctx: ToolContext,
) -> dict:
	"""Put saved Charts (by the names insights_save_chart gave) at the end of a dashboard, in order.
	With `create`, make the dashboard first; without it, the dashboard must exist.
	`time_range` is the period the dashboard opens on, for every card: a spec's `time.range` (such
	as {"last": 30, "unit": "day"}) or "any". `time_interval` is the interval its cards are shown
	by. Left out, each chart keeps its own, or a dashboard that exists keeps what it has.
	"""
	check_enabled()
	charts = list(dict.fromkeys(charts))
	period = {}
	if time_range is not None:
		# `Dashboard.validate_period` reads a range as JSON, or "any"
		period["time_range"] = time_range if isinstance(time_range, str) else json.dumps(time_range)
	if time_interval:
		period["time_interval"] = time_interval
	if create:
		_check_create("Dashboard")
		doc = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": dashboard,
				# opens in the Insights sidebar, as the page's own New Dashboard does
				"module": "Analytics",
				"items": [{"item_type": "Chart", "chart": c, "width": width} for c in charts],
				**period,
			}
		)
		for chart in charts:
			frappe.read_doc("Chart", chart)
		doc.insert()
		added = list(charts)
	else:
		# not read_doc: it drops the fields the user may not read, and the save would refuse
		doc = frappe.get_doc("Dashboard", dashboard)
		doc.check_permission("read")
		# the first chart's save checks the period too, so a refused one adds no chart
		doc.update(period)
		added = [c for c in charts if doc.add_chart(c, width)["added"]]
		if period and not added:
			doc.save()
	return {"dashboard": doc.name, "added": added, "link": dashboard_href(doc.name)}


def _dashboard_words(args: dict) -> str:
	lines = [
		_("{0} the dashboard {1} and add: {2}").format(
			_("Make") if args.get("create") else _("Open"),
			args.get("dashboard", "?"),
			", ".join(_chart_title(c) for c in args.get("charts") or []),
		)
	]
	if args.get("time_range") is not None:
		lines.append(_("Opens on the period: {0}").format(json.dumps(args["time_range"], default=str)))
	if args.get("time_interval"):
		lines.append(_("Shown by: {0}").format(args["time_interval"]))
	return "\n".join(lines)


def _chart_title(name: str) -> str:
	"""A chart as a person knows it: its title, then its name, which is a hash."""
	title = frappe.db.get_value("Chart", name, "chart_name") if isinstance(name, str) else None
	return f"{title} ({name})" if title else str(name)


def _check_create(doctype: str) -> None:
	"""The document API refuses with no words the agent could pass on; say who may."""
	if not frappe.has_permission(doctype, "create"):
		frappe.throw(
			_("Your roles may not create a {0}. An administrator can give you a role that may.").format(
				_(doctype)
			),
			frappe.PermissionError,
			title=_("Not Permitted"),
		)


def insights_tool_names() -> set[str]:
	"""The Flow Tools of Insights an agent goes without while Insights is off: none while it is on."""
	from frappe.flow.tools.builtins import builtin_name

	return set() if is_enabled() else {builtin_name(t.name) for t in TOOLS}


def insights_skill_names() -> list[str]:
	"""The Flow Skills of Insights an agent goes without while Insights is off: none while it is on."""
	return [] if is_enabled() else [SKILL]


TOOLS = [insights_find, insights_query, insights_save_chart, insights_save_metric, insights_add_to_dashboard]
