# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A balance (`over_time: to_date`) and a value a year before (`offset`, `compare`), as
`mvp/growth-design.md` topic 1 reads them: each balance checked against plain SQL, each case of
the year before by its rows."""

import datetime
import json

import frappe
from frappe.analytics import api, rows
from frappe.analytics.engine import RunOptions, run
from frappe.analytics.periods import period_after, period_before
from frappe.analytics.spec import CalendarRange, DateRange, SpecError, dump, parse
from frappe.analytics.tests import metric_doc
from frappe.analytics.tests.test_dataset import delete_datasets
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate

COMPANY, ENTRY = "BL Company", "BL Entry"
ROLE = "BL Reader"
READER = "bl-reader@example.com"  # Desk User and ROLE; a User Permission on BL A in one test
METRIC = "BL Stock"
DATASET = "BL Entries"
TABLE = "_test_bl_entries"
# posting date, item, company, quantity, amount, currency
ENTRIES = [
	("2023-02-28", "i1", "BL A", 5, 50, "INR"),
	("2024-01-10", "i1", "BL A", 10, 100, "INR"),
	("2024-01-20", "i2", "BL B", 4, 40, "USD"),
	("2024-02-28", "i1", "BL A", -3, -30, "INR"),
	("2024-02-29", "i1", "BL A", 7, 70, "INR"),
	("2024-03-15", "i2", "BL B", 6, 60, "USD"),
	("2024-05-05", "i1", "BL A", -2, -20, "INR"),
	("2025-01-10", "i1", "BL A", 1, 10, "INR"),
	("2025-02-28", "i1", "BL A", 2, 20, "INR"),
	("2025-03-01", "i2", "BL B", 3, 30, "USD"),
]
# a row dated after today: a balance at today leaves it out
FUTURE = (str(add_days(getdate(), 400)), "i1", "BL A", 100, 1000, "INR")
MONTHS_2024 = {"from": "2024-02-01", "to": "2024-05-31"}


def _doctype(name, fields):
	if frappe.db.exists("DocType", name):
		frappe.delete_doc("DocType", name, force=True)
	frappe.db.sql_ddl(f"drop table if exists `tab{name}`")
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
		}
	).insert()


def stock(**metric) -> dict:
	return {
		"key": "qty",
		"label": "Stock",
		"doctype": ENTRY,
		"aggregate": "sum",
		"field": "qty",
		"date_field": "posting_date",
		"over_time": "to_date",
		**metric,
	}


def flow(**metric) -> dict:
	return {k: v for k, v in stock(**metric).items() if k != "over_time" or "over_time" in metric}


def spec(*metrics, interval="month", range=MONTHS_2024, **kw) -> dict:
	time = {}
	if interval:
		time["interval"] = interval
	if range:
		time["range"] = range
	return {"version": 2, "metrics": list(metrics), **({"time": time} if time else {}), **kw}


def values(result) -> dict:
	"""{(period, group, ...): value} of a result's last value."""
	dims = [i for i, c in enumerate(result["columns"]) if c["kind"] != "metric"]
	return {tuple(r[i] for i in dims): r[-1] for r in result["rows"]}


def sql_balance(end, where="", values=()) -> float:
	"""Plain SQL: every row up to `end`, as a balance means it."""
	total = frappe.db.sql(
		f"select sum(qty) from `tab{ENTRY}` where posting_date <= %s {where}", (str(end), *values)
	)[0][0]
	return float(total or 0)


def month_ends(start: str, end: str) -> list[tuple[str, datetime.date]]:
	"""Each month of the range as its key and its last day."""
	out, day = [], getdate(start).replace(day=1)
	while day <= getdate(end):
		following = (day.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
		out.append((str(day), following - datetime.timedelta(days=1)))
		day = following
	return out


class TestBalances(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		if not frappe.db.exists("Role", ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert()
		if not frappe.db.exists("User", READER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": READER,
					"first_name": "bl-reader",
					"send_welcome_email": 0,
					"roles": [{"role": "Desk User"}, {"role": ROLE}],
				}
			).insert()
		_doctype(COMPANY, [{"fieldname": "region", "fieldtype": "Data", "label": "Region"}])
		_doctype(
			ENTRY,
			[
				{"fieldname": "item", "fieldtype": "Data", "label": "Item"},
				{"fieldname": "company", "fieldtype": "Link", "options": COMPANY, "label": "Company"},
				{"fieldname": "qty", "fieldtype": "Float", "label": "Qty"},
				{"fieldname": "amount", "fieldtype": "Currency", "options": "currency", "label": "Amount"},
				{"fieldname": "currency", "fieldtype": "Link", "options": "Currency", "label": "Currency"},
				{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
			],
		)
		for name in ("BL A", "BL B"):
			frappe.get_doc({"doctype": COMPANY, "region": name}).insert().rename(name, force=True)
		for posting_date, item, company, qty, amount, currency in (*ENTRIES, FUTURE):
			frappe.get_doc(
				{
					"doctype": ENTRY,
					"posting_date": posting_date,
					"item": item,
					"company": company,
					"qty": qty,
					"amount": amount,
					"currency": currency,
				}
			).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.delete_doc("Metric", METRIC, force=True, ignore_missing=True)
		for name in frappe.get_all("User Permission", {"user": READER}, pluck="name"):
			frappe.delete_doc("User Permission", name, ignore_permissions=True)
		delete_datasets("BL ")
		frappe.db.sql_ddl(f"drop table if exists {TABLE}")
		for dt in (ENTRY, COMPANY):
			frappe.delete_doc("DocType", dt, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")

	# how a balance reads (the page's "How each reads")

	def test_each_month_is_every_row_up_to_its_end_as_plain_sql_reads_it(self):
		got = values(run(spec(stock())))
		self.assertEqual(
			got, {(month,): sql_balance(end) for month, end in month_ends("2024-02-01", "2024-05-31")}
		)
		# the rows before the range are its opening: 5 + 10 + 4
		self.assertEqual(got[("2024-02-01",)], 19 + 4)

	def test_a_month_with_no_rows_carries_the_one_before(self):
		got = values(run(spec(stock())))
		self.assertEqual(got[("2024-04-01",)], got[("2024-03-01",)])
		self.assertEqual(got[("2024-03-01",)], 29)

	def test_grouped_by_a_field_each_group_is_its_own_balance(self):
		got = values(run(spec(stock(), group_by=["item"])))
		for month, end in month_ends("2024-02-01", "2024-05-31"):
			for item in ("i1", "i2"):
				self.assertEqual(
					got[(month, item)], sql_balance(end, "and item = %s", (item,)), (month, item)
				)
		self.assertEqual(got[("2024-04-01", "i2")], 10)

	def test_a_count_to_date_counts_every_row_up_to_each_end(self):
		got = values(run(spec(stock(key="n", label="Entries", aggregate="count", field=None))))
		for month, end in month_ends("2024-02-01", "2024-05-31"):
			count = frappe.db.count(ENTRY, {"posting_date": ["<=", end]})
			self.assertEqual(got[(month,)], count)
			self.assertIsInstance(got[(month,)], int)

	def test_a_number_reads_it_at_the_ranges_end_or_today(self):
		at_end = run(spec(stock(), interval=None, range={"from": "2024-01-01", "to": "2024-02-29"}))
		self.assertEqual(at_end["rows"], [[sql_balance("2024-02-29")]])
		# no range: today, so a row dated ahead is not in it yet
		today = run(spec(stock(), interval=None, range=None))
		self.assertEqual(today["rows"], [[sql_balance(getdate())]])
		self.assertEqual(today["rows"][0][0], sum(e[3] for e in ENTRIES))

	def test_a_dashboards_period_says_which_periods_show_and_reads_the_rows_before(self):
		result = run(spec(stock()), RunOptions(time_range=DateRange("2025-01-01", "2025-03-31")))
		got = values(result)
		self.assertEqual(sorted(got), [("2025-01-01",), ("2025-02-01",), ("2025-03-01",)])
		self.assertEqual(got, {(m,): sql_balance(end) for m, end in month_ends("2025-01-01", "2025-03-31")})

	def test_a_number_card_reads_its_period_to_date_against_the_same_days_before(self):
		options = RunOptions(time_range=CalendarRange("current", "month"), compare_to_date=True, number=True)
		with self.freeze_time("2024-03-20"):
			result = run(spec(stock(), range=None), options)
		self.assertEqual(result["rows"], [["2024-03-01", sql_balance("2024-03-20")]])
		previous = result["partial"]["last"]["previous"]
		self.assertEqual((previous["from"], previous["to"]), ("2024-02-01", "2024-02-20"))
		self.assertEqual(previous["values"], {"qty": sql_balance("2024-02-20")})

	def test_change_and_share_read_the_balance(self):
		got = values(run(spec(stock(show_as="change"))))
		# a balance's change is the month's own rows
		self.assertEqual(got[("2024-03-01",)], 6)
		self.assertEqual(got[("2024-04-01",)], 0)
		# the range's first month against January's end, which the range leaves out (R511)
		self.assertEqual(got[("2024-02-01",)], 4)
		share = values(run(spec(stock(show_as="share_of_total"), group_by=["item"])))
		self.assertAlmostEqual(share[("2024-03-01", "i2")], 10 * 100 / 29)

	def test_a_balances_column_says_it_and_does_not_add_up_over_periods(self):
		column = run(spec(stock()))["columns"][-1]
		self.assertEqual(
			(column["over_time"], column["aggregate"], column["total"]), ("to_date", None, "last")
		)
		# with no period, the groups of one moment add up
		column = run(spec(stock(), interval=None, group_by=["item"]))["columns"][-1]
		self.assertEqual((column["over_time"], column["aggregate"]), ("to_date", "sum"))
		public = api.query(spec(stock()))
		self.assertEqual(public["columns"][-1]["over_time"], "to_date")

	def test_the_rows_behind_a_point_are_the_ones_dated_in_its_period(self):
		out = rows.rows(parse(spec(stock())), {"time": "2024-03-01"}, "qty")
		self.assertEqual(len(out["rows"]), 1)

	def test_a_saved_metric_is_a_balance_wherever_it_is_used(self):
		frappe.delete_doc("Metric", METRIC, force=True, ignore_missing=True)
		body = {k: v for k, v in stock().items() if k not in ("key", "label")}
		doc = frappe.get_doc(metric_doc(METRIC, body)).insert()
		stored = json.loads(doc.spec)
		self.assertEqual((stored["over_time"], stored["version"]), ("to_date", 2))
		got = values(run(spec({"metric": METRIC})))
		self.assertEqual(got, values(run(spec(stock()))))
		with self.assertRaises(frappe.ValidationError) as caught:
			run(spec({"metric": METRIC, "show_as": "running_total"}))
		self.assertIn(
			"is read at each period's end: it already counts everything before", str(caught.exception)
		)
		frappe.clear_last_message()

	def test_a_balance_over_a_dataset_reads_as_over_a_doctype(self):
		frappe.db.sql_ddl(f"drop table if exists {TABLE}")
		frappe.db.sql_ddl(f"create table {TABLE} (posting_date date, item varchar(20), qty decimal(18,2))")
		for e in ENTRIES:
			frappe.db.sql(f"insert into {TABLE} values (%s, %s, %s)", (e[0], e[1], e[3]))
		frappe.db.commit()
		delete_datasets("BL ")
		frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": DATASET,
				"query": f"select posting_date, item, qty from {TABLE}",
				"columns": [
					{"fieldname": "posting_date", "label": "Posting Date", "fieldtype": "Date"},
					{"fieldname": "item", "label": "Item", "fieldtype": "Data"},
					{"fieldname": "qty", "label": "Qty", "fieldtype": "Float"},
				],
				"roles": [{"role": ROLE}],
			}
		).insert()
		frappe.db.commit()
		metric = {k: v for k, v in stock().items() if k != "doctype"}
		got = values(run(spec({**metric, "dataset": DATASET}, group_by=["item"])))
		self.assertEqual(got, values(run(spec(stock(), group_by=["item"]))))

	def test_too_many_periods_to_fill_still_give_each_groups_balance(self):
		from unittest.mock import patch

		# an item whose rows are all before the range still has its balance, at the last period read
		with patch("frappe.analytics.periods.MAX_FILLED_ROWS", 1):
			result = run(spec(stock(), group_by=["item"], range={"from": "2025-02-01", "to": "2025-02-28"}))
		got = values(result)
		self.assertEqual(got[("2025-02-01", "i1")], sql_balance("2025-02-28", "and item = %s", ("i1",)))
		self.assertEqual(got[("2025-02-01", "i2")], sql_balance("2025-02-28", "and item = %s", ("i2",)))

	def test_a_tables_total_leaves_out_a_value_of_the_period_before(self):
		result = api.query(spec(flow(), flow(key="prev", label="Prev", offset="previous")), totals=1)
		self.assertIn("qty", result["totals"])
		self.assertNotIn("prev", result["totals"])

	# what a balance refuses, in the page's words

	def test_what_a_balance_refuses(self):
		refused = {
			"a filter on its own date": (
				stock(filters=[["posting_date", ">=", "2024-01-01"]]),
				"A number read at each period's end counts every row up to it, so its date is not filtered: pick the period instead",
			),
			"a running total": (
				stock(show_as="running_total"),
				"is read at each period's end: it already counts everything before",
			),
			"an average": (stock(aggregate="avg"), "so it is a sum or a count"),
			"no date": (stock(date_field=None), "give it the date its rows are read up to"),
			"each record's last row": (stock(over_time="last"), "is not read yet"),
			"per": (stock(per=["item"]), "is not read yet"),
			"latest_by": (stock(latest_by="posting_date"), "is not read yet"),
		}
		for case, (metric, words) in refused.items():
			with self.subTest(case), self.assertRaises(SpecError) as caught:
				parse(spec({k: v for k, v in metric.items() if v is not None}))
			self.assertIn(words, str(caught.exception))
			frappe.clear_last_message()

	def test_the_querys_filter_on_its_date_is_refused_and_a_dashboards_is_skipped(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			run(spec(stock(), filters=[["posting_date", ">=", "2024-01-01"]]))
		self.assertIn("pick the period instead", str(caught.exception))
		frappe.clear_last_message()
		from frappe.analytics.spec import Filter

		result = run(spec(stock()), RunOptions(filters=(Filter("posting_date", ">=", "2024-03-01"),)))
		self.assertIn("balance", [s.get("reason") for s in result["skipped_filters"]])
		self.assertEqual(values(result), values(run(spec(stock()))))

	# currencies and permissions

	def test_a_balance_of_two_currencies_is_refused_or_read_apart_as_a_sum_is(self):
		amount = stock(key="amount", label="Amount", field="amount")
		self.assertTrue(run(spec(amount))["refused"])
		self.assertTrue(run(spec(flow(key="amount", label="Amount", field="amount")))["refused"])
		apart = values(run(spec(amount, group_by=["currency"])))
		self.assertEqual(apart[("2024-03-01", "USD")], 100)
		self.assertEqual(apart[("2024-03-01", "INR")], 190)

	def test_a_restricted_readers_balance_counts_only_their_rows(self):
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": READER,
				"allow": COMPANY,
				"for_value": "BL A",
				"apply_to_all_doctypes": 1,
			}
		).insert(ignore_permissions=True)
		try:
			frappe.set_user(READER)
			got = values(run(spec(stock())))
			for month, end in month_ends("2024-02-01", "2024-05-31"):
				self.assertEqual(got[(month,)], sql_balance(end, "and company = %s", ("BL A",)))
			self.assertEqual(got[("2024-02-01",)], 19)
		finally:
			frappe.set_user("Administrator")
			for name in frappe.get_all("User Permission", {"user": READER}, pluck="name"):
				frappe.delete_doc("User Permission", name, ignore_permissions=True)

	# the spec

	def test_the_keys_round_trip_and_an_old_spec_is_unchanged(self):
		new = spec(stock(), flow(key="ly", label="LY", offset="year"))
		self.assertEqual(dump(parse(new)), {**new, "metrics": [{**m} for m in new["metrics"]]})
		old = {
			"version": 1,
			"metrics": [{k: v for k, v in flow().items()}],
			"time": {"interval": "month", "range": MONTHS_2024},
		}
		self.assertEqual(dump(parse(old)), old)
		# the same rows as before this version: each month's own
		got = values(run(old))
		self.assertEqual(got[("2024-03-01",)], 6)
		self.assertEqual(got[("2024-04-01",)], 0)


class TestAYearBefore(IntegrationTestCase):
	"""Reads TestBalances' rows: made here again, so each class runs alone."""

	setUpClass = TestBalances.setUpClass
	tearDownClass = TestBalances.tearDownClass

	def setUp(self):
		frappe.set_user("Administrator")

	def test_a_value_a_year_before_is_matched_by_period(self):
		got = run(
			spec(
				flow(),
				flow(key="ly", label="LY", offset="year"),
				range={"from": "2025-01-01", "to": "2025-03-31"},
			)
		)
		by = {r[0]: r[1:] for r in got["rows"]}
		# January 2024 was 10 + 4, February 2024 -3 + 7 (29 Feb in it), March 2024 6
		self.assertEqual(by, {"2025-01-01": [1, 14], "2025-02-01": [2, 4], "2025-03-01": [3, 6]})
		self.assertEqual(got["columns"][-1]["offset"], "year")

	def test_a_balance_a_year_before_is_the_balance_then(self):
		got = values(
			run(
				spec(
					stock(key="ly", label="LY", offset="year"),
					range={"from": "2025-01-01", "to": "2025-03-31"},
				)
			)
		)
		self.assertEqual(
			got,
			{
				("2025-01-01",): sql_balance("2024-01-31"),
				("2025-02-01",): sql_balance("2024-02-29"),
				("2025-03-01",): sql_balance("2024-03-31"),
			},
		)

	def test_matched_by_groups(self):
		got = values(
			run(
				spec(
					flow(key="ly", label="LY", offset="year"),
					group_by=["item"],
					range={"from": "2025-01-01", "to": "2025-03-31"},
				)
			)
		)
		self.assertEqual(got[("2025-01-01", "i1")], 10)
		self.assertEqual(got[("2025-01-01", "i2")], 4)

	def test_before_the_first_row_is_no_value_not_zero(self):
		got = values(
			run(
				spec(
					flow(key="ly", label="LY", offset="year"),
					range={"from": "2024-01-01", "to": "2024-03-31"},
				)
			)
		)
		# January 2023 is before the first row (28 Feb 2023); March 2023 had none after it
		self.assertEqual(got, {("2024-01-01",): None, ("2024-02-01",): 5, ("2024-03-01",): 0})

	def test_29_february_a_year_before_is_28_february(self):
		got = values(
			run(
				spec(
					flow(key="ly", label="LY", offset="year"),
					interval="day",
					range={"from": "2024-02-28", "to": "2024-02-29"},
				)
			)
		)
		self.assertEqual(got, {("2024-02-28",): 5, ("2024-02-29",): 5})
		got = values(
			run(
				spec(
					flow(key="ly", label="LY", offset="year"),
					interval="day",
					range={"from": "2025-02-28", "to": "2025-03-01"},
				)
			)
		)
		# 28 Feb 2025 reads 28 Feb 2024, not the 29th
		self.assertEqual(got, {("2025-02-28",): -3, ("2025-03-01",): 0})

	def test_week_53_has_no_week_a_year_before(self):
		self.assertIsNone(period_before("year", "week", "2026-12-31"))
		self.assertEqual(period_before("year", "week", "2026-03-02"), "2025-03-03")
		self.assertIsNone(period_after("year", "week", "2026-01-01"))
		self.assertEqual(period_after("year", "day", "2023-02-28"), "2024-02-28")
		self.assertIsNone(period_after("year", "day", "2024-02-29"))

	def test_a_period_still_running_reads_the_same_days_a_year_before(self):
		ly = flow(key="ly", label="LY", offset="year")
		with self.freeze_time("2025-03-14"):
			self.assertEqual(
				values(run(spec(ly, range={"calendar": "current", "unit": "month"}))), {("2025-03-01",): 0}
			)
		with self.freeze_time("2025-03-15"):
			self.assertEqual(
				values(run(spec(ly, range={"calendar": "current", "unit": "month"}))), {("2025-03-01",): 6}
			)

	def test_the_period_before(self):
		got = values(run(spec(flow(key="prev", label="Prev", offset="previous"))))
		self.assertEqual(
			got, {("2024-02-01",): 14, ("2024-03-01",): 4, ("2024-04-01",): 6, ("2024-05-01",): 0}
		)
		with self.assertRaises(SpecError):
			parse(spec(flow(offset="previous"), interval=None))
		frappe.clear_last_message()

	def test_a_change_against_a_year_before(self):
		march = {"from": "2025-01-01", "to": "2025-03-31"}
		change = values(run(spec(flow(show_as="change", compare="year"), range=march)))
		self.assertEqual(change, {("2025-01-01",): 1 - 14, ("2025-02-01",): 2 - 4, ("2025-03-01",): 3 - 6})
		percent = values(run(spec(flow(show_as="percent_change", compare="year"), range=march)))
		self.assertAlmostEqual(percent[("2025-01-01",)], (1 - 14) * 100 / 14)
		column = run(spec(flow(show_as="change", compare="year"), range=march))["columns"][-1]
		self.assertEqual(column["compare"], "year")
		with self.assertRaises(SpecError):
			parse(spec(flow(compare="year")))
		frappe.clear_last_message()

	def test_a_number_card_against_a_year_before(self):
		# its period's own: February 2025 (a dashboard's last month), a whole month
		options = RunOptions(
			time_range=CalendarRange("previous", "month"), compare_to_date=True, number=True, compare="year"
		)
		with self.freeze_time("2025-03-10"):
			result = run(spec(flow(), range=None), options)
			public = api.query(
				spec(flow(), range=None),
				time_range={"calendar": "previous", "unit": "month"},
				compare_to_date=1,
				number=1,
				compare="year",
			)
		self.assertEqual(result["rows"], [["2025-02-01", 2]])
		compare = result["compare"]
		# against the whole February a year before, 29 Feb in it
		self.assertEqual(
			(compare["period"], compare["from"], compare["to"], compare["values"]),
			("2025-02-01", "2024-02-01", "2024-02-29", {"qty": 4}),
		)
		self.assertEqual(public["compare"]["values"], {"qty": 4})
		# a range with no interval: the range a year before
		result = run(
			spec(flow(), interval=None, range={"from": "2025-01-01", "to": "2025-03-31"}),
			RunOptions(compare_to_date=True, number=True, compare="year"),
		)
		self.assertEqual(result["compare"]["values"], {"qty": 14 + 4 + 6})

	def test_a_number_card_against_a_year_before_says_a_real_0(self):
		# April 2025 has no row, nor April 2024: rows came before it, so it is 0, not no value
		options = RunOptions(
			time_range=CalendarRange("previous", "month"), compare_to_date=True, number=True, compare="year"
		)
		with self.freeze_time("2025-05-10"):
			result = run(
				spec(flow(key="n", label="Entries", aggregate="count", field=None), range=None), options
			)
		self.assertEqual(result["compare"]["values"], {"n": 0})

	def test_a_value_a_year_before_is_not_shown_as_a_change(self):
		with self.assertRaises(SpecError):
			parse(spec(flow(offset="year", show_as="change", compare="year")))
		frappe.clear_last_message()

	def test_a_formula_of_a_value_and_its_year_before(self):
		growth = {
			"key": "growth",
			"label": "Growth",
			"formula": "{now} - {then}",
			"parts": [flow(key="now", label="Now"), flow(key="then", label="Then", offset="year")],
		}
		got = values(run(spec(growth, range={"from": "2025-01-01", "to": "2025-03-31"})))
		self.assertEqual(got, {("2025-01-01",): 1 - 14, ("2025-02-01",): 2 - 4, ("2025-03-01",): 3 - 6})

	def test_a_metric_stores_no_offset_or_compare(self):
		body = {k: v for k, v in flow(offset="year").items() if k not in ("key", "label")}
		with self.assertRaises(SpecError):
			frappe.get_doc(metric_doc("BL Offset", body)).insert()
		frappe.clear_last_message()

	def test_the_rows_behind_a_year_before_are_that_periods(self):
		s = parse(
			spec(flow(key="ly", label="LY", offset="year"), range={"from": "2025-01-01", "to": "2025-03-31"})
		)
		out = rows.rows(s, {"time": "2025-02-01"}, "ly")
		self.assertEqual(len(out["rows"]), 2)
