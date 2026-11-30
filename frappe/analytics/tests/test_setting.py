# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import importlib
import inspect
import pkgutil
from unittest.mock import call, patch

import frappe
import frappe.analytics
from frappe.analytics import MODULE, check_enabled
from frappe.app_state import clear_cache_after_maintenance
from frappe.boot import get_app_modules, get_module_sidebars
from frappe.tests import IntegrationTestCase

USER = "analytics-setting-test@example.com"


def analytics_endpoints() -> list:
	"""Every whitelisted function of `frappe.analytics`, found by importing each of its modules."""
	for module in pkgutil.walk_packages(frappe.analytics.__path__, "frappe.analytics."):
		if ".tests" not in module.name and ".test_" not in module.name:
			importlib.import_module(module.name)
	return [fn for fn in frappe.whitelisted if fn.__module__.startswith("frappe.analytics.")]


class TestSetting(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=0, commit=True))
		frappe.delete_doc("User", USER, force=True, ignore_missing=True)
		frappe.get_doc(
			{
				"doctype": "User",
				"email": USER,
				"first_name": "Setting",
				"roles": [{"role": "Desk User"}],
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.delete_doc("User", USER, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def test_every_endpoint_refuses_while_off(self):
		endpoints = analytics_endpoints()
		self.assertGreaterEqual(len(endpoints), 13)
		frappe.set_user(USER)
		self.addCleanup(frappe.set_user, "Administrator")
		for fn in endpoints:
			required = [
				p.name
				for p in inspect.signature(fn).parameters.values()
				if p.default is inspect.Parameter.empty
			]
			with self.subTest(endpoint=f"{fn.__module__}.{fn.__qualname__}"):
				with self.assertRaisesRegex(frappe.PermissionError, "Insights is not enabled"):
					fn(**dict.fromkeys(required, ""))

	def test_on_lets_the_request_through(self):
		with self.change_settings("System Settings", enable_analytics=1, commit=True):
			check_enabled()

	def test_dashboard_keeps_develops_permissions(self):
		self.assertFalse(frappe.has_permission("Dashboard", "create", user=USER))
		self.assertTrue(frappe.has_permission("Dashboard", "read", user=USER))
		manager = frappe.get_doc("User", USER)
		manager.add_roles("Dashboard Manager")
		self.addCleanup(manager.remove_roles, "Dashboard Manager")
		self.assertTrue(frappe.has_permission("Dashboard", "create", user=USER))

	def test_a_dashboards_insights_fields_keep_while_off(self):
		manager = frappe.get_doc("User", USER)
		manager.add_roles("Dashboard Manager")
		self.addCleanup(manager.remove_roles, "Dashboard Manager")
		names = ("AS Desk Board", "AS Text Board", "AS Insights Board")
		self.addCleanup(
			lambda: [frappe.delete_doc("Dashboard", n, force=True, ignore_missing=True) for n in names]
		)
		frappe.set_user(USER)
		self.addCleanup(frappe.set_user, "Administrator")
		# a Desk dashboard saves as before
		desk = frappe.get_doc({"doctype": "Dashboard", "dashboard_name": "AS Desk Board"}).insert()
		desk.chart_options = "{}"
		desk.save()
		text = {"item_type": "Text", "text": "Read me"}
		with self.assertRaisesRegex(frappe.PermissionError, "Insights is not enabled"):
			frappe.get_doc(
				{"doctype": "Dashboard", "dashboard_name": "AS Text Board", "items": [text]}
			).insert()
		frappe.clear_last_message()
		with self.change_settings("System Settings", enable_analytics=1, commit=True):
			board = frappe.get_doc(
				{"doctype": "Dashboard", "dashboard_name": "AS Insights Board", "items": [text]}
			).insert()
		# while off, a dashboard Insights made saves with its items as they are, not with others
		board.reload()
		board.chart_options = "{}"
		board.save()
		for change in (
			lambda b: b.append("items", {"item_type": "Text", "text": "More"}),
			lambda b: b.items[0].update({"width": "Full"}),
			lambda b: b.set("items", []),
			lambda b: b.set(
				"filters_json", '{"version": 1, "filters": [{"label": "Status", "fieldname": "status"}]}'
			),
		):
			board.reload()
			change(board)
			with self.assertRaisesRegex(frappe.PermissionError, "Insights is not enabled"):
				board.save()
			frappe.clear_last_message()

	def test_a_link_to_insights_leaves_the_meta_the_setup_wizard_cached(self):
		"""The setup wizard reads meta with every module on. While Insights is off, a site's own
		Link to Metric is left out of the form again after it, without clearing the whole cache."""
		field = frappe.get_doc(
			{
				"doctype": "Custom Field",
				"dt": "ToDo",
				"fieldname": "as_metric",
				"label": "AS Metric",
				"fieldtype": "Link",
				"options": "Metric",
				"insert_after": "description",
			}
		).insert()
		self.addCleanup(field.delete)
		frappe.clear_cache(doctype="ToDo")
		frappe.local.request_cache.clear()
		self.assertIsNone(frappe.get_meta("ToDo").get_field("as_metric"))
		frappe.clear_cache(doctype="ToDo")
		frappe.flags.in_setup_wizard = True
		try:
			frappe.local.request_cache.clear()
			self.assertTrue(frappe.get_meta("ToDo").get_field("as_metric"))
		finally:
			frappe.flags.in_setup_wizard = False
		with patch("frappe.clear_cache", wraps=frappe.clear_cache) as clear_cache:
			clear_cache_after_maintenance()
		self.assertNotIn(call(), clear_cache.call_args_list)
		frappe.local.request_cache.clear()
		self.assertIsNone(frappe.get_meta("ToDo").get_field("as_metric"))

	def test_the_modules_doctypes_close_while_off(self):
		for doctype in ("Chart", "Metric"):
			self.assertFalse(frappe.has_permission(doctype, "read", user=USER), doctype)
		with self.change_settings("System Settings", enable_analytics=1, commit=True):
			self.assertTrue(frappe.has_permission("Chart", "create", user=USER))

	def test_the_module_leaves_the_desks_lists_while_off(self):
		frappe.set_user(USER)
		self.addCleanup(frappe.set_user, "Administrator")

		def shown() -> dict:
			# the disabled modules are kept for the request
			if getattr(frappe.local, "request_cache", None):
				frappe.local.request_cache.clear()
			return {
				"app switcher": MODULE in get_app_modules("frappe"),
				"sidebar": "Insights" in get_module_sidebars(),
				"page": frappe.get_doc("Page", "insights").is_permitted(),
			}

		self.assertEqual(shown(), {"app switcher": False, "sidebar": False, "page": False})
		with self.change_settings("System Settings", enable_analytics=1, commit=True):
			self.assertEqual(shown(), {"app switcher": True, "sidebar": True, "page": True})
