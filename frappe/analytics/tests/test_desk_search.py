import json

import frappe
from frappe.desk.search import awesomebar_search
from frappe.tests import IntegrationTestCase


class TestDeskSearch(IntegrationTestCase):
	"""Desk's search finds a chart and a metric by its name (critic 4 #5)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))

	def setUp(self):
		spec = {"version": 1, "metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}]}
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "Qzx Open ToDos",
				"chart_type": "Number",
				"spec": json.dumps(spec),
			}
		).insert()
		metric = frappe.get_doc(
			{"doctype": "Metric", "metric_name": "Qzx Open", "document_type": "ToDo", "aggregate": "Count"}
		).insert()
		self.chart, self.metric = chart.name, metric.name

	def tearDown(self):
		frappe.delete_doc("Chart", self.chart, force=True)
		frappe.delete_doc("Metric", self.metric, force=True)

	def test_a_chart_and_a_metric_are_found_by_their_names_the_exact_one_first(self):
		found = {r["route"][0]: r for r in awesomebar_search("qzx open")}
		chart = found[f"/desk/insights/charts/{self.chart}"]
		metric = found[f"/desk/insights/metrics/{self.metric.replace(' ', '%20')}"]
		self.assertEqual(chart["label"], "Qzx Open ToDos Chart")
		self.assertEqual(metric["label"], "Qzx Open Metric")
		# the metric is named so: above Desk's "Search for" row; the chart's name starts so: under it
		self.assertGreater(metric["index"], 100)
		self.assertLess(chart["index"], 100)

	def test_nothing_is_found_while_insights_is_off(self):
		with self.change_settings("System Settings", enable_analytics=0):
			self.assertFalse(
				[r for r in awesomebar_search("qzx open") if r["route"][0].startswith("/desk/insights/")]
			)
