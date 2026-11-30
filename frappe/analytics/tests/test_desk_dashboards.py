# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""One of Desk's own dashboards (number cards and charts, no items) is listed as Desk's, and only to
one for whom something on it opens (critic 5 #11)."""

import frappe
from frappe.analytics.api import get_home, get_list
from frappe.tests import IntegrationTestCase

READER = "qzx-desk-reader@example.com"


class TestDeskDashboards(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		if not frappe.db.exists("User", READER):
			frappe.get_doc({"doctype": "User", "email": READER, "first_name": "Qzx"}).insert()
		frappe.get_doc("User", READER).add_roles("Desk User")

	def setUp(self):
		self.boards = []
		for name, doctype in (("Qzx Desk ToDos", "ToDo"), ("Qzx Desk Errors", "Error Log")):
			card = frappe.get_doc(
				{
					"doctype": "Number Card",
					"label": name,
					"type": "Document Type",
					"document_type": doctype,
					"function": "Count",
				}
			).insert()
			board = frappe.get_doc(
				{"doctype": "Dashboard", "dashboard_name": name, "cards": [{"card": card.name}]}
			).insert()
			self.addCleanup(frappe.delete_doc, "Number Card", card.name, force=True)
			self.addCleanup(frappe.delete_doc, "Dashboard", board.name, force=True)
			self.boards.append(board.name)

	def listed(self):
		rows = get_list("Dashboard", fields=["name"], filters=[["name", "like", "Qzx Desk%"]])
		return {r.name: r.desk_view for r in rows}

	def test_a_desk_dashboard_is_said_so_and_listed_only_where_it_opens(self):
		todos, errors = self.boards
		self.assertEqual(self.listed(), {todos: True, errors: True})
		with self.set_user(READER):
			self.assertEqual(self.listed(), {todos: True})
			home = {d.name: d for d in get_home()["dashboards"] if d.name in self.boards}
		self.assertEqual(list(home), [todos])
		self.assertTrue(home[todos].desk_view)
