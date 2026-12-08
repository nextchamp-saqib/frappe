# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A reader is told who may change what they read."""

import frappe
import frappe.share
from frappe.analytics.access import who_can_change
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests import metric_doc
from frappe.analytics.tests.test_dataset import (
	OTHER,
	ROLE,
	dataset_doc,
	delete_datasets,
	drop_orders_table,
	make_orders_table,
	make_users,
)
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
			metric_doc("ACC Error Logs", {"doctype": "Error Log", "aggregate": "count"})
		).insert()

	def test_a_reader_who_cannot_read_its_doctype_is_told_why(self):
		from frappe.analytics.page.insights.api import get_metric_lock

		self.assertIsNone(get_metric_lock(self.metric.name))
		with self.set_user(READER):
			self.assertEqual(get_metric_lock(self.metric.name), "You cannot read Error Log")

	def test_a_refused_reader_reads_its_filters_fields_by_label_and_type(self):
		"""Critic 5 #20: Kaveri read "Published 1" where Administrator reads "Published is Yes"."""
		from frappe.analytics.page.insights.api import get_metric_named_fields

		metric = frappe.get_doc(
			metric_doc(
				"ACC Seen Error Logs",
				{"doctype": "Error Log", "aggregate": "count", "filters": [["seen", "=", 1]]},
			)
		).insert()
		self.addCleanup(frappe.delete_doc, "Metric", metric.name, force=True)
		with self.set_user(READER):
			(seen,) = get_metric_named_fields(metric.name)
		self.assertEqual((seen["fieldname"], seen["fieldtype"]), ("seen", "Check"))
		self.assertEqual(seen["label"], frappe.get_meta("Error Log").get_label("seen"))


SHARED = "acc-shared@example.com"  # a desk user with no role on the Dataset's list
READ_ONLY = {"read": True, "write": False, "delete": False, "make_standard": False}


class TestReadersRights(IntegrationTestCase):
	"""A page's menu asks for its reader's rights (`get_permissions`): a reader gets the read-only
	rights, by role or through a share, a Dataset's reader by its role list too; one who may not
	read it gets the refusal."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_orders_table()
		make_users()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		if not frappe.db.exists("User", SHARED):
			frappe.get_doc(
				{"doctype": "User", "email": SHARED, "first_name": "Acc", "send_welcome_email": 0}
			).insert()
		if not frappe.db.exists("Role", "ACC Nothing"):
			frappe.get_doc({"doctype": "Role", "role_name": "ACC Nothing", "desk_access": 1}).insert()
		frappe.get_doc("User", SHARED).add_roles("ACC Nothing")
		delete_datasets("ACC ")
		cls.docs = {
			"Dataset": frappe.get_doc(dataset_doc("ACC Orders")).insert().name,
			"Metric": frappe.get_doc(metric_doc("ACC ToDos", {"doctype": "ToDo", "aggregate": "count"}))
			.insert()
			.name,
			"Chart": frappe.get_doc(
				{
					"doctype": "Chart",
					"chart_name": "ACC Rights",
					"chart_type": "Number",
					"spec": '{"version": 1, "metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}]}',
				}
			)
			.insert()
			.name,
			"Dashboard": frappe.get_doc({"doctype": "Dashboard", "dashboard_name": "ACC Rights"})
			.insert()
			.name,
		}

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		for doctype in ("Dashboard", "Chart", "Metric"):
			frappe.delete_doc(doctype, cls.docs[doctype], force=True)
		delete_datasets("ACC ")
		drop_orders_table()
		super().tearDownClass()

	def rights(self, user, doctype):
		frappe.local.analytics_dataset_read = None
		with self.set_user(user):
			may = page_api.get_permissions(doctype, self.docs[doctype])
		return {k: may[k] for k in READ_ONLY}

	def test_a_reader_by_role_gets_the_read_only_rights(self):
		# OTHER is a Desk User: Metric, Chart and Dashboard by that role, the Dataset by none
		for doctype in ("Metric", "Chart", "Dashboard"):
			self.assertEqual(self.rights(OTHER, doctype), READ_ONLY, doctype)
		frappe.get_doc("User", OTHER).add_roles(ROLE)
		try:
			# not the Dataset's document, its list of roles
			self.assertFalse(frappe.has_permission("Dataset", "read", self.docs["Dataset"], user=OTHER))
			self.assertEqual(self.rights(OTHER, "Dataset"), READ_ONLY)
		finally:
			frappe.get_doc("User", OTHER).remove_roles(ROLE)

	def test_one_who_may_not_read_it_is_refused(self):
		# every desk user reads Metrics, Charts and Dashboards (Desk User); a Dataset only by its list
		for user in (OTHER, SHARED):
			with self.subTest(user), self.assertRaises(frappe.PermissionError):
				self.rights(user, "Dataset")
			frappe.clear_last_message()

	def test_a_reader_through_a_share_gets_the_read_only_rights(self):
		frappe.share.add_docshare(
			"Dataset", self.docs["Dataset"], SHARED, read=1, flags={"ignore_share_permission": True}
		)
		try:
			for doctype in self.docs:
				self.assertEqual(self.rights(SHARED, doctype), READ_ONLY, doctype)
			# its page reads its rows as its Desk form opens: the share is a read, both doors agree
			frappe.local.analytics_dataset_read = None
			with self.set_user(SHARED):
				self.assertTrue(frappe.has_permission("Dataset", "read", self.docs["Dataset"]))
				self.assertEqual(page_api.get_dataset(self.docs["Dataset"])["name"], self.docs["Dataset"])
				rows = page_api.get_rows({"version": 2, "source": {"dataset": self.docs["Dataset"]}}, limit=5)
				self.assertTrue(rows["rows"])
		finally:
			frappe.db.delete("DocShare", {"user": SHARED})
		# the share taken back, both doors refuse
		frappe.local.analytics_dataset_read = None
		with self.set_user(SHARED):
			self.assertFalse(frappe.has_permission("Dataset", "read", self.docs["Dataset"]))
			with self.assertRaises(frappe.PermissionError):
				page_api.get_dataset(self.docs["Dataset"])
		frappe.clear_last_message()

	def test_a_reader_by_role_of_a_standard_dataset_is_not_offered_its_copy(self):
		# a copy holds the query, which the reader by role does not read
		frappe.db.set_value("Dataset", self.docs["Dataset"], {"is_standard": 1, "module": "Core"})
		frappe.get_doc("User", OTHER).add_roles(ROLE)
		frappe.local.analytics_dataset_read = None
		try:
			with self.set_user(OTHER):
				self.assertFalse(page_api.get_dataset(self.docs["Dataset"])["can_duplicate"])
				with self.assertRaises(frappe.PermissionError):
					page_api.duplicate("Dataset", self.docs["Dataset"])
			frappe.clear_last_message()
		finally:
			frappe.get_doc("User", OTHER).remove_roles(ROLE)
			frappe.db.set_value("Dataset", self.docs["Dataset"], {"is_standard": 0, "module": None})
