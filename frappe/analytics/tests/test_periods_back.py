# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""N periods back (`offset` and `compare` as `{"periods": N}`) and a power in a formula (`^`), as
`mvp/central-site-design.md` part 4 reads them. The DocType holds one row on the 10th of each month
of 2024 whose quantity is the month's number, so every value is worked out from the calendar."""

import json
import math

import frappe
from frappe.analytics import api
from frappe.analytics.engine import RunOptions, run
from frappe.analytics.periods import moment_before, period_after, period_before
from frappe.analytics.spec import CalendarRange, SpecError, dump, dump_options, parse, parse_options
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate

ENTRY = "PB Entry"
YEAR = {"from": "2024-01-01", "to": "2024-12-31"}


def flow(**metric) -> dict:
	return {
		"key": "qty",
		"label": "Qty",
		"doctype": ENTRY,
		"aggregate": "sum",
		"field": "qty",
		"date_field": "posting_date",
		**metric,
	}


def spec(*metrics, interval="month", range=YEAR) -> dict:
	time = {"interval": interval} if interval else {}
	if range:
		time["range"] = range
	return {"version": 2, "metrics": list(metrics), **({"time": time} if time else {})}


def values(result, at=-1) -> dict:
	return {r[0]: r[at] for r in result["rows"]}


class TestPeriodsBack(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		if frappe.db.exists("DocType", ENTRY):
			frappe.delete_doc("DocType", ENTRY, force=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{ENTRY}`")
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": ENTRY,
				"module": "Core",
				"custom": 1,
				"autoname": "hash",
				"fields": [
					{"fieldname": "qty", "fieldtype": "Float", "label": "Qty"},
					{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
			}
		).insert()
		for month in range(1, 13):
			frappe.get_doc({"doctype": ENTRY, "qty": month, "posting_date": f"2024-{month:02}-10"}).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.delete_doc("DocType", ENTRY, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def test_a_value_three_months_before(self):
		result = run(spec(flow(key="back", label="Back", offset={"periods": 3})))
		got = values(result)
		# April shows January's 1; the three months before January's first row have no value (R238)
		self.assertEqual(
			{k: v for k, v in got.items() if v is not None}, {f"2024-{m:02}-01": m - 3 for m in range(4, 13)}
		)
		self.assertNotIn("2024-03-01", {k for k, v in got.items() if v is not None})
		self.assertEqual(result["columns"][-1]["offset"], {"periods": 3})

	def test_a_change_against_two_quarters_before(self):
		got = values(run(spec(flow(show_as="change", compare={"periods": 2}), interval="quarter")))
		# a quarter holds 1+2+3, 4+5+6, 7+8+9, 10+11+12
		self.assertEqual(
			got, {"2024-01-01": None, "2024-04-01": None, "2024-07-01": 24 - 6, "2024-10-01": 33 - 15}
		)
		percent = values(
			run(spec(flow(show_as="percent_change", compare={"periods": 2}), interval="quarter"))
		)
		self.assertAlmostEqual(percent["2024-10-01"], (33 - 15) * 100 / 15)

	def test_one_period_back_is_the_period_before_and_is_written_so(self):
		s = spec(
			flow(key="back", label="Back", offset={"periods": 1}),
			flow(show_as="change", key="c", label="C", compare={"periods": 1}),
		)
		self.assertEqual(
			[m.get("offset") or m.get("compare") for m in dump(parse(s))["metrics"]], ["previous", "previous"]
		)
		self.assertEqual(
			values(run(s), -2),
			values(
				run(
					spec(
						flow(key="back", label="Back", offset="previous"),
						flow(show_as="change", key="c", label="C"),
					)
				),
				-2,
			),
		)

	def test_refusals(self):
		for bad in (
			spec(flow(offset={"periods": 25})),
			spec(flow(offset={"periods": 0})),
			spec(flow(offset={"periods": "3"})),
			spec(flow(offset={"periods": 3, "unit": "month"})),
			spec(flow(offset="periods")),
			# N periods of no interval have no length
			spec(flow(offset={"periods": 3}), interval=None),
		):
			with self.subTest(bad=bad["metrics"][0]["offset"]), self.assertRaises(SpecError):
				parse(bad)
			frappe.clear_last_message()

	def test_old_specs_read_and_dump_as_before(self):
		for stored in (
			{"version": 1, "metrics": [{"key": "n", "label": "N", "doctype": "ToDo", "aggregate": "count"}]},
			spec(flow(key="ly", label="LY", offset="year"), flow(key="p", label="P", offset="previous")),
			spec(flow(show_as="change", compare="year")),
		):
			# each written at the lowest version that reads it, as it was
			self.assertEqual(dump(parse(stored)), stored)
		# N periods back is stored at version 2
		self.assertEqual(dump(parse({**spec(flow(offset={"periods": 3})), "version": 1}))["version"], 2)

	def test_period_keys_n_back(self):
		self.assertEqual(period_before(3, "month", "2024-02-01"), "2023-11-01")
		self.assertEqual(period_after(3, "month", "2023-11-01"), "2024-02-01")
		self.assertEqual(period_before(2, "week", "2024-01-15"), "2024-01-01")
		self.assertEqual(period_after(2, "week", "2024-01-01"), "2024-01-15")
		self.assertEqual(period_before(4, "quarter", "2024-04-01"), "2023-04-01")
		self.assertEqual(period_before(5, "day", "2024-03-02"), "2024-02-26")
		# a whole month against a whole month: 30 Apr three months back is 31 Jan
		self.assertEqual(moment_before(3, "month", getdate("2024-04-30")), getdate("2024-01-30"))

	def test_a_number_card_against_three_months_before(self):
		options = RunOptions(
			time_range=CalendarRange("previous", "month"), compare_to_date=True, number=True, compare=3
		)
		with self.freeze_time("2024-06-20"):
			result = run(spec(flow(), range=None), options)
			public = api.query(
				spec(flow(), range=None),
				time_range={"calendar": "previous", "unit": "month"},
				compare_to_date=1,
				number=1,
				compare='{"periods": 3}',
			)
		self.assertEqual(result["rows"], [["2024-05-01", 5]])
		compare = result["compare"]
		self.assertEqual(
			(compare["against"], compare["from"], compare["to"], compare["values"]),
			({"periods": 3}, "2024-02-01", "2024-02-29", {"qty": 2}),
		)
		self.assertEqual(public["compare"]["values"], {"qty": 2})

	def test_a_saved_cards_periods_are_read_again_by_its_run(self):
		# a saved card's own comparison is read once from its options, then again as the run's
		self.assertEqual(api.run_options(compare=3).compare, 3)
		self.assertEqual(api.run_options(compare='{"periods": 3}').compare, 3)

	def test_a_number_card_against_periods_needs_an_interval(self):
		options = RunOptions(
			time_range=CalendarRange("previous", "month"), compare_to_date=True, number=True, compare=3
		)
		with self.freeze_time("2024-06-20"), self.assertRaises(frappe.ValidationError):
			run(spec(flow(), interval=None, range=None), options)
		frappe.clear_last_message()

	def test_a_number_with_a_range_and_no_interval_compares_with_the_span_before(self):
		"""C2: "last 60 days" against the 60 days before them, moved by days (R240)."""
		from frappe.analytics.spec import RollingRange

		options = RunOptions(time_range=RollingRange(60, "day"), compare_to_date=True, number=True)
		with self.freeze_time("2024-06-20"):
			result = run(spec(flow(), interval=None, range=None), options)
		covers, compare = result["covers"], result["compare"]
		start, end = getdate(covers["from"]), getdate(covers["to"])
		days = (end - start).days + 1
		before_from, before_to = getdate(compare["from"]), getdate(compare["to"])
		self.assertEqual((compare["against"], (before_to - before_from).days + 1), ("previous", days))
		self.assertEqual((start - before_to).days, 1)
		month_of = {getdate(f"2024-{m:02}-10"): m for m in range(1, 13)}
		self.assertEqual(result["rows"], [[sum(m for d, m in month_of.items() if start <= d <= end)]])
		self.assertEqual(
			compare["values"], {"qty": sum(m for d, m in month_of.items() if before_from <= d <= before_to)}
		)
		# a card read by an interval keeps the period before of its own, said in `partial`
		own = RunOptions(compare_to_date=True, number=True)
		with self.freeze_time("2024-06-20"):
			self.assertNotIn("compare", run(spec(flow(), range={"last": 60, "unit": "day"}), own))
		# a calendar range or fixed dates: no span before (old cards draw no new change)
		with self.freeze_time("2024-06-20"):
			for calendar in (
				{"calendar": "current", "unit": "year"},
				{"from": "2024-03-01", "to": "2024-03-31"},
				{"last": 2, "unit": "month", "periods": "to_date"},
			):
				options = RunOptions(compare_to_date=True, number=True)
				self.assertNotIn("compare", run(spec(flow(), interval=None, range=calendar), options))
		# no range: no span to move
		with self.freeze_time("2024-06-20"):
			self.assertNotIn(
				"compare",
				run(spec(flow(), interval=None, range=None), RunOptions(compare_to_date=True, number=True)),
			)

	def test_a_number_cards_options_take_periods_back(self):
		self.assertEqual(parse_options({"compare": {"periods": 3}}, "Number")["compare"], {"periods": 3})
		self.assertEqual(parse_options({"compare": {"periods": 1}}, "Number")["compare"], "previous")
		self.assertEqual(dump_options({"compare": {"periods": 6}}, "Number")["version"], 2)

	def test_a_dashboards_compare_takes_periods_back(self):
		from frappe.analytics.spec import dump_dashboard_filters, parse_dashboard_compare

		stored = dump_dashboard_filters([], 3)
		self.assertEqual(stored, {"version": 2, "filters": [], "compare": {"periods": 3}})
		self.assertEqual(parse_dashboard_compare(stored), 3)
		# the dashboards saved before read and store as they did
		self.assertEqual(dump_dashboard_filters([], "year"), {"version": 2, "filters": [], "compare": "year"})
		self.assertEqual(
			parse_dashboard_compare({"version": 2, "filters": [], "compare": "previous"}), "previous"
		)
		# one period back is the period before
		self.assertEqual(parse_dashboard_compare({"version": 2, "compare": {"periods": 1}}), "previous")

	def test_a_dashboards_periods_before_reach_only_cards_read_by_an_interval(self):
		"""A Number card with no interval keeps its own comparison: N periods of no interval is none."""
		import json

		def card(interval):
			return frappe._dict(
				chart_type="Number",
				spec=json.dumps(spec(flow(), interval=interval, range=None)),
				options=json.dumps({"compare": "year"}),
			)

		self.assertEqual(api.number_compare(card("month"), '{"periods": 3}'), 3)
		self.assertEqual(api.number_compare(card(None), '{"periods": 3}'), "year")
		# the period before and a year before reach it, as they did
		self.assertEqual(api.number_compare(card(None), "previous"), "previous")

	def test_a_compound_rate_with_a_power(self):
		growth = {
			"key": "cmgr",
			"label": "CMGR",
			"formula": "({now} / {then}) ^ (1 / 3) - 1",
			"parts": [flow(key="now", label="Now"), flow(key="then", label="Then", offset={"periods": 3})],
		}
		got = values(run(spec(growth)))
		self.assertAlmostEqual(got["2024-12-01"], (12 / 9) ** (1 / 3) - 1)
		self.assertIsNone(got["2024-02-01"])
		# ^ binds tighter than * and -: 2 * 3 ^ 2 - 1 is 17
		self.assertEqual(
			values(run(spec(flow(), {"key": "p", "label": "P", "formula": "2 * 3 ^ 2 - 1 + {qty} * 0"})))[
				"2024-01-01"
			],
			17,
		)

	def test_a_power_with_no_value_is_empty_not_an_error(self):
		# a root of a negative number (R239), 0 to a negative power, a power too large to hold
		for formula in ("({qty} - 20) ^ 0.5", "({qty} - {qty}) ^ -1", "({qty} + 10) ^ 1000"):
			with self.subTest(formula=formula):
				got = values(run(spec(flow(), {"key": "p", "label": "P", "formula": formula})))
				self.assertIsNone(got["2024-01-01"])
		self.assertTrue(
			math.isclose(
				values(run(spec(flow(), {"key": "p", "label": "P", "formula": "{qty} ^ 2"})))["2024-03-01"], 9
			)
		)

	def test_a_power_is_a_formulas_alone(self):
		with self.assertRaises(SpecError):
			parse(spec(flow(), {"key": "p", "label": "P", "formula": "{qty} ** 2"}))
		frappe.clear_last_message()
		with self.assertRaises(SpecError):
			parse(
				{
					**spec(flow()),
					"calculated": [{"key": "sq", "arithmetic": "{qty} ^ 2"}],
				}
			)
		frappe.clear_last_message()

	def test_a_saved_formula_of_saved_metrics_reads_a_part_periods_before(self):
		"""Ticket 220 (C2): a formula of saved Metrics saved as a Metric, one part 3 months before,
		reads as the same formula in a chart; the lock and the page name its parts."""
		from frappe.analytics.engine import metric_parts

		names = ("PB Qty", "PB Growth")
		for name in names:
			frappe.delete_doc("Metric", name, force=True, ignore_missing=True)
		base = {k: v for k, v in flow().items() if k not in ("key", "label")}
		frappe.get_doc(
			{"doctype": "Metric", "metric_name": "PB Qty", "spec": json.dumps({"version": 2, **base})}
		).insert()
		formula = {
			"version": 3,
			"formula": "({p1} / {p2}) ^ (1 / 3) - 1",
			"parts": [
				{"metric": "PB Qty", "key": "p1"},
				{"metric": "PB Qty", "key": "p2", "offset": {"periods": 3}},
			],
			"format": "percent",
		}
		try:
			frappe.get_doc(
				{"doctype": "Metric", "metric_name": "PB Growth", "spec": json.dumps(formula)}
			).insert()
			got = values(run(spec({"metric": "PB Growth", "key": "g"})))
			# a percent reads its ratio as a percent, as a share does
			self.assertAlmostEqual(got["2024-12-01"], ((12 / 9) ** (1 / 3) - 1) * 100)
			self.assertIsNone(got["2024-02-01"])
			self.assertEqual(metric_parts("PB Growth"), ["PB Qty", "PB Qty"])
			from frappe.analytics.page.insights.api import metric_words

			self.assertIn("PB Qty 3 periods before", metric_words(json.dumps(formula), "PB Growth"))

			# read 3 months before itself, and against then: its parts read 6 months before there
			def growth(month):
				return ((month / (month - 3)) ** (1 / 3) - 1) * 100

			both = spec(
				{"metric": "PB Growth", "key": "g"},
				{"metric": "PB Growth", "key": "back", "offset": {"periods": 3}},
				{"metric": "PB Growth", "key": "vs", "show_as": "change", "compare": {"periods": 3}},
			)
			result = run(both)
			back, vs = values(result, -2), values(result, -1)
			self.assertAlmostEqual(back["2024-12-01"], growth(9))
			self.assertAlmostEqual(vs["2024-12-01"], growth(12) - growth(9))
			self.assertIsNone(back["2024-06-01"])
			# a total has no period, so none of a growth that reads one before
			from frappe.analytics.page.insights.api import query

			self.assertNotIn("g", query(spec=both, totals=1).get("totals") or {})
			# Explore learns it is a change already: no "3 months before" beside it (ticket 221)
			from frappe.analytics.page.insights.api import search_metrics

			found = {m["name"]: m for m in search_metrics(names=json.dumps(list(names)))}
			self.assertTrue(found["PB Growth"].get("reads_before"))
			self.assertNotIn("reads_before", found["PB Qty"])
		finally:
			for name in reversed(names):
				frappe.delete_doc("Metric", name, force=True, ignore_missing=True)
