import json

import frappe
from frappe.desk.search import awesomebar_search
from frappe.tests import IntegrationTestCase

READER = "qzx-search-reader@example.com"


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

	def test_two_charts_of_one_name_are_told_apart(self):
		"""Grammar N4: two rows never read alike; each says its type, as home's search does."""
		spec = {"version": 1, "metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}]}
		twin = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "Qzx Open ToDos",
				"chart_type": "Bar",
				"spec": json.dumps(spec),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", twin.name, force=True)
		labels = {r["label"] for r in awesomebar_search("qzx open todos") if r["type"] == "Chart"}
		self.assertEqual(labels, {"Qzx Open ToDos · Number Chart", "Qzx Open ToDos · Bar Chart"})

	def test_a_typed_name_ranks_above_desks_own_rows(self):
		"""Desk scores its rows by fuzzy_match.js: "Net Sales" against the report "Payment Terms
		Status for Sales Order" scores 213, and an exact name of 9 letters 345 (measured in Desk)."""
		(metric,) = [r for r in awesomebar_search("qzx open") if r["type"] == "Metric"]
		self.assertGreater(metric["index"], 345)

	def test_only_what_opens_for_the_reader_is_offered(self):
		spec = {"version": 1, "metrics": [{"key": "n", "doctype": "Error Log", "aggregate": "count"}]}
		chart = frappe.get_doc(
			{"doctype": "Chart", "chart_name": "Qzx Errors", "chart_type": "Number", "spec": json.dumps(spec)}
		).insert()
		metric = frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": "Qzx Errors",
				"document_type": "Error Log",
				"aggregate": "Count",
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		self.addCleanup(frappe.delete_doc, "Metric", metric.name, force=True)
		self.desk_user()
		labels = lambda: {r["label"] for r in awesomebar_search("qzx")}  # noqa: E731
		self.assertIn("Qzx Errors Metric", labels())
		with self.set_user(READER):
			found = labels()
		# the ToDo ones open for a Desk User; the Error Log ones would refuse
		self.assertEqual(found, {"Qzx Open ToDos Chart", "Qzx Open Metric"})

	def test_a_chart_on_a_doctype_the_reader_only_selects_is_not_offered(self):
		"""Critic 6 #7: a Desk User may select a Currency, to pick one in a Link, and not read it, so
		Desk's list refuses them Currency. A chart and a metric on it would refuse them too: the
		search does not offer them."""
		spec = {"version": 1, "metrics": [{"key": "n", "doctype": "Currency", "aggregate": "count"}]}
		chart = frappe.get_doc(
			{"doctype": "Chart", "chart_name": "Qzx Coins", "chart_type": "Number", "spec": json.dumps(spec)}
		).insert()
		metric = frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": "Qzx Coins",
				"document_type": "Currency",
				"aggregate": "Count",
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		self.addCleanup(frappe.delete_doc, "Metric", metric.name, force=True)
		self.desk_user()
		labels = lambda: {r["label"] for r in awesomebar_search("qzx coins")}  # noqa: E731
		self.assertEqual(labels(), {"Qzx Coins Chart", "Qzx Coins Metric"})
		with self.set_user(READER):
			self.assertTrue(frappe.has_permission("Currency", "select"))
			self.assertFalse(frappe.has_permission("Currency", "read"))
			self.assertEqual(labels(), set())

	def desk_user(self):
		if not frappe.db.exists("User", READER):
			frappe.get_doc({"doctype": "User", "email": READER, "first_name": "Qzx"}).insert()
		frappe.get_doc("User", READER).add_roles("Desk User")

	def test_nothing_is_found_while_insights_is_off(self):
		with self.change_settings("System Settings", enable_analytics=0):
			self.assertFalse(
				[r for r in awesomebar_search("qzx open") if r["route"][0].startswith("/desk/insights/")]
			)
