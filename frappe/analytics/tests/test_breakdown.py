# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A figure opened by another column (R493): a region's sales by its countries, narrowed to the
point, with the chart's filters, a dashboard's filters and period, and the reader's rights. A
column the reader may not read is not offered and is refused by the server."""

import frappe
from frappe.analytics import breakdown
from frappe.analytics.engine import RunOptions, run
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import Filter, parse
from frappe.tests import IntegrationTestCase

SALE, COUNTRY = "BRK Sale", "BRK Country"
ROLE, NARROW_ROLE = "BRK Reader", "BRK Sales Only"
READER = "brk-reader@example.com"  # reads both DocTypes, not Sale's level 1
NARROW = "brk-narrow@example.com"  # reads Sale only

# country, region
COUNTRIES = [("France", "EU"), ("Spain", "EU"), ("Kenya", "Africa")]
# country, kind, amount, posted, note (level 1)
SALES = [
	("France", "A", 10, "2026-10-03", "x"),
	("France", "B", 5, "2026-11-04", "y"),
	("Spain", "A", 7, "2026-11-05", "x"),
	("Spain", "B", 1, "2026-11-20", "z"),
	("Kenya", "A", 100, "2026-11-06", "x"),
]


def _drop():
	for doctype in (SALE, COUNTRY):
		frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{doctype}`")
	for user in (READER, NARROW):
		frappe.delete_doc("User", user, force=True, ignore_missing=True)
	for role in (ROLE, NARROW_ROLE):
		frappe.delete_doc("Role", role, force=True, ignore_missing=True)


class TestBreakdown(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		_drop()
		for role in (ROLE, NARROW_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert()
		frappe.get_doc({"doctype": "User", "email": READER, "first_name": "Reader"}).insert().add_roles(ROLE)
		frappe.get_doc({"doctype": "User", "email": NARROW, "first_name": "Narrow"}).insert().add_roles(
			NARROW_ROLE
		)
		admin = {"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1}
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": COUNTRY,
				"module": "Core",
				"custom": 1,
				"autoname": "Prompt",
				"fields": [
					{"fieldname": "region", "fieldtype": "Select", "label": "Region", "options": "EU\nAfrica"}
				],
				"permissions": [admin, {"role": ROLE, "read": 1}],
			}
		).insert()
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": SALE,
				"module": "Core",
				"custom": 1,
				"autoname": "hash",
				"fields": [
					{"fieldname": "country", "fieldtype": "Link", "options": COUNTRY, "label": "Country"},
					{"fieldname": "kind", "fieldtype": "Select", "options": "A\nB", "label": "Kind"},
					{"fieldname": "amount", "fieldtype": "Int", "label": "Amount"},
					{"fieldname": "posted", "fieldtype": "Date", "label": "Posted"},
					{"fieldname": "note", "fieldtype": "Data", "label": "Note", "permlevel": 1},
				],
				"permissions": [
					{**admin, "permlevel": 0},
					{**admin, "permlevel": 1},
					{"role": ROLE, "read": 1},
					{"role": NARROW_ROLE, "read": 1},
				],
			}
		).insert()
		for name, region in COUNTRIES:
			frappe.get_doc({"doctype": COUNTRY, "__newname": name, "region": region}).insert()
		for country, kind, amount, posted, note in SALES:
			frappe.get_doc(
				{
					"doctype": SALE,
					"country": country,
					"kind": kind,
					"amount": amount,
					"posted": posted,
					"note": note,
				}
			).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		_drop()
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.delete("User Permission", {"user": READER})
		frappe.db.commit()
		super().tearDown()

	@staticmethod
	def chart(**more) -> dict:
		sales = {
			"key": "sales",
			"label": "Sales",
			"doctype": SALE,
			"aggregate": "sum",
			"field": "amount",
			"date_field": "posted",
		}
		return {"version": 5, "metrics": [sales], "group_by": ["country.region"], **more}

	def test_a_region_opens_into_its_countries(self):
		out = breakdown.breakdown(self.chart(), {"group": {"country.region": "EU"}}, "country")
		self.assertEqual(out["rows"], [["France", 15], ["Spain", 8]])
		self.assertEqual(out["by"]["label"], "Country")
		# a level deeper: Spain's kinds, from the spec the breakdown gives
		deeper = breakdown.breakdown(out["spec"], {"group": {"country": "Spain"}}, "kind")
		self.assertEqual(deeper["rows"], [["A", 7], ["B", 1]])
		# and its rows behind, one step away
		behind = page_api.get_point_rows(page_api.dump(out["spec"]), point={"group": {"country": "Spain"}})
		self.assertEqual(sorted(r["amount"] for r in behind["rows"]), [1, 7])

	def test_a_period_keeps_its_change(self):
		chart = self.chart(
			metrics=[
				{
					"key": "sales",
					"label": "Sales",
					"doctype": SALE,
					"aggregate": "sum",
					"field": "amount",
					"date_field": "posted",
				},
				{
					"key": "change",
					"label": "Change",
					"doctype": SALE,
					"aggregate": "sum",
					"field": "amount",
					"date_field": "posted",
					"show_as": "change",
				},
			],
			time={"interval": "month", "range": {"from": "2026-10-01", "to": "2026-11-30"}},
		)
		out = breakdown.breakdown(chart, {"time": "2026-11-01", "group": {"country.region": "EU"}}, "country")
		self.assertNotIn("period", [c["name"] for c in out["columns"]])
		# France: 5 in November against 10 in October; Spain: 8 against nothing then
		self.assertEqual(out["rows"], [["Spain", 8, 8], ["France", 5, -5]])

	def test_a_dashboards_filters_and_period_hold(self):
		options = RunOptions(filters=(Filter("kind", "=", "A"),))
		out = breakdown.breakdown(
			self.chart(), {"group": {"country.region": "EU"}}, "country", options=options
		)
		self.assertEqual(out["rows"], [["France", 10], ["Spain", 7]])
		# the same figure the chart shows for the point
		chart = dict(run(self.chart(), options)["rows"])
		self.assertEqual(sum(r[1] for r in out["rows"]), chart["EU"])

	def test_only_what_the_reader_may_read_is_offered_and_opened(self):
		frappe.set_user(READER)
		offered = {c["fieldname"] for c in breakdown.columns(parse(self.chart()))}
		self.assertIn("country", offered)
		self.assertIn("kind", offered)
		self.assertNotIn("note", offered)  # level 1
		self.assertNotIn("amount", offered)  # an amount, not a thing
		self.assertNotIn("country.region", offered)  # grouped by it already
		with self.assertRaises(frappe.PermissionError):
			breakdown.breakdown(self.chart(), {"group": {"country.region": "EU"}}, "note")
		# a reader of Sale alone: nothing of Country is offered, and the chart's own path is refused
		frappe.set_user(NARROW)
		flat = self.chart(group_by=["kind"])
		offered = {c["fieldname"] for c in breakdown.columns(parse(flat))}
		self.assertIn("country", offered)
		self.assertFalse([f for f in offered if f.startswith("country.")])
		with self.assertRaises(frappe.PermissionError):
			breakdown.breakdown(flat, {"group": {"kind": "A"}}, "country.region")

	def test_user_permissions_narrow_the_breakdown(self):
		frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": COUNTRY, "for_value": "Spain"}
		).insert()
		frappe.db.commit()
		frappe.set_user(READER)
		out = breakdown.breakdown(self.chart(), {"group": {"country.region": "EU"}}, "country")
		self.assertEqual(out["rows"], [["Spain", 8]])

	def test_the_makers_next_level_is_saved_with_the_chart(self):
		from frappe.analytics.spec import parse_options

		self.assertEqual(parse_options({"drill_by": "country"}, "Table"), {"drill_by": "country"})
		self.assertEqual(
			parse_options({"drill_by": "customer.territory"}, "Bar")["drill_by"], "customer.territory"
		)
		with self.assertRaises(frappe.ValidationError):
			parse_options({"drill_by": "no such; thing"}, "Bar")
