# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json

import frappe
from frappe.analytics.page.insights.api import get_home, get_list, get_sources, most_first
from frappe.analytics.terms import singular, stem
from frappe.analytics.tests import metric_doc
from frappe.tests import IntegrationTestCase

USER = "insights-home-test@example.com"
ROLE = "AH Reader"
# the home offers a framework DocType only from Contacts: the test's own live there
READABLE, UNREADABLE = "AH Readable", "AH Unreadable"
# the user may select it, to pick one in a Link, and not read it
SELECTED = "AH Selected"
CHART = "AH Selected Count"


def _drop():
	for doctype in (READABLE, UNREADABLE, SELECTED):
		frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{doctype}`")
	frappe.delete_doc("User", USER, force=True, ignore_missing=True)
	frappe.delete_doc("Role", ROLE, force=True, ignore_missing=True)


def _clean_selected():
	frappe.set_user("Administrator")
	for name in frappe.get_all("Chart", {"chart_name": CHART}, pluck="name"):
		frappe.delete_doc("Chart", name, force=True)
	frappe.delete_doc("Metric", CHART, force=True, ignore_missing=True)
	frappe.db.delete(SELECTED)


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
		select = {"role": ROLE, "select": 1, "read": 0, "write": 0, "create": 0, "delete": 0}
		for doctype, perm in (
			(READABLE, {"role": ROLE, "read": 1}),
			(UNREADABLE, {"role": "System Manager", "read": 1}),
			(SELECTED, select),
		):
			frappe.get_doc(
				{
					"doctype": "DocType",
					"name": doctype,
					"module": "Contacts",
					"custom": 1,
					"autoname": "hash",
					"fields": [{"fieldname": "title", "fieldtype": "Data", "label": "Title"}],
					"permissions": [{"role": "System Manager", "read": 1}, perm],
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

	def test_search_offers_data_tables_not_child_tables_or_virtual_ones(self):
		"""Home's search lists Explore's own DocTypes (get_sources), as every picker of them does."""
		names = {d["name"] for d in get_sources()["doctypes"]}
		self.assertIn("Contact", names)
		self.assertNotIn("Contact Email", names)  # a child table
		virtual = set(frappe.get_all("DocType", filters={"is_virtual": 1}, pluck="name"))
		self.assertFalse(names & virtual)  # no table to read rows from
		self.assertNotIn("doctypes", get_home("contact"))

	def test_a_user_is_offered_only_what_they_may_read(self):
		frappe.set_user(USER)
		names = [d["name"] for d in get_sources()["doctypes"]]
		self.assertIn(READABLE, names)
		self.assertNotIn(UNREADABLE, names)
		for name in names + [d["name"] for d in get_home()["doctypes"]]:
			self.assertTrue(frappe.has_permission(name, "read"), name)

	def test_home_says_who_may_make_a_metric(self):
		# its Metrics heading's + is shown only to one who may (choice 34 A)
		self.assertTrue(get_home()["can_create_metric"])
		frappe.set_user(USER)
		self.assertFalse(get_home()["can_create_metric"])

	def test_nothing_on_a_doctype_the_user_only_selects_is_offered(self):
		"""Critic 6 #7: a chart or a certified metric on a DocType the user may select and not read
		would open empty; home lists neither, nor the DocType, in its lists or its search."""
		frappe.get_doc({"doctype": SELECTED, "title": "one"}).insert()
		spec = {"version": 1, "metrics": [{"key": "n", "doctype": SELECTED, "aggregate": "count"}]}
		frappe.get_doc(
			{"doctype": "Chart", "chart_name": CHART, "chart_type": "Number", "spec": json.dumps(spec)}
		).insert()
		frappe.get_doc(metric_doc(CHART, {"doctype": SELECTED, "aggregate": "count"}, certified=1)).insert()
		self.addCleanup(_clean_selected)

		def offered(home):
			return {c["title"] for c in home["charts"]} | {m["metric_name"] for m in home["metrics"]}

		self.assertEqual(offered(get_home("ah selected")), {CHART})
		frappe.set_user(USER)
		self.assertTrue(frappe.has_permission(SELECTED, "select"))
		self.assertFalse(frappe.has_permission(SELECTED, "read"))
		self.assertFalse(offered(get_home()) & {CHART})
		self.assertEqual(offered(get_home("ah selected")), set())
		self.assertNotIn(SELECTED, [d["name"] for d in get_sources()["doctypes"]])
		self.assertNotIn(SELECTED, [d["name"] for d in get_home()["doctypes"]])

	def test_a_doctype_is_known_by_its_reports_names(self):
		"""Critic 5 C-9: "general ledger" finds GL Entry by its report, General Ledger."""
		report = frappe.get_all(
			"Report",
			filters={"disabled": 0, "is_standard": "Yes", "ref_doctype": ["in", ["User", "Contact", "ToDo"]]},
			fields=["name", "ref_doctype"],
			limit=1,
		)[0]
		row = next(d for d in get_sources()["doctypes"] if d["name"] == report.ref_doctype)
		self.assertIn(report.name, row["reports"])

	def test_a_doctype_is_found_by_the_first_sentence_of_its_description(self):
		"""Critic 5 C-9: "bill" finds Purchase Invoice, "A bill from a supplier for what you bought." """
		frappe.db.set_value("DocType", READABLE, "description", "A note kept. More about how it works.")
		self.addCleanup(frappe.db.set_value, "DocType", READABLE, "description", None)
		row = next(d for d in get_sources()["doctypes"] if d["name"] == READABLE)
		self.assertEqual(row["description"], "A note kept")

	def test_the_doctypes_worked_with_come_whole_after_the_often_explored(self):
		sources = get_sources()
		self.assertEqual(sources["used"][: len(sources["often"])], sources["often"])

	def test_doctypes_tied_in_use_keep_one_order(self):
		"""Critic 7 #23: home and the Source picker list the often explored in one order, though
		the database returns routes visited as often in no set order."""
		self.assertEqual(most_first({"ToDo": 1, "Note": 1, "Contact": 2}), ["Contact", "Note", "ToDo"])
		self.assertEqual(most_first({"Note": 1, "ToDo": 1, "Contact": 2}), ["Contact", "Note", "ToDo"])

	def test_a_search_finds_a_plural_typed(self):
		"""Critic 5 C-9: "orders" finds a chart or a metric named "Order …" as well as "… Orders"."""
		spec = {"version": 1, "metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}]}
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "AH Widget Count",
				"chart_type": "Number",
				"spec": json.dumps(spec),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True, ignore_missing=True)
		self.assertIn(chart.name, [c["name"] for c in get_home("AH Widgets")["charts"]])
		self.assertEqual(singular("Sales Orders"), "Sales Order")
		self.assertEqual(singular("journal entries"), "journal entr")
		self.assertEqual(singular("taxes"), "tax")
		self.assertEqual(singular("address"), "address")
		self.assertEqual(singular("gas"), "gas")

	def test_a_search_tries_a_stem_only_when_the_words_find_nothing(self):
		"""Critic 6 #43: "quote" finds a chart named "… Quotation …"; "state" finds "… Statement …"
		and not "… Status …", as the island's pickers do (option_list.js `stem_ok`)."""
		spec = {"version": 1, "metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}]}
		names = {}
		for title in ("AH Quotation Count", "AH Statement Count", "AH Status Count"):
			chart = frappe.get_doc(
				{"doctype": "Chart", "chart_name": title, "chart_type": "Number", "spec": json.dumps(spec)}
			).insert()
			self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True, ignore_missing=True)
			names[title] = chart.name
		found = lambda text: {c["name"] for c in get_home(text)["charts"]}  # noqa: E731
		self.assertEqual(found("AH Quote"), {names["AH Quotation Count"]})
		self.assertEqual(found("AH State"), {names["AH Statement Count"]})
		self.assertEqual(stem("quote"), "quot")
		self.assertIsNone(stem("rate"))
		self.assertIsNone(stem("fee"))
		self.assertEqual(singular("quote"), "quote")

	def test_the_lists_say_who_changed_a_record_by_full_name(self):
		"""Ticket 134: the lists name who changed a record as home does, never "You" or an email."""
		board = frappe.get_doc({"doctype": "Dashboard", "dashboard_name": "AH Board"}).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", board.name, force=True, ignore_missing=True)
		frappe.db.set_value("Dashboard", board.name, "modified_by", USER, update_modified=False)
		rows = get_list("Dashboard", ["name", "modified_by"], [["name", "=", board.name]])
		self.assertEqual(
			rows,
			[
				{
					"name": board.name,
					"modified_by": USER,
					"desk_view": False,
					"locked": False,
					"modified_by_name": "Home",
				}
			],
		)
		with self.assertRaises(frappe.PermissionError):
			get_list("User", ["name"])
