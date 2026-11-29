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
from frappe.analytics import api, check_enabled, engine
from frappe.analytics.spec import (
	DOCTYPE_AGGREGATES,
	DOCTYPE_FORMATS,
	FORMULA_REF,
	dump,
	dumps,
	parse,
	parse_source,
)
from frappe.core.doctype.user_permission.user_permission import get_user_permissions
from frappe.flow.lib.tool import ToolContext, tool
from frappe.utils import strip_html

ChartType = Literal["Number", "Line", "Bar", "Row", "Donut", "Table"]
Width = Literal["Full", "Half", "Third", "Quarter"]
Aggregate = Literal["count", "count_distinct", "sum", "avg", "min", "max"]
Format = Literal["number", "currency", "percent"]

# what the model reads of a result; the chart itself shows every row
MAX_ROWS = 100
MAX_DOCTYPES = 25
MAX_RELATED = 40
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


@tool(display_template="Looking up {{ search }}{{ doctype }} in Insights")
def insights_find(search: str | None = None, doctype: str | None = None, *, ctx: ToolContext) -> dict:
	"""Find what Insights can count for this user.

	With `search` (one or two words, such as "sales" or "invoice"): the saved Metrics that match,
	certified first, and the DocTypes the user may read whose name matches. With neither: the
	certified Metrics and the DocTypes the user works with most.
	With `doctype`: its fields (each marked group, number or date when it can be one of them), its
	Link fields with the DocType each reaches (look that DocType up for its fields, then use the path
	`link_field.field`), the DocTypes whose records point at it, and the saved Metrics that read it.
	"""
	check_enabled()
	if doctype:
		return _describe(doctype)
	metrics = api.search_metrics(text=search or None)
	if not search:
		metrics = [m for m in metrics if m.certified] or metrics
	doctypes = api.get_sources()["doctypes"]
	if search:
		words = search.lower().split()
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
		if f["fieldtype"] == "Link" and f.get("options") and f["fieldname"] not in BOOKKEEPING_LINKS:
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
	`compare_to_date` (with `time.interval` and no group) adds the same span of the period before:
	this year to today against last year to the same day.
	A refused spec comes back as `error`, with the engine's message; fix the spec and run it again.
	The answer has `explore`, the link that opens this spec in Explore, or `explore_gap` when
	Explore cannot open it for editing.
	"""
	check_enabled()
	try:
		parsed = parse(spec)
		result = engine.run(parsed, api.run_options(compare_to_date=compare_to_date))
	except (frappe.ValidationError, frappe.PermissionError, frappe.DoesNotExistError) as e:
		return _refused(e)
	canonical = dump(parsed)
	columns = [
		{k: c[k] for k in ("name", "label", "fieldtype", "currency", "show_as") if c.get(k)}
		for c in result["columns"]
	]
	out = {
		"columns": columns,
		"rows": result["rows"][:MAX_ROWS],
		"row_count": len(result["rows"]),
	}
	for key in ("skipped_filters", "partial", "currency_split", "not_permitted", "empty_periods_not_filled"):
		if result.get(key):
			out[key] = result[key]
	if limited := _limited_to(parsed):
		out["limited_to"] = limited
	if len(result["rows"]) > MAX_ROWS:
		out["note"] = _("Only the first {0} rows are shown here; a chart shows them all.").format(MAX_ROWS)
	_add_explore(out, canonical, chart_type)
	return out


def _limited_to(spec) -> dict:
	"""The user's own User Permissions that narrow the spec's DocTypes, by the DocType they name:
	the numbers are of these records only."""
	permissions = get_user_permissions()
	if not permissions:
		return {}
	out = {}
	for doctype in api.spec_doctypes(spec):
		for df in frappe.get_meta(doctype).get_link_fields():
			if df.ignore_user_permissions or df.options not in permissions:
				continue
			docs = [
				p["doc"]
				for p in permissions[df.options]
				if not p.get("applicable_for") or p["applicable_for"] == doctype
			]
			if docs:
				out[df.options] = sorted(set(docs) | set(out.get(df.options, [])))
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
	`page/insights/explore/state.js`): one source for every number, a formula only as one
	aggregate over another, and a date to put a time interval on."""
	return _gap(spec, spec.get("steps") or {}, chart_type, 0)


def _gap(spec: dict, steps: dict, chart_type: str | None, depth: int) -> str | None:
	if depth > EXPLORE_MAX_DEPTH:
		return _("its steps are more than {0} deep").format(EXPLORE_MAX_DEPTH)
	sources, date_field = set(), None
	for m in spec["metrics"]:
		if m.get("metric"):
			doctypes = engine.metric_doctypes(m["metric"])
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
	# a formula reads over time by its parts' date field, as `api.search_metrics` says
	for ref in FORMULA_REF.findall(row.formula or ""):
		if field := frappe.get_cached_value("Metric", ref, "date_field"):
			return field
	return None


# keeping the answer


def _spec_words(args: dict) -> str:
	spec = args.get("spec")
	return json.dumps(spec, indent=1, default=str)[:600] if spec else ""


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
	*,
	ctx: ToolContext,
) -> dict:
	"""Save a spec as a Chart the user owns. Run it with insights_query first.

	Returns the chart's name, its `link` (where it opens in Explore) and, when Explore can only show
	it and not change it, `explore_gap`: tell the user so.
	"""
	check_enabled()
	doc = frappe.get_doc(
		{
			"doctype": "Chart",
			"chart_name": title,
			"chart_type": chart_type,
			"description": description,
			"spec": dumps(parse(spec)),
		}
	).insert()
	out = {"chart": doc.name, "title": doc.chart_name, "link": chart_href(doc.name)}
	if gap := explore_gap(json.loads(doc.spec), chart_type):
		out["explore_gap"] = _("Explore shows this chart but cannot change it: {0}.").format(gap)
	return out


@tool(
	requires_confirmation=True,
	confirm_prompt=lambda args: _("Save the metric {0}: {1}").format(
		args.get("name", "?"),
		args.get("formula")
		or " ".join(str(args.get(k)) for k in ("aggregate", "field", "doctype") if args.get(k)),
	),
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
	*,
	ctx: ToolContext,
) -> dict:
	"""Save a Metric: a number people reuse by name, in charts and other metrics. Only some roles
	may; a refusal says so.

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
			}
		)
	doc = frappe.get_doc(values).insert()
	return {"metric": doc.name, "link": metric_href(doc.name), "use_as": {"metric": doc.name}}


@tool(
	requires_confirmation=True,
	confirm_prompt=lambda args: _("{0} the dashboard {1} and add: {2}").format(
		_("Make") if args.get("create") else _("Open"),
		args.get("dashboard", "?"),
		", ".join(args.get("charts") or []),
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
		doc = frappe.get_doc("Dashboard", dashboard)
		added = [c for c in charts if doc.add_chart(c, width)["added"]]
	return {"dashboard": doc.name, "added": added, "link": dashboard_href(doc.name)}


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


TOOLS = [insights_find, insights_query, insights_save_chart, insights_save_metric, insights_add_to_dashboard]
