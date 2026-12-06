# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""What the screens of a level and a year before ask of the server (ticket 195): a Metric open at
each period's end, stored as two balances; a dashboard's one comparison for its Number cards; and
what a Number of the period before and a level's first change say."""

import json

import frappe
from frappe.analytics import api
from frappe.analytics.engine import RunOptions, run
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import (
	CalendarRange,
	SpecError,
	dump_dashboard_filters,
	parse_dashboard_compare,
	parse_dashboard_filters,
)
from frappe.tests import IntegrationTestCase

TICKET = "LS Ticket"
OPEN = "LS Open Tickets"
FLOW = "LS Tickets Opened"
CARD = "LS Opened This Month"
BOARD = "LS Board"
# opened on, closed on
TICKETS = [
	("2024-01-05", "2024-02-10"),
	("2024-01-20", None),
	("2024-02-15", "2024-04-01"),
	("2024-03-03", None),
	("2025-03-04", None),
]
MONTHS = {"from": "2024-01-01", "to": "2024-04-30"}


def part(key, date_field) -> dict:
	return {
		"key": key,
		"label": key.title(),
		"doctype": TICKET,
		"aggregate": "count",
		"date_field": date_field,
		"over_time": "to_date",
	}


OPEN_SPEC = {
	"version": 2,
	"formula": "{opened} - {closed}",
	"parts": [part("opened", "opened_on"), part("closed", "closed_on")],
}


def by_period(result) -> dict:
	return {r[0]: r[-1] for r in result["rows"]}


class TestLevelScreens(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		if frappe.db.exists("DocType", TICKET):
			frappe.delete_doc("DocType", TICKET, force=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{TICKET}`")
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": TICKET,
				"module": "Core",
				"custom": 1,
				"autoname": "hash",
				"fields": [
					{"fieldname": "opened_on", "fieldtype": "Date", "label": "Opened On"},
					{"fieldname": "closed_on", "fieldtype": "Date", "label": "Closed On"},
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
			}
		).insert()
		for opened, closed in TICKETS:
			frappe.get_doc({"doctype": TICKET, "opened_on": opened, "closed_on": closed}).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.delete_doc("Dashboard", BOARD, force=True, ignore_missing=True)
		for name in frappe.get_all("Chart", {"chart_name": CARD}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		for name in (OPEN, FLOW):
			frappe.delete_doc("Metric", name, force=True, ignore_missing=True)
		frappe.delete_doc("DocType", TICKET, force=True, ignore_missing=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{TICKET}`")
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")

	def save_metric(self, name, spec):
		frappe.delete_doc("Metric", name, force=True, ignore_missing=True)
		return frappe.get_doc({"doctype": "Metric", "metric_name": name, "spec": json.dumps(spec)}).insert()

	# 30 C: open at each period's end, a formula of two balances

	def test_open_at_each_months_end_is_opened_less_closed_so_far(self):
		self.save_metric(OPEN, OPEN_SPEC)
		result = run(
			{
				"version": 2,
				"metrics": [{"metric": OPEN, "key": "open"}],
				"time": {"interval": "month", "range": MONTHS},
			}
		)
		self.assertEqual(
			by_period(result), {"2024-01-01": 2, "2024-02-01": 2, "2024-03-01": 3, "2024-04-01": 2}
		)
		# a count of what is open is a whole number
		self.assertEqual(result["columns"][-1]["fieldtype"], "Int")
		# read at each month's end, so its total is its last month, not a sum
		self.assertEqual(result["columns"][-1]["over_time"], "to_date")
		self.assertEqual(result["columns"][-1]["total"], "last")

	def test_an_open_metric_is_named_a_level_where_it_is_picked(self):
		self.save_metric(OPEN, OPEN_SPEC)
		found = {m["name"]: m for m in page_api.search_metrics(text="LS Open")}
		self.assertEqual(found[OPEN]["over_time"], "to_date")
		self.assertEqual(found[OPEN]["date_field"], "opened_on")
		self.assertEqual(found[OPEN]["doctype"], TICKET)
		self.assertEqual(found[OPEN]["words"], "Open at each period's end: from Opened On to Closed On")

	def test_an_open_metric_refuses_a_running_total(self):
		self.save_metric(OPEN, OPEN_SPEC)
		with self.assertRaises(frappe.ValidationError):
			run(
				{
					"version": 2,
					"metrics": [{"metric": OPEN, "key": "open", "show_as": "running_total"}],
					"time": {"interval": "month", "range": MONTHS},
				}
			)
		frappe.clear_last_message()

	def test_a_metrics_formula_holds_no_other_inline_part(self):
		flow = {**OPEN_SPEC, "parts": [{**p, "over_time": None} for p in OPEN_SPEC["parts"]]}
		for p in flow["parts"]:
			del p["over_time"]
		with self.assertRaises(SpecError):
			self.save_metric(OPEN, {**flow, "version": 1})
		frappe.clear_last_message()

	# 32 B: a dashboard's one comparison

	def test_a_dashboards_comparison_round_trips_with_its_version(self):
		stored = dump_dashboard_filters([{"fieldname": "status"}], "year")
		self.assertEqual(stored, {"version": 2, "filters": [{"fieldname": "status"}], "compare": "year"})
		self.assertEqual(parse_dashboard_compare(stored), "year")
		self.assertEqual(parse_dashboard_filters(stored), [{"fieldname": "status"}])
		# one stored before it reads as it was, at its version
		old = {"version": 1, "filters": [{"fieldname": "status"}]}
		self.assertIsNone(parse_dashboard_compare(old))
		self.assertEqual(dump_dashboard_filters(parse_dashboard_filters(old)), old)
		# the period before, saved over each card's own
		self.assertEqual(parse_dashboard_compare(dump_dashboard_filters([], "previous")), "previous")
		with self.assertRaises(SpecError):
			parse_dashboard_compare({"version": 2, "filters": [], "compare": "quarter"})
		frappe.clear_last_message()

	def test_a_dashboards_comparison_wins_over_each_cards_own_while_set(self):
		self.save_metric(
			FLOW, {"version": 1, "doctype": TICKET, "aggregate": "count", "date_field": "opened_on"}
		)
		for name in frappe.get_all("Chart", {"chart_name": CARD}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		card = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": CARD,
				"chart_type": "Number",
				"spec": json.dumps(
					{"version": 1, "metrics": [{"metric": FLOW, "key": "n"}], "time": {"interval": "month"}}
				),
			}
		).insert()
		frappe.delete_doc("Dashboard", BOARD, force=True, ignore_missing=True)
		board = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": BOARD,
				"items": [{"item_type": "Chart", "chart": card.name, "width": "Third"}],
				"filters_json": json.dumps({"version": 2, "filters": [], "compare": "year"}),
			}
		).insert()
		self.assertEqual(json.loads(board.filters_json)["compare"], "year")
		self.assertEqual(page_api.get_dashboard(BOARD)["compare"], "year")
		period = json.dumps({"calendar": "current", "unit": "month"})
		with self.freeze_time("2025-03-20"):
			saved = page_api.get_chart_data(card.name, time_range=period, dashboard=BOARD)
			# a reader's visit over it: the period before
			visit = page_api.get_chart_data(card.name, time_range=period, dashboard=BOARD, compare="previous")
			# a visit's "Each card's own": this card's own is the period before
			own = page_api.get_chart_data(card.name, time_range=period, dashboard=BOARD, compare="own")
			alone = page_api.get_chart_data(card.name, time_range=period)
		self.assertEqual(saved["result"]["compare"]["values"], {"n": 1})
		self.assertEqual(
			(saved["result"]["compare"]["from"], saved["result"]["compare"]["to"]),
			("2024-03-01", "2024-03-20"),
		)
		self.assertNotIn("compare", visit["result"])
		self.assertNotIn("compare", own["result"])
		self.assertNotIn("compare", alone["result"])

	# 193's open items

	def test_a_number_of_the_period_before_reads_the_period_before(self):
		flow = {
			"key": "n",
			"label": "Opened",
			"doctype": TICKET,
			"aggregate": "count",
			"date_field": "opened_on",
		}
		options = RunOptions(time_range=CalendarRange("current", "month"), compare_to_date=True, number=True)
		with self.freeze_time("2024-02-20"):
			result = run(
				{"version": 2, "metrics": [{**flow, "offset": "previous"}], "time": {"interval": "month"}},
				options,
			)
		# February's card, a period before: January's two tickets
		self.assertEqual(result["rows"][-1][-1], 2)

	def test_a_levels_first_period_is_not_said_cut(self):
		spec = {
			"version": 2,
			"metrics": [part("opened", "opened_on")],
			"time": {"interval": "month", "range": {"from": "2024-01-15", "to": "2024-04-30"}},
		}
		# January's level is everything up to its end, whatever day the range starts
		self.assertNotIn("first", run(spec).get("partial") or {})
		flow = {**spec, "metrics": [{**part("opened", "opened_on"), "over_time": None}]}
		del flow["metrics"][0]["over_time"]
		self.assertIn("first", run(flow).get("partial") or {})

	def test_a_levels_first_change_is_no_value_not_0(self):
		spec = {
			"version": 2,
			"metrics": [{**part("opened", "opened_on"), "show_as": "change"}],
			"time": {"interval": "month", "range": MONTHS},
		}
		result = run(spec)
		self.assertIsNone(by_period(result)["2024-01-01"])
		self.assertEqual(by_period(result)["2024-02-01"], 1)

	def test_the_public_result_names_a_dashboards_comparison(self):
		with self.freeze_time("2025-03-20"):
			out = api.query(
				{
					"version": 2,
					"metrics": [{**part("opened", "opened_on"), "over_time": None}],
					"time": {"interval": "month"},
				},
				time_range={"calendar": "current", "unit": "month"},
				compare_to_date=1,
				number=1,
				compare="year",
			)
		self.assertEqual(out["compare"]["values"], {"opened": 1})
