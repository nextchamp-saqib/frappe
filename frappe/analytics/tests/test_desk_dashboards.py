# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""One of Desk's own dashboards (number cards and charts, no items) is listed as Desk's, and only to
one for whom something on it opens (critic 5 #11)."""

import json

import frappe
from frappe.analytics.page.insights.api import get_dashboard, get_dashboards, get_home, get_list
from frappe.tests import IntegrationTestCase

READER = "qzx-desk-reader@example.com"
# may change any dashboard, as Kaveri may, and read no Error Log
WRITER = "qzx-desk-writer@example.com"


class TestDeskDashboards(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		if not frappe.db.exists("User", READER):
			frappe.get_doc({"doctype": "User", "email": READER, "first_name": "Qzx"}).insert()
		frappe.get_doc("User", READER).add_roles("Desk User")
		if not frappe.db.exists("User", WRITER):
			frappe.get_doc({"doctype": "User", "email": WRITER, "first_name": "Qzx"}).insert()
		frappe.get_doc("User", WRITER).add_roles("Desk User", "Dashboard Manager")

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

	def test_a_desk_dashboard_that_opens_for_nothing_is_refused_by_the_page(self):
		"""Critic 6 #9: Kaveri's typed address of Desk's Project dashboard went to Desk's own
		refusal, a fourth shape; it is refused as any dashboard is, naming what she cannot read."""
		todos, errors = self.boards
		with self.set_user(READER):
			opened = get_dashboard(todos)
			self.assertTrue(opened["desk_view"])
			self.assertNotIn("locked", opened)
			refused = get_dashboard(errors)
		self.assertTrue(refused["desk_view"])
		self.assertEqual(refused["locked"], "You cannot read Error Log")

	def count_chart(self) -> str:
		spec = {"version": 1, "metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}]}
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "Qzx Desk Count",
				"chart_type": "Number",
				"spec": json.dumps(spec),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		return chart

	def test_a_desk_dashboard_is_no_place_to_add_a_chart_to(self):
		"""Insights cannot draw it: Add to Dashboard leaves it out, and adding is refused (critic 6 #10)."""
		chart = self.count_chart()
		ours = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": "Qzx Insights Board",
				"items": [{"item_type": "Chart", "chart": chart.name}],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", ours.name, force=True)
		offered = get_dashboards()["dashboards"]
		self.assertIn(ours.name, offered)
		self.assertFalse(set(self.boards) & set(offered))
		board = frappe.get_doc("Dashboard", self.boards[0])
		self.assertRaises(frappe.ValidationError, board.add_chart, chart.name)
		frappe.clear_last_message()
		self.assertFalse(frappe.get_all("Dashboard Item", filters={"parent": self.boards[0]}))

	def test_a_desk_dashboard_gains_no_item_by_a_save(self):
		"""Critic 7 #4: one item would have Insights draw Desk's dashboard for everyone, and Insights
		cannot draw its charts. Kaveri, who may change any dashboard and read none of the Project
		dashboard's, was offered Edit on its refusal, and Edit's Save (`save_as_read`) would add it."""
		from frappe.analytics.page.insights.api import save_as_read

		chart = self.count_chart()
		errors = self.boards[1]
		item = {"item_type": "Chart", "chart": chart.name, "width": "Half"}
		with self.set_user(WRITER):
			self.assertTrue(frappe.has_permission("Dashboard", "write", errors))
			self.assertEqual(get_dashboard(errors)["locked"], "You cannot read Error Log")
			modified = str(frappe.db.get_value("Dashboard", errors, "modified"))
			self.assertRaisesRegex(
				frappe.ValidationError,
				"drawn by Desk",
				save_as_read,
				"Dashboard",
				errors,
				{"items": [item]},
				modified,
			)
			frappe.clear_last_message()
		# nor by a plain save, for anyone: the form's items table is the same door
		board = frappe.get_doc("Dashboard", errors)
		board.append("items", item)
		self.assertRaisesRegex(frappe.ValidationError, "drawn by Desk", board.save)
		frappe.clear_last_message()
		self.assertFalse(frappe.get_all("Dashboard Item", filters={"parent": errors}))
		# a dashboard made with Desk's cards and items at once is not drawn by Desk's view either
		self.assertRaises(
			frappe.ValidationError,
			frappe.get_doc(
				{
					"doctype": "Dashboard",
					"dashboard_name": "Qzx Both",
					"cards": [{"card": board.cards[0].card}],
					"items": [item],
				}
			).insert,
		)
		frappe.clear_last_message()
		# its Desk cards taken off in the same save, it is an Insights dashboard: that is a choice
		board.reload()
		board.cards = []
		board.append("items", item)
		board.save()
		self.assertEqual(get_dashboard(errors)["items"][0]["chart"], chart.name)

	def test_a_desk_dashboards_report_chart_is_refused_by_its_reports_doctype(self):
		"""A Report chart has no DocType of its own: the refusal names its report's (Kaveri's Project
		dashboard holds only the report chart Project Summary)."""
		report = frappe.get_doc(
			{
				"doctype": "Report",
				"report_name": "Qzx Error Report",
				"ref_doctype": "Error Log",
				"report_type": "Report Builder",
				"is_standard": "No",
				"module": "Core",
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Report", report.name, force=True)
		chart = frappe.get_doc(
			{
				"doctype": "Dashboard Chart",
				"chart_name": "Qzx Error Report Chart",
				"chart_type": "Report",
				"report_name": report.name,
				"type": "Bar",
				"is_public": 1,
				"use_report_chart": 1,
				"filters_json": "{}",
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard Chart", chart.name, force=True)
		board = frappe.get_doc(
			{"doctype": "Dashboard", "dashboard_name": "Qzx Desk Report", "charts": [{"chart": chart.name}]}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", board.name, force=True)
		with self.set_user(READER):
			self.assertEqual(get_dashboard(board.name)["locked"], "You cannot read Error Log")
