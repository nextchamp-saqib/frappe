# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Flow's tools for Insights: find what can be counted, run a spec, and keep the answer as a Chart,
a Metric or a Dashboard. Each runs as the session's user through the module's API and the document
API, and refuses while Insights is off. The skill `skills/insights` says how to use them."""

from __future__ import annotations

import json
import re
from typing import Any, Literal
from urllib.parse import quote

import frappe
from frappe import _
from frappe.analytics import api, check_enabled, engine, is_enabled
from frappe.analytics.spec import (
	DOCTYPE_AGGREGATES,
	DOCTYPE_FORMATS,
	dump,
	dump_stored,
	parse,
	parse_options,
	parse_source,
	parse_stored,
)
from frappe.core.doctype.user_permission.user_permission import get_user_permissions
from frappe.flow.lib.tool import ToolContext, tool
from frappe.utils import strip_html

ChartType = Literal["Number", "Line", "Bar", "Row", "Donut", "Table", "List"]
Width = Literal["Full", "Half", "Third", "Quarter"]
Aggregate = Literal["count", "count_distinct", "sum", "avg", "min", "max"]
Format = Literal["number", "currency", "percent"]

# what the model reads of a result; the chart itself shows every row
MAX_ROWS = 100
MAX_DOCTYPES = 25
MAX_RELATED = 40
MAX_LIMITED_TO = 10
# the skill `skills/insights/SKILL.md`, as Flow names an app's skill
SKILL = "frappe/insights"
# the formulas Explore shows as one number over another (state.js, `number_from_metric`)
EXPLORE_FORMULA = re.compile(r"^\{([a-z0-9_]+)\}( \* 100 \/| [-+*/]) \{([a-z0-9_]+)\}$")
EXPLORE_MAX_DEPTH = 3
# Link fields every DocType has, which nobody groups numbers by
BOOKKEEPING_LINKS = frozenset({"name", "owner", "modified_by", "amended_from"})


def chart_href(name: str) -> str:
	return f"/desk/insights/charts/{quote(name, safe='')}"


def metric_href(name: str) -> str:
	return f"/desk/insights/metrics/{quote(name, safe='')}"


def dashboard_href(name: str) -> str:
	return f"/desk/insights/dashboards/{quote(name, safe='')}"


def explore_href(spec: dict) -> str:
	return "/desk/insights/explore?spec=" + quote(json.dumps(spec, separators=(",", ":")), safe="")


# finding what can be counted


@tool(display_template="Looking up data in Insights")
def insights_find(search: str | None = None, doctype: str | None = None, *, ctx: ToolContext) -> dict:
	"""Find what Insights can count for this user.

	With `search` (a word or a few, such as "sales" or "invoice"): the saved Metrics that match any
	word, certified first, and the DocTypes the user may read whose name matches one. With neither: the
	certified Metrics and the DocTypes the user works with most.
	With `doctype`: its fields (each marked group, number or date when it can be one of them), its
	Link fields with the DocType each reaches (look that DocType up for its fields, then use the path
	`link_field.field`), the DocTypes whose records point at it, and the saved Metrics that read it.
	"""
	check_enabled()
	if doctype:
		return _describe(doctype)
	words = (search or "").lower().split()
	if words:
		# a metric matches on its name or description as one phrase: look for each word
		found = {m["name"]: m for word in words for m in api.search_metrics(text=word)}
		metrics = sorted(found.values(), key=lambda m: (not m["certified"], m["metric_name"]))
	else:
		metrics = [m for m in api.search_metrics() if m.certified]
	doctypes = api.get_sources()["doctypes"]
	if words:
		doctypes = [d for d in doctypes if any(w in d["label"].lower() for w in words)]
	return {
		"metrics": [_metric(m) for m in metrics],
		"doctypes": [d["name"] for d in doctypes[:MAX_DOCTYPES]],
		"today": frappe.utils.today(),
	}


def _metric(m: dict) -> dict:
	out = {"name": m["name"], "means": m["words"], "doctype": m["doctype"], "date_field": m["date_field"]}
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
		"metrics": [_metric(m) for m in api.search_metrics(doctype=doctype)],
	}
	if parent := described["source"].get("parent_doctype"):
		out["parent_doctype"] = parent
	if related := described.get("related"):
		out["pointed_at_by"] = [
			{"doctype": r["doctype"], "link_field": r["link_field"]} for r in related[:MAX_RELATED]
		]
	return out


# running a spec


@tool(display_template="Running a query in Insights")
def insights_query(
	spec: dict[str, Any],
	chart_type: ChartType | None = None,
	compare_to_date: bool = False,
	*,
	ctx: ToolContext,
) -> dict:
	"""Run a spec (version 1, as the insights skill describes it) as the user, and get its rows.

	`chart_type` is how the answer would be drawn; it only matters for whether Explore can open it.
	`List` runs a list of records (a rows query) instead: its first rows and how many there are.
	`compare_to_date` (with `time.interval` and no group) adds the same span of the period before:
	this year to today against last year to the same day.
	A refused spec comes back as `error`, with the engine's message; fix the spec and run it again.
	A number that would add amounts of several currencies comes back as `refused`, with its ways.
	The answer has `explore`, the link that opens this spec in Explore, or `explore_gap` when
	Explore cannot open it for editing.
	"""
	check_enabled()
	if chart_type == "List":
		return _list_query(spec)
	try:
		parsed = parse(spec)
		result = engine.run(parsed, api.run_options(compare_to_date=compare_to_date))
	except (frappe.ValidationError, frappe.PermissionError, frappe.DoesNotExistError) as e:
		return _refused(e)
	canonical = dump(parsed)
	columns = [
		{
			k: c[k]
			for k in (
				"name",
				"label",
				"fieldtype",
				"currency",
				"currency_field",
				"currency_group",
				"currency_by",
				"currencies",
				"show_as",
				"time_zone",
				"multiplies",
			)
			if c.get(k)
		}
		for c in result["columns"]
	]
	out = {
		"columns": columns,
		"rows": result["rows"][:MAX_ROWS],
		"row_count": len(result["rows"]),
	}
	for key in ("skipped_filters", "partial", "not_permitted", "refused", "empty_periods_not_filled"):
		if result.get(key):
			out[key] = result[key]
	if limited := _limited_to(parsed):
		out["limited_to"] = limited
	if len(result["rows"]) > MAX_ROWS:
		out["note"] = _("Only the first {0} rows are shown here; a chart shows them all.").format(MAX_ROWS)
	_add_explore(out, canonical, chart_type)
	return out


def _list_query(spec: dict) -> dict:
	try:
		parsed = parse_stored(spec, "List")
		result = api.list_rows(parsed, api.run_options(), 0, MAX_ROWS)
	except (frappe.ValidationError, frappe.PermissionError, frappe.DoesNotExistError) as e:
		return _refused(e)
	out = {
		"columns": [
			{k: c[k] for k in ("name", "label", "fieldtype", "interval") if c.get(k)}
			for c in result["columns"]
		],
		"rows": result["rows"],
		"row_count": result["total"],
	}
	if result.get("total_capped"):
		out["note"] = _("There are more than {0} rows.").format(result["total"] - 1)
	if result.get("not_permitted"):
		out["not_permitted"] = result["not_permitted"]
	if limited := _limited_to(parsed):
		out["limited_to"] = limited
	_add_explore(out, dump_stored(parsed, "List"), "List")
	return out


def _limited_to(spec) -> dict:
	"""The user's own User Permissions that narrow the spec's DocTypes, by the DocType they name,
	each with its first few values and how many there are."""
	permissions = get_user_permissions()
	if not permissions:
		return {}
	allowed: dict[str, set] = {}
	for doctype in api.spec_doctypes(spec):
		links = [
			(df.options, df.ignore_user_permissions) for df in frappe.get_meta(doctype).get_link_fields()
		]
		# the DocType's own records are narrowed through `name`
		for target, ignored in [(doctype, False), *links]:
			if ignored or target not in permissions:
				continue
			docs = {
				p["doc"]
				for p in permissions[target]
				if not p.get("applicable_for") or p["applicable_for"] == doctype
			}
			if docs:
				allowed.setdefault(target, set()).update(docs)
	if not allowed:
		return {}
	out = {
		target: {"records": sorted(docs)[:MAX_LIMITED_TO], "count": len(docs)}
		for target, docs in allowed.items()
	}
	if not frappe.get_system_settings("apply_strict_user_permissions"):
		out["note"] = _("Rows with no value in these fields are counted too.")
	return out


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
	gap = explore_gap(spec, chart_type)
	if gap:
		out["explore_gap"] = gap
	else:
		out["explore"] = explore_href(spec)


def explore_gap(spec: dict, chart_type: str | None = None) -> str | None:
	"""Why Explore cannot open a spec (a canonical one, as `dump` writes it) for editing, or None
	when it can. The rules are Explore's own (`steps_from_spec` in
	`page/insights/explore/state.js`): no new column of a result's rows and no any-of filter, one
	source for every number, a formula only as one aggregate over another, and a date to put a time
	interval on; a List as `steps_from_rows` reads it."""
	return _gap(spec, spec.get("steps") or {}, chart_type, 0)


def _gap(spec: dict, steps: dict, chart_type: str | None, depth: int) -> str | None:
	if chart_type == "List":
		return _list_gap(spec)
	if depth > EXPLORE_MAX_DEPTH:
		return _("its steps are more than {0} deep").format(EXPLORE_MAX_DEPTH)
	filters = [spec.get("filters")] + [
		p.get("filters") for m in spec["metrics"] for p in [m, *(m.get("parts") or [])]
	]
	if any(isinstance(f, dict) for fs in filters for f in fs or ()):
		return _any_of_gap()
	sources, date_field = set(), None
	for m in spec["metrics"]:
		if m.get("metric"):
			doctypes = engine.metric_doctypes(m["metric"])
			if not doctypes:
				return _("there is no saved metric {0}").format(m["metric"])
			if len(doctypes) != 1:
				return _("the saved metric {0} reads more than one DocType").format(m["metric"])
			sources.add(("doctype", next(iter(doctypes)), ""))
			date_field = date_field or _metric_date_field(m["metric"])
		elif m.get("formula"):
			match = EXPLORE_FORMULA.match(m["formula"])
			parts = {p["key"]: p for p in m.get("parts") or []}
			top, below = (parts.get(match.group(1)), parts.get(match.group(3))) if match else (None, None)
			if len(parts) != 2 or not top or not below or top.get("metric") or below.get("metric"):
				return _("the formula {0} is not one aggregate over another").format(m["formula"])
			sources |= {_source_key(top), _source_key(below)}
			date_field = date_field or top.get("date_field")
		else:
			sources.add(_source_key(m))
			date_field = date_field or m.get("date_field")
	if len(sources) != 1:
		return _("its numbers come from more than one source ({0})").format(
			", ".join(sorted(s[1] for s in sources))
		)
	kind, name, _parent = next(iter(sources))
	# Explore's Columns section makes new columns of a DocType's rows (ticket 131)
	if kind == "step" and spec.get("calculated"):
		return _("it makes new columns of a result's rows ({0}), which Explore cannot edit yet").format(
			", ".join(c["key"] for c in spec["calculated"])
		)
	if kind == "step":
		if name not in steps:
			return _("it reads a step {0} it does not have").format(name)
		if gap := _gap(steps[name], steps, None, depth + 1):
			return gap
	time = spec.get("time") or {}
	if time.get("interval") and not date_field:
		if spec.get("group_by") or chart_type != "Number":
			return _("it has a time interval but no date field to put it on")
	return None


def _any_of_gap() -> str:
	return _("it has an any of these filter, which Explore cannot edit yet")


def _list_gap(rows: dict) -> str | None:
	"""Explore opens a list as `steps_from_rows` in `explore/state.js` reads it: rows of one
	DocType, with plain filters."""
	if rows.get("steps"):
		return _("it is a list of a result's rows, which Explore cannot open yet")
	if any(isinstance(f, dict) for f in rows.get("filters") or ()):
		return _any_of_gap()
	return None


def _source_key(m: dict) -> tuple[str, str, str]:
	if m.get("step"):
		return ("step", m["step"], "")
	return ("doctype", m.get("doctype"), m.get("parent_doctype") or "")


def _metric_date_field(name: str) -> str | None:
	row = frappe.get_cached_value("Metric", name, ["type", "date_field", "formula"], as_dict=True)
	if not row:
		return None
	if row.date_field or row.type != "Formula":
		return row.date_field
	return engine.formula_date_field(row.formula)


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
	row), `color_scale` (a value's key to "sequential", Table), and `x_label`, `y_label`, `y_min`,
	`show_values`. A key the type does not draw is refused.

	A refused spec or save comes back as `error`. Otherwise: the chart's name, its `link` (where it opens in Explore) and, when Explore can only show
	it and not change it, `explore_gap`: tell the user so.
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
	out = {"chart": doc.name, "title": doc.chart_name, "link": chart_href(doc.name)}
	if gap := explore_gap(json.loads(doc.spec), chart_type):
		out["explore_gap"] = _("Explore shows this chart but cannot change it: {0}.").format(gap)
	return out


def _metric_words(args: dict) -> str:
	what = args.get("formula") or " ".join(
		str(args.get(k)) for k in ("aggregate", "field", "doctype") if args.get(k)
	)
	lines = [_("Save the metric {0}: {1}").format(args.get("name", "?"), what)]
	if args.get("filters"):
		lines.append(_("Where: {0}").format(json.dumps(args["filters"], default=str)))
	if args.get("date_field"):
		lines.append(_("Dated by: {0}").format(args["date_field"]))
	return "\n".join(lines)


@tool(
	requires_confirmation=True,
	confirm_prompt=lambda args: _metric_words(args),
	display_template="Saving the metric {{ name }}",
)
def insights_save_metric(
	name: str,
	description: str,
	doctype: str | None = None,
	aggregate: Aggregate | None = None,
	field: str | None = None,
	filters: list[list] | None = None,
	date_field: str | None = None,
	formula: str | None = None,
	format: Format = "number",
	currency: str | None = None,
	*,
	ctx: ToolContext,
) -> dict:
	"""Save a Metric: a number people reuse by name, in charts and other metrics. Only some roles
	may; a refusal says so. `currency` says where an aggregate's currency is read when its field
	does not say it, as on a spec's value.

	Either an aggregate (`doctype`, `aggregate`, `field` unless it counts, `filters` as
	[field, operator, value] lists, `date_field` for periods), or a `formula` over saved Metrics by
	name, such as "{Net Sales} / {Sales Invoices}". A spec then names it as {"metric": name}.
	"""
	check_enabled()
	_check_create("Metric")
	values = {
		"doctype": "Metric",
		"metric_name": name,
		"description": description,
		"format": {v: k for k, v in DOCTYPE_FORMATS.items()}[format],
	}
	if formula:
		values.update({"type": "Formula", "formula": formula, "date_field": date_field})
	else:
		values.update(
			{
				"type": "Aggregate",
				"document_type": doctype,
				"aggregate": {v: k for k, v in DOCTYPE_AGGREGATES.items()}[aggregate or "count"],
				"field": field,
				"filters": json.dumps(filters) if filters else None,
				"date_field": date_field,
				"currency": currency,
			}
		)
	doc = frappe.get_doc(values).insert()
	return {"metric": doc.name, "link": metric_href(doc.name), "use_as": {"metric": doc.name}}


@tool(
	requires_confirmation=True,
	confirm_prompt=lambda args: _("{0} the dashboard {1} and add: {2}").format(
		_("Make") if args.get("create") else _("Open"),
		args.get("dashboard", "?"),
		", ".join(_chart_title(c) for c in args.get("charts") or []),
	),
	display_template="Adding charts to {{ dashboard }}",
)
def insights_add_to_dashboard(
	charts: list[str],
	dashboard: str,
	create: bool = False,
	width: Width = "Half",
	*,
	ctx: ToolContext,
) -> dict:
	"""Put saved Charts (by the names insights_save_chart gave) at the end of a dashboard, in order.
	With `create`, make the dashboard first; without it, the dashboard must exist."""
	check_enabled()
	charts = list(dict.fromkeys(charts))
	if create:
		_check_create("Dashboard")
		doc = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": dashboard,
				# opens in the Insights sidebar, as the page's own New Dashboard does
				"module": "Analytics",
				"items": [{"item_type": "Chart", "chart": c, "width": width} for c in charts],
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
		added = [c for c in charts if doc.add_chart(c, width)["added"]]
	return {"dashboard": doc.name, "added": added, "link": dashboard_href(doc.name)}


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
