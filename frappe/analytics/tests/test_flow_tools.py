# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Flow's Insights tools, called as Flow calls them (`tool(**args, ctx=...)`), with no model, as the
user the session runs for."""

import json
from urllib.parse import unquote

import frappe
from frappe.analytics.flow_tools import (
	SKILL,
	TOOLS,
	insights_add_to_dashboard,
	insights_find,
	insights_query,
	insights_save_chart,
	insights_save_metric,
)
from frappe.analytics.spec import dump, parse
from frappe.analytics.tests import metric_doc
from frappe.flow import ToolContext
from frappe.flow.daemon.callback import confirm_prompt
from frappe.flow.doctype.flow_skill.flow_skill import sync_skills
from frappe.flow.tools.builtins import (
	BUILTIN_TOOLS,
	SKILL_TOOL_SLUG,
	builtin_name,
	read_records,
	sync_builtin_tools,
)
from frappe.tests import IntegrationTestCase

DESK_USER = "flow-tools-desk@example.com"  # Desk User only
MANAGER = "flow-tools-manager@example.com"  # Desk User and Dashboard Manager
ANALYST = "flow-tools-analyst@example.com"  # System Manager: may save a Metric
OTHER = "flow-tools-other@example.com"  # owns ToDos the desk user may not see
METRIC = "FT Open ToDos"
PREFIX = "FT "


def ctx(user: str) -> ToolContext:
	return ToolContext(session_id="flow-tools-test", agent="Test Agent", user=user)


def todo_count(**filters) -> dict:
	return {
		"key": "todos",
		"label": "ToDos",
		"doctype": "ToDo",
		"aggregate": "count",
		"date_field": "date",
		**filters,
	}


def spec(*metrics, **rest) -> dict:
	return {"version": 1, "metrics": list(metrics) or [todo_count()], **rest}


def _clean():
	frappe.set_user("Administrator")
	for doctype, field in (
		("Dashboard", "dashboard_name"),
		("Chart", "chart_name"),
		("Metric", "metric_name"),
	):
		for name in frappe.get_all(doctype, {field: ["like", f"{PREFIX}%"]}, pluck="name"):
			frappe.delete_doc(doctype, name, force=True)
	frappe.db.delete("ToDo", {"description": ["like", f"{PREFIX}%"]})
	for user in (DESK_USER, MANAGER, ANALYST, OTHER):
		frappe.delete_doc("User", user, force=True, ignore_missing=True)


class TestFlowTools(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		_clean()
		for user, roles in (
			(DESK_USER, ["Desk User"]),
			(MANAGER, ["Desk User", "Dashboard Manager"]),
			(ANALYST, ["System Manager"]),
			(OTHER, ["Desk User"]),
		):
			doc = frappe.get_doc({"doctype": "User", "email": user, "first_name": user.split("@")[0]})
			doc.insert(ignore_permissions=True)
			doc.add_roles(*roles)
		for owner, status, date in (
			(DESK_USER, "Open", "2026-01-10"),
			(DESK_USER, "Open", "2026-02-10"),
			(DESK_USER, "Closed", "2026-02-11"),
			(OTHER, "Open", "2026-02-12"),
		):
			frappe.set_user(owner)
			frappe.get_doc(
				{"doctype": "ToDo", "description": f"{PREFIX}{owner}", "status": status, "date": date}
			).insert()
		frappe.set_user("Administrator")
		frappe.get_doc(
			metric_doc(
				METRIC,
				{
					"doctype": "ToDo",
					"aggregate": "count",
					"date_field": "date",
					"filters": [["status", "=", "Open"]],
				},
				certified=1,
			)
		).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		_clean()
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user(DESK_USER)
		self.addCleanup(frappe.set_user, "Administrator")

	def mine(self) -> list:
		"""The FT ToDos the desk user's own list shows."""
		return [["description", "like", f"{PREFIX}%"]]

	# registration

	def test_the_assistant_has_every_tool(self):
		names = {t.name for t in BUILTIN_TOOLS}
		self.assertEqual({t.name for t in TOOLS} - names, set())
		self.assertEqual(
			{t.name for t in TOOLS if t.requires_confirmation},
			{"insights_save_chart", "insights_save_metric", "insights_add_to_dashboard"},
		)

	def test_every_confirmation_says_what_it_saves(self):
		prompts = (
			(insights_save_chart, {"title": "FT Chart", "chart_type": "Bar", "spec": spec()}),
			(
				insights_save_metric,
				{
					"name": "FT Metric",
					"metric": {
						"doctype": "ToDo",
						"aggregate": "count",
						"filters": [["status", "=", "Closed"]],
					},
				},
			),
			(insights_add_to_dashboard, {"charts": ["abc"], "dashboard": "FT Board", "create": True}),
		)
		for tool, args in prompts:
			with self.subTest(tool=tool.name):
				text = confirm_prompt(tool, args)
				self.assertIn(args.get("title") or args.get("name") or args["dashboard"], text)
				for words in ('"status", "=", "Closed"', "abc"):
					if words in json.dumps(args):
						self.assertIn(words, text)

	# finding

	def test_find_lists_metrics_the_user_can_compute(self):
		found = insights_find(search="FT", ctx=ctx(DESK_USER))
		metric = next(m for m in found["metrics"] if m["name"] == METRIC)
		self.assertEqual(metric["doctype"], "ToDo")
		self.assertEqual(metric["date_field"], "date")
		self.assertTrue(metric["certified"])
		self.assertIn("Count of ToDo rows", metric["means"])

	def test_find_lists_only_doctypes_the_user_may_read(self):
		# Scheduled Job Log: System Manager only, and a table (Error Log is virtual: never offered)
		found = insights_find(search="log", ctx=ctx(DESK_USER))
		self.assertNotIn("Scheduled Job Log", found["doctypes"])
		frappe.set_user(ANALYST)
		self.assertIn("Scheduled Job Log", insights_find(search="log", ctx=ctx(ANALYST))["doctypes"])

	def test_find_describes_a_doctype(self):
		found = insights_find(doctype="ToDo", ctx=ctx(DESK_USER))
		self.assertIn("status: Status (Select, group)", found["fields"])
		self.assertIn("date: Due Date (Date, group, date)", found["fields"])
		self.assertIn({"field": "allocated_to", "doctype": "User"}, found["links"])
		self.assertIn(METRIC, [m["name"] for m in found["metrics"]])

	def test_find_refuses_a_doctype_the_user_may_not_read(self):
		with self.assertRaises(frappe.PermissionError):
			insights_find(doctype="Error Log", ctx=ctx(DESK_USER))

	# running

	def test_query_counts_only_the_users_own_rows(self):
		out = insights_query(
			spec=spec(todo_count(filters=[["description", "like", f"{PREFIX}%"]])), ctx=ctx(DESK_USER)
		)
		listed = frappe.get_list("ToDo", filters=self.mine(), pluck="name")
		self.assertEqual(out["rows"], [[len(listed)]])
		self.assertEqual(len(listed), 3)
		frappe.set_user(OTHER)
		out = insights_query(
			spec=spec(todo_count(filters=[["description", "like", f"{PREFIX}%"]])), ctx=ctx(OTHER)
		)
		self.assertEqual(out["rows"], [[1]])

	def test_query_by_month_opens_in_explore(self):
		s = spec(
			{"metric": METRIC},
			filters=[["description", "like", f"{PREFIX}%"]],
			time={"interval": "month", "range": {"from": "2026-01-01", "to": "2026-02-28"}},
		)
		out = insights_query(spec=s, chart_type="Line", ctx=ctx(DESK_USER))
		self.assertEqual([c["name"] for c in out["columns"]], ["period", "ft_open_todos"])
		self.assertEqual([r[1] for r in out["rows"]], [1, 1])
		spec_part, chart_type = out["explore"].split("?spec=", 1)[1].split("&chart_type=")
		self.assertEqual(json.loads(unquote(spec_part)), dump(parse(s)))
		self.assertEqual(chart_type, "Line")

	def test_a_balance_and_a_year_before_reach_flow_in_their_words(self):
		"""Ticket 193: a balance's column says it, a Number's change against a year before comes back,
		and saving a balance Metric says what it reads."""
		mine = [["description", "like", f"{PREFIX}%"]]
		frappe.set_user(DESK_USER)
		balance = todo_count(over_time="to_date", filters=mine)
		months = {"interval": "month", "range": {"from": "2026-01-01", "to": "2026-02-28"}}
		out = insights_query(spec=spec(balance, time=months), chart_type="Line", ctx=ctx(DESK_USER))
		self.assertEqual([r[1] for r in out["rows"]], [1, 3])
		self.assertEqual(out["columns"][-1]["over_time"], "to_date")
		last_year = todo_count(key="ly", label="A year before", offset="year", filters=mine)
		out = insights_query(spec=spec(last_year, time=months), ctx=ctx(DESK_USER))
		self.assertEqual(out["columns"][-1]["offset"], "year")
		out = insights_query(
			spec=spec(todo_count(filters=mine), time={"interval": "month"}),
			chart_type="Number",
			compare_to_date=True,
			compare="year",
			ctx=ctx(DESK_USER),
		)
		self.assertEqual(out["compare"]["against"], "year")
		prompt = confirm_prompt(insights_save_metric, {"name": "x", "metric": balance})
		self.assertIn("Read as a balance", prompt)

	def test_query_runs_a_new_column_and_an_any_of(self):
		mine = [["description", "like", f"{PREFIX}%"]]
		s = spec(
			todo_count(filters=mine),
			calculated=[
				{
					"key": "urgent",
					"label": "Urgent",
					"if": [{"when": [["priority", "=", "High"]], "then": "Yes"}],
					"else": "No",
				}
			],
			group_by=["urgent"],
			filters=[{"any": [["status", "=", "Open"], ["status", "=", "Closed"]]}],
		)
		out = insights_query(spec=s, chart_type="Bar", ctx=ctx(DESK_USER))
		listed = frappe.get_list("ToDo", filters=self.mine(), fields=["priority", "status"])
		want = {}
		for r in listed:
			if r.status in ("Open", "Closed"):
				key = "Yes" if r.priority == "High" else "No"
				want[key] = want.get(key, 0) + 1
		self.assertEqual(dict(map(tuple, out["rows"])), want)
		# Explore opens every spec, one it cannot change read only (`why_fixed` in made_from.js)
		self.assertTrue(out["explore"].startswith("/desk/insights/explore?spec="))

	def test_query_says_the_hours_time_zone_and_groups_that_multiply(self):
		mine = [["description", "like", f"{PREFIX}%"]]
		hourly = spec(
			todo_count(date_field="creation"),
			filters=mine,
			time={"interval": "hour", "range": {"last": 24, "unit": "hour"}},
		)
		out = insights_query(spec=hourly, chart_type="Bar", ctx=ctx(DESK_USER))
		self.assertEqual(out["columns"][0]["time_zone"], frappe.utils.get_system_timezone())
		self.assertEqual(sum(r[1] for r in out["rows"]), 3)
		by_assignee = spec(
			todo_count(), filters=mine, group_by=[{"field": "_assign", "each": True, "key": "assigned_to"}]
		)
		out = insights_query(spec=by_assignee, chart_type="Row", ctx=ctx(DESK_USER))
		self.assertTrue(out["columns"][0]["multiplies"])
		self.assertEqual(out["rows"], [[None, 3]])

	def test_a_refused_spec_comes_back_with_the_engines_message(self):
		for bad, words in (
			(spec(group_by=["no_such_field"]), "no_such_field"),
			({"version": 1, "metrics": [todo_count()], "timespan": "this year"}, "time.range"),
			(spec(todo_count(date_field=None), time={"interval": "month"}), "date field"),
		):
			with self.subTest(words=words):
				out = insights_query(spec=bad, ctx=ctx(DESK_USER))
				self.assertIn(words, out["error"])
				self.assertNotIn("<strong>", out["error"])
				self.assertNotIn("rows", out)

	def test_data_the_user_may_not_read_is_refused(self):
		out = insights_query(
			spec=spec({"key": "errors", "doctype": "Error Log", "aggregate": "count"}), ctx=ctx(DESK_USER)
		)
		self.assertTrue(out["permission"])
		self.assertIn("Error Log", out["error"])
		self.assertNotIn("rows", out)

	def test_the_users_own_restrictions_are_named(self):
		frappe.set_user("Administrator")
		permission = frappe.get_doc(
			{"doctype": "User Permission", "user": DESK_USER, "allow": "Role", "for_value": "Desk User"}
		).insert()
		self.addCleanup(frappe.delete_doc, "User Permission", permission.name, ignore_permissions=True)
		frappe.set_user(DESK_USER)
		out = insights_query(spec=spec(), ctx=ctx(DESK_USER))
		# the result's own words, as a chart says them under it (`user_permissions.limited_by`)
		# a ToDo is read as its own or assigned: a rule of the DocType, said beside (critic 4 F-41)
		limited = [
			{"doctype": "Role", "values": ["Desk User"], "count": 1},
			{"doctype": "ToDo", "rule": True},
		]
		self.assertEqual(out["limited_by"], limited)
		self.assertIn("no value", out["limited_by_note"])
		self.assertEqual(out["rows"], [[3]])
		rows = {"version": 1, "source": {"doctype": "ToDo"}, "columns": ["name"]}
		self.assertEqual(
			insights_query(spec=rows, chart_type="List", ctx=ctx(DESK_USER))["limited_by"], limited
		)

	def test_a_rule_that_narrows_the_rows_is_said_with_no_user_permission(self):
		"""A permission query leaves out rows no User Permission names: a count of them reads 0 with
		nothing said (critic 4 F-41). The result says its rows are what the user can read."""
		from frappe.analytics.user_permissions import limited_by

		frappe.set_user(DESK_USER)
		self.assertEqual(limited_by(["ToDo"]), [{"doctype": "ToDo", "rule": True}])
		self.assertEqual(limited_by(["Role"]), [])
		frappe.set_user("Administrator")
		self.assertEqual(limited_by(["ToDo"]), [])

	# keeping

	def test_save_chart_as_the_user(self):
		out = insights_save_chart(
			title="FT Open by status",
			spec=spec({"metric": METRIC}, group_by=["status"]),
			chart_type="Bar",
			ctx=ctx(DESK_USER),
		)
		doc = frappe.get_doc("Chart", out["chart"])
		self.assertEqual(doc.owner, DESK_USER)
		self.assertEqual(out["link"], f"/desk/insights/charts/{doc.name}")

	def test_save_chart_keeps_how_it_is_drawn(self):
		frappe.set_user(DESK_USER)
		options = {
			"stacked": "percent",
			"series": {"open": {"type": "line", "axis": "y2", "color": "green"}},
			"reference_lines": [{"value": 3, "label": "Target"}],
		}
		out = insights_save_chart(
			title="FT Drawn",
			spec=spec({"metric": METRIC}, group_by=["status"]),
			chart_type="Bar",
			options=options,
			ctx=ctx(DESK_USER),
		)
		self.assertEqual(
			json.loads(frappe.db.get_value("Chart", out["chart"], "options")), {"version": 1, **options}
		)
		self.assertIn(
			'"reference_lines"',
			confirm_prompt(
				insights_save_chart, {"title": "x", "chart_type": "Bar", "spec": spec(), "options": options}
			),
		)
		# what the type does not draw is refused, in words
		out = insights_save_chart(
			title="FT Not drawn",
			spec=spec({"metric": METRIC}, group_by=["status"]),
			chart_type="Donut",
			options={"stacked": True},
			ctx=ctx(DESK_USER),
		)
		self.assertIn("is not a key of a Donut chart's options", out["error"])
		# a colour is one of the palette's names, not any CSS colour
		out = insights_save_chart(
			title="FT Not a palette colour",
			spec=spec({"metric": METRIC}, group_by=["status"]),
			chart_type="Bar",
			options={"series": {"open": {"color": "#00ff00"}}},
			ctx=ctx(DESK_USER),
		)
		self.assertIn("options.series.open.color", out["error"])

	def test_save_chart_refuses_explores_own_state(self):
		frappe.set_user(DESK_USER)
		out = insights_save_chart(
			title="FT Steps",
			spec=spec({"metric": METRIC}),
			chart_type="Number",
			options={"explore": {"steps": [{"source": "Note"}], "at": 0}},
			ctx=ctx(DESK_USER),
		)
		self.assertIn("options.explore", out["error"])
		self.assertFalse(frappe.db.exists("Chart", {"chart_name": "FT Steps"}))

	def test_a_list_of_records_is_read_and_saved(self):
		rows = {
			"version": 1,
			"source": {"doctype": "ToDo"},
			"columns": ["description", "status"],
			"filters": [["description", "like", f"{PREFIX}%"]],
			"order_by": [{"by": "date", "order": "asc"}],
		}
		out = insights_query(spec=rows, chart_type="List", ctx=ctx(DESK_USER))
		# the user's own ToDos only, oldest first
		self.assertEqual(out["row_count"], 3)
		self.assertEqual([r["status"] for r in out["rows"]], ["Open", "Open", "Closed"])
		self.assertEqual([c["name"] for c in out["columns"]], ["description", "status"])
		# a list opens in Explore as a list, not grouped (ticket 131)
		spec_part, chart_type = out["explore"].split("?spec=", 1)[1].split("&chart_type=")
		self.assertEqual(json.loads(unquote(spec_part))["columns"], rows["columns"])
		self.assertEqual(chart_type, "List")
		saved = insights_save_chart(title="FT My ToDos", spec=rows, chart_type="List", ctx=ctx(DESK_USER))
		self.assertEqual(frappe.db.get_value("Chart", saved["chart"], "chart_type"), "List")
		# a spec of numbers is not a list
		self.assertIn(
			"holds a list of rows",
			insights_query(spec=spec(), chart_type="List", ctx=ctx(DESK_USER))["error"],
		)

	def test_save_chart_refuses_a_spec_the_engine_refuses(self):
		out = insights_save_chart(
			title="FT Bad", spec=spec(group_by=["no_such_field"]), chart_type="Bar", ctx=ctx(DESK_USER)
		)
		self.assertIn("no_such_field", out["error"])
		self.assertFalse(frappe.db.exists("Chart", {"chart_name": "FT Bad"}))

	def test_a_desk_user_cannot_save_a_metric(self):
		with self.assertRaisesRegex(frappe.PermissionError, "may not create a Metric"):
			insights_save_metric(
				name="FT Closed ToDos",
				description="ToDos closed",
				metric={"doctype": "ToDo", "aggregate": "count", "filters": [["status", "=", "Closed"]]},
				ctx=ctx(DESK_USER),
			)
		self.assertFalse(frappe.db.exists("Metric", "FT Closed ToDos"))

	def test_a_saved_metric_is_used_by_name(self):
		frappe.set_user(ANALYST)
		out = insights_save_metric(
			name="FT Closed ToDos",
			description="ToDos closed",
			metric={
				"doctype": "ToDo",
				"aggregate": "count",
				"filters": [["status", "=", "Closed"]],
				"date_field": "date",
			},
			ctx=ctx(ANALYST),
		)
		self.assertEqual(out["link"], "/desk/insights/metrics/FT%20Closed%20ToDos")
		stored = frappe.db.get_value(
			"Metric", "FT Closed ToDos", ["type", "document_type", "spec"], as_dict=True
		)
		self.assertEqual((stored["type"], stored["document_type"]), ("Aggregate", "ToDo"))
		self.assertEqual(json.loads(stored["spec"])["aggregate"], "count")
		formula = insights_save_metric(
			name="FT Closed Share",
			description="Closed over open",
			metric={
				"formula": "{closed} / {open}",
				"parts": [{"metric": "FT Closed ToDos", "key": "closed"}, {"metric": METRIC, "key": "open"}],
				"format": "percent",
			},
			ctx=ctx(ANALYST),
		)
		stored = frappe.db.get_value("Metric", formula["metric"], ["type", "spec"], as_dict=True)
		self.assertEqual((stored["type"], json.loads(stored["spec"])["format"]), ("Formula", "percent"))
		frappe.set_user(DESK_USER)
		rows = insights_query(
			spec=spec(out["use_as"], filters=[["description", "like", f"{PREFIX}%"]]), ctx=ctx(DESK_USER)
		)["rows"]
		self.assertEqual(rows, [[1]])

	def test_a_desk_user_cannot_make_a_dashboard(self):
		chart = insights_save_chart(title="FT Mine", spec=spec(), chart_type="Number", ctx=ctx(DESK_USER))
		with self.assertRaisesRegex(frappe.PermissionError, "may not create a Dashboard"):
			insights_add_to_dashboard(
				charts=[chart["chart"]], dashboard="FT Board", create=True, ctx=ctx(DESK_USER)
			)
		self.assertFalse(frappe.db.exists("Dashboard", "FT Board"))

	def test_make_a_dashboard_of_charts_and_add_one_more(self):
		frappe.set_user(MANAGER)
		charts = [
			insights_save_chart(title=f"FT Chart {i}", spec=spec(), chart_type="Number", ctx=ctx(MANAGER))[
				"chart"
			]
			for i in range(3)
		]
		out = insights_add_to_dashboard(
			charts=charts[:2], dashboard="FT Board", create=True, width="Third", ctx=ctx(MANAGER)
		)
		self.assertEqual(out["link"], "/desk/insights/dashboards/FT%20Board")
		again = insights_add_to_dashboard(charts=charts, dashboard="FT Board", ctx=ctx(MANAGER))
		self.assertEqual(again["added"], [charts[2]])
		items = frappe.get_doc("Dashboard", "FT Board").items
		self.assertEqual([i.chart for i in items], charts)
		self.assertEqual(frappe.db.get_value("Dashboard", "FT Board", "module"), "Analytics")

	def test_the_specs_new_keys_are_saved_and_read_back(self):
		# what Explore and the dashboard added since the skill was written, written by Flow's tools
		# and read back by its own `read_records`, as the user
		frappe.set_user(MANAGER)
		read = lambda doctype, name, fields: read_records(  # noqa: E731
			doctype=doctype, filters={"name": name}, fields=fields, ctx=ctx(MANAGER)
		)["records"][0]
		by_status = {"metrics": [todo_count()], "group_by": ["status"]}
		specs = {
			"other": spec(
				todo_count(),
				group_by=["status"],
				order_by=[{"by": "todos", "order": "desc"}],
				limit=1,
				other=True,
			),
			"values": spec(
				todo_count(), group_by=["status"], order_by=[{"by": "status", "values": ["Open", "Closed"]}]
			),
			"calculated": spec(
				todo_count(), calculated=[{"key": "s", "label": "S", "text": "status"}], group_by=["s"]
			),
			"steps": spec(
				{"key": "n", "label": "N", "step": "by status", "aggregate": "count"},
				steps={"by status": by_status},
			),
		}
		for key, s in specs.items():
			with self.subTest(key=key):
				out = insights_save_chart(title=f"FT Key {key}", spec=s, chart_type="Bar", ctx=ctx(MANAGER))
				saved = json.loads(read("Chart", out["chart"], ["spec"])["spec"])
				self.assertIn(key, json.dumps(saved))
				self.assertEqual(saved, dump(parse(s)))
		rows = {"version": 1, "source": {"doctype": "ToDo"}, "columns": ["status"], "limit": 5}
		out = insights_save_chart(title="FT Key list", spec=rows, chart_type="List", ctx=ctx(MANAGER))
		self.assertEqual(json.loads(read("Chart", out["chart"], ["spec"])["spec"])["columns"], ["status"])
		# a Metric's decimal places
		frappe.set_user(ANALYST)
		places = {"doctype": "ToDo", "aggregate": "count", "precision": 1}
		metric = insights_save_metric(name="FT Decimals", description="d", metric=places, ctx=ctx(ANALYST))
		self.assertEqual(json.loads(frappe.get_doc("Metric", metric["metric"]).spec)["precision"], 1)
		prompt = confirm_prompt(insights_save_metric, {"name": "x", "metric": places})
		self.assertIn("Decimal places: 1", prompt)
		# a dashboard's period and interval, made with them and changed after
		frappe.set_user(MANAGER)
		period = {"last": 30, "unit": "day"}
		board = insights_add_to_dashboard(
			charts=[out["chart"]],
			dashboard="FT Period",
			create=True,
			time_range=period,
			time_interval="Week",
			ctx=ctx(MANAGER),
		)
		got = read("Dashboard", board["dashboard"], ["time_range", "time_interval"])
		self.assertEqual((json.loads(got["time_range"]), got["time_interval"]), (period, "Week"))
		insights_add_to_dashboard(charts=[], dashboard="FT Period", time_range="any", ctx=ctx(MANAGER))
		self.assertEqual(json.loads(read("Dashboard", "FT Period", ["time_range"])["time_range"]), "any")
		# a model's JSON text reads as its object
		week = '{"last": 7, "unit": "day"}'
		insights_add_to_dashboard(charts=[], dashboard="FT Period", time_range=week, ctx=ctx(MANAGER))
		self.assertEqual(
			json.loads(read("Dashboard", "FT Period", ["time_range"])["time_range"]), json.loads(week)
		)
		# a period refused adds no chart either
		more = insights_save_chart(title="FT Key more", spec=spec(), chart_type="Number", ctx=ctx(MANAGER))
		with self.assertRaises(frappe.ValidationError):
			insights_add_to_dashboard(
				charts=[more["chart"]], dashboard="FT Period", time_range={"last": "x"}, ctx=ctx(MANAGER)
			)
		self.assertNotIn(more["chart"], [i.chart for i in frappe.get_doc("Dashboard", "FT Period").items])
		self.assertIn(
			'Opens on the period: {"last": 30',
			confirm_prompt(insights_add_to_dashboard, {"dashboard": "x", "charts": [], "time_range": period}),
		)

	def test_adding_to_a_dashboard_that_does_not_exist_is_refused(self):
		frappe.set_user(MANAGER)
		chart = insights_save_chart(title="FT Lone", spec=spec(), chart_type="Number", ctx=ctx(MANAGER))
		with self.assertRaises(frappe.DoesNotExistError):
			insights_add_to_dashboard(charts=[chart["chart"]], dashboard="FT Nowhere", ctx=ctx(MANAGER))

	# the setting

	def test_an_agent_goes_without_the_tools_and_skill_while_insights_is_off(self):
		frappe.set_user("Administrator")
		sync_builtin_tools()
		sync_skills()
		agent = frappe.new_doc("Flow Agent")
		for t in TOOLS:
			agent.append("tools", {"tool": builtin_name(t.name)})
		agent.append("tools", {"tool": builtin_name(SKILL_TOOL_SLUG)})
		agent.append("skills", {"skill": SKILL})
		names = {t.name for t in TOOLS}
		self.assertTrue(names <= {t.name for t in agent.client_tools()})
		self.assertIn(SKILL, [s["name"] for s in agent.visible_skills()])
		with self.change_settings("System Settings", enable_analytics=0):
			self.assertFalse(names & {t.name for t in agent.client_tools()})
			self.assertNotIn(SKILL, [s["name"] for s in agent.visible_skills()])

	def test_every_tool_refuses_while_insights_is_off(self):
		calls = (
			(insights_find, {"search": "FT"}),
			(insights_query, {"spec": spec()}),
			(insights_save_chart, {"title": "FT Off", "spec": spec(), "chart_type": "Number"}),
			(
				insights_save_metric,
				{"name": "FT Off", "description": "off", "metric": {"doctype": "ToDo", "aggregate": "count"}},
			),
			(insights_add_to_dashboard, {"charts": ["x"], "dashboard": "FT Off", "create": True}),
		)
		self.assertEqual([t.name for t, _args in calls], [t.name for t in TOOLS])
		frappe.set_user("Administrator")
		with self.change_settings("System Settings", enable_analytics=0):
			frappe.set_user(ANALYST)
			for tool, args in calls:
				with self.subTest(tool=tool.name):
					with self.assertRaisesRegex(frappe.PermissionError, "Insights is not enabled"):
						tool(**args, ctx=ctx(ANALYST))
