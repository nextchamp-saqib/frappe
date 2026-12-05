# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""What Explore's lists read of a source: the fields a person can use and not the form's own, the
currencies an amount's rows are in, the fields saved charts group by, and the often explored
DocTypes in one call."""

import json
from unittest.mock import patch

import frappe
from frappe.analytics import api
from frappe.analytics.page.insights import api as page_api
from frappe.permissions import add_user_permission
from frappe.tests import IntegrationTestCase

COMPANY = "ADS Company"
ENTRY = "ADS Entry"
ROLE = "ADS Reader"
USER = "ads-reader@example.com"
COMPANIES = (("ADS Rupee", "INR"), ("ADS Dollar", "USD"))


def _drop(name):
	frappe.delete_doc("DocType", name, force=True, ignore_missing=True)
	frappe.db.sql_ddl(f"drop table if exists `tab{name}`")


def _doctype(name, fields, **kw):
	_drop(name)
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "hash",
			"fields": fields,
			"permissions": [
				{"role": "System Manager", "read": 1, "write": 1, "create": 1},
				{"role": ROLE, "read": 1},
			],
			**kw,
		}
	).insert()


def _delete_charts():
	for name in frappe.get_all("Chart", {"chart_name": ["like", "ADS %"]}, pluck="name"):
		frappe.delete_doc("Chart", name, force=True)


class TestDescribe(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		_delete_charts()
		if not frappe.db.exists("Role", ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert()
		_doctype(
			COMPANY,
			[
				{
					"fieldname": "default_currency",
					"fieldtype": "Link",
					"options": "Currency",
					"label": "Currency",
				}
			],
			autoname="Prompt",
		)
		_doctype(
			ENTRY,
			[
				{"fieldname": "company", "fieldtype": "Link", "options": COMPANY, "label": "Company"},
				{"fieldname": "status", "fieldtype": "Data", "label": "Status"},
				{
					"fieldname": "amount",
					"fieldtype": "Currency",
					"options": f"{COMPANY}:company:default_currency",
					"label": "Amount",
				},
				{"fieldname": "layout", "fieldtype": "Section Break", "label": "More"},
				{"fieldname": "note", "fieldtype": "Data", "label": "Note", "report_hide": 1},
				{"fieldname": "shown", "fieldtype": "Data", "label": "Shown", "is_virtual": 1},
			],
		)
		for company, currency in COMPANIES:
			frappe.get_doc({"doctype": COMPANY, "__newname": company, "default_currency": currency}).insert()
			for status in ("Open", "Paid"):
				frappe.get_doc({"doctype": ENTRY, "company": company, "status": status, "amount": 5}).insert()
		if frappe.db.exists("User", USER):
			frappe.delete_doc("User", USER, force=True)
		user = frappe.get_doc(
			{"doctype": "User", "email": USER, "first_name": "Reader", "send_welcome_email": 0}
		).insert()
		user.add_roles(ROLE, "Desk User")
		add_user_permission(COMPANY, COMPANIES[0][0], USER, ignore_permissions=True)
		for title, groups in (("ADS By Status", ["status"]), ("ADS By Both", ["status", "company"])):
			metric = {"label": "Rows", "doctype": ENTRY, "aggregate": "count"}
			frappe.get_doc(
				{
					"doctype": "Chart",
					"chart_name": title,
					"chart_type": "Bar",
					"spec": json.dumps({"version": 1, "metrics": [metric], "group_by": groups}),
				}
			).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		_delete_charts()
		frappe.db.delete("User Permission", {"user": USER})
		frappe.delete_doc("User", USER, force=True, ignore_missing=True)
		for name in (ENTRY, COMPANY):
			_drop(name)
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")

	def fields(self):
		return {f["fieldname"]: f for f in page_api.describe_source({"doctype": ENTRY})["fields"]}

	def test_a_metrics_condition_says_an_empty_value_in_words(self):
		"""ERPNext's "to deliver" cards list an empty status: a metric's words never say None
		(critic 4 #17)."""
		self.assertEqual(
			api.condition_in_words(["status", "in", ["Open", "Closed", None]], "ToDo"),
			"Status is Open, Closed or empty",
		)
		self.assertEqual(api.condition_in_words(["status", "=", None], "ToDo"), "Status is not set")
		self.assertEqual(
			api.condition_in_words(["docstatus", "=", 1], "ToDo"), "Document Status is Submitted"
		)
		self.assertEqual(api.condition_in_words(["enabled", "=", 0], "User"), "Enabled is No")

	def test_a_metrics_condition_says_a_comparison_in_words_and_the_sites_formats(self):
		"""A metric's description says "more than 3,00,000", as the panel's item and a card's
		subtitle do, not "> 300000" (critic 4 F-19, F-20)."""
		money = frappe.utils.fmt_money
		self.assertEqual(
			api.condition_in_words(["amount", ">", 300000], ENTRY),
			f"Amount more than {money(300000, precision=0)}",
		)
		self.assertEqual(
			api.condition_in_words(["amount", "<=", 12.5], ENTRY), f"Amount at most {money(12.5)}"
		)
		self.assertEqual(
			api.condition_in_words(["amount", "between", [1000, 5000]], ENTRY),
			f"Amount {money(1000, precision=0)} to {money(5000, precision=0)}",
		)
		day = frappe.utils.formatdate
		self.assertEqual(
			api.condition_in_words(["creation", ">=", "2026-04-01"], ENTRY),
			f"Created On From {day('2026-04-01')}",
		)
		# a period or "set" of a date field stays in words: no day to format
		self.assertEqual(
			api.condition_in_words(["creation", "timespan", "this month"], ENTRY),
			"Created On This month",
		)
		self.assertEqual(api.condition_in_words(["creation", "is", "set"], ENTRY), "Created On is set")
		# a text compared stays as it is
		self.assertEqual(api.condition_in_words(["status", "like", "%Open%"], ENTRY), "Status contains Open")

	def test_a_condition_reads_as_every_screen_says_it(self):
		"""One condition, one sentence: the cases `conditions.test.mjs` holds the island's words to
		(critic 5 A-4)."""
		path = frappe.get_app_path(
			"frappe", "analytics", "page", "insights", "builder_shell", "conditions.cases.json"
		)
		with open(path) as f:
			cases = json.load(f)
		for c in cases:
			field, op, value = c["filter"]
			# a day as the cases write it, and a document's status in words, as the island's test does
			with self.subTest(c["says"]), patch("frappe.utils.formatdate", lambda d: d):
				if c.get("docstatus"):
					self.assertEqual(api.condition_in_words([field, op, value], ENTRY), c["says"])
					continue
				self.assertEqual(
					api.condition_words(
						c["label"],
						[field, op, value],
						c["kind"],
						c.get("check", False),
						c.get("each_currency", False),
					),
					c["says"],
				)

	def test_the_forms_own_fields_are_left_out(self):
		fields = self.fields()
		self.assertIn("status", fields)
		for form_only in ("layout", "note", "shown"):
			self.assertNotIn(form_only, fields)

	def test_an_amount_says_the_currencies_its_rows_are_in(self):
		currencies = lambda: [c["currency"] for c in self.fields()["amount"]["currencies"]]  # noqa: E731
		self.assertEqual(currencies(), ["INR", "USD"])
		self.assertEqual(self.fields()["amount"]["currencies"][0]["symbol"], "₹")
		# only the rows the user reads
		frappe.set_user(USER)
		self.assertEqual(currencies(), ["INR"])

	def test_the_fields_saved_charts_group_by_are_counted(self):
		often = page_api.describe_source({"doctype": ENTRY})["often_grouped"]
		self.assertEqual(often, [{"fieldname": "status", "charts": 2}, {"fieldname": "company", "charts": 1}])

	def test_the_fields_charts_group_by_are_read_once_until_a_chart_changes(self):
		often = lambda: page_api.describe_source({"doctype": ENTRY})["often_grouped"]  # noqa: E731
		often()
		with patch.object(api, "_parsed", wraps=api._parsed) as parsed:
			often()
			self.assertEqual(parsed.call_count, 0)
		metric = {"label": "Rows", "doctype": ENTRY, "aggregate": "count"}
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "ADS By Company",
				"chart_type": "Bar",
				"spec": json.dumps({"version": 1, "metrics": [metric], "group_by": ["company"]}),
			}
		).insert()
		self.assertEqual(
			often(), [{"fieldname": "company", "charts": 2}, {"fieldname": "status", "charts": 2}]
		)
		chart.delete()
		self.assertEqual(
			often(), [{"fieldname": "status", "charts": 2}, {"fieldname": "company", "charts": 1}]
		)

	def test_the_sources_come_with_the_often_explored(self):
		visit = frappe.get_doc(
			{"doctype": "Route History", "route": f"List/{ENTRY}", "user": "Administrator"}
		)
		self.addCleanup(visit.insert().delete)
		# a test DocType is in the framework's own module, which home leaves out
		with patch.object(page_api, "_explorable", lambda names: names):
			home = [d["name"] for d in page_api.get_home()["doctypes"]]
			self.assertIn(ENTRY, home)
			self.assertEqual(page_api.get_sources()["often"], home)
