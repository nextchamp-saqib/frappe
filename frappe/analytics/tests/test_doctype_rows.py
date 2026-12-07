# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A DocType's rows read as a step's (`mvp/central-site-design.md` parts 1 and 5, steps L4 and M2):
a value of a Dataset's rows on each record, and a DocType's amounts in one currency, each row at the
rate on its own date. The figures are checked against plain SQL over the same tables, so the three
databases are compared with the engine. The fixture is the test's own: parties, sales in their
own currencies, rates as Currency Exchange keeps them, and a Dataset of visits that points at the
parties."""

import json
from unittest.mock import patch

import frappe
from frappe.analytics import api, datasets, engine
from frappe.analytics.result import Refused
from frappe.analytics.spec import parse
from frappe.analytics.tests.test_dataset import OTHER, READER, ROLE, delete_datasets, make_users
from frappe.analytics.tests.test_dataset_links import column, dataset
from frappe.tests import IntegrationTestCase

PREFIX = "DTR "
PARTY, SALE, RATE = "DTR Party", "DTR Sale", "DTR Rate"
VISITS, DAY_RATES = "DTR Visits", "DTR Day Rates"
LIMITED = "dtr-limited@example.com"  # ROLE, and a User Permission on party P1

PARTIES = ("P1", "P2", "P3")
# name, party, region, currency, amount, sale date
SALES = [
	("S01", "P1", "North", "USD", 100.0, "2026-01-05"),
	("S02", "P1", "North", "INR", 8300.0, "2026-01-10"),
	("S03", "P2", "South", "INR", 8400.0, "2026-02-02"),
	("S04", "P2", "South", "EUR", 50.0, "2026-02-03"),
	("S05", "P3", "North", "GBP", 0.0, "2026-02-04"),
	("S06", "P3", "South", "USD", 200.0, "2026-02-20"),
	("S07", "P1", "South", "INR", 4200.0, "2026-03-01"),
]
# from, to, date, rate, for buying, for selling
RATES = [
	("USD", "INR", "2026-01-01", 82.0, 1, 1),
	("USD", "INR", "2026-01-05", 83.0, 1, 1),
	("USD", "INR", "2026-02-01", 84.0, 1, 1),
	("USD", "INR", "2026-02-15", 99.0, 1, 0),  # for buying only: left out
	("EUR", "USD", "2026-01-01", 1.1, 1, 1),
]
# visit, party, visit date, minutes
VISIT_ROWS = [
	("V1", "P1", "2026-01-02", 30),
	("V2", "P1", "2026-02-02", 10),
	("V3", "P2", "2026-01-15", 45),
	("V4", "P9", "2026-01-20", 5),  # no such party
]
# the plain SQL a converted sum is checked against: each sale at the latest selling rate on or
# before its date, else 1 over the latest the other way; a sale already in USD at 1
PLAIN_SQL = """select sum(case
	when s.currency = 'USD' or s.amount = 0 then s.amount
	else s.amount * coalesce(
		(select r.exchange_rate from `tabDTR Rate` r where r.from_currency = s.currency
			and r.to_currency = 'USD' and r.date <= s.sale_date and r.for_selling = 1
			order by r.date desc, r.creation desc limit 1),
		1 / (select r.exchange_rate from `tabDTR Rate` r where r.from_currency = 'USD'
			and r.to_currency = s.currency and r.date <= s.sale_date and r.for_selling = 1
			order by r.date desc, r.creation desc limit 1))
	end)
from `tabDTR Sale` s where s.docstatus < 2 {where}"""


def plain(where: str = "") -> float:
	return frappe.db.sql(PLAIN_SQL.format(where=where))[0][0]


def make_doctypes():
	for doctype in (SALE, RATE, PARTY):
		if frappe.db.exists("DocType", doctype):
			frappe.delete_doc("DocType", doctype, force=True)
	permissions = [{"role": "System Manager", "read": 1, "write": 1, "create": 1}, {"role": ROLE, "read": 1}]

	def doctype(name, fields, autoname="hash"):
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": name,
				"module": "Core",
				"custom": 1,
				"autoname": autoname,
				"fields": fields,
				"permissions": permissions,
			}
		).insert()

	doctype(
		PARTY, [{"fieldname": "party_name", "fieldtype": "Data", "label": "Party Name"}], "field:party_name"
	)
	doctype(
		SALE,
		[
			{"fieldname": "sale_name", "fieldtype": "Data", "label": "Sale Name"},
			{"fieldname": "party", "fieldtype": "Link", "options": PARTY, "label": "Party"},
			{"fieldname": "region", "fieldtype": "Data", "label": "Region"},
			{"fieldname": "currency", "fieldtype": "Link", "options": "Currency", "label": "Currency"},
			{"fieldname": "amount", "fieldtype": "Currency", "options": "currency", "label": "Amount"},
			{"fieldname": "sale_date", "fieldtype": "Date", "label": "Sale Date"},
		],
		"field:sale_name",
	)
	doctype(
		RATE,
		[
			{"fieldname": "from_currency", "fieldtype": "Link", "options": "Currency", "label": "From"},
			{"fieldname": "to_currency", "fieldtype": "Link", "options": "Currency", "label": "To"},
			{"fieldname": "date", "fieldtype": "Date", "label": "Date"},
			{"fieldname": "exchange_rate", "fieldtype": "Float", "label": "Exchange Rate"},
			{"fieldname": "for_buying", "fieldtype": "Check", "label": "For Buying"},
			{"fieldname": "for_selling", "fieldtype": "Check", "label": "For Selling"},
		],
	)


def make_rows():
	for doctype in (SALE, RATE, PARTY):
		frappe.db.delete(doctype)
	for code in ("USD", "INR", "EUR", "GBP"):
		if not frappe.db.exists("Currency", code):
			frappe.get_doc({"doctype": "Currency", "currency_name": code, "enabled": 1}).insert()
	for p in PARTIES:
		frappe.get_doc({"doctype": PARTY, "party_name": p}).insert()
	for name, party, region, currency, amount, day in SALES:
		frappe.get_doc(
			{
				"doctype": SALE,
				"sale_name": name,
				"party": party,
				"region": region,
				"currency": currency,
				"amount": amount,
				"sale_date": day,
			}
		).insert()
	for f, t, day, rate, buying, selling in RATES:
		frappe.get_doc(
			{
				"doctype": RATE,
				"from_currency": f,
				"to_currency": t,
				"date": day,
				"exchange_rate": rate,
				"for_buying": buying,
				"for_selling": selling,
			}
		).insert()


def sale_metric(aggregate="sum", rates=None, **extra) -> dict:
	return {
		"key": "sold",
		"doctype": SALE,
		"aggregate": aggregate,
		"field": "amount",
		"date_field": "sale_date",
		"convert": {"to": "USD", "rates": rates or {"doctype": RATE}},
		**extra,
	}


def visits(**extra) -> dict:
	return {"key": "visits", "dataset": VISITS, "link_field": "party", "aggregate": "count", **extra}


def run(*metrics, **spec) -> dict:
	return frappe.analytics.run({"version": 2, "metrics": list(metrics), **spec})


def engine_run(*metrics, **spec) -> dict:
	return engine.run({"version": 2, "metrics": list(metrics), **spec})


class TestDocTypeRows(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_users()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		make_doctypes()
		make_rows()
		if not frappe.db.exists("User", LIMITED):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": LIMITED,
					"first_name": "DTR",
					"send_welcome_email": 0,
					"roles": [{"role": r} for r in ("Desk User", ROLE)],
				}
			).insert()
		if not frappe.db.exists("User Permission", {"user": LIMITED, "allow": PARTY}):
			frappe.get_doc(
				{"doctype": "User Permission", "user": LIMITED, "allow": PARTY, "for_value": "P1"}
			).insert()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.delete("User Permission", {"user": LIMITED})
		delete_datasets(PREFIX)
		for doctype in (SALE, RATE, PARTY):
			frappe.delete_doc("DocType", doctype, force=True)
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		self.enterContext(patch("frappe.enqueue"))
		delete_datasets(PREFIX)
		dataset(
			VISITS,
			["visit", "party", "visit_date", "minutes"],
			VISIT_ROWS,
			[
				column("visit"),
				column("party", "Link", options=PARTY),
				column("visit_date", "Date"),
				column("minutes", "Int"),
			],
			key_column="visit",
		)
		dataset(
			DAY_RATES,
			["from_currency", "to_currency", "date", "exchange_rate"],
			[r[:4] for r in RATES if r[5]],
			[
				column("from_currency"),
				column("to_currency"),
				column("date", "Date"),
				column("exchange_rate", "Float"),
			],
		)
		self.fresh()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.clear_last_message()

	def fresh(self):
		for key in (
			"analytics_dataset_read",
			"analytics_dataset_sources",
			"analytics_dataset_reads",
			"analytics_converted_sources",
			"analytics_not_converted",
			"analytics_doctype_sources",
			"analytics_can_read",
		):
			setattr(frappe.local, key, None)

	def as_user(self, user):
		frappe.set_user(user)
		self.fresh()

	# M2: a DocType's amounts in one currency

	def test_a_doctype_sum_in_one_currency_is_the_plain_sqls(self):
		result = run(sale_metric())
		self.assertAlmostEqual(result["rows"][0][0], plain(), places=6)
		self.assertEqual(result["columns"][0]["currency"], "USD")
		self.assertEqual(result["convert"], [{"metric": "sold", "to": "USD", "rates": RATE}])

	def test_a_saved_arithmetic_of_amounts_is_an_amount_in_their_currency(self):
		"""Ticket 221 (C1 for a DocType): Amount * 2, saved on the DocType with no format, converts as
		Amount does, and without convert is one figure per currency, never their sum."""
		from frappe.analytics.tests.test_saved_columns import save_column

		frappe.db.delete("Analytics Column", {"source": SALE})
		save_column(SALE, "doubled", {"arithmetic": "{amount} * 2"}, source_type="DocType")
		try:
			self.fresh()
			result = run(sale_metric(field="doubled"))
			self.assertAlmostEqual(result["rows"][0][0], 2 * plain(), places=6)
			self.assertEqual(result["columns"][0]["currency"], "USD")
			plain_sum = {k: v for k, v in sale_metric(field="doubled").items() if k != "convert"}
			refused = engine_run(plain_sum)
			self.assertEqual(refused["rows"], [])
			self.assertEqual(refused["refused"]["reason"], "several_currencies")
		finally:
			frappe.db.delete("Analytics Column", {"source": SALE})

	def test_the_rows_behind_a_converted_point_show_each_amount_as_it_is_and_in_one_currency(self):
		from frappe.analytics import rows as point_rows

		out = point_rows.rows(
			{"version": 2, "metrics": [sale_metric()], "time": {"interval": "month"}},
			{"time": "2026-01-01"},
			"sold",
		)
		names = [c["name"] for c in out["columns"]]
		self.assertLess(names.index("amount__as_it_is"), names.index("amount"))
		said = {c["name"]: c for c in out["columns"]}
		self.assertEqual(said["amount"]["label"], "In USD")
		self.assertEqual(said["amount"]["currency"], "USD")
		self.assertEqual(said["amount__as_it_is"]["currency_field"], "currency")
		got = {r["name"]: (r["amount__as_it_is"], r["amount"], r["currency"]) for r in out["rows"]}
		sales = {s[0]: s for s in SALES}
		self.assertEqual({sales[n][0] for n in got}, {"S01", "S02"})
		for name, (as_it_is, _converted, currency) in got.items():
			self.assertEqual((as_it_is, currency), (sales[name][4], sales[name][3]))
		# S02, 8,300 INR on 10 Jan, at 1 over the USD to INR rate of 5 Jan (83)
		self.assertAlmostEqual(got["S02"][1], 8300 / 83.0, places=6)
		self.assertEqual(got["S01"][1], 100.0)

	def test_by_month_and_by_a_field_each_group_the_plain_sqls(self):
		by_month = run(sale_metric(), time={"interval": "month"})
		for period, value in by_month["rows"]:
			first = frappe.utils.getdate(period)
			last = frappe.utils.get_last_day(first)
			# a range of days: Postgres has no LIKE on a date
			self.assertAlmostEqual(value, plain(f"and s.sale_date between '{first}' and '{last}'"), places=6)
		by_region = run(sale_metric(), group_by=["region"])
		for region, value in by_region["rows"]:
			self.assertAlmostEqual(value, plain(f"and s.region = '{region}'"), places=6)

	def test_rates_from_a_dataset_give_the_same_figure(self):
		self.assertAlmostEqual(
			run(sale_metric(rates={"dataset": DAY_RATES}))["rows"][0][0], plain(), places=6
		)

	def test_a_range_and_a_filter_are_read_where_the_rows_are(self):
		feb = {"range": {"from": "2026-02-01", "to": "2026-02-28"}}
		result = run(sale_metric(), time=feb, filters=[["region", "=", "South"]])
		want = plain("and s.sale_date between '2026-02-01' and '2026-02-28' and s.region = 'South'")
		self.assertAlmostEqual(result["rows"][0][0], want, places=6)
		# only February's South rows crossed into DuckDB
		counts = {
			s.con.execute("select count(*) from ds").fetchone()[0]
			for s in frappe.local.analytics_doctype_sources.values()
		}
		self.assertEqual(counts - {0}, {3})

	def test_an_average_converts_each_row(self):
		values = []
		for _n, _p, _r, currency, amount, day in SALES:
			values.append(
				plain(f"and s.sale_date = '{day}' and s.currency = '{currency}' and s.amount = {amount}")
			)
		self.assertAlmostEqual(run(sale_metric("avg"))["rows"][0][0], sum(values) / len(values), places=6)

	def test_a_row_with_no_rate_leaves_each_currency_and_says_which(self):
		frappe.get_doc(
			{
				"doctype": SALE,
				"sale_name": "S00",
				"party": "P1",
				"region": "North",
				"currency": "INR",
				"amount": 900,
				"sale_date": "2025-12-30",
			}
		).insert()
		try:
			result = engine_run(sale_metric())
			self.assertIn("refused", result)
			[entry] = result["convert"]
			self.assertIn(
				f"No rate from INR to USD on or before {frappe.utils.formatdate('2025-12-30')}",
				entry["not_converted"],
			)
			# the Metric's own filter leaves that row out where the rows are read: it asks no rate
			# (212's review)
			self.fresh()
			south = run(sale_metric(filters=[["region", "=", "South"]]))
			self.assertNotIn("not_converted", south["convert"][0])
			self.assertAlmostEqual(south["rows"][0][0], plain("and s.region = 'South'"), places=6)
			self.fresh()
			by_currency = run(sale_metric(), group_by=["currency"])
			self.assertEqual({r[0]: r[1] for r in by_currency["rows"]}["INR"], 8300 + 8400 + 4200 + 900)
			# headed by the amount, not by a name that claims one currency (210's review)
			self.assertEqual(by_currency["columns"][-1]["label"], "Amount")
			self.fresh()
			with self.assertRaisesRegex(Refused, "^No rate from INR to USD"):
				run(sale_metric())
		finally:
			frappe.delete_doc(SALE, "S00", force=True)

	def test_a_converted_sum_reads_each_days_sum_per_currency_not_each_record(self):
		"""R251: the database sums per day, currency and group; each day's sum at that day's rate."""
		extra = [
			("S08", "P1", "North", "INR", 1000.0, "2026-01-10"),
			("S09", "P2", "North", "INR", 700.0, "2026-01-10"),
		]
		for name, party, region, currency, amount, day in extra:
			frappe.get_doc(
				{
					"doctype": SALE,
					"sale_name": name,
					"party": party,
					"region": region,
					"currency": currency,
					"amount": amount,
					"sale_date": day,
				}
			).insert()
		try:
			for aggregate in ("sum", "min", "max"):
				self.fresh()
				by_region = run(sale_metric(aggregate), group_by=["region"])
				for region, value in by_region["rows"]:
					each = frappe.db.sql(
						PLAIN_SQL.replace("select sum(", f"select {aggregate}(").format(
							where=f"and s.region = '{region}'"
						)
					)[0][0]
					self.assertAlmostEqual(value, each, places=6)
				# S02, S08 and S09 are one row of North's INR on 10 Jan: 9 sales, 7 rows
				rows = {
					s.con.execute("select count(*) from ds").fetchone()[0]
					for s in frappe.local.analytics_doctype_sources.values()
				}
				self.assertEqual(rows - {0}, {len(SALES) + len(extra) - 2})
		finally:
			for name, *_rest in extra:
				frappe.delete_doc(SALE, name, force=True)

	def test_a_days_amounts_that_add_up_to_zero_still_ask_for_their_rate(self):
		for name, amount in (("S10", 500.0), ("S11", -500.0)):
			frappe.get_doc(
				{
					"doctype": SALE,
					"sale_name": name,
					"party": "P1",
					"region": "North",
					"currency": "INR",
					"amount": amount,
					"sale_date": "2025-12-30",
				}
			).insert()
		try:
			result = engine_run(sale_metric())
			self.assertIn(
				f"No rate from INR to USD on or before {frappe.utils.formatdate('2025-12-30')}",
				result["convert"][0]["not_converted"],
			)
		finally:
			for name in ("S10", "S11"):
				frappe.delete_doc(SALE, name, force=True)

	def test_a_converted_sum_by_the_hour_or_grouped_by_its_datetime_reads_records(self):
		"""R251: a day's sum would put a dashboard's hour, or a group of the date's own time, at
		midnight: those read records, as an hourly spec does."""
		metric = sale_metric(date_field="creation")
		spec = {"version": 2, "metrics": [metric]}
		self.fresh()
		asked = engine.run({**spec, "time": {"interval": "day"}}, api.run_options(interval="hour"))
		self.fresh()
		hourly = engine.run({**spec, "time": {"interval": "hour"}})
		self.assertEqual(asked["rows"], hourly["rows"])
		self.fresh()
		grouped = run(metric, group_by=["creation"])
		self.fresh()
		with patch.object(engine.Query, "summed", lambda self, m: None):
			records = run(metric, group_by=["creation"])
		self.assertEqual(grouped["rows"], records["rows"])

	def test_a_converted_sum_over_more_rows_than_the_cap_is_the_plain_sqls(self):
		"""R251: a value that only converts is not held by the cap of records (R227)."""
		many = engine.MAX_ROWS + 5
		days = [frappe.utils.add_days("2026-01-01", i % 59) for i in range(many)]
		currencies = ("USD", "INR", "EUR")
		frappe.db.bulk_insert(
			SALE,
			["name", "sale_name", "party", "region", "currency", "amount", "sale_date", "docstatus"],
			[
				(
					f"B{i}",
					f"B{i}",
					PARTIES[i % 3],
					("North", "South")[i % 2],
					currencies[i % 3],
					10 + i % 97,
					days[i],
					0,
				)
				for i in range(many)
			],
		)
		try:
			for spec in ({}, {"time": {"interval": "month"}}):
				self.fresh()
				result = run(sale_metric(), **spec)
				for row in result["rows"]:
					where = ""
					if spec:
						first = frappe.utils.getdate(row[0])
						where = f"and s.sale_date between '{first}' and '{frappe.utils.get_last_day(first)}'"
					self.assertAlmostEqual(row[-1], plain(where), places=4)
			# an average reads records as before, and the cap holds it
			self.fresh()
			with self.assertRaisesRegex(frappe.ValidationError, "has more than"):
				run(sale_metric("avg"))
		finally:
			frappe.db.delete(SALE, {"name": ("like", "B%")})

	def test_a_reader_who_may_not_read_the_rates_sees_each_currency(self):
		self.as_user(READER)
		with patch("frappe.analytics.links.can_read", lambda doctype, parent=None: doctype != RATE):
			result = engine_run(sale_metric())
		self.assertIn("You cannot read the rates", result["convert"][0]["not_converted"])

	def test_a_spec_and_a_save_check_the_doctype_value(self):
		for m, said in (
			(sale_metric(field="region"), "not an amount"),
			(sale_metric(date_field="region"), "is not a date"),
			(sale_metric(rates={"doctype": PARTY}), "holds no rates"),
			(sale_metric(rates={"doctype": "DTR None"}), "no DocType of rates"),
		):
			with self.subTest(said), self.assertRaisesRegex(frappe.ValidationError, said):
				engine.check(parse({"version": 2, "metrics": [m]}))
			frappe.clear_last_message()

	def test_an_unconverted_doctype_value_reads_as_before(self):
		"""No step: the site's database answers it, as before this ticket."""
		spec = {
			"version": 2,
			"metrics": [{k: v for k, v in sale_metric().items() if k != "convert"}],
			"group_by": ["currency"],
		}
		q = engine.Query(parse(spec))
		self.assertIsNone(q.metrics["sold"].step)
		self.assertEqual(q.steps, {})

	# L4: a Dataset's rows on each record of a DocType

	def test_a_related_dataset_value_on_each_record(self):
		result = run(
			{"key": "n", "doctype": PARTY, "aggregate": "count"},
			related=[visits(), visits(key="minutes", aggregate="sum", field="minutes")],
			group_by=["name", "visits", "minutes"],
		)
		self.assertEqual(sorted(result["rows"]), [["P1", 2, 40, 1], ["P2", 1, 45, 1], ["P3", 0, 0, 1]])

	def test_a_related_dataset_value_through_a_link(self):
		"""Each sale grouped by its party's number of visits: a related value through `via`."""
		result = run(
			{"key": "n", "doctype": SALE, "aggregate": "count"},
			related=[visits(via="party")],
			group_by=["visits"],
		)
		self.assertEqual(sorted(result["rows"]), [[0, 2], [1, 2], [2, 3]])

	def test_a_related_dataset_value_beside_a_related_doctype_value(self):
		result = run(
			{"key": "n", "doctype": PARTY, "aggregate": "count"},
			related=[
				visits(),
				{"key": "sales", "doctype": SALE, "link_field": "party", "aggregate": "count"},
			],
			group_by=["name", "visits", "sales"],
		)
		self.assertEqual(sorted(result["rows"]), [["P1", 2, 3, 1], ["P2", 1, 2, 1], ["P3", 0, 2, 1]])

	def test_user_permissions_hold_on_both_sides(self):
		"""LIMITED reads party P1 only: its records, and only the visits that point at P1."""
		self.as_user(LIMITED)
		result = run(
			{"key": "n", "doctype": SALE, "aggregate": "count"},
			related=[visits(via="party")],
			group_by=["party", "visits"],
		)
		self.assertEqual(result["rows"], [["P1", 2, 3]])

	def test_the_in_list_offers_both_sides_of_the_rates(self):
		"""212's review: rates from USD to INR also convert INR rows to USD (1 over the rate)."""
		from frappe.analytics.page.insights.api import get_rate_sources

		[mine] = [s for s in get_rate_sources() if s["name"] == DAY_RATES]
		self.assertEqual(mine["to"], ["EUR", "INR", "USD"])

	def test_a_dashboard_filter_on_a_record_the_reader_may_not_see_is_said_not_read_as_zero(self):
		"""212's review: a converted value read as rows meets a dashboard's record filter as a plain one does."""
		self.as_user(LIMITED)
		on = lambda party: engine.RunOptions(  # noqa: E731
			record_filters=(engine.RecordFilter("party", PARTY, "=", party, ((SALE, "party", None),)),)
		)
		hidden = engine.run({"version": 2, "metrics": [sale_metric()]}, on("P2"))
		self.assertEqual([e["doctype"] for e in hidden["not_permitted"]], [PARTY])
		self.assertEqual(hidden["rows"], [])
		self.fresh()
		seen = engine.run({"version": 2, "metrics": [sale_metric()]}, on("P1"))
		self.assertNotIn("not_permitted", seen)
		self.assertAlmostEqual(seen["rows"][0][0], plain("and s.party = 'P1'"), places=6)

	def test_a_chart_on_a_doctype_that_reads_a_dataset_the_reader_may_not_read_is_locked(self):
		secret = f"{PREFIX}Secret Visits"
		dataset(
			secret,
			["visit", "party"],
			[r[:2] for r in VISIT_ROWS],
			[column("visit"), column("party", "Link", options=PARTY)],
			roles=("System Manager",),
		)
		spec = parse(
			{
				"version": 2,
				"metrics": [{"key": "n", "doctype": PARTY, "aggregate": "count"}],
				"related": [visits(dataset=secret)],
				"group_by": ["visits"],
			}
		)
		self.assertEqual(api._denied_sources(spec), [])
		self.as_user(READER)
		self.assertEqual(api._denied_sources(spec), [f"Dataset {secret}"])
		related = [r.get("dataset") for r in api.describe(parse_source(PARTY), {})["related"]]
		self.assertIn(VISITS, related)
		self.assertNotIn(secret, related)
		with self.assertRaises(frappe.PermissionError):
			engine.run(spec)

	def test_rows_past_the_cap_are_refused_with_the_caps_words(self):
		"""R227."""
		with (
			patch.object(engine, "MAX_ROWS", 3),
			self.assertRaisesRegex(
				frappe.ValidationError, "DTR Sale has more than 3 rows here: narrow the range or the filters"
			),
		):
			run(
				{"key": "n", "doctype": SALE, "aggregate": "count"},
				related=[visits(via="party")],
				group_by=["visits"],
			)

	def test_describe_lists_the_datasets_that_point_at_a_doctype(self):
		related = api.describe(parse_source(PARTY), {})["related"]
		self.assertIn(
			{
				"dataset": VISITS,
				"label": VISITS,
				"link_field": "party",
				"link_label": "Party",
				"kind": "link",
			},
			related,
		)


def parse_source(doctype):
	from frappe.analytics.spec import parse_source as parse_one

	return parse_one({"doctype": doctype})
