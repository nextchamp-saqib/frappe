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
						for interval in INTERVALS:
							with self.subTest(period=period, interval=interval):
								result = run(self.spec({"range": period, "interval": interval}))
								rows, covers = result["rows"], result["covers"]
								# the buckets may start at their first period's start (ticket 221): a
								# number over the days they say they cover is their sum
								days = {"from": covers["from"], "to": covers["to"]}
								[number] = run(self.spec({"range": days}))["rows"]
								self.assertEqual([sum(r[1] for r in rows), sum(r[2] for r in rows)], number)

	def test_a_rolling_range_by_period_reads_whole_periods(self):
		"""Ticket 221: "last 3 months" by month reads three whole months and the running one; a
		Number with no periods keeps the rolling days; a range shorter than one period keeps its
		first day and says the period is cut."""
		last_3 = {"last": 3, "unit": "month"}
		with self.freeze_time(TODAY):
			result = run(self.spec({"range": last_3, "interval": "month"}))
			self.assertEqual(result["rows"][0][0], "2026-08-01")
			self.assertEqual(result["covers"]["from"], "2026-08-01")
			self.assertNotIn("first", result.get("partial") or {})
			self.assertEqual(run(self.spec({"range": last_3}))["covers"]["from"], "2026-08-18")
			by_week = run(self.spec({"range": last_3, "interval": "week"}))
			self.assertEqual(by_week["covers"]["from"], by_week["rows"][0][0])
			short = run(self.spec({"range": {"last": 7, "unit": "day"}, "interval": "month"}))
			self.assertEqual(short["covers"]["from"], "2026-11-11")
			self.assertEqual(short["partial"]["last"]["from"], "2026-11-11")

	def test_a_bucket_the_period_cuts_is_partial(self):
		with self.freeze_time(TODAY):
			result = run(self.spec({"range": {"from": "2026-10-19", "to": TODAY}, "interval": "month"}))
		# a range of days that starts on 19 Oct: October's bucket holds 19 to 31 Oct only
		self.assertEqual(result["rows"][0][0], "2026-10-01")
		self.assertEqual(result["partial"]["first"], {"period": "2026-10-01", "from": "2026-10-19"})
		self.assertEqual(result["partial"]["last"]["period"], "2026-11-01")
