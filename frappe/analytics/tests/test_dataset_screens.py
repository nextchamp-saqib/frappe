# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""What a Dataset's screens ask of the server: a run of an unsaved query for its writer, the page's
and the list's reads as writer and as reader, and the document's delete guard and rename, which keep
the Charts and Metrics that read it working."""

import json

import frappe
from frappe.analytics import datasets
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import datasets_read, parse_stored, parse_stored_metric
from frappe.analytics.tests.test_dataset import (
	NAME,
	OTHER,
	READER,
	TABLE,
	dataset_doc,
	delete_datasets,
	drop_orders_table,
	make_orders_table,
	make_users,
)
from frappe.tests import IntegrationTestCase

METRIC = "DS Screen Amount"
CHART = "DS Screen Chart"
RENAMED = "DS Orders Renamed"


def metric_on(dataset=NAME) -> dict:
	spec = {"version": 2, "dataset": dataset, "aggregate": "sum", "field": "qty"}
	return {"doctype": "Metric", "metric_name": METRIC, "spec": json.dumps(spec)}


def chart_on(dataset=NAME) -> dict:
	spec = {
		"version": 2,
		"metrics": [{"key": "q", "label": "Qty", "dataset": dataset, "aggregate": "sum", "field": "qty"}],
		"group_by": ["region"],
	}
	options = {"explore": {"steps": [{"source": {"type": "Dataset", "name": dataset}}]}}
	return {
		"doctype": "Chart",
		"chart_name": CHART,
		"chart_type": "Bar",
		"spec": json.dumps(spec),
		"options": json.dumps(options),
	}


class TestDatasetScreens(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_orders_table()
		make_users()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))

	@classmethod
	def tearDownClass(cls):
		cls.clean()
		drop_orders_table()
		super().tearDownClass()

	@staticmethod
	def clean():
		frappe.set_user("Administrator")
		for name in frappe.get_all("Chart", {"chart_name": CHART}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		frappe.delete_doc("Metric", METRIC, force=True, ignore_missing=True)
		delete_datasets()

	def as_user(self, user):
		frappe.set_user(user)
		frappe.local.analytics_dataset_read = None

	def setUp(self):
		self.clean()
		frappe.get_doc(dataset_doc()).insert()

	def test_a_run_gives_typed_columns_first_rows_count_time_and_the_doctypes_read(self):
		out = page_api.run_dataset_query(
			f"select o.region, o.qty, o.user_id, o.currency, u.full_name from {TABLE} o"
			" join `tabUser` u on u.name = o.user_id"
		)
		types = {c["fieldname"]: c["fieldtype"] for c in out["columns"]}
		self.assertEqual(types["qty"], "Int")
		self.assertEqual(out["total"], 40)
		self.assertEqual(len(out["rows"]), 40)
		self.assertGreaterEqual(out["seconds"], 0)
		self.assertEqual(out["reads"], ["User"])
		hint = {c["fieldname"]: c.get("names_of") for c in out["columns"]}
		# its values are users' names and currencies' codes; a region is no DocType's
		self.assertEqual(hint["user_id"], "User")
		self.assertEqual(hint["currency"], "Currency")
		self.assertIsNone(hint["region"])

	def test_a_run_refuses_what_a_read_refuses(self):
		# the framework's check of a Query Report's SQL refuses as a PermissionError
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
			page_api.run_dataset_query(f"update {TABLE} set qty = 0")
		# a query that starts with its common table expressions runs as a select does
		ran = page_api.run_dataset_query(f"with t as (select * from {TABLE}) select * from t")
		self.assertEqual(ran["total"], 40)
		with self.assertRaises(frappe.ValidationError) as caught, self.patch_cap(10):
			page_api.run_dataset_query(f"select * from {TABLE}")
		self.assertIn("more than", str(caught.exception))

	def patch_cap(self, n):
		from unittest.mock import patch

		return patch.object(datasets, "MAX_ROWS", n)

	def test_only_a_system_manager_runs_a_query_or_sees_the_sql(self):
		for user in (READER, OTHER):
			self.as_user(user)
			with self.assertRaises(frappe.PermissionError):
				page_api.run_dataset_query(f"select * from {TABLE}")
			with self.assertRaises(frappe.PermissionError):
				page_api.get_reader_roles()
			with self.assertRaises(frappe.PermissionError):
				page_api.dataset_used_in(NAME)
		self.as_user(READER)
		page = page_api.get_dataset(NAME)
		self.assertFalse(page["can_write"])
		self.assertNotIn("doc", page)
		self.assertNotIn("query", json.dumps(page, default=str))
		self.assertEqual([c.fieldname for c in page["columns"]][:2], ["order_date", "region"])
		listed = page_api.get_datasets()
		self.assertEqual([d["name"] for d in listed], [NAME])
		self.assertNotIn("roles", listed[0])
		self.as_user(OTHER)
		self.assertEqual(page_api.get_datasets(), [])
		with self.assertRaises(frappe.PermissionError):
			page_api.get_dataset(NAME)
		self.as_user("Administrator")
		page = page_api.get_dataset(NAME)
		self.assertTrue(page["can_write"])
		self.assertIn(TABLE, page["doc"]["query"])

	def test_a_dataset_in_use_is_not_deleted_and_says_what_reads_it(self):
		frappe.get_doc(metric_on()).insert()
		chart = frappe.get_doc(chart_on()).insert()
		used = page_api.dataset_used_in(NAME)
		self.assertEqual(used["metrics"], [METRIC])
		self.assertEqual([c["name"] for c in used["charts"]], [chart.name])
		with self.assertRaises(frappe.LinkExistsError) as caught:
			frappe.delete_doc("Dataset", NAME)
		self.assertIn(METRIC, str(caught.exception))
		self.assertIn(CHART, str(caught.exception))
		self.assertTrue(frappe.db.exists("Dataset", NAME))
		frappe.delete_doc("Chart", chart.name)
		frappe.delete_doc("Metric", METRIC)
		frappe.delete_doc("Dataset", NAME)
		self.assertFalse(frappe.db.exists("Dataset", NAME))

	def test_a_rename_moves_the_metrics_and_charts_that_read_it(self):
		frappe.get_doc(metric_on()).insert()
		chart = frappe.get_doc(chart_on()).insert()
		frappe.rename_doc("Dataset", NAME, RENAMED)
		try:
			self.assertEqual(frappe.db.get_value("Dataset", RENAMED, "dataset_name"), RENAMED)
			metric = parse_stored_metric(frappe.db.get_value("Metric", METRIC, "spec"), METRIC)
			self.assertEqual(datasets_read(metric), {RENAMED})
			chart.reload()
			self.assertEqual(datasets_read(parse_stored(chart.spec, chart.chart_type)), {RENAMED})
			step = json.loads(chart.options)["explore"]["steps"][0]
			self.assertEqual(step["source"], {"type": "Dataset", "name": RENAMED})
			# and both still run
			self.assertTrue(page_api.query(json.loads(chart.spec))["rows"])
		finally:
			frappe.delete_doc("Chart", chart.name, force=True)
			frappe.delete_doc("Metric", METRIC, force=True)
			frappe.delete_doc("Dataset", RENAMED, force=True)

	def test_a_read_says_how_long_its_query_took(self):
		# a request starts with none and reads each Dataset once; tests share one request, so what
		# those before read is let go
		frappe.local.analytics_dataset_reads = None
		frappe.local.analytics_dataset_sources = None
		out = page_api.query({"version": 2, "metrics": [{"key": "n", "dataset": NAME, "aggregate": "count"}]})
		self.assertEqual([(r["name"], r["rows"]) for r in out["dataset_reads"]], [(NAME, 40)])
		rows = page_api.get_rows({"version": 2, "source": {"dataset": NAME}, "columns": ["region"]}, limit=5)
		self.assertEqual(rows["dataset_reads"][0]["name"], NAME)
