# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A reader is told who may change what they read."""

import frappe
from frappe.analytics.access import who_can_change
from frappe.tests import IntegrationTestCase

READER = "acc-reader@example.com"


class TestWhoCanChange(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		if not frappe.db.exists("User", READER):
			frappe.get_doc({"doctype": "User", "email": READER, "first_name": "Acc"}).insert()
		frappe.get_doc("User", READER).add_roles("Desk User")
		cls.dashboard = frappe.get_doc(
			{"doctype": "Dashboard", "dashboard_name": "ACC Who Can Change"}
		).insert()

	def test_a_reader_is_told_the_roles_that_write(self):
		with self.set_user(READER):
			out = who_can_change("Dashboard", self.dashboard.name)
		self.assertIn("System Manager", out["roles"])
		self.assertIn("Dashboard Manager", out["roles"])
		self.assertNotIn("Desk User", out["roles"])
		self.assertIsNone(out["owner"])

	def test_a_chart_its_owner_may_change_names_the_owner(self):
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "ACC Chart",
				"chart_type": "Number",
				"spec": '{"version": 1, "metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}]}',
			}
		).insert()
		self.assertEqual(who_can_change("Chart", chart.name)["owner"], "Administrator")

	def test_an_owner_without_the_role_that_writes_their_own_is_not_named(self):
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "ACC Chart of a website user",
				"chart_type": "Number",
				"spec": '{"version": 1, "metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}]}',
			}
		).insert()
		website = "acc-website@example.com"
		if not frappe.db.exists("User", website):
			frappe.get_doc(
				{"doctype": "User", "email": website, "first_name": "Web", "user_type": "Website User"}
			).insert()
		chart.db_set("owner", website)
		self.assertIsNone(who_can_change("Chart", chart.name)["owner"])

	def test_only_insights_doctypes(self):
		with self.assertRaises(frappe.PermissionError):
			who_can_change("User", "Administrator")


class TestMetricLock(IntegrationTestCase):
	"""A metric's page asks once whether its reader can compute it (critic 4 #19: a refused page
	asked for its fields, rows and numbers, and the browser logged each 403)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		if not frappe.db.exists("User", READER):
			frappe.get_doc({"doctype": "User", "email": READER, "first_name": "Acc"}).insert()
		frappe.get_doc("User", READER).add_roles("Desk User")
		cls.metric = frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": "ACC Error Logs",
				"document_type": "Error Log",
				"aggregate": "Count",
			}
		).insert()

	def test_a_reader_who_cannot_read_its_doctype_is_told_why(self):
		from frappe.analytics.api import get_metric_lock

		self.assertIsNone(get_metric_lock(self.metric.name))
		with self.set_user(READER):
			self.assertEqual(get_metric_lock(self.metric.name), "You cannot read Error Log")

	def test_a_refused_reader_reads_its_filters_fields_by_label_and_type(self):
		"""Critic 5 #20: Kaveri read "Published 1" where Administrator reads "Published is Yes"."""
		from frappe.analytics.api import get_metric_named_fields

		metric = frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": "ACC Seen Error Logs",
				"document_type": "Error Log",
				"aggregate": "Count",
				"filters": '[["seen", "=", 1]]',
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Metric", metric.name, force=True)
		with self.set_user(READER):
			(seen,) = get_metric_named_fields(metric.name)
		self.assertEqual((seen["fieldname"], seen["fieldtype"]), ("seen", "Check"))
		self.assertEqual(seen["label"], frappe.get_meta("Error Log").get_label("seen"))
