# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A dashboard's filters on a card over a SQL Dataset beside a card over a DocType, when the two
share a column: a date range, one value and several values reach both cards alike."""

import json

import frappe
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests.test_dataset import delete_datasets
from frappe.tests import IntegrationTestCase

DATASET = "DS Dashboard ToDos"
DASHBOARD = "DSD Dashboard"
MARK = "DSD todo"
# (date, status, priority)
TODOS = [
	("2026-01-05", "Open", "High"),
	("2026-01-20", "Open", "Medium"),
	("2026-02-03", "Closed", "Low"),
	("2026-02-14", "Open", "High"),
	("2026-03-01", "Cancelled", "Medium"),
	("2026-03-09", "Closed", "High"),
]
FILTERS = [
	{"label": "Status", "fieldname": "status", "fieldtype": "Select", "options": "Open\nClosed\nCancelled"},
	{"label": "Priority", "fieldname": "priority", "fieldtype": "Select", "options": "High\nMedium\nLow"},
	{"label": "Assigned To", "fieldname": "allocated_to", "fieldtype": "Link", "options": "User"},
]


def todo_table() -> str:
	return "`tabToDo`" if frappe.db.db_type == "mariadb" else '"tabToDo"'


class TestDatasetOnADashboard(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		frappe.set_user("Administrator")
		cls.clean()
		for date, status, priority in TODOS:
			frappe.get_doc(
				{
					"doctype": "ToDo",
					"description": f"{MARK} {date}",
					"date": date,
					"status": status,
					"priority": priority,
				}
			).insert()
		frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": DATASET,
				"query": "with todos as (select name, date, status, priority, description"
				f" from {todo_table()})\nselect name, date, status, priority from todos"
				f" where description like '{MARK}%'",
				"columns": [
					{"fieldname": "name", "label": "ToDo", "fieldtype": "Link", "options": "ToDo"},
					{"fieldname": "date", "label": "Due Date", "fieldtype": "Date"},
					{"fieldname": "status", "label": "Status", "fieldtype": "Data"},
					{"fieldname": "priority", "label": "Priority", "fieldtype": "Data"},
				],
			}
		).insert()
		cls.charts = {}
		for title, source in (
			("DSD On ToDo", {"doctype": "ToDo", "filters": [["description", "like", f"{MARK}%"]]}),
			("DSD On Dataset", {"dataset": DATASET}),
		):
			metric = {"label": title, "aggregate": "count", "date_field": "date", **source}
			cls.charts[title] = (
				frappe.get_doc(
					{
						"doctype": "Chart",
						"chart_name": title,
						"chart_type": "Number",
						"spec": json.dumps({"version": 2, "metrics": [metric]}),
					}
				)
				.insert()
				.name
			)
		frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": DASHBOARD,
				"items": [{"item_type": "Chart", "chart": c, "width": "Half"} for c in cls.charts.values()],
				"filters_json": json.dumps({"version": 1, "filters": FILTERS}),
			}
		).insert()
		# the Dataset reads on a connection of its own: only committed rows
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		cls.clean()
		frappe.db.commit()
		super().tearDownClass()

	@classmethod
	def clean(cls):
		frappe.set_user("Administrator")
		frappe.delete_doc("Dashboard", DASHBOARD, force=True, ignore_missing=True)
		for name in frappe.get_all("Chart", {"chart_name": ["like", "DSD %"]}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		delete_datasets(DATASET)
		frappe.db.delete("ToDo", {"description": ["like", f"{MARK}%"]})

	def setUp(self):
		frappe.local.analytics_dataset_read = None
		frappe.local.analytics_dataset_sources = None

	def numbers(self, filters=None, time_range=None) -> dict:
		out = {}
		for title, chart in self.charts.items():
			data = page_api.get_chart_data(
				chart, filters=filters, time_range=time_range and json.dumps(time_range), dashboard=DASHBOARD
			)
			result = data["result"]
			self.assertEqual(result.get("skipped_filters"), [], title)
			out[title] = result["rows"][-1][-1]
		return out

	def want(self, keep) -> dict:
		n = sum(1 for t in TODOS if keep(*t))
		return {title: n for title in self.charts}

	def test_the_dataset_reads_its_rows(self):
		self.assertEqual(
			self.numbers(time_range={"from": "2026-01-01", "to": "2026-12-31"}), self.want(lambda *t: True)
		)

	def test_one_value_reaches_both_cards(self):
		self.assertEqual(
			self.numbers({"status": "Open"}, {"from": "2026-01-01", "to": "2026-12-31"}),
			self.want(lambda d, s, p: s == "Open"),
		)

	def test_several_values_reach_both_cards(self):
		self.assertEqual(
			self.numbers({"priority": ["High", "Low"]}, {"from": "2026-01-01", "to": "2026-12-31"}),
			self.want(lambda d, s, p: p in ("High", "Low")),
		)

	def test_a_date_range_reaches_both_cards(self):
		self.assertEqual(
			self.numbers(time_range={"from": "2026-01-10", "to": "2026-02-28"}),
			self.want(lambda d, s, p: "2026-01-10" <= d <= "2026-02-28"),
		)

	def test_the_filters_together_reach_both_cards(self):
		self.assertEqual(
			self.numbers(
				{"status": "Open", "priority": ["High"]}, {"from": "2026-02-01", "to": "2026-03-31"}
			),
			self.want(lambda d, s, p: s == "Open" and p == "High" and "2026-02-01" <= d <= "2026-03-31"),
		)

	def test_a_filter_on_a_column_the_dataset_lacks_is_said_skipped(self):
		def skipped(title):
			data = page_api.get_chart_data(
				self.charts[title], filters={"allocated_to": "Administrator"}, dashboard=DASHBOARD
			)
			return [e.get("filter") for e in data["result"]["skipped_filters"]]

		self.assertEqual(skipped("DSD On ToDo"), [])
		self.assertEqual(skipped("DSD On Dataset"), [["allocated_to", "=", "Administrator"]])
