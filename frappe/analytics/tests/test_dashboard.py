# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A dashboard filter applies to the charts it names, and the rows behind a point carry the
DocType's list view fields the reader may read."""

import json

import frappe
from frappe.analytics import api
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.rows import rows
from frappe.analytics.spec import CURRENT_VERSION, SpecError
from frappe.tests import IntegrationTestCase

ORDER = "ADB Order"
COMPANY = "ADB Company"
READER_ROLE = "ADB Reader"
READER = "adb-reader@example.com"
# may select an Order, to pick one in a Link, and not read it; reads Company
SELECTOR_ROLE = "ADB Selector"
SELECTOR = "adb-selector@example.com"
DASHBOARD = "ADB Dashboard"
OTHER_DASHBOARD = "ADB Other Dashboard"
# a module the reader is blocked from: its dashboards are not theirs to read
TITLES = ("ADB Total", "ADB Count")

# (company, status, amount, cost)
ORDERS = [("A", "Open", 100, 1), ("A", "Paid", 50, 2), ("B", "Open", 70, 3)]


def _delete_charts() -> None:
	for name in frappe.get_all("Chart", {"chart_name": ["like", "ADB %"]}, pluck="name"):
		frappe.delete_doc("Chart", name, force=True)


def _user(email: str, roles: list[str]) -> None:
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True)
	user = frappe.get_doc({"doctype": "User", "email": email, "first_name": "ADB"}).insert()
	user.add_roles(*roles)


class TestDashboard(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		for role in (READER_ROLE, SELECTOR_ROLE):
			if not frappe.db.exists("Role", role):
				frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert()
		if frappe.db.exists("DocType", ORDER):
			frappe.delete_doc("DocType", ORDER, force=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{ORDER}`")
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": ORDER,
				"module": "Core",
				"custom": 1,
				"autoname": "hash",
				"title_field": "customer",
				"fields": [
					{"fieldname": "customer", "fieldtype": "Data", "label": "Customer"},
					{"fieldname": "company", "fieldtype": "Data", "label": "Company"},
					{"fieldname": "status", "fieldtype": "Data", "label": "Status", "in_list_view": 1},
					{"fieldname": "amount", "fieldtype": "Currency", "label": "Amount", "in_list_view": 1},
					{
						"fieldname": "cost",
						"fieldtype": "Currency",
						"label": "Cost",
						"in_list_view": 1,
						"permlevel": 1,
					},
					# no column in the table: the rows never select it
					{
						"fieldname": "summary",
						"fieldtype": "Data",
						"label": "Summary",
						"in_list_view": 1,
						"is_virtual": 1,
					},
				],
				"permissions": [
					{"role": "System Manager", "read": 1, "write": 1, "create": 1},
					{"role": "System Manager", "read": 1, "write": 1, "permlevel": 1},
					{"role": READER_ROLE, "read": 1},
					{"role": SELECTOR_ROLE, "select": 1, "read": 0, "write": 0, "create": 0, "delete": 0},
				],
			}
		).insert()
		for company, status, amount, cost in ORDERS:
			frappe.get_doc(
				{
					"doctype": ORDER,
					"customer": f"{company} customer",
					"company": company,
					"status": status,
					"amount": amount,
					"cost": cost,
				}
			).insert()
		if frappe.db.exists("DocType", COMPANY):
			frappe.delete_doc("DocType", COMPANY, force=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{COMPANY}`")
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": COMPANY,
				"module": "Core",
				"custom": 1,
				"autoname": "Prompt",
				"fields": [{"fieldname": "title", "fieldtype": "Data", "label": "Title"}],
				"permissions": [
					{"role": "System Manager", "read": 1, "write": 1, "create": 1},
					{"role": READER_ROLE, "read": 1},
					{"role": SELECTOR_ROLE, "read": 1},
				],
			}
		).insert()
		for name in ("ADB X", "ADB Y", "ADB Z"):
			frappe.get_doc({"doctype": COMPANY, "__newname": name}).insert()
		_user(READER, [READER_ROLE, "Desk User"])
		_user(SELECTOR, [SELECTOR_ROLE, "Desk User"])
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for dashboard in (DASHBOARD, OTHER_DASHBOARD):
			frappe.delete_doc("Dashboard", dashboard, force=True, ignore_missing=True)
		_delete_charts()
		for user in (READER, SELECTOR):
			frappe.delete_doc("User", user, force=True, ignore_missing=True)
		frappe.db.delete("User Permission", {"user": READER})
		for doctype in (ORDER, COMPANY):
			frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True)
			# deleting a DocType keeps its table and rows
			frappe.db.sql_ddl(f"drop table if exists `tab{doctype}`")
		for role in (READER_ROLE, SELECTOR_ROLE):
			frappe.delete_doc("Role", role, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		for dashboard in (DASHBOARD, OTHER_DASHBOARD):
			frappe.delete_doc("Dashboard", dashboard, force=True, ignore_missing=True)
		_delete_charts()
		# a Chart's name is generated: the tests name a chart by its title
		self.charts = {}
		for title, aggregate in zip(TITLES, ("sum", "count"), strict=True):
			metric = {"label": title, "doctype": ORDER, "aggregate": aggregate, "date_field": "creation"}
			if aggregate == "sum":
				metric["field"] = "amount"
			self.charts[title] = (
				frappe.get_doc(
					{
						"doctype": "Chart",
						"chart_name": title,
						"chart_type": "Number",
						"spec": json.dumps({"version": 1, "metrics": [metric]}),
					}
				)
				.insert()
				.name
			)

	def tearDown(self):
		frappe.set_user("Administrator")

	def names(self, titles):
		# what is not a title goes through as it is, so a wrong applies_to stays wrong
		return [self.charts.get(t, t) if isinstance(t, str) else t for t in titles]

	def make_dashboard(self, applies_to: list | None = None, charts: tuple = TITLES):
		"""`applies_to` and `charts` name charts by title."""
		company = {"label": "Company", "fieldname": "company", "fieldtype": "Data"}
		if applies_to is not None:
			company["applies_to"] = self.names(applies_to) if isinstance(applies_to, list) else applies_to
		return frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": DASHBOARD,
				"items": [{"item_type": "Chart", "chart": c, "width": "Half"} for c in self.names(charts)],
				"filters_json": json.dumps({"version": 1, "filters": [company]}),
			}
		).insert()

	def number(self, chart: str, dashboard: str | None = None) -> float:
		data = page_api.get_chart_data(self.charts[chart], filters={"company": "A"}, dashboard=dashboard)
		return data["result"]["rows"][-1][-1]

	# an empty result says why, as narrowly as it can (grammar T3, critic 5 #4)

	def test_an_empty_result_names_the_narrowest_cause(self):
		def why(spec, **kwargs):
			metric = {
				"label": "n",
				"key": "n",
				"doctype": ORDER,
				"aggregate": "count",
				"date_field": "creation",
			}
			return page_api.query(json.dumps({"version": 1, "metrics": [metric], **spec}), **kwargs).get(
				"empty"
			)

		# rows: nothing to say
		self.assertIsNone(why({}, filters={"company": "A"}))
		# none under the bar's filter
		self.assertEqual(
			why({}, filters={"company": "C"}), {"doctype": ORDER, "cause": "bar", "by": ["company"]}
		)
		# rows under the bar's, none under the card's own filter
		own = {"filters": [["status", "=", "Closed"]]}
		self.assertEqual(
			why(own, filters={"company": "A"}), {"doctype": ORDER, "cause": "own", "by": ["status"]}
		)
		# no row of the DocType at all, whatever the filters: said once, not as a filter's
		frappe.db.delete(ORDER)
		try:
			self.assertEqual(
				why(own, filters={"company": "C"}), {"doctype": ORDER, "cause": "none", "limited": False}
			)
			rows = page_api.get_rows(
				json.dumps({"version": 1, "source": {"doctype": ORDER}, "columns": ["name"]})
			)
			self.assertEqual(rows["empty"]["cause"], "none")
		finally:
			frappe.db.rollback()

	def test_an_empty_result_names_only_the_filters_that_emptied_it(self):
		"""Critic 7 #6, #5: "Document Status is not Cancelled" was named, with a button, where it
		emptied nothing, and a saved metric's own filter was never named at all."""

		def why(spec, where=(), **kwargs):
			metric = {
				"label": "n",
				"key": "n",
				"doctype": ORDER,
				"aggregate": "count",
				"date_field": "creation",
			}
			if where:
				metric = {**metric, "filters": [list(f) for f in where]}
			return page_api.query(json.dumps({"version": 1, "metrics": [metric], **spec}), **kwargs).get(
				"empty"
			)

		def by(*filters, **kwargs):
			return why({"filters": [list(f) for f in filters]}, **kwargs)["by"]

		# Status left nothing; Company A has rows: Status alone is named
		self.assertEqual(by(("company", "=", "A"), ("status", "=", "Closed")), ["status"])
		# each leaves nothing by itself: both are named, each must change
		self.assertEqual(by(("company", "=", "C"), ("status", "=", "Closed")), ["company", "status"])
		# no Paid order of B, but removing either leaves rows (A's Paid one, B's Open one): both
		self.assertEqual(by(("company", "=", "B"), ("status", "=", "Paid")), ["company", "status"])
		# no removal frees it and each alone has rows: they left nothing together, none is named
		together = (("company", "=", "B"), ("status", "=", "Paid"), ("cost", "=", 1))
		self.assertEqual(by(*together), [])
		# the period alone: every order is newer than it
		past = {"interval": "month", "range": {"from": "2000-01-01", "to": "2000-01-31"}}
		own = why({"time": past, "filters": [["company", "=", "A"]]})
		self.assertEqual((own["cause"], own["by"]), ("own", ["period"]))
		# the bar's filters: Open orders exist, none of C
		bar = why({}, filters={"company": "C", "status": "Open"})
		self.assertEqual((bar["cause"], bar["by"]), ("bar", ["company"]))
		# a value's own condition leaves nothing whatever the filters: it is named, in words
		value = why({"filters": [["company", "=", "A"]]}, where=[("status", "=", "Closed")])
		self.assertEqual(value["by"], [])
		self.assertEqual(value["value"], [{"label": "n", "conditions": ["Status is Closed"]}])
		# the bar's period is one of the causes: with nothing in it at all, it is the one named,
		# not the card's own Status that also leaves nothing
		past = json.dumps({"from": "2000-01-01", "to": "2000-01-31"})
		self.assertEqual(why({"filters": [["status", "=", "Closed"]]}, time_range=past)["by"], ["period"])
		# a bar's period with rows, and the card's Status: the Status
		year = json.dumps({"calendar": "current", "unit": "year"})
		self.assertEqual(why({"filters": [["status", "=", "Closed"]]}, time_range=year)["by"], ["status"])
		# and a value's condition is blamed only when it leaves nothing under no period at all
		self.assertEqual(why({}, where=[("status", "=", "Open")], time_range=past)["by"], ["period"])
		# a Number reads its last period: with nothing in it at all, that period is the cause, not the
		# bar's filter that also leaves nothing (ticket 162's #11)
		number = {"time": {"interval": "month", "range": {"last": 1, "unit": "year"}}}
		self.assertEqual(why(number, filters={"company": "C"}, compare_to_date=1)["by"], ["company"])
		self.enterContext(self.freeze_time(frappe.utils.add_months(frappe.utils.nowdate(), 1)))
		self.assertEqual(why(number, filters={"company": "C"}, compare_to_date=1)["by"], ["period"])

	def test_an_empty_result_over_several_doctypes_names_its_cause(self):
		"""Critic 6 #5: a card over several DocTypes had no cause, so it named its own period while
		the bar's filter had emptied it."""

		def why(spec, **kwargs):
			metrics = [
				{"label": d, "key": f"n{k}", "doctype": d, "aggregate": "count", "date_field": "creation"}
				for k, d in enumerate((ORDER, COMPANY))
			]
			spec = {"version": 1, "metrics": metrics, "time": {"interval": "month"}, **spec}
			return page_api.query(json.dumps(spec), **kwargs).get("empty")

		past = {"from": "2000-01-01", "to": "2000-01-31"}
		both = {"doctype": ORDER, "doctypes": [ORDER, COMPANY]}
		self.assertIsNone(why({}))
		# no row of either under the bar's period
		self.assertEqual(why({}, time_range=json.dumps(past)), {**both, "cause": "bar", "by": ["period"]})
		# the bar's filter, on a field both have, emptied it; its period did not
		self.assertEqual(
			why({}, filters=json.dumps([["name", "=", "nothing"]])), {**both, "cause": "bar", "by": ["name"]}
		)
		# none under the card's own period
		self.assertEqual(
			why({"time": {"interval": "month", "range": past}}), {**both, "cause": "own", "by": ["period"]}
		)
		frappe.db.delete(ORDER)
		frappe.db.delete(COMPANY)
		try:
			self.assertEqual(why({}), {**both, "cause": "none", "limited": False})
		finally:
			frappe.db.rollback()

	def test_a_value_of_a_doctype_with_no_rows_is_not_a_cause(self):
		"""Review of critic 6 #5: with one of two DocTypes empty, the other's read took the empty one's
		value and filters, so it named filters that emptied nothing, or failed on a field it lacks."""

		def why(company_filter):
			metrics = [
				{
					"label": "Lost orders",
					"key": "a",
					"doctype": ORDER,
					"aggregate": "count",
					"date_field": "creation",
					"filters": [["status", "=", "Lost"]],
				},
				{
					"label": "Companies",
					"key": "b",
					"doctype": COMPANY,
					"aggregate": "count",
					"date_field": "creation",
					"filters": [company_filter],
				},
			]
			spec = {
				"version": 1,
				"metrics": metrics,
				"time": {"interval": "month", "range": {"last": 1, "unit": "year"}},
				"filters": [["name", "!=", "nothing"]],
			}
			return page_api.query(json.dumps(spec)).get("empty")

		frappe.db.delete(COMPANY)
		try:
			for company_filter in (["owner", "=", "Administrator"], ["title", "=", "x"]):
				empty = why(company_filter)
				self.assertEqual((empty["cause"], empty["by"]), ("own", []), company_filter)
				self.assertEqual([v["label"] for v in empty["value"]], ["Lost orders"], company_filter)
		finally:
			frappe.db.rollback()

	def test_a_filter_on_a_new_column_over_several_doctypes_is_read_on_each(self):
		"""Review of critic 6 #5: a filter on a new column was dropped where a DocType has no field
		of its name, so the period was named for what the filter emptied."""
		metrics = [
			{"label": d, "key": f"n{k}", "doctype": d, "aggregate": "count", "date_field": "creation"}
			for k, d in enumerate((ORDER, COMPANY))
		]
		spec = {
			"version": 1,
			"calculated": [{"key": "who", "label": "Who", "first_set": ["owner"], "else": "x"}],
			"metrics": metrics,
			"time": {"interval": "month", "range": {"last": 1, "unit": "year"}},
			"filters": [["who", "=", "nobody"]],
		}
		empty = page_api.query(json.dumps(spec)).get("empty")
		self.assertEqual((empty["cause"], empty["by"]), ("own", ["who"]))

	# applies_to

	def test_a_filter_without_applies_to_reaches_every_chart(self):
		self.make_dashboard()
		self.assertEqual(self.number("ADB Total", DASHBOARD), 150)
		self.assertEqual(self.number("ADB Count", DASHBOARD), 2)

	def test_a_filter_reaches_only_the_charts_it_applies_to(self):
		self.make_dashboard(applies_to=["ADB Total"])
		self.assertEqual(self.number("ADB Total", DASHBOARD), 150)
		self.assertEqual(self.number("ADB Count", DASHBOARD), 3)
		# asked without its dashboard, a chart takes every filter it is given, as before
		self.assertEqual(self.number("ADB Count"), 2)

	def test_a_filter_that_applies_to_no_chart_reaches_none(self):
		self.make_dashboard(applies_to=[])
		self.assertEqual(self.number("ADB Total", DASHBOARD), 220)
		self.assertEqual(self.number("ADB Count", DASHBOARD), 3)
		self.assertEqual(page_api.get_dashboard(DASHBOARD)["filters"][0]["applies_to"], [])

	def test_the_dashboard_reports_applies_to(self):
		self.make_dashboard(applies_to=["ADB Count"])
		board = page_api.get_dashboard(DASHBOARD)
		self.assertEqual(board["filters"][0]["applies_to"], self.names(["ADB Count"]))

	def test_the_dashboard_and_its_list_say_who_made_it(self):
		"""One who may change or delete another's dashboard is told whose it is (critic 4 #4)."""
		self.make_dashboard()
		board = page_api.get_dashboard(DASHBOARD)
		owner = frappe.db.get_value("Dashboard", DASHBOARD, "owner")
		self.assertEqual((board["owner"], board["owner_name"]), (owner, frappe.utils.get_fullname(owner)))
		[row] = page_api.get_list("Dashboard", fields=["name", "owner"], filters={"name": DASHBOARD})
		self.assertEqual(row["owner_name"], frappe.utils.get_fullname(owner))

	def test_the_dashboard_keeps_its_period_as_the_specs_range(self):
		doc = self.make_dashboard()
		self.assertIsNone(page_api.get_dashboard(DASHBOARD)["time_range"])
		for stored, read in (
			({"calendar": "current", "unit": "quarter"}, {"calendar": "current", "unit": "quarter"}),
			({"last": 30, "unit": "day"}, {"last": 30, "unit": "day"}),
			("any", "any"),
		):
			doc.time_range = json.dumps(stored)
			doc.save()
			self.assertEqual(page_api.get_dashboard(DASHBOARD)["time_range"], read)
		# what the spec does not read is refused, as a chart's range is
		for wrong in (
			"this quarter",
			'{"last": 30, "unit": "decade"}',
			'{"from": "2026-03-01", "to": "2026-01-01"}',
		):
			doc = frappe.get_doc("Dashboard", DASHBOARD)
			doc.time_range = wrong
			with self.subTest(wrong), self.assertRaises(SpecError):
				doc.save()
			frappe.clear_last_message()

	def test_a_chart_that_left_the_dashboard_leaves_its_filters(self):
		self.make_dashboard(applies_to=["ADB Total", "ADB Count"], charts=("ADB Count",))
		filters = json.loads(frappe.db.get_value("Dashboard", DASHBOARD, "filters_json"))["filters"]
		self.assertEqual(filters[0]["applies_to"], self.names(["ADB Count"]))

	def test_a_chart_added_from_explore_joins_the_filters_that_name_their_charts(self):
		"""As a card added in Edit does: a filter that names its charts names the new one too."""
		self.make_dashboard(applies_to=["ADB Total"], charts=("ADB Total",))
		frappe.get_doc("Dashboard", DASHBOARD).add_chart(self.charts["ADB Count"])
		self.assertEqual(
			page_api.get_dashboard(DASHBOARD)["filters"][0]["applies_to"],
			self.names(["ADB Total", "ADB Count"]),
		)
		self.assertEqual(self.number("ADB Count", DASHBOARD), 2)

	def test_the_filters_are_read_by_their_version(self):
		"""Stored as `{"version", "filters"}` with the lowest version that reads them; filters of a
		newer version are refused by name, and a bare list is not read."""
		self.make_dashboard()
		stored = json.loads(frappe.db.get_value("Dashboard", DASHBOARD, "filters_json"))
		self.assertEqual(stored["version"], 1)
		self.assertEqual([f["fieldname"] for f in stored["filters"]], ["company"])
		for value, words in (
			(
				{"version": CURRENT_VERSION + 1, "filters": stored["filters"]},
				"made by a newer version of Frappe",
			),
			(stored["filters"], "must be an object"),
			({"filters": stored["filters"]}, "needs its version"),
		):
			frappe.db.set_value("Dashboard", DASHBOARD, "filters_json", json.dumps(value))
			with self.subTest(value), self.assertRaises(SpecError) as caught:
				page_api.get_dashboard(DASHBOARD)
			frappe.clear_last_message()
			self.assertIn(words, str(caught.exception))

	def test_applies_to_is_a_list_of_chart_names(self):
		total = self.charts["ADB Total"]
		for wrong in (total, [1], [{"chart": total}]):
			with self.subTest(wrong=wrong), self.assertRaises(frappe.ValidationError):
				self.make_dashboard(applies_to=wrong)

	def test_a_dashboard_with_items_opens_on_the_insights_page(self):
		self.make_dashboard()
		doc = frappe.get_doc("Dashboard", DASHBOARD)
		doc.run_method("onload")
		self.assertEqual(doc.get_onload().get("route"), ["insights", "dashboards", DASHBOARD])
		self.assertNotIn("island", doc.get_onload())

	def test_an_empty_dashboard_is_the_insights_pages_and_stores_nothing(self):
		# a new dashboard holds no words of the product's: the page says it is empty
		frappe.get_doc({"doctype": "Dashboard", "dashboard_name": DASHBOARD}).insert()
		doc = frappe.get_doc("Dashboard", DASHBOARD)
		self.assertEqual(doc.items, [])
		doc.run_method("onload")
		self.assertEqual(doc.get_onload().get("route"), ["insights", "dashboards", DASHBOARD])

	def test_a_dashboard_of_desks_own_cards_keeps_desks_view(self):
		card = frappe.get_doc(
			{
				"doctype": "Number Card",
				"label": "ADB Card",
				"type": "Document Type",
				"document_type": ORDER,
				"function": "Count",
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Number Card", card.name, force=True)
		frappe.get_doc(
			{"doctype": "Dashboard", "dashboard_name": DASHBOARD, "cards": [{"card": card.name}]}
		).insert()
		doc = frappe.get_doc("Dashboard", DASHBOARD)
		doc.run_method("onload")
		self.assertNotIn("route", doc.get_onload())

	def test_any_time_drops_the_charts_own_timespan(self):
		chart = frappe.get_doc("Chart", self.charts["ADB Count"])
		spec = json.loads(chart.spec)
		chart.spec = json.dumps({**spec, "time": {"range": {"calendar": "previous", "unit": "year"}}})
		chart.save()
		self.assertEqual(page_api.get_chart_data(chart.name)["result"]["rows"][-1][-1], 0)
		data = page_api.get_chart_data(chart.name, time_range=api.ANY_TIME)
		self.assertEqual(data["result"]["rows"][-1][-1], 3)
		# the run says what it read in place of the chart's own range
		self.assertEqual(data["run"]["time_range"], api.ANY_TIME)

	def test_a_user_who_cannot_read_the_dashboard_cannot_ask_by_it(self):
		self.make_dashboard(applies_to=["ADB Total"])
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			self.number("ADB Count", DASHBOARD)

	# a Desk User

	def test_a_desk_user_saves_their_own_chart_and_not_anothers(self):
		frappe.set_user(READER)
		spec = {"version": 1, "metrics": [{"label": "Orders", "doctype": ORDER, "aggregate": "count"}]}
		mine = frappe.get_doc(
			{"doctype": "Chart", "chart_name": "ADB Mine", "chart_type": "Number", "spec": json.dumps(spec)}
		).insert()
		mine.chart_type = "Bar"
		mine.save()
		self.assertEqual(page_api.get_chart_data(mine.name)["result"]["rows"], [[3]])
		# a chart of Administrator's: read, not written over or deleted
		theirs = frappe.get_doc("Chart", self.charts["ADB Count"])
		self.assertFalse(page_api.get_chart(theirs.name)["can_write"])
		theirs.chart_type = "Bar"
		self.assertRaises(frappe.PermissionError, theirs.save)
		self.assertRaises(frappe.PermissionError, frappe.delete_doc, "Chart", theirs.name)
		frappe.clear_last_message()
		self.assertEqual(frappe.db.get_value("Chart", theirs.name, "chart_type"), "Number")

	def test_a_card_on_a_doctype_the_user_only_selects_is_refused_and_the_rest_draw(self):
		"""Critic 6 #7 and #9: SELECTOR may select an Order and not read it, as Desk's list refuses
		them; its cards say so, never a count of 0, and the card on Company, which they read, draws."""
		spec = {"version": 1, "metrics": [{"label": "N", "doctype": COMPANY, "aggregate": "count"}]}
		self.charts["ADB Companies"] = (
			frappe.get_doc(
				{
					"doctype": "Chart",
					"chart_name": "ADB Companies",
					"chart_type": "Number",
					"spec": json.dumps(spec),
				}
			)
			.insert()
			.name
		)
		self.make_dashboard(charts=(*TITLES, "ADB Companies"))
		frappe.set_user(SELECTOR)
		self.assertTrue(frappe.has_permission(ORDER, "select"))
		self.assertEqual(len(frappe.get_list(ORDER)), len(ORDERS))
		board = page_api.get_dashboard(DASHBOARD)
		locks = {i["chart_doc"]["title"]: i.get("locked") for i in board["items"]}
		refusal = f"You cannot read {ORDER}"
		self.assertEqual(locks, {"ADB Total": refusal, "ADB Count": refusal, "ADB Companies": None})
		self.assertEqual((board["charts"], board["usable"], board.get("locked")), (3, 1, None))
		for title in TITLES:
			self.assertEqual(
				page_api.get_chart_data(self.charts[title], dashboard=DASHBOARD)["locked"], refusal
			)
		# Add Chart's list leaves out what would refuse them
		listed = page_api.get_list("Chart", fields=["name", "chart_name"], limit_page_length=50)
		locked = {r["chart_name"]: r["locked"] for r in listed if r["chart_name"].startswith("ADB")}
		self.assertEqual(locked, {"ADB Total": True, "ADB Count": True, "ADB Companies": False})
		companies = page_api.get_chart_data(self.charts["ADB Companies"], dashboard=DASHBOARD)
		self.assertNotIn("locked", companies)
		self.assertEqual(companies["result"]["rows"], [[3]])

	def test_a_card_whose_chart_was_deleted_says_so_and_the_rest_draw(self):
		# ticket 199: the whole dashboard said "Not found" for one card's chart
		self.make_dashboard()
		gone = self.charts["ADB Count"]
		frappe.db.delete("Chart", gone)
		board = page_api.get_dashboard(DASHBOARD)
		locks = {i["chart"]: i.get("locked") for i in board["items"]}
		self.assertIsNone(locks[self.charts["ADB Total"]])
		self.assertIn("was deleted", locks[gone])
		self.assertEqual((board["charts"], board["usable"], board.get("locked")), (2, 1, None))

	def test_a_desk_user_is_offered_only_the_dashboards_they_may_write(self):
		self.make_dashboard()
		frappe.set_user(READER)
		self.assertTrue(frappe.has_permission("Dashboard", "read", DASHBOARD))
		self.assertEqual(page_api.get_dashboards(), {"dashboards": [], "can_create": False})
		board = page_api.get_dashboard(DASHBOARD)
		self.assertEqual((board["can_write"], board["can_delete"]), (False, False))

	def test_a_filters_default_is_one_the_user_may_use(self):
		company = {
			"label": "Company",
			"fieldname": "company",
			"fieldtype": "Link",
			"options": COMPANY,
			"default": "ADB X",
			"note": "Pick a company",
		}
		frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": DASHBOARD,
				"items": [{"item_type": "Chart", "chart": self.charts["ADB Count"], "width": "Half"}],
				"filters_json": json.dumps({"version": 1, "filters": [company]}),
			}
		).insert()

		def allow(*names):
			frappe.set_user("Administrator")
			frappe.db.delete("User Permission", {"user": READER})
			for name in names:
				frappe.get_doc(
					{"doctype": "User Permission", "user": READER, "allow": COMPANY, "for_value": name}
				).insert()
			frappe.cache.hdel("user_permissions", READER)
			frappe.set_user(READER)
			[f] = page_api.get_dashboard(DASHBOARD)["filters"]
			return f.get("default"), f.get("note")

		self.addCleanup(frappe.cache.hdel, "user_permissions", READER)
		self.addCleanup(frappe.db.delete, "User Permission", {"user": READER})
		frappe.set_user(READER)
		self.assertEqual(page_api.get_dashboard(DASHBOARD)["filters"][0]["default"], "ADB X")
		# one company: it is the default, and there is nothing to pick
		self.assertEqual(allow("ADB Y"), ("ADB Y", None))
		# the default is one of theirs: it stays
		self.assertEqual(allow("ADB X", "ADB Y"), ("ADB X", "Pick a company"))
		# two others, none their default: no value, so the board does not read zeros
		self.assertEqual(allow("ADB Y", "ADB Z"), ("", "Pick a company"))
		# a default of several values keeps the ones the user may use
		frappe.set_user("Administrator")
		company["default"] = ["ADB X", "ADB Z"]
		frappe.db.set_value(
			"Dashboard", DASHBOARD, "filters_json", json.dumps({"version": 1, "filters": [company]})
		)
		self.assertEqual(allow("ADB X", "ADB Y", "ADB Z")[0], ["ADB X", "ADB Z"])
		self.assertEqual(allow("ADB X", "ADB Y")[0], "ADB X")
		self.assertEqual(allow("ADB Y"), ("ADB Y", None))
		# an empty list is no value: the dashboard opens with none
		frappe.set_user("Administrator")
		company["default"] = []
		frappe.db.set_value(
			"Dashboard", DASHBOARD, "filters_json", json.dumps({"version": 1, "filters": [company]})
		)
		self.assertEqual(allow("ADB Y")[0], None)

	# Keep on a refused chart's way

	def test_keep_saves_the_way_over_the_chart_as_it_was_read(self):
		frappe.set_user(READER)
		chart = self.readers_chart()
		read = page_api.get_chart(chart.name)
		self.assertIn("explore", read["options"])
		way = {**read["spec"], "group_by": ["company"]}
		saved = page_api.save_as_read("Chart", chart.name, {"spec": json.dumps(way)}, read["modified"])
		kept = page_api.get_chart(chart.name)
		self.assertEqual(kept["spec"]["group_by"], ["company"])
		# Explore reopens the chart from its spec, not from the steps it saved before
		self.assertNotIn("explore", kept["options"])
		self.assertEqual(kept["modified"], str(saved["modified"]))
		self.assertNotEqual(kept["modified"], read["modified"])

	def test_keep_does_not_overwrite_a_chart_changed_since_it_was_read(self):
		frappe.set_user(READER)
		chart = self.readers_chart()
		read = page_api.get_chart(chart.name)
		# changed in another tab after this one read it
		chart.reload()
		chart.chart_name = "ADB Renamed"
		chart.save()
		way = {**read["spec"], "group_by": ["company"]}
		with self.assertRaises(frappe.TimestampMismatchError):
			page_api.save_as_read("Chart", chart.name, {"spec": json.dumps(way)}, read["modified"])
		frappe.clear_last_message()
		stored = page_api.get_chart(chart.name)
		self.assertEqual((stored["title"], stored["spec"].get("group_by")), ("ADB Renamed", None))

	def test_keep_needs_write_on_the_chart(self):
		frappe.set_user(READER)
		read = page_api.get_chart(self.charts["ADB Count"])
		with self.assertRaises(frappe.PermissionError):
			page_api.save_as_read("Chart", read["name"], {"spec": json.dumps(read["spec"])}, read["modified"])
		frappe.clear_last_message()

	def readers_chart(self):
		spec = {"version": 1, "metrics": [{"label": "Orders", "doctype": ORDER, "aggregate": "count"}]}
		explore = {"explore": {"steps": [], "at": 0}}
		return frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "ADB Mine",
				"chart_type": "Bar",
				"spec": json.dumps(spec),
				"options": json.dumps(explore),
			}
		).insert()

	# the rows behind a point

	def test_rows_carry_the_list_view_fields_the_reader_may_read(self):
		spec = {"version": 1, "metrics": [{"label": "Orders", "doctype": ORDER, "aggregate": "count"}]}
		frappe.set_user(READER)
		out = rows(spec)
		names = [c["name"] for c in out["columns"]]
		self.assertEqual(names[:4], ["name", "customer", "status", "amount"])
		self.assertEqual(out["title_field"], "customer")
		self.assertNotIn("cost", names)
		self.assertNotIn("summary", names)
		self.assertTrue(all("cost" not in r for r in out["rows"]))
		self.assertEqual(out["total"], 3)
		frappe.set_user("Administrator")
		self.assertIn("cost", [c["name"] for c in rows(spec)["columns"]])

	def test_the_rows_behind_a_point_are_counted_as_desks_list_counts(self):
		from frappe.analytics.engine import COUNT_UPPER_BOUND

		fields = ["name", "customer", "status", "amount", "cost"]
		many = [(frappe.generate_hash(), "many", "Open", 1, 0) for _ in range(COUNT_UPPER_BOUND)]
		frappe.db.bulk_insert(ORDER, fields, many)
		self.addCleanup(frappe.db.delete, ORDER, {"customer": "many"})
		spec = {"version": 1, "metrics": [{"label": "Orders", "doctype": ORDER, "aggregate": "count"}]}
		frappe.set_user(READER)
		out = rows(spec, limit=10)
		self.assertEqual((out["total"], out["total_capped"]), (COUNT_UPPER_BOUND, True))
		# a page past the bound counts on, one row past the page: here every row
		later = rows(spec, start=1000, limit=10)
		self.assertEqual((later["total"], later["total_capped"]), (COUNT_UPPER_BOUND + 3, False))
		few = {**spec, "filters": [["customer", "!=", "many"]]}
		self.assertEqual((rows(few)["total"], rows(few)["total_capped"]), (3, False))

	def test_a_setup_record_no_card_groups_or_filters_by_is_marked(self):
		# critic 5 #16: + Filter offers Role (no tree, no image, no address) to a search only, and
		# a User (a person: an image) to everyone; a card grouped by Role makes it the dashboard's
		count = {"version": 1, "metrics": [{"key": "count", "doctype": "ToDo", "aggregate": "count"}]}
		by_role = {**count, "group_by": ["role"]}

		def setup(specs):
			fields = page_api.get_dashboard_filter_fields([], specs=specs)
			return {f["fieldname"]: f.get("setup", False) for f in fields if f["fieldtype"] == "Link"}

		self.assertEqual((setup([count])["role"], setup([count])["allocated_to"]), (True, False))
		self.assertFalse(setup([count, by_role])["role"])
		self.assertFalse(setup([{**count, "filters": [["role", "=", "System Manager"]]}])["role"])
		self.assertTrue(page_api.is_setup_record("Letter Head"))
		self.assertFalse(page_api.is_setup_record("User"))

	def test_a_field_one_link_away_its_records_list_filters_by_is_offered(self):
		# ticket 220, C3: a ToDo card is filtered by its user's User Type (User's standard filter,
		# through ToDo's Allocated To), named by its path; not by every field of a User
		count = {"version": 1, "metrics": [{"key": "count", "doctype": "ToDo", "aggregate": "count"}]}
		paths = {
			f["fieldname"]: f["label"]
			for f in page_api.get_dashboard_filter_fields([], specs=[count])
			if "." in f["fieldname"]
		}
		self.assertEqual(paths, {"allocated_to.user_type": "Allocated To \u203a User Type"})

	def test_a_select_desk_keeps_for_itself_is_marked(self):
		# critic 6 #26: + Filter offers a Select in neither the list view nor the standard filters
		# (Event's Repeat On, Event Category) to a search only, unless a card groups or filters by it
		count = {"version": 1, "metrics": [{"key": "count", "doctype": "Event", "aggregate": "count"}]}

		def setup(specs):
			fields = page_api.get_dashboard_filter_fields([], specs=specs)
			return {f["fieldname"]: f.get("setup", False) for f in fields if f["fieldtype"] == "Select"}

		self.assertEqual(
			(setup([count])["repeat_on"], setup([count])["event_category"], setup([count])["status"]),
			(True, True, False),
		)
		self.assertFalse(setup([{**count, "group_by": ["event_category"]}])["event_category"])
		self.assertTrue(page_api._desk_own_option("Event", "naming_series", set()))
