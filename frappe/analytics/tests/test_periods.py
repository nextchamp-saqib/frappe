# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A period means the same days whatever the interval: a number over a period equals the sum of
that period's buckets, and a bucket the period cuts is marked partial."""

import frappe
from frappe.analytics.engine import run
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate

DOCTYPE = "APD Entry"
TODAY = "2026-11-18"
# a record every 3 days for three years up to today, each of 10
FIRST = add_days(getdate(TODAY), -3 * 365)
UNITS = ("day", "week", "month", "quarter", "year")
INTERVALS = ("day", "week", "month", "quarter", "year")


class TestPeriods(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		frappe.delete_doc("DocType", DOCTYPE, force=True, ignore_missing=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{DOCTYPE}`")
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": DOCTYPE,
				"module": "Core",
				"custom": 1,
				"autoname": "hash",
				"fields": [
					{"fieldname": "amount", "fieldtype": "Float", "label": "Amount"},
					{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
			}
		).insert()
		day = FIRST
		while day <= getdate(TODAY):
			frappe.get_doc({"doctype": DOCTYPE, "amount": 10, "posting_date": day}).db_insert()
			day = add_days(day, 3)
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.delete_doc("DocType", DOCTYPE, force=True, ignore_missing=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{DOCTYPE}`")
		frappe.db.commit()
		super().tearDownClass()

	def spec(self, time: dict) -> dict:
		metric = {"doctype": DOCTYPE, "date_field": "posting_date"}
		return {
			"version": 1,
			"metrics": [
				{**metric, "key": "total", "label": "Total", "aggregate": "sum", "field": "amount"},
				{**metric, "key": "rows", "label": "Rows", "aggregate": "count"},
			],
			"time": time,
		}

	def test_a_number_over_a_period_is_the_sum_of_its_buckets(self):
		with self.freeze_time(TODAY):
			for unit in UNITS:
				for last in (1, 3):
					for periods in (None, "to_date"):
						period = {"last": last, "unit": unit, **({"periods": periods} if periods else {})}
						[number] = run(self.spec({"range": period}))["rows"]
						for interval in INTERVALS:
							with self.subTest(period=period, interval=interval):
								rows = run(self.spec({"range": period, "interval": interval}))["rows"]
								self.assertEqual([sum(r[1] for r in rows), sum(r[2] for r in rows)], number)

	def test_a_bucket_the_period_cuts_is_partial(self):
		with self.freeze_time(TODAY):
			result = run(self.spec({"range": {"last": 30, "unit": "day"}, "interval": "month"}))
		# 30 days back from 18 Nov is 19 Oct: October's bucket holds 19 to 31 Oct only
		self.assertEqual(result["rows"][0][0], "2026-10-01")
		self.assertEqual(result["partial"]["first"], {"period": "2026-10-01", "from": "2026-10-19"})
		self.assertEqual(result["partial"]["last"]["period"], "2026-11-01")
