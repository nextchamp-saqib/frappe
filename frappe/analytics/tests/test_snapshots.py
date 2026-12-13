# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A level stated for each period of a grain (`over_time: snapshot`), as
`mvp/remaining-gaps-design.md` part 1 reads it: a longer period, a total, "Any time" and a
comparison read the last grain with rows, each checked against plain SQL."""

import json

import frappe
from frappe.analytics import api, rows
from frappe.analytics.engine import RunOptions, is_level, level_reading, run
from frappe.analytics.page.insights.api import search_metrics
from frappe.analytics.spec import CalendarRange, SpecError, dump, parse, parse_stored_metric
from frappe.analytics.tests import metric_doc
from frappe.analytics.tests.test_dataset import delete_datasets
from frappe.tests import IntegrationTestCase

BILL = "SN Bill"
METRIC, FLOW_METRIC, NET = "SN Revenue", "SN Signups", "SN Net Revenue"
DATASET = "SN Bills"
TABLE = "_test_sn_bills"
TODAY = "2024-06-15"
# one bill per account per month: account, region, month, amount, credits, status
BILLS = [
	*(("a1", "North", f"2024-{m:02}-01", 9 + m, 1, "Paid") for m in range(1, 7)),
	# a2 leaves after April
	*(("a2", "South", f"2024-{m:02}-01", 20, 0, "Paid") for m in range(1, 5)),
	# a3 joins in March
	*(("a3", "North", f"2024-{m:02}-01", 5, 0, "Paid") for m in range(3, 7)),
	# not paid: the metric's own filter leaves it out, so South has no paid bill in June
	("a4", "South", "2024-06-01", 50, 0, "Unpaid"),
	# a bill for a month still to come is not a level yet
	("a1", "North", "2024-07-01", 99, 0, "Paid"),
]


def revenue(**metric) -> dict:
	return {
		"key": "rr",
		"label": "Revenue",
		"doctype": BILL,
		"aggregate": "sum",
		"field": "amount",
		"date_field": "period_month",
		"filters": [["status", "=", "Paid"]],
		"over_time": "snapshot",
		"grain": "month",
		**metric,
	}


def spec(*metrics, interval="quarter", range=None, **kw) -> dict:
	time = {}
	if interval:
		time["interval"] = interval
	if range:
		time["range"] = range
	return {"version": 4, "metrics": list(metrics), **({"time": time} if time else {}), **kw}


def values(result) -> dict:
	"""{(period, group, ...): value} of a result's last value."""
	dims = [i for i, c in enumerate(result["columns"]) if c["kind"] != "metric"]
	return {tuple(r[i] for i in dims): r[-1] for r in result["rows"]}


def sql_month(month: str, where="", args=()) -> float | None:
	"""Plain SQL: the paid bills of one month, as a level means it."""
	total = frappe.db.sql(
		f"select sum(amount) from `tab{BILL}` where status = 'Paid' and period_month = %s {where}",
		(month, *args),
	)[0][0]
	return None if total is None else float(total)


class TestSnapshots(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		if frappe.db.exists("DocType", BILL):
			frappe.delete_doc("DocType", BILL, force=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{BILL}`")
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": BILL,
				"module": "Core",
				"custom": 1,
				"autoname": "hash",
				"fields": [
					{"fieldname": "account", "fieldtype": "Data", "label": "Account"},
					{"fieldname": "region", "fieldtype": "Data", "label": "Region"},
					{"fieldname": "period_month", "fieldtype": "Date", "label": "Period Month"},
					{"fieldname": "amount", "fieldtype": "Float", "label": "Amount"},
					{"fieldname": "credits", "fieldtype": "Float", "label": "Credits"},
					{"fieldname": "status", "fieldtype": "Data", "label": "Status"},
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
			}
		).insert()
		for account, region, month, amount, credits, status in BILLS:
			frappe.get_doc(
				{
					"doctype": BILL,
					"account": account,
					"region": region,
					"period_month": month,
					"amount": amount,
					"credits": credits,
					"status": status,
				}
			).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for name in (NET, METRIC, FLOW_METRIC):
			frappe.delete_doc("Metric", name, force=True, ignore_missing=True)
		delete_datasets("SN ")
		frappe.db.sql_ddl(f"drop table if exists {TABLE}")
		frappe.delete_doc("DocType", BILL, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")

	# how a level reads by period

	def test_a_limit_keeps_every_period_of_a_group_with_no_level_at_the_end(self):
		"""a2 left after April: over Jan to June it has no level at the end, which is what the groups
		are ranked by, yet a limit of 10 shows every row the table has without one (R485); a change
		ranks by its own value."""
		months = {"from": "2024-01-01", "to": "2024-06-30"}
		whole = run(spec(revenue(), interval="month", range=months, group_by=["account"]))
		limited = run(spec(revenue(), interval="month", range=months, group_by=["account"], limit=10))
		self.assertEqual(limited["rows"], whole["rows"])
		self.assertIn("a2", {r[1] for r in limited["rows"]})
		# two accounts: a1 and a3 lead in June, a2 has none then and is left out
		two = run(spec(revenue(), interval="month", range=months, group_by=["account"], limit=2))
		self.assertEqual({r[1] for r in two["rows"]}, {"a1", "a3"})
		both = (revenue(), revenue(key="chg", show_as="change"))
		changes = run(spec(*both, interval="month", range=months, group_by=["account"]))
		limited = run(spec(*both, interval="month", range=months, group_by=["account"], limit=10))
		self.assertEqual(limited["rows"], changes["rows"])

	def test_a_limit_ranked_by_a_change_ranks_by_the_change_shown(self):
		"""R517: a limit ranked by a change keeps the groups of the largest changes in the last
		period, not of the largest plain values. Paid bills, April and May: a1 13 -> 14 (+1, +7.7%),
		a2 20 -> none (-20, -100%), a3 5 -> 5 (0, 0%)."""
		paid = {k: v for k, v in revenue().items() if k not in ("over_time", "grain")}
		months = {"from": "2024-04-01", "to": "2024-05-31"}

		def kept(key, order, limit, **more):
			with self.freeze_time(TODAY):
				result = run(
					spec(
						paid,
						dict(paid, key=key, **more),
						interval="month",
						range=months,
						group_by=["account"],
						order_by=[{"by": key, "order": order}],
						limit=limit,
					)
				)
			return {r[1] for r in result["rows"]}

		# the largest fall is a2's, though its plain value ranks it second
		self.assertEqual(kept("chg", "asc", 1, show_as="change"), {"a2"})
		self.assertEqual(kept("chg", "desc", 1, show_as="change"), {"a1"})
		self.assertEqual(kept("pct", "asc", 1, show_as="percent_change"), {"a2"})
		self.assertEqual(kept("pct", "desc", 2, show_as="percent_change"), {"a1", "a3"})

	def test_each_month_is_its_own_bills_as_plain_sql_reads_them(self):
		with self.freeze_time(TODAY):
			got = values(
				run(spec(revenue(), interval="month", range={"from": "2024-01-01", "to": "2024-06-30"}))
			)
		self.assertEqual(got, {(f"2024-{m:02}-01",): sql_month(f"2024-{m:02}-01") for m in range(1, 7)})

	def test_a_quarter_reads_its_last_month_not_the_sum_of_three(self):
		with self.freeze_time(TODAY):
			result = run(spec(revenue(), range={"from": "2024-01-01", "to": "2024-06-30"}))
		self.assertEqual(
			values(result),
			{("2024-01-01",): sql_month("2024-03-01"), ("2024-04-01",): sql_month("2024-06-01")},
		)
		self.assertEqual(values(result)[("2024-01-01",)], 12 + 20 + 5)
		column = result["columns"][-1]
		self.assertEqual((column["over_time"], column["grain"]), ("snapshot", "month"))
		self.assertEqual(column["at"], {"2024-01-01": "2024-03-01", "2024-04-01": "2024-06-01"})
		# it does not add up across periods: a table's total is its last
		self.assertEqual((column["aggregate"], column["total"]), (None, "last"))

	def test_a_period_whose_last_month_has_no_rows_yet_reads_the_last_with_rows(self):
		# on 20 May June's bills are a month still to come: the quarter reads May, and says so
		with self.freeze_time("2024-05-20"):
			result = run(spec(revenue(), range={"from": "2024-04-01", "to": "2024-06-30"}))
		self.assertEqual(values(result), {("2024-04-01",): sql_month("2024-05-01")})
		self.assertEqual(result["columns"][-1]["at"], {"2024-04-01": "2024-05-01"})

	def test_with_no_interval_it_reads_the_latest_month_up_to_today(self):
		with self.freeze_time(TODAY):
			result = run(spec(revenue(), interval=None))
		# not July's bill, a month still to come
		self.assertEqual(result["rows"], [[sql_month("2024-06-01")]])
		self.assertEqual(result["columns"][-1]["at"], "2024-06-01")
		with self.freeze_time(TODAY):
			within = run(spec(revenue(), interval=None, range={"from": "2024-01-01", "to": "2024-02-15"}))
		# a range that ends inside a month reads that month's level
		self.assertEqual(within["rows"], [[sql_month("2024-02-01")]])

	def test_a_group_without_rows_in_the_last_month_has_no_value_there(self):
		with self.freeze_time(TODAY):
			got = values(
				run(spec(revenue(), group_by=["region"], range={"from": "2024-01-01", "to": "2024-06-30"}))
			)
		self.assertEqual(got[("2024-01-01", "South")], sql_month("2024-03-01", "and region = 'South'"))
		self.assertEqual(got[("2024-04-01", "North")], sql_month("2024-06-01", "and region = 'North'"))
		# South's April figure is not carried into June: it is churn, not a missing row
		self.assertIsNone(got.get(("2024-04-01", "South")))

	def test_by_region_with_no_period_the_regions_add_up(self):
		with self.freeze_time(TODAY):
			result = api.query(spec(revenue(), interval=None, group_by=["region"]), totals=1)
		got = values(result)
		self.assertEqual(got, {("North",): sql_month("2024-06-01", "and region = 'North'")})
		self.assertEqual(result["columns"][-1]["aggregate"], "sum")
		self.assertEqual(result["totals"]["rr"], sql_month("2024-06-01"))

	def test_a_tables_total_by_month_is_the_ranges_last_month(self):
		with self.freeze_time(TODAY):
			result = api.query(
				spec(revenue(), interval="month", range={"from": "2024-01-01", "to": "2024-04-30"}), totals=1
			)
		self.assertEqual(result["totals"]["rr"], sql_month("2024-04-01"))

	def test_the_rows_behind_a_quarter_are_its_last_months(self):
		within = {"from": "2024-01-01", "to": "2024-06-30"}
		with self.freeze_time(TODAY):
			q1 = rows.rows(parse(spec(revenue(), range=within)), {"time": "2024-01-01"}, "rr")
			latest = rows.rows(parse(spec(revenue(), interval=None)), {}, "rr")
		march = frappe.db.count(BILL, {"period_month": "2024-03-01", "status": "Paid"})
		self.assertEqual(q1["total"], march)
		self.assertEqual({str(r["period_month"]) for r in q1["rows"]}, {"2024-03-01"})
		# with no period: the latest month with rows up to today, not July's bill still to come
		self.assertEqual({str(r["period_month"]) for r in latest["rows"]}, {"2024-06-01"})

	# what a request adds: a dashboard's period, the Number card and its comparisons

	def test_a_number_card_this_quarter_and_any_time(self):
		options = RunOptions(
			time_range=CalendarRange("current", "quarter"), compare_to_date=True, number=True
		)
		with self.freeze_time(TODAY):
			result = run(spec(revenue(), interval="month"), options)
		self.assertEqual(result["rows"], [["2024-04-01", sql_month("2024-06-01")]])
		self.assertEqual(result["columns"][-1]["at"], {"2024-04-01": "2024-06-01"})
		# against the same days of the quarter before: its last month with rows, March
		previous = result["partial"]["last"]["previous"]
		self.assertEqual(previous["values"], {"rr": sql_month("2024-03-01")})
		self.assertNotIn("first", result["partial"])
		any_time = RunOptions(any_time=True, compare_to_date=True, number=True)
		with self.freeze_time(TODAY):
			result = run(spec(revenue(), interval="month"), any_time)
		self.assertEqual(result["rows"], [[sql_month("2024-06-01")]])
		self.assertEqual(result["columns"][-1]["at"], "2024-06-01")

	def test_a_value_periods_before_reads_that_periods_last_month(self):
		within = {"from": "2024-01-01", "to": "2024-06-30"}
		with self.freeze_time(TODAY):
			got = values(run(spec(revenue(key="before", label="Before", offset="previous"), range=within)))
			back = values(
				run(
					spec(
						revenue(key="back", label="Back", offset={"periods": 3}),
						interval="month",
						range=within,
					)
				)
			)
			change = values(run(spec(revenue(show_as="change"), range=within)))
		# the quarter before Q2 is Q1: March's level
		self.assertEqual(got[("2024-04-01",)], sql_month("2024-03-01"))
		self.assertEqual(back[("2024-06-01",)], sql_month("2024-03-01"))
		self.assertEqual(change[("2024-04-01",)], sql_month("2024-06-01") - sql_month("2024-03-01"))

	def test_a_dashboards_week_is_skipped_and_a_charts_week_refused(self):
		with self.freeze_time(TODAY):
			result = run(spec(revenue(), interval="month"), RunOptions(interval="week"))
		self.assertIn({"interval": "week", "reason": "grain"}, result["skipped_filters"])
		self.assertEqual(result["columns"][0]["interval"], "month")
		with self.assertRaises(frappe.ValidationError) as caught:
			run(spec(revenue(), interval="week"))
		self.assertIn("is read by month: group by month or longer", str(caught.exception))
		frappe.clear_last_message()

	def test_what_a_snapshot_refuses(self):
		refused = {
			"a running total": (revenue(show_as="running_total"), "a running total would add it up again"),
			"no grain": (revenue(grain=None), "give the period each row states it for, as grain"),
			"a grain without a snapshot": (revenue(over_time=None), "a grain goes with a level"),
			"no date": (revenue(date_field=None), "give it the date that says which month"),
			"an unknown grain": (revenue(grain="fortnight"), "is not a value of"),
		}
		for case, (metric, words) in refused.items():
			with self.subTest(case), self.assertRaises(SpecError) as caught:
				parse(spec({k: v for k, v in metric.items() if v is not None}))
			self.assertIn(words, str(caught.exception))
			frappe.clear_last_message()

	# a formula, a saved Metric, a step and a Dataset

	def test_a_formula_of_levels_is_a_level_and_one_with_a_flow_reads_each_its_way(self):
		net = {
			"key": "net",
			"label": "Net",
			"formula": "{rr} - {cr}",
			"parts": [revenue(), revenue(key="cr", label="Credits", field="credits")],
		}
		within = {"from": "2024-01-01", "to": "2024-06-30"}
		with self.freeze_time(TODAY):
			result = run(spec(net, range=within))
		credits = frappe.db.sql(
			f"select sum(credits) from `tab{BILL}` where status = 'Paid' and period_month = '2024-06-01'"
		)[0][0]
		self.assertEqual(values(result)[("2024-04-01",)], sql_month("2024-06-01") - credits)
		column = result["columns"][-1]
		self.assertEqual(
			(column["over_time"], column["grain"], column["total"]), ("snapshot", "month", "last")
		)
		# a level per bill: a level over the quarter's sum of a flow, each part read its own way
		bills = {
			"key": "n",
			"label": "Bills",
			"doctype": BILL,
			"aggregate": "count",
			"date_field": "period_month",
		}
		per = {"key": "per", "label": "Per", "formula": "{rr} / {n}", "parts": [revenue(), bills]}
		with self.freeze_time(TODAY):
			got = values(run(spec(per, range=within)))
		count = frappe.db.count(BILL, {"period_month": ["between", ["2024-04-01", "2024-06-30"]]})
		self.assertAlmostEqual(got[("2024-04-01",)], sql_month("2024-06-01") / count)

	def test_a_saved_metric_is_a_level_wherever_it_is_used(self):
		for name in (NET, METRIC):
			frappe.delete_doc("Metric", name, force=True, ignore_missing=True)
		body = {k: v for k, v in revenue().items() if k not in ("key", "label")}
		doc = frappe.get_doc(metric_doc(METRIC, body)).insert()
		stored = json.loads(doc.spec)
		self.assertEqual((stored["over_time"], stored["grain"], stored["version"]), ("snapshot", "month", 4))
		# a variant that reads another field of the same rows is a level too
		frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": NET,
				"spec": json.dumps({"version": 3, "metric": METRIC, "aggregate": "sum", "field": "credits"}),
			}
		).insert()
		for name in (METRIC, NET):
			metric = parse_stored_metric(frappe.db.get_value("Metric", name, "spec"), name)
			self.assertTrue(is_level(metric), name)
			self.assertEqual(level_reading(metric), {"over_time": "snapshot", "grain": "month"})
		with self.freeze_time(TODAY):
			got = values(run(spec({"metric": METRIC})))
			net = run(spec({"metric": NET}))
		self.assertEqual(got[("2024-04-01",)], sql_month("2024-06-01"))
		self.assertEqual(net["columns"][-1]["over_time"], "snapshot")
		# every screen that lists them says how they read
		listed = {m["name"]: m for m in search_metrics(names=[METRIC, NET])}
		for name in (METRIC, NET):
			self.assertEqual((listed[name]["over_time"], listed[name]["grain"]), ("snapshot", "month"))
		self.assertIn("a level: each period reads its last month with rows", listed[METRIC]["words"])

	def test_a_steps_column_keeps_the_level(self):
		within = {"from": "2024-01-01", "to": "2024-06-30"}
		step = {
			"metrics": [revenue()],
			"group_by": ["account"],
			"time": {"interval": "month", "range": within},
		}
		again = {
			"key": "t",
			"label": "Total",
			"step": "s1",
			"aggregate": "sum",
			"field": "rr",
			"date_field": "period",
		}
		with self.freeze_time(TODAY):
			result = run(
				{"version": 4, "steps": {"s1": step}, "metrics": [again], "time": {"interval": "quarter"}}
			)
		self.assertEqual(
			values(result),
			{("2024-01-01",): sql_month("2024-03-01"), ("2024-04-01",): sql_month("2024-06-01")},
		)
		self.assertEqual(result["columns"][-1]["over_time"], "snapshot")
		# its change from the month before is what moved in the month: a quarter adds up its three
		moved = {**step, "metrics": [revenue(show_as="change")]}
		with self.freeze_time(TODAY):
			result = run(
				{"version": 4, "steps": {"s1": moved}, "metrics": [again], "time": {"interval": "quarter"}}
			)
		self.assertEqual(values(result)[("2024-04-01",)], sql_month("2024-06-01") - sql_month("2024-03-01"))

	def test_a_snapshot_over_a_dataset_reads_as_over_a_doctype(self):
		frappe.db.sql_ddl(f"drop table if exists {TABLE}")
		frappe.db.sql_ddl(
			f"create table {TABLE} (account varchar(20), region varchar(20), period_month date, amount decimal(18,2), status varchar(20))"
		)
		for account, region, month, amount, _credits, status in BILLS:
			frappe.db.sql(
				f"insert into {TABLE} values (%s, %s, %s, %s, %s)", (account, region, month, amount, status)
			)
		frappe.db.commit()
		delete_datasets("SN ")
		frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": DATASET,
				"query": f"select account, region, period_month, amount, status from {TABLE}",
				"columns": [
					{"fieldname": "account", "label": "Account", "fieldtype": "Data"},
					{"fieldname": "region", "label": "Region", "fieldtype": "Data"},
					{"fieldname": "period_month", "label": "Period Month", "fieldtype": "Date"},
					{"fieldname": "amount", "label": "Amount", "fieldtype": "Float"},
					{"fieldname": "status", "label": "Status", "fieldtype": "Data"},
				],
			}
		).insert()
		frappe.db.commit()
		metric = {k: v for k, v in revenue().items() if k != "doctype"}
		within = {"from": "2024-01-01", "to": "2024-06-30"}
		with self.freeze_time(TODAY):
			got = values(run(spec({**metric, "dataset": DATASET}, group_by=["region"], range=within)))
			by_doctype = values(run(spec(revenue(), group_by=["region"], range=within)))
			latest = run(spec({**metric, "dataset": DATASET}, interval=None))
		self.assertEqual(got, by_doctype)
		self.assertEqual(latest["rows"], [[sql_month("2024-06-01")]])

	def test_the_keys_round_trip_and_a_flows_answer_is_unchanged(self):
		value = spec(revenue())
		self.assertEqual(dump(parse(value)), value)
		flow = {k: v for k, v in revenue().items() if k not in ("over_time", "grain")}
		within = {"from": "2024-01-01", "to": "2024-06-30"}
		with self.freeze_time(TODAY):
			got = values(run({**spec(flow, range=within), "version": 3}))
		# a flow still adds up the quarter's three months
		self.assertEqual(got[("2024-01-01",)], sum(sql_month(f"2024-{m:02}-01") for m in (1, 2, 3)))
