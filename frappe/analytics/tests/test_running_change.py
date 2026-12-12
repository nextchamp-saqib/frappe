# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A change against the period before, in a period still running, is against the same days of the
period before (R491): 12 days of December against the first 12 of November, 30 March against all
of February. A settled period is set against the whole one before, and a level against the
period before's end. The DocType holds a record of 1 on every day, and one of kind B on every day
from the 15th, so every figure is a count of days."""

import datetime

import frappe
from frappe.analytics.engine import RunOptions, run
from frappe.tests import IntegrationTestCase

DOCTYPE = "RCH Entry"
FIRST = datetime.date(2025, 10, 1)
DAY = datetime.timedelta(days=1)


class TestRunningChange(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		cls.drop()
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": DOCTYPE,
				"module": "Core",
				"custom": 1,
				"autoname": "hash",
				"fields": [
					{"fieldname": "amount", "fieldtype": "Int", "label": "Amount"},
					{"fieldname": "kind", "fieldtype": "Select", "label": "Kind", "options": "A\nB"},
					{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
			}
		).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		cls.drop()
		frappe.db.commit()
		super().tearDownClass()

	@staticmethod
	def drop():
		frappe.delete_doc("DocType", DOCTYPE, force=True, ignore_missing=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{DOCTYPE}`")

	def records_up_to(self, today: datetime.date):
		frappe.db.delete(DOCTYPE)
		now = frappe.utils.now()
		rows, day = [], FIRST
		while day <= today:
			rows.append((f"a-{day}", 1, "A", day, now, now, "Administrator", "Administrator"))
			if day.day >= 15:
				rows.append((f"b-{day}", 1, "B", day, now, now, "Administrator", "Administrator"))
			day += DAY
		frappe.db.bulk_insert(
			DOCTYPE,
			["name", "amount", "kind", "posting_date", "creation", "modified", "owner", "modified_by"],
			rows,
		)

	def on(self, today: str, spec: dict, options=None) -> dict:
		today = datetime.date.fromisoformat(today)
		self.records_up_to(today)
		with self.freeze_time(datetime.datetime.combine(today, datetime.time(10))):
			return run({"version": 5, **spec}, options or RunOptions())

	@staticmethod
	def total(**more) -> dict:
		return {
			"key": "total",
			"label": "Total",
			"doctype": DOCTYPE,
			"aggregate": "sum",
			"field": "amount",
			"date_field": "posting_date",
			**more,
		}

	def by_month(self, *metrics, **more) -> dict:
		return {
			"metrics": list(metrics),
			"time": {"interval": "month", "range": {"from": "2026-09-01", "to": "2027-12-31"}},
			**more,
		}

	def test_the_running_month_against_the_same_days_of_the_last(self):
		spec = self.by_month(self.total(), self.total(key="change", show_as="change"))
		result = self.on("2026-12-12", spec)
		rows = {r[0]: r[1:] for r in result["rows"]}
		# Nov is settled: 30 days and 16 of B against October's 31 and 17
		self.assertEqual(rows["2026-11-01"], [46, -2])
		# Dec 1-12 against Nov 1-12, not all of November (12 - 46)
		self.assertEqual(rows["2026-12-01"], [12, 0])
		column = next(c for c in result["columns"] if c["name"] == "change")
		self.assertEqual(
			column["against_days"],
			{
				"period": "2026-12-01",
				"interval": "month",
				"against": "previous",
				"from": "2026-11-01",
				"to": "2026-11-12",
			},
		)
		# a settled month says no days
		settled = self.on("2026-11-30", spec)
		self.assertNotIn("against_days", next(c for c in settled["columns"] if c["name"] == "change"))

	def test_a_shorter_month_before_ends_at_its_own_end(self):
		spec = self.by_month(self.total(key="pct", show_as="percent_change"))
		rows = dict(self.on("2027-03-30", spec)["rows"])
		# 30 days of March (and 16 of B) against all 28 of February (and 14 of B)
		self.assertAlmostEqual(rows["2027-03-01"], (46 - 42) * 100 / 42)

	def test_each_group_against_its_own_same_days(self):
		spec = self.by_month(self.total(key="change", show_as="change"), group_by=["kind"])
		rows = {(r[0], r[1]): r[2] for r in self.on("2026-12-12", spec)["rows"]}
		self.assertEqual(rows[("2026-12-01", "A")], 0)
		# B has no row before the 15th: Dec 1-12's 0 against Nov 1-12's 0, not all of November's 16
		self.assertEqual(rows[("2026-12-01", "B")], 0)
		rows = {(r[0], r[1]): r[2] for r in self.on("2026-12-20", spec)["rows"]}
		# Dec 15-20 is 6 days of B against Nov 15-20's 6
		self.assertEqual(rows[("2026-12-01", "B")], 0)
		self.assertEqual(rows[("2026-12-01", "A")], 0)

	def test_a_year_before_is_read_to_the_same_day(self):
		spec = self.by_month(self.total(key="change", show_as="change", compare="year"))
		result = self.on("2026-12-12", spec)
		self.assertEqual(dict(result["rows"])["2026-12-01"], 0)
		column = next(c for c in result["columns"] if c["name"] == "change")
		self.assertEqual(
			column["against_days"],
			{
				"period": "2026-12-01",
				"interval": "month",
				"against": "year",
				"from": "2025-12-01",
				"to": "2025-12-12",
			},
		)

	def test_a_formula_reads_its_parts_over_the_same_days(self):
		spec = self.by_month(
			self.total(),
			{"key": "twice", "formula": "{total} * 2", "show_as": "change"},
		)
		rows = {r[0]: r[2] for r in self.on("2026-12-12", spec)["rows"]}
		self.assertEqual(rows["2026-12-01"], 0)
		self.assertEqual(rows["2026-11-01"], -4)

	def test_a_level_is_against_the_period_befores_end(self):
		spec = self.by_month(self.total(key="level", show_as="change", over_time="to_date"))
		result = self.on("2026-12-12", spec)
		# every row up to 12 Dec against every row up to 30 Nov: the 12 days since, and B's
		self.assertEqual(dict(result["rows"])["2026-12-01"], 12)
		self.assertNotIn("against_days", next(c for c in result["columns"] if c["name"] == "level"))

	def test_a_settled_month_opened_by_a_column_says_no_days(self):
		from frappe.analytics import breakdown

		spec = self.by_month(self.total(), self.total(key="change", show_as="change"))
		self.records_up_to(datetime.date(2026, 12, 12))
		with self.freeze_time(datetime.datetime(2026, 12, 12, 10)):
			nov = breakdown.breakdown({"version": 5, **spec}, {"time": "2026-11-01"}, "kind")
			dec = breakdown.breakdown({"version": 5, **spec}, {"time": "2026-12-01"}, "kind")
		change = lambda out: next(c for c in out["columns"] if c["name"] == "change")  # noqa: E731
		self.assertNotIn("against_days", change(nov))
		self.assertEqual(change(dec)["against_days"]["to"], "2026-11-12")
		# November's B against all of October's B; December's A against Nov 1-12's A
		self.assertEqual(dict((r[0], r[2]) for r in nov["rows"])["B"], -1)
		self.assertEqual(dict((r[0], r[2]) for r in dec["rows"])["A"], 0)

	def test_a_number_card_is_unchanged(self):
		spec = {"metrics": [self.total()], "time": {"interval": "month"}}
		result = self.on("2026-12-12", spec, RunOptions(compare_to_date=True))
		previous = result["partial"]["last"]["previous"]
		self.assertEqual((previous["from"], previous["to"]), ("2026-11-01", "2026-11-12"))
		self.assertEqual(previous["values"], {"total": 12})
