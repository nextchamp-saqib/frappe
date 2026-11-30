# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import frappe
from frappe.analytics.api import get_home, get_list
from frappe.tests import IntegrationTestCase

USER = "insights-home-test@example.com"
ROLE = "AH Reader"
# the home offers a framework DocType only from Contacts: the test's own live there
READABLE, UNREADABLE = "AH Readable", "AH Unreadable"


def _drop():
	for doctype in (READABLE, UNREADABLE):
		frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{doctype}`")
	frappe.delete_doc("User", USER, force=True, ignore_missing=True)
	frappe.delete_doc("Role", ROLE, force=True, ignore_missing=True)


class TestInsightsHome(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		_drop()
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert()
		frappe.get_doc(
			{
				"doctype": "User",
				"email": USER,
				"first_name": "Home",
				"user_type": "System User",
				"roles": [{"role": "Desk User"}, {"role": ROLE}],
			}
		).insert()
		for doctype, role in ((READABLE, ROLE), (UNREADABLE, "System Manager")):
			frappe.get_doc(
				{
					"doctype": "DocType",
					"name": doctype,
					"module": "Contacts",
					"custom": 1,
					"autoname": "hash",
					"fields": [{"fieldname": "title", "fieldtype": "Data", "label": "Title"}],
					"permissions": [{"role": role, "read": 1}],
				}
			).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		_drop()
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		self.addCleanup(frappe.set_user, "Administrator")

	def test_search_offers_data_tables_not_child_tables_or_machinery(self):
		names = [d["name"] for d in get_home("contact")["doctypes"]]
		self.assertIn("Contact", names)
		self.assertNotIn("Contact Email", names)  # a child table
		names = [d["name"] for d in get_home("doctype")["doctypes"]]
		self.assertNotIn("DocType", names)  # the framework's own

	def test_a_user_is_offered_only_what_they_may_read(self):
		frappe.set_user(USER)
		self.assertEqual([d["name"] for d in get_home("AH ")["doctypes"]], [READABLE])
		home = get_home()
		for d in home["doctypes"] + get_home("contact")["doctypes"] + get_home("user")["doctypes"]:
			self.assertTrue(frappe.has_permission(d["name"], "read"), d["name"])

	def test_the_lists_say_who_changed_a_record_by_full_name(self):
		"""Ticket 134: the lists name who changed a record as home does, never "You" or an email."""
		board = frappe.get_doc({"doctype": "Dashboard", "dashboard_name": "AH Board"}).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", board.name, force=True, ignore_missing=True)
		frappe.db.set_value("Dashboard", board.name, "modified_by", USER, update_modified=False)
		rows = get_list("Dashboard", ["name", "modified_by"], [["name", "=", board.name]])
		self.assertEqual(
			rows,
			[{"name": board.name, "modified_by": USER, "desk_view": False, "modified_by_name": "Home"}],
		)
		with self.assertRaises(frappe.PermissionError):
			get_list("User", ["name"])
