# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The engine on the edges of the calendar: the first and the last day of a month, a quarter, a
fiscal year and a calendar year, a week's first and last day, and a leap day. Each test names its
day and freezes the clock on it. The DocType holds a record of 1 on every day up to that day, so
every number is a count of days, worked out here from the calendar alone: the range's days, each
bucket's days, the bucket a range cuts, and the same days of the period before."""

import datetime

from dateutil.relativedelta import relativedelta

import frappe
from frappe.analytics.engine import RunOptions, run
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate

DOCTYPE = "APE Entry"
FIRST = datetime.date(2024, 1, 1)
INTERVALS = ("day", "week", "month", "quarter", "year")
DAY = datetime.timedelta(days=1)


def fiscal_year(day, filters):
	"""The suite's `analytics_fiscal_year`: April to March."""
	day = getdate(day)
	start = datetime.date(day.year if day.month >= 4 else day.year - 1, 4, 1)
	return start, datetime.date(start.year + 1, 3, 31)


def start_of(unit: str, day: datetime.date) -> datetime.date:
	if unit == "day":
		return day
	if unit == "week":
		# the suite's weeks start on Monday
		return day - datetime.timedelta(days=day.weekday())
	if unit == "month":
		return day.replace(day=1)
	if unit == "quarter":
		return datetime.date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)
	if unit == "fiscal_year":
		return fiscal_year(day, ())[0]
	return datetime.date(day.year, 1, 1)


def end_of(unit: str, day: datetime.date) -> datetime.date:
	if unit == "fiscal_year":
		return fiscal_year(day, ())[1]
	step = {"day": relativedelta(days=1), "week": relativedelta(weeks=1), "month": relativedelta(months=1)}
	step |= {"quarter": relativedelta(months=3), "year": relativedelta(years=1)}
	return start_of(unit, day) + step[unit] - DAY


def ranges(today: datetime.date) -> dict:
	"""Each range a reader picks, and the first and last day it covers on `today`."""
	before = {u: start_of(u, start_of(u, today) - DAY) for u in ("month", "quarter", "year", "fiscal_year")}
	return {
		"this month": (
			{"calendar": "current", "unit": "month"},
			start_of("month", today),
			end_of("month", today),
		),
		"this month to date": (
			{"last": 1, "unit": "month", "periods": "to_date"},
			start_of("month", today),
			today,
		),
		"this quarter": (
			{"calendar": "current", "unit": "quarter"},
			start_of("quarter", today),
			end_of("quarter", today),
		),
		"this year": (
			{"calendar": "current", "unit": "year"},
			start_of("year", today),
			end_of("year", today),
		),
		"this fiscal year": (
			{"calendar": "current", "unit": "fiscal_year"},
			*fiscal_year(today, ()),
		),
		"last month": (
			{"calendar": "previous", "unit": "month"},
			before["month"],
			end_of("month", before["month"]),
		),
		"last quarter": (
			{"calendar": "previous", "unit": "quarter"},
			before["quarter"],
			end_of("quarter", before["quarter"]),
		),
		"last year": (
			{"calendar": "previous", "unit": "year"},
			before["year"],
			end_of("year", before["year"]),
		),
		"last fiscal year": (
			{"calendar": "previous", "unit": "fiscal_year"},
			*fiscal_year(before["fiscal_year"], ()),
		),
		# a rolling range is today and the span before it, as Desk's timespan
		"last 7 days": ({"last": 7, "unit": "day"}, today - relativedelta(days=7), today),
		"last 4 weeks": ({"last": 4, "unit": "week"}, today - relativedelta(weeks=4), today),
		"last 3 months": ({"last": 3, "unit": "month"}, today - relativedelta(months=3), today),
		"last 3 months to date": (
			{"last": 3, "unit": "month", "periods": "to_date"},
			start_of("month", today - relativedelta(months=2)),
			today,
		),
		"last 2 quarters": ({"last": 2, "unit": "quarter"}, today - relativedelta(months=6), today),
		# the last N whole periods, without the running one (R513)
		**{
			f"last {n} full {unit}s": (
				{"last": n, "unit": unit, "periods": "complete"},
				start_of(unit, start_of(unit, today) - back),
				start_of(unit, today) - DAY,
			)
			for n, unit, back in (
				(2, "week", relativedelta(weeks=2)),
				(3, "month", relativedelta(months=3)),
				(12, "month", relativedelta(months=12)),
				(2, "quarter", relativedelta(months=6)),
				(1, "year", relativedelta(years=1)),
			)
		},
		# a metric's tile on home: twelve months by month
		"last year to date": ({"last": 1, "unit": "year"}, today - relativedelta(years=1), today),
	}


# the fewest days a period of each interval holds
SHORTEST = {"day": 1, "week": 7, "month": 28, "quarter": 89, "year": 365}


def whole_start(period: dict, interval: str, start: datetime.date, today: datetime.date) -> datetime.date:
	"""A rolling range read by periods at least as long as its interval's shortest period starts at
	its first period's start (ticket 221): no bucket holds only some of its days."""
	if "last" not in period or (today - start).days < SHORTEST[interval]:
		return start
	return start_of(interval, start)


def days(start, end) -> int:
	return (end - start).days + 1


class TestPeriodEdges(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(
			cls.change_settings(
				"System Settings", enable_analytics=1, first_day_of_the_week="Monday", commit=True
			)
		)
		cls.enterClassContext(
			cls.patch_hooks(
				{"analytics_fiscal_year": ["frappe.analytics.tests.test_period_edges.fiscal_year"]}
			)
		)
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
		"""A record of 1 on every day from FIRST to `today`, and none after it."""
		frappe.db.delete(DOCTYPE)
		now = frappe.utils.now()
		rows = []
		day = FIRST
		while day <= today:
			rows.append((f"ape-{day}", 1, day, now, now, "Administrator", "Administrator"))
			day += DAY
		frappe.db.bulk_insert(
			DOCTYPE, ["name", "amount", "posting_date", "creation", "modified", "owner", "modified_by"], rows
		)

	def run_on(self, time: dict) -> dict:
		metric = {"key": "total", "label": "Total", "doctype": DOCTYPE, "aggregate": "sum", "field": "amount"}
		spec = {"version": 1, "metrics": [{**metric, "date_field": "posting_date"}], "time": time}
		return run(spec, RunOptions(compare_to_date=True))

	def check_day(self, today: str):
		today = getdate(today)
		self.records_up_to(today)
		with self.freeze_time(datetime.datetime.combine(today, datetime.time(10))):
			for name, (period, start, end) in ranges(today).items():
				last = min(end, today)
				with self.subTest(today=str(today), range=name):
					result = self.run_on({"range": period})
					self.assertEqual(result["rows"], [[days(start, last)]])
					self.assertEqual(
						(result["covers"]["from"], result["covers"]["to"]), (str(start), str(last))
					)
				for interval in INTERVALS:
					with self.subTest(today=str(today), range=name, interval=interval):
						self.check_buckets(
							self.run_on({"range": period, "interval": interval}),
							interval,
							whole_start(period, interval, start, today),
							last,
						)

	def check_buckets(self, result, interval, start, last):
		"""Every bucket from the range's first day to its last (or today), each with its own days in
		the range; the bucket the range starts inside, and the one it ends inside, partial; and the
		last one's same days of the period before, as many days as it holds."""
		buckets = []
		at = start_of(interval, start)
		while at <= last:
			buckets.append([str(at), days(max(at, start), min(end_of(interval, at), last))])
			at = end_of(interval, at) + DAY
		self.assertEqual(result["rows"], buckets)

		partial = {}
		if last < end_of(interval, last):
			partial["last"] = {
				"period": str(start_of(interval, last)),
				"from": str(max(start_of(interval, last), start)),
				"to": str(last),
			}
			before = start_of(interval, start_of(interval, last) - DAY)
			partial["last"]["previous"] = {
				"from": str(before),
				# as many days as this period has had, in a period before that can hold them
				"to": str(min(before + (last - start_of(interval, last)), end_of(interval, before))),
				"values": {
					"total": min(days(start_of(interval, last), last), days(before, end_of(interval, before)))
				},
			}
		if start_of(interval, start) < start:
			partial["first"] = {"period": str(start_of(interval, start)), "from": str(start)}
		self.assertEqual(result.get("partial"), partial or None)

	def test_the_first_of_a_month(self):
		self.check_day("2026-12-01")

	def test_the_fifteenth_of_a_month(self):
		self.check_day("2026-12-15")

	def test_the_last_of_a_month_on_a_monday(self):
		self.check_day("2026-11-30")

	def test_the_first_of_a_quarter(self):
		self.check_day("2026-10-01")

	def test_the_last_of_a_quarter_and_of_a_year(self):
		self.check_day("2026-12-31")

	def test_the_first_of_a_year(self):
		self.check_day("2027-01-01")

	def test_the_first_of_a_fiscal_year(self):
		self.check_day("2026-04-01")

	def test_the_last_of_a_fiscal_year(self):
		self.check_day("2027-03-31")

	def test_the_first_of_a_week(self):
		self.check_day("2026-12-07")

	def test_the_last_of_a_week(self):
		self.check_day("2026-12-06")

	def test_a_leap_day(self):
		self.check_day("2028-02-29")

	def test_the_day_after_a_leap_day(self):
		self.check_day("2028-03-01")
