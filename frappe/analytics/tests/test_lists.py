# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The Charts, Metrics and Dashboards lists offer only what opens for the reader, by the rule Desk's
search, home and Add Chart follow (`chart_access`, `links.can_read`), and a page of them is full
however many are left out, so its count is the count of what it shows (critic 7 #3)."""

import json
from unittest.mock import patch

import frappe
from frappe.analytics.page.insights.api import get_dashboards, get_list, where_used
from frappe.analytics.tests import metric_doc
from frappe.tests import IntegrationTestCase

READER = "qzx-list-reader@example.com"


class TestLists(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		if not frappe.db.exists("User", READER):
			frappe.get_doc({"doctype": "User", "email": READER, "first_name": "Qzx"}).insert()
		frappe.get_doc("User", READER).add_roles("Desk User")

	def setUp(self):
		# made oldest first: the newest of each kind is one the reader cannot read (Error Log)
		self.made = {}
		for doctype in ("ToDo", "Error Log"):
			metric = frappe.get_doc(
				metric_doc(f"Qzx List {doctype}", {"doctype": doctype, "aggregate": "count"})
			).insert()
			spec = {"version": 1, "metrics": [{"key": "n", "metric": metric.name}]}
			chart = frappe.get_doc(
				{
					"doctype": "Chart",
					"chart_name": f"Qzx List {doctype}",
					"chart_type": "Number",
					"spec": json.dumps(spec),
				}
			).insert()
			board = frappe.get_doc(
				{
					"doctype": "Dashboard",
					"dashboard_name": f"Qzx List {doctype}",
					"items": [{"item_type": "Chart", "chart": chart.name}],
				}
			).insert()
			self.addCleanup(frappe.delete_doc, "Metric", metric.name, force=True)
			self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
			self.addCleanup(frappe.delete_doc, "Dashboard", board.name, force=True)
			self.made[doctype] = {"Metric": metric.name, "Chart": chart.name, "Dashboard": board.name}

	def listed(self, doctype, **kw):
		title = {"Chart": "chart_name", "Metric": "metric_name", "Dashboard": "dashboard_name"}[doctype]
		return [
			r.name
			for r in get_list(
				doctype,
				fields=["name"],
				filters=[[title, "like", "Qzx List%"]],
				order_by="creation desc",
				**kw,
			)
		]

	def test_a_list_leaves_out_what_would_refuse_the_reader(self):
		for doctype in ("Chart", "Metric", "Dashboard"):
			todo, errors = self.made["ToDo"][doctype], self.made["Error Log"][doctype]
			self.assertEqual(self.listed(doctype, leave_out_locked=1), [errors, todo], doctype)
			with self.set_user(READER):
				self.assertEqual(self.listed(doctype, leave_out_locked=1), [todo], doctype)
				# a page of one is full: the refused newest one does not take its place
				self.assertEqual(
					self.listed(doctype, leave_out_locked=1, limit_page_length=1), [todo], doctype
				)
				# the other callers (a dashboard's stale check, About) still read every row, marked
				rows = get_list(
					doctype,
					fields=["name"],
					filters=[["name", "in", [todo, errors]]],
					order_by="creation desc",
				)
				self.assertEqual([(r.name, r.locked) for r in rows], [(errors, True), (todo, False)], doctype)

	def test_what_uses_a_metric_offers_only_what_opens(self):
		"""A metric's Used in and its Delete notice: a chart or a formula that reads the metric and a
		DocType the reader may not read is counted among those they cannot read, not offered."""
		todo, errors = self.made["ToDo"]["Metric"], self.made["Error Log"]["Metric"]
		spec = {
			"version": 1,
			"metrics": [{"key": "a", "metric": todo}, {"key": "b", "metric": errors}],
		}
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "Qzx List Both",
				"chart_type": "Table",
				"spec": json.dumps(spec),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		formula = frappe.get_doc(
			metric_doc(
				"Qzx List Formula",
				{
					"formula": "{todo} + {errors}",
					"parts": [{"metric": todo, "key": "todo"}, {"metric": errors, "key": "errors"}],
				},
			)
		).insert()
		self.addCleanup(frappe.delete_doc, "Metric", formula.name, force=True)
		used = where_used(todo)
		self.assertIn(chart.name, [c["name"] for c in used["charts"]])
		self.assertIn(formula.name, used["metrics"])
		with self.set_user(READER):
			used = where_used(todo)
		self.assertNotIn(chart.name, [c["name"] for c in used["charts"]])
		self.assertNotIn(formula.name, used["metrics"])
		# the chart and the formula that read Error Log too are counted
		self.assertEqual(used["unread"], 2)

	def test_add_to_dashboard_offers_no_dashboard_that_refuses(self):
		"""Its page refuses the reader and offers no Edit: Add to Dashboard does not offer it either."""
		boards = [self.made[d]["Dashboard"] for d in ("ToDo", "Error Log")]
		frappe.get_doc("User", READER).add_roles("Dashboard Manager")
		self.addCleanup(frappe.get_doc("User", READER).remove_roles, "Dashboard Manager")
		self.assertEqual([b for b in get_dashboards()["dashboards"] if b in boards], boards[::-1])
		with self.set_user(READER):
			self.assertEqual([b for b in get_dashboards()["dashboards"] if b in boards], boards[:1])

	def test_a_page_read_past_rows_left_out_is_not_the_last(self):
		"""Rows the database gave and the list left out do not make a page look like the last one: a
		Desk dashboard that opens nothing and an Insights one that refuses, newest, fill a read of two."""
		card = frappe.get_doc(
			{
				"doctype": "Number Card",
				"label": "Qzx List Desk",
				"type": "Document Type",
				"document_type": "Error Log",
				"function": "Count",
			}
		).insert()
		desk = frappe.get_doc(
			{"doctype": "Dashboard", "dashboard_name": "Qzx List Desk", "cards": [{"card": card.name}]}
		).insert()
		self.addCleanup(frappe.delete_doc, "Number Card", card.name, force=True)
		self.addCleanup(frappe.delete_doc, "Dashboard", desk.name, force=True)
		with self.set_user(READER), patch("frappe.analytics.page.insights.api.LIST_READ", 2):
			self.assertEqual(
				self.listed("Dashboard", leave_out_locked=1, limit_page_length=2),
				[self.made["ToDo"]["Dashboard"]],
			)
