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
from frappe.analytics.spec import dump, parse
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

	def test_a_range_of_one_period_has_its_change(self):
		"""R511: a range of one whole period reads the period before it, which the range leaves out,
		so its change is there as a Number's is; the first period of a longer range has its change
		too. A period before the value's first row has none."""

		def months(start, end, *metrics, **more):
			return {
				"metrics": list(metrics),
				"time": {"interval": "month", "range": {"from": start, "to": end}},
				**more,
			}

		change = self.total(key="change", show_as="change")
		pct = self.total(key="pct", show_as="percent_change")
		# November alone: 46 against October's 48
		rows = self.on("2026-12-12", months("2026-11-01", "2026-11-30", self.total(), change, pct))["rows"]
		self.assertEqual([r[:3] for r in rows], [["2026-11-01", 46, -2]])
		self.assertAlmostEqual(rows[0][3], -2 * 100 / 48)
		# by a group, each against its own
		rows = self.on("2026-12-12", months("2026-11-01", "2026-11-30", change, group_by=["kind"]))["rows"]
		self.assertEqual(sorted(rows), [["2026-11-01", "A", -1], ["2026-11-01", "B", -1]])
		# a two-month range: its first month too
		rows = dict(self.on("2026-12-12", months("2026-10-01", "2026-11-30", change))["rows"])
		self.assertEqual(rows, {"2026-10-01": 2, "2026-11-01": -2})
		# the first month with rows has no change: September has none
		rows = dict(self.on("2026-12-12", months("2025-10-01", "2025-10-31", change))["rows"])
		self.assertEqual(rows, {"2025-10-01": None})

	def test_a_value_periods_before_has_its_change_in_a_range_of_one_period(self):
		"""R511, review: a value one period before, shown as a change, in a range of one month: its
		month is October's 48, against September's 46, not against itself."""
		spec = {
			"metrics": [self.total(key="before", offset={"periods": 1}, show_as="change")],
			"time": {"interval": "month", "range": {"from": "2026-11-01", "to": "2026-11-30"}},
		}
		self.assertEqual(self.on("2026-12-12", spec)["rows"], [["2026-11-01", 2]])

	def test_a_group_gone_in_a_range_of_one_period(self):
		"""R511: a group with a value in the period before and none in the range's one period changes
		by all it had."""
		spec = {
			"metrics": [self.total(key="change", show_as="change")],
			"time": {"interval": "week", "range": {"from": "2026-11-16", "to": "2026-11-22"}},
			"group_by": ["kind"],
		}
		self.records_up_to(datetime.date(2026, 12, 12))
		frappe.db.delete(DOCTYPE, {"kind": "B", "posting_date": [">=", "2026-11-16"]})
		with (
			self.change_settings("System Settings", first_day_of_the_week="Monday"),
			self.freeze_time(datetime.datetime(2026, 12, 12, 10)),
		):
			rows = run({"version": 5, **spec})["rows"]
		# the week of 16 November: A 7 against 7; B none against the 15th's 1
		self.assertEqual(sorted(rows), [["2026-11-16", "A", 0], ["2026-11-16", "B", -1]])

	def test_a_week_a_quarter_and_a_year_of_one_period(self):
		"""R511 in each interval: one whole period against the one before it."""

		def one(interval, start, end, today="2027-01-05"):
			spec = {
				"metrics": [self.total(key="change", show_as="change")],
				"time": {"interval": interval, "range": {"from": start, "to": end}},
			}
			return dict(self.on(today, spec)["rows"])

		# a week: 7 of A and 7 of B against the week before, which holds one day of B
		with self.change_settings("System Settings", first_day_of_the_week="Monday"):
			self.assertEqual(one("week", "2026-11-16", "2026-11-22"), {"2026-11-16": 14 - 8})
		# Q3: 92 + 50 against Q2's 91 + 49
		self.assertEqual(one("quarter", "2026-07-01", "2026-09-30"), {"2026-07-01": 2})
		# 2026: 365 + 197 against 2025's rows, which start on 1 October: 92 + 50
		self.assertEqual(one("year", "2026-01-01", "2026-12-31"), {"2026-01-01": 562 - 142})

	def test_the_most_of_text_is_text(self):
		"""The most of a text field is text, as a Stored copy of the result keeps it (R512)."""
		most = {"key": "kind", "label": "Kind", "doctype": DOCTYPE, "aggregate": "max", "field": "kind"}
		result = self.on("2026-12-12", {"metrics": [most]})
		self.assertEqual(result["rows"], [["B"]])
		self.assertEqual(result["columns"][0]["fieldtype"], "Data")

	def test_a_value_at_any_time_makes_no_row_of_its_own(self):
		"""R512: each kind's first day ever beside its months, read at any time, on the rows the
		total makes, with no row for a kind in a month it has none."""
		first = {
			"key": "first",
			"label": "First",
			"doctype": DOCTYPE,
			"aggregate": "min",
			"field": "posting_date",
			"over_time": "ever",
		}
		spec = {
			"metrics": [self.total(), first],
			"time": {"interval": "month", "range": {"from": "2026-11-01", "to": "2026-11-30"}},
			"group_by": ["kind"],
		}
		result = self.on("2026-12-12", spec)
		self.assertEqual(
			sorted([*r[:3], str(r[3])] for r in result["rows"]),
			[["2026-11-01", "A", 30, "2025-10-01"], ["2026-11-01", "B", 16, "2025-10-15"]],
		)
		self.assertEqual(result["columns"][-1]["fieldtype"], "Date")
		# B has no row before the 15th: the first half of a month makes no row for it
		spec["time"]["range"] = {"from": "2026-11-01", "to": "2026-11-14"}
		self.assertEqual([r[1] for r in self.on("2026-12-12", spec)["rows"]], ["A"])
		for wrong in ({"aggregate": "sum", "field": "amount"}, {"show_as": "change"}):
			with self.assertRaisesRegex(frappe.ValidationError, "over_time ever"):
				run({"version": 5, **spec, "metrics": [self.total(), {**first, **wrong}]})
		# a spec that holds it is read from version 5
		self.assertEqual(dump(parse({"version": 5, **spec}))["version"], 5)
