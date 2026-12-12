# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The public result of `frappe.analytics.run`, `run_metric`, `run_chart` and the whitelisted
`api.query` and `get_chart_data`: version 1, its keys, and a refused number raised, never returned as
empty rows. The page's own methods keep the engine's whole result."""

import datetime
import json

import frappe
from frappe.analytics import api
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.result import COLUMN_KEYS, NOTE_KEYS, VERSION, public
from frappe.tests import IntegrationTestCase

PREFIX = "PR192"
READER = "pr192-reader@example.com"  # Desk User: reads their own ToDos, no Error Log
# version 1, every key: adding one is a change of this test, on purpose
RESULT_KEYS = {
	"version",
	"columns",
	"rows",
	"totals",
	"covers",
	"partial",
	"other",
	"limited_by",
	"left_out",
	"skipped_filters",
	"in_each_currency",
	"total",
	"dataset_reads",
	# ticket 193: a Number's change against a year before
	"compare",
	# ticket 210: a value in one currency, or why it is not
	"convert",
}
COLUMN_KEYS_V1 = {
	"name",
	"label",
	"kind",
	"fieldtype",
	"options",
	"interval",
	"time_zone",
	"currency",
	"currency_column",
	"precision",
	"aggregate",
	"metric",
	"show_as",
	# ticket 193, added: a balance, a value a period or a year before, a change against a year before
	"over_time",
	"offset",
	"compare",
	# ticket 220, added: the titles of the keys of a Link to a Dataset with a title column
	"titles",
	# ticket 223, added: a snapshot's grain, and the grain each period read
	"grain",
	"at",
	# a change in a running period: the days it is against (R491)
	"against_days",
}
FIELDTYPES = {"Date", "Datetime", "Data", "Link", "Select", "Check", "Int", "Float", "Currency", "Percent"}


def todos(**spec) -> dict:
	metric = {
		"key": "todos",
		"label": "ToDos",
		"doctype": "ToDo",
		"aggregate": "count",
		"date_field": "creation",
	}
	return {"version": 2, "metrics": [metric], "filters": [["description", "like", f"{PREFIX}%"]], **spec}


class TestThePublicResult(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		frappe.set_user("Administrator")
		if not frappe.db.exists("User", READER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": READER,
					"first_name": "PR192",
					"send_welcome_email": 0,
					"roles": [{"role": "Desk User"}],
				}
			).insert()
		for i, status in enumerate(("Open", "Open", "Closed")):
			frappe.get_doc(
				{"doctype": "ToDo", "description": f"{PREFIX} {i}", "status": status, "allocated_to": READER}
			).insert()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.delete("ToDo", {"description": ["like", f"{PREFIX}%"]})
		for name in frappe.get_all("Chart", {"chart_name": ["like", f"{PREFIX}%"]}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		frappe.db.delete("User Permission", {"user": READER})
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.clear_last_message()

	def chart(self, chart_type: str, spec: dict) -> str:
		doc = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": f"{PREFIX} {chart_type} {frappe.generate_hash(length=4)}",
				"chart_type": chart_type,
				"spec": json.dumps(spec),
			}
		).insert()
		return doc.name

	def check_contract(self, result: dict):
		self.assertEqual(result["version"], 1)
		self.assertLessEqual(set(result), RESULT_KEYS)
		for c in result["columns"]:
			self.assertLessEqual(set(c), COLUMN_KEYS_V1, c)
			self.assertIn(c["fieldtype"], FIELDTYPES, c)
			self.assertIn(c["kind"], ("time", "group", "metric", "column"), c)
			if c["fieldtype"] == "Currency":
				self.assertTrue(c.get("currency") or c.get("currency_column"), c)

	def test_version_1_lists_every_key_on_purpose(self):
		self.assertEqual(VERSION, 1)
		self.assertEqual({"version", "columns", "rows", "other", "dataset_reads", *NOTE_KEYS}, RESULT_KEYS)
		base = {"name", "label", "kind", "fieldtype", "options", "currency", "currency_column", "aggregate"}
		self.assertEqual(base | set(COLUMN_KEYS), COLUMN_KEYS_V1)

	def test_a_grouped_read_over_time(self):
		result = frappe.analytics.run(
			todos(group_by=["status"], time={"interval": "month", "range": {"last": 1, "unit": "month"}})
		)
		self.check_contract(result)
		period, status, count = result["columns"]
		self.assertEqual((period["kind"], period["fieldtype"], period["interval"]), ("time", "Date", "month"))
		self.assertEqual((status["kind"], status["name"]), ("group", "status"))
		self.assertEqual((count["kind"], count["fieldtype"], count["aggregate"]), ("metric", "Int", "count"))
		self.assertEqual({r[1]: r[2] for r in result["rows"]}, {"Open": 2, "Closed": 1})
		self.assertIsInstance(result["rows"][0][0], datetime.date)
		self.assertIn("covers", result)
		# over REST a date is an ISO string
		self.assertEqual(json.loads(frappe.as_json(result))["rows"][0][0], str(result["rows"][0][0]))

	def test_a_number(self):
		result = frappe.analytics.run(todos())
		self.check_contract(result)
		self.assertEqual(result["rows"], [[3]])
		self.assertEqual(len(result["columns"]), 1)

	def test_dataset_reads_say_only_when_the_rows_are_from(self):
		# the page's timing stays the page's (test_dataset_stored: a read says only its own Datasets)
		read = {"name": "X", "rows": 3, "seconds": 0.2, "table": False, "stored": True, "as_of": "t"}
		out = public({"columns": [], "rows": [], "dataset_reads": [read]})
		self.assertEqual(out["dataset_reads"], [{"dataset": "X", "stored": True, "as_of": "t"}])

	def test_rows_as_dicts(self):
		result = frappe.analytics.run(todos(group_by=["status"]), as_dict=True)
		self.assertEqual({r["status"]: r["todos"] for r in result["rows"]}, {"Open": 2, "Closed": 1})
		self.assertEqual(api.query(todos(group_by=["status"]), as_dict=1)["rows"], result["rows"])

	def test_the_rest_past_a_limit_is_named(self):
		result = frappe.analytics.run(
			todos(group_by=["status"], order_by=[{"by": "todos", "order": "desc"}], limit=1, other=True)
		)
		self.assertEqual(result["other"], "Other")
		self.assertEqual([r[0] for r in result["rows"]], ["Open", "Other"])

	def test_a_source_the_user_may_not_read_raises(self):
		frappe.set_user(READER)
		spec = {"version": 2, "metrics": [{"key": "n", "doctype": "Error Log", "aggregate": "count"}]}
		with self.assertRaises(frappe.PermissionError):
			frappe.analytics.run(spec)

	def test_a_chart_the_user_may_not_read_raises_and_the_page_gets_the_lock(self):
		chart = self.chart(
			"Number", {"version": 2, "metrics": [{"key": "n", "doctype": "Error Log", "aggregate": "count"}]}
		)
		frappe.set_user(READER)
		with self.assertRaisesRegex(frappe.PermissionError, "Error Log"):
			frappe.analytics.run_chart(chart)
		self.assertIn("locked", page_api.get_chart_data(chart))

	def test_a_locked_chart_names_no_record_of_its_source(self):
		"""Ticket 200: the lock without the numbers, and without the values that name the records."""
		secret = f"{PREFIX} Secret Method"
		spec = {
			"version": 2,
			"metrics": [{"key": "n", "doctype": "Error Log", "aggregate": "count"}],
			"calculated": [
				{"key": "mine", "label": "Mine", "if": [{"when": [["method", "=", secret]], "then": 1}]}
			],
			"group_by": ["method"],
			"filters": [{"any": [["method", "=", secret], ["method", "in", [secret]]]}],
			"order_by": [{"by": "method", "values": [secret]}],
		}
		chart = self.chart("Bar", spec)
		frappe.db.set_value(
			"Chart", chart, "options", json.dumps({"explore": {"steps": [{"filters": [secret]}]}})
		)
		dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": f"{PREFIX} Locked",
				"items": [{"item_type": "Chart", "chart": chart, "width": "Half"}],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", dashboard.name, force=True)
		self.assertIn(secret, json.dumps(page_api.get_chart(chart)))

		frappe.set_user(READER)
		opened = page_api.get_chart(chart)
		answer = page_api.get_chart_data(chart)
		card = page_api.get_dashboard(dashboard.name)["items"][0]
		for read in (
			opened,
			answer,
			card,
			frappe.client.get("Chart", chart),
			frappe.read_doc("Chart", chart),
		):
			self.assertNotIn(secret, frappe.as_json(read))
		# the card and the page draw the lock as before, and the chart is still the same chart
		self.assertEqual(opened["locked"], "You cannot read Error Log")
		self.assertEqual(answer["locked"], "You cannot read Error Log")
		self.assertEqual(card["locked"], "You cannot read Error Log")
		self.assertEqual(card["chart_doc"]["spec"]["group_by"], ["method"])
		self.assertEqual(
			card["chart_doc"]["spec"]["calculated"][0]["if"][0]["when"], [["method", "is", "set"]]
		)

	def test_a_chart_the_user_may_not_compute_is_not_saved_by_them(self):
		"""The owner who lost the source's read is shown the chart without its filters; their save
		would write that back for everyone (ticket 200's review)."""
		secret = f"{PREFIX} Secret Method"
		spec = {
			"version": 2,
			"metrics": [{"key": "n", "doctype": "Error Log", "aggregate": "count"}],
			"filters": [["method", "=", secret]],
		}
		chart = self.chart("Number", spec)
		frappe.db.set_value("Chart", chart, "owner", READER)
		frappe.set_user(READER)
		shown = frappe.client.get("Chart", chart)
		self.assertNotIn(secret, shown["spec"])
		with self.assertRaisesRegex(frappe.PermissionError, "^You cannot read Error Log$"):
			frappe.client.save({**shown, "description": "changed"})
		frappe.set_user("Administrator")
		self.assertIn(secret, frappe.db.get_value("Chart", chart, "spec"))

	def test_a_chart_the_user_may_not_compute_is_not_duplicated(self):
		locked = self.chart(
			"Number", {"version": 2, "metrics": [{"key": "n", "doctype": "Error Log", "aggregate": "count"}]}
		)
		readable = self.chart("Number", todos())
		frappe.set_user(READER)
		charts = frappe.db.count("Chart")
		with self.assertRaisesRegex(frappe.PermissionError, "^You cannot read Error Log$"):
			page_api.duplicate("Chart", locked)
		self.assertEqual(frappe.db.count("Chart"), charts)
		copy = page_api.duplicate("Chart", readable)["name"]
		self.assertEqual(frappe.db.get_value("Chart", copy, "owner"), READER)

	def test_a_filter_on_a_record_the_user_may_not_see_raises_and_the_page_is_told(self):
		frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": "Role", "for_value": "Desk User"}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.db.delete, "User Permission", {"user": READER})
		frappe.set_user(READER)
		spec = todos(filters=[["role", "=", "System Manager"]])
		with self.assertRaisesRegex(frappe.PermissionError, "System Manager"):
			frappe.analytics.run(spec)
		with self.assertRaises(frappe.PermissionError):
			api.query(spec)
		self.assertEqual(page_api.query(spec)["not_permitted"][0]["value"], "System Manager")
		# what the User Permissions narrow is said beside the rows
		self.assertEqual(
			frappe.analytics.run(todos())["limited_by"][0],
			{"doctype": "Role", "values": ["Desk User"], "count": 1},
		)

	def test_a_charts_result_is_the_public_shape_and_a_list_says_its_total(self):
		grouped = self.chart("Bar", todos(group_by=["status"]))
		result = api.get_chart_data(grouped)
		self.check_contract(result)
		self.assertEqual(result, frappe.analytics.run_chart(grouped))
		listed = self.chart(
			"List",
			{
				"version": 2,
				"source": {"doctype": "ToDo"},
				"columns": ["description", "status"],
				"filters": [["description", "like", f"{PREFIX}%"]],
			},
		)
		result = frappe.analytics.run_chart(listed, as_dict=True)
		self.check_contract(result)
		self.assertEqual(result["total"], 3)
		self.assertEqual({r["status"] for r in result["rows"]}, {"Open", "Closed"})
		self.assertEqual([c["name"] for c in result["columns"]], ["description", "status"])

	def test_totals_when_asked(self):
		result = api.query(todos(group_by=["status"]), totals=1)
		self.assertEqual(result["totals"], {"todos": 3})
		self.assertNotIn("totals", api.query(todos(group_by=["status"])))
