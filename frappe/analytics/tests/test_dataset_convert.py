# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Dataset's amounts in one currency (`mvp/central-site-design.md` part 5, step M1): `convert` on
a value of a Dataset, each row at the latest rate on or before its own date from a Dataset of rates,
else 1 over the latest rate the other way. A row with an amount and no rate, or rates the reader may
not read, leave every row as it is: one figure per currency (R1), and the result says why. Each
figure against the rows worked out here. Literal SQL rows: no table."""

import datetime
import json
from unittest.mock import patch

import frappe
from frappe.analytics import datasets, engine
from frappe.analytics.result import Refused
from frappe.analytics.spec import SpecError, dump, parse
from frappe.analytics.tests.test_dataset import OTHER, READER, ROLE, delete_datasets, make_users
from frappe.analytics.tests.test_dataset_links import column, dataset
from frappe.tests import IntegrationTestCase

PREFIX = "DC "
BILLS, RATES = "DC Bills", "DC Rates"

# name, amount, currency, bill date
BILL_ROWS = [
	("B1", 100.0, "USD", "2026-01-05"),
	("B2", 8300.0, "INR", "2026-01-10"),  # at 83 (5 Jan)
	("B3", 8400.0, "INR", "2026-02-02"),  # at 84 (1 Feb): the later rate on its own date
	("B4", 50.0, "EUR", "2026-02-03"),  # EUR -> USD 1.1
	("B5", 0.0, "GBP", "2026-02-04"),  # nothing to convert: needs no rate
	("B6", 200.0, "USD", "2026-02-20"),
]
# from, to, date, rate
RATE_ROWS = [
	("USD", "INR", "2026-01-01", 82.0),
	("USD", "INR", "2026-01-05", 83.0),
	("USD", "INR", "2026-02-01", 84.0),
	("USD", "INR", "2026-03-01", 85.0),  # after every bill
	("EUR", "USD", "2026-01-01", 1.1),
]
RATE_COLUMNS = [
	column("from_currency"),
	column("to_currency"),
	column("date", "Date"),
	column("exchange_rate", "Float"),
]


def in_usd(bill) -> float:
	_name, amount, currency, day = bill
	if currency == "USD" or not amount:
		return amount
	if currency == "EUR":
		return amount * 1.1
	rate = [r for r in RATE_ROWS if r[1] == currency and r[2] <= day][-1][3]
	return amount / rate


def make(bill_rows=BILL_ROWS, rate_rows=RATE_ROWS, rate_roles=(ROLE,)):
	dataset(
		RATES,
		["from_currency", "to_currency", "date", "exchange_rate"],
		rate_rows,
		RATE_COLUMNS,
		roles=rate_roles,
	)
	dataset(
		BILLS,
		["name", "amount", "currency", "bill_date"],
		bill_rows,
		[
			column("name"),
			column("amount", "Currency", options="currency"),
			column("currency"),
			column("bill_date", "Date"),
		],
		roles=(ROLE,),
	)


def metric(aggregate="sum", **extra) -> dict:
	return {
		"key": "billed",
		"dataset": BILLS,
		"aggregate": aggregate,
		"field": "amount",
		"date_field": "bill_date",
		"convert": {"to": "USD", "rates": {"dataset": RATES}},
		**extra,
	}


def run(*metrics, **spec) -> dict:
	return frappe.analytics.run({"version": 2, "metrics": list(metrics), **spec})


def engine_run(*metrics, **spec) -> dict:
	"""The engine's own result: a refused number is said, not raised."""
	return engine.run({"version": 2, "metrics": list(metrics), **spec})


class TestDatasetConvert(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_users()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))

	def setUp(self):
		frappe.set_user("Administrator")
		self.enterContext(patch("frappe.enqueue"))
		self.clean()

	def tearDown(self):
		frappe.set_user("Administrator")
		self.clean()
		frappe.clear_last_message()

	def clean(self):
		for name in frappe.get_all("Metric", {"metric_name": ["like", f"{PREFIX}%"]}, pluck="name"):
			frappe.delete_doc("Metric", name, force=True)
		delete_datasets(PREFIX)
		frappe.db.commit()
		self.fresh()

	def fresh(self):
		for key in (
			"analytics_dataset_read",
			"analytics_dataset_sources",
			"analytics_dataset_reads",
			"analytics_converted_sources",
			"analytics_not_converted",
		):
			setattr(frappe.local, key, None)

	def as_user(self, user):
		frappe.set_user(user)
		self.fresh()

	def test_a_sum_in_one_currency_is_one_figure_each_row_at_its_days_rate(self):
		make()
		result = run(metric())
		self.assertEqual(len(result["rows"]), 1)
		self.assertAlmostEqual(result["rows"][0][0], sum(in_usd(b) for b in BILL_ROWS), places=6)
		self.assertEqual(result["columns"][0]["currency"], "USD")
		self.assertEqual(result["convert"], [{"metric": "billed", "to": "USD", "rates": RATES}])
		self.assertNotIn("refused", result)

	def test_rates_saved_from_a_query_by_month_take_its_period_as_their_date(self):
		"""A rates Dataset made from a query grouped by month names its date `period`: each month's
		average rate holds from its first day (R480)."""
		from frappe.analytics.page.insights.api import save_as_dataset

		make()
		monthly = PREFIX + "Monthly Rates"
		save_as_dataset(
			monthly,
			json.dumps(
				{
					"version": 5,
					"metrics": [
						{
							"key": "exchange_rate",
							"dataset": RATES,
							"aggregate": "avg",
							"field": "exchange_rate",
							"date_field": "date",
						}
					],
					"group_by": ["from_currency", "to_currency"],
					"time": {"interval": "month"},
				}
			),
		)
		self.fresh()
		result = run(metric(convert={"to": "USD", "rates": {"dataset": monthly}}))
		# January's USD to INR is (82 + 83) / 2 from 1 Jan, February's 84 from 1 Feb
		want = 100 + 8300 / 82.5 + 8400 / 84 + 50 * 1.1 + 200
		self.assertAlmostEqual(result["rows"][0][0], want, places=6)
		self.assertNotIn("not_converted", result["convert"][0])

	def test_by_month_each_month_its_own_rows_rates(self):
		make()
		result = run(metric(), time={"interval": "month"})
		got = {str(r[0])[:7]: r[1] for r in result["rows"]}
		for month in ("2026-01", "2026-02"):
			want = sum(in_usd(b) for b in BILL_ROWS if b[3].startswith(month))
			self.assertAlmostEqual(got[month], want, places=6)

	def test_grouped_by_the_rows_own_currency_each_group_converted(self):
		make()
		result = run(metric(), group_by=["currency"])
		got = {r[0]: r[1] for r in result["rows"]}
		self.assertAlmostEqual(got["INR"], 8300 / 83 + 8400 / 84, places=6)
		self.assertAlmostEqual(got["EUR"], 55.0, places=6)

	def test_an_average_a_lowest_and_a_highest_convert_each_row(self):
		make()
		values = [in_usd(b) for b in BILL_ROWS]
		for aggregate, want in (
			("avg", sum(values) / len(values)),
			("min", min(values)),
			("max", max(values)),
		):
			with self.subTest(aggregate=aggregate):
				self.fresh()
				self.assertAlmostEqual(run(metric(aggregate))["rows"][0][0], want, places=6)

	def test_without_convert_it_is_one_figure_per_currency_as_before(self):
		"""R1 stays the default."""
		make()
		plain = {k: v for k, v in metric().items() if k != "convert"}
		result = engine_run(plain)
		self.assertIn("refused", result)
		self.assertNotIn("convert", result)

	def test_a_row_with_no_rate_leaves_every_row_in_its_currency_and_says_which(self):
		"""R242: a rate dated after the row only is no rate for it."""
		make(bill_rows=[*BILL_ROWS, ("B7", 900.0, "INR", "2025-12-30")])
		result = engine_run(metric())
		self.assertIn("refused", result)
		[entry] = result["convert"]
		self.assertEqual(
			entry["not_converted"],
			f"No rate from INR to USD on or before {frappe.utils.formatdate('2025-12-30')} in <strong>{RATES}</strong>",
		)
		# each currency's own figure, as R1 draws it
		by = run(metric(), group_by=["currency"])
		self.assertEqual({r[0]: r[1] for r in by["rows"]}["INR"], 8300 + 8400 + 900)
		# the API's refusal says why first
		self.fresh()
		with self.assertRaisesRegex(Refused, "^No rate from INR to USD"):
			run(metric())

	def test_a_row_outside_the_values_range_with_no_rate_undoes_nothing(self):
		"""Rates that start after the oldest row: a value over February converts; one over every row
		does not, and names that row."""
		make(bill_rows=[*BILL_ROWS, ("B0", 900.0, "INR", "2020-06-01")])
		february = {"range": {"from": "2026-02-01", "to": "2026-02-28"}}
		result = engine_run(metric(), time=february)
		self.assertNotIn("refused", result)
		self.assertNotIn("not_converted", result["convert"][0])
		want = sum(in_usd(b) for b in BILL_ROWS if b[3].startswith("2026-02"))
		self.assertAlmostEqual(result["rows"][0][0], want, places=6)
		# a rolling range reads its own days too
		with self.freeze_time("2026-02-28"):
			self.fresh()
			rolling = engine_run(metric(), time={"range": {"last": 30, "unit": "day"}})
		self.assertNotIn("not_converted", rolling["convert"][0])
		self.fresh()
		[entry] = engine_run(metric())["convert"]
		self.assertIn(frappe.utils.formatdate("2020-06-01"), entry["not_converted"])

	def test_a_range_that_converts_after_one_that_did_not_says_nothing_of_it(self):
		"""Two reads in one request: the one over every row names the row with no rate; the next, over
		February, converts and says no reason (ticket 221)."""
		make(bill_rows=[*BILL_ROWS, ("B0", 900.0, "INR", "2020-06-01")])
		self.assertIn("not_converted", engine_run(metric())["convert"][0])
		february = {"range": {"from": "2026-02-01", "to": "2026-02-28"}}
		self.assertNotIn("not_converted", engine_run(metric(), time=february)["convert"][0])

	def test_a_row_with_no_currency_has_no_rate(self):
		"""R244."""
		make(bill_rows=[*BILL_ROWS, ("B7", 5.0, None, "2026-02-10")])
		[entry] = engine_run(metric())["convert"]
		self.assertIn("says no currency", entry["not_converted"])

	def test_two_rates_on_one_day_the_last_row_read(self):
		"""R241."""
		make(rate_rows=[*RATE_ROWS, ("USD", "INR", "2026-02-01", 80.0)])
		got = run(metric())["rows"][0][0]
		want = sum(in_usd(b) for b in BILL_ROWS) - 8400 / 84 + 8400 / 80
		self.assertAlmostEqual(got, want, places=6)

	def test_a_reader_who_may_not_read_the_rates_sees_each_currency(self):
		"""No rate is revealed by a figure converted for one who may not read the rates."""
		make(rate_roles=("System Manager",))
		self.as_user(READER)
		result = engine_run(metric())
		self.assertIn("refused", result)
		self.assertIn("You cannot read the rates", result["convert"][0]["not_converted"])
		self.as_user(OTHER)
		with self.assertRaises(frappe.PermissionError):
			run(metric())

	def test_a_value_a_period_before_converts_at_that_periods_rates(self):
		make()
		result = run(
			metric(),
			{**metric(), "key": "before", "offset": "previous"},
			time={"interval": "month", "range": {"from": "2026-02-01", "to": "2026-02-28"}},
		)
		row = result["rows"][-1]
		self.assertAlmostEqual(row[1], sum(in_usd(b) for b in BILL_ROWS if b[3] >= "2026-02"), places=6)
		self.assertAlmostEqual(row[2], sum(in_usd(b) for b in BILL_ROWS if b[3] < "2026-02"), places=6)

	def test_a_saved_metric_converts_and_follows_a_rename_of_its_rates(self):
		make()
		frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": f"{PREFIX}Billed",
				"spec": json.dumps({"version": 2, **{k: v for k, v in metric().items() if k != "key"}}),
			}
		).insert()
		self.assertAlmostEqual(
			run({"metric": f"{PREFIX}Billed", "key": "b"})["rows"][0][0], sum(in_usd(b) for b in BILL_ROWS)
		)
		with self.assertRaisesRegex(frappe.LinkExistsError, f"{PREFIX}Billed"):
			frappe.delete_doc("Dataset", RATES)
		frappe.clear_last_message()
		frappe.rename_doc("Dataset", RATES, f"{PREFIX}Day Rates")
		spec = json.loads(frappe.db.get_value("Metric", f"{PREFIX}Billed", "spec"))
		self.assertEqual(spec["convert"]["rates"], {"dataset": f"{PREFIX}Day Rates"})

	# what is refused

	def test_what_a_spec_says_of_a_conversion_is_checked(self):
		cases = (
			({**metric(), "dataset": None, "step": "s"}, "on a DocType's or a Dataset's value"),
			(metric("count", field=None), "only a sum"),
			({**metric(), "date_field": None}, "give the value a date_field"),
			({**metric(), "convert": {"to": "usd", "rates": {"dataset": RATES}}}, "a currency code"),
			({**metric(), "convert": {"to": "USD"}}, "must be an object"),
			(
				{
					**metric(),
					"convert": {"to": "USD", "rates": {"doctype": "Currency Exchange", "dataset": RATES}},
				},
				"names one of a dataset and a doctype",
			),
		)
		for m, said in cases:
			m = {k: v for k, v in m.items() if v is not None}
			with self.subTest(said=said), self.assertRaisesRegex(SpecError, said):
				parse({"version": 2, "metrics": [m]})
			frappe.clear_last_message()

	def test_a_save_checks_the_field_the_date_and_the_rates(self):
		make()
		frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": f"{PREFIX}Not Rates",
				"query": "select 'USD' as code",
				"roles": [{"role": ROLE}],
			}
		).insert()
		cases = (
			(
				{**metric(), "convert": {"to": "USD", "rates": {"dataset": f"{PREFIX}Not Rates"}}},
				"holds no rates",
			),
			(
				{**metric(), "convert": {"to": "USD", "rates": {"dataset": f"{PREFIX}None"}}},
				"no Dataset of rates",
			),
			({**metric(), "field": "name"}, "not an amount"),
		)
		for m, said in cases:
			with self.subTest(said=said), self.assertRaisesRegex(frappe.ValidationError, said):
				frappe.analytics.engine.check(parse({"version": 2, "metrics": [m]}))
			frappe.clear_last_message()

	def test_it_dumps_as_read_and_an_old_value_dumps_as_before(self):
		spec = {"version": 2, "metrics": [metric()]}
		self.assertEqual(dump(parse(spec))["metrics"][0]["convert"], metric()["convert"])
		old = {"version": 1, "metrics": [{"key": "n", "label": "N", "doctype": "ToDo", "aggregate": "count"}]}
		self.assertEqual(dump(parse(old)), old)

	def test_a_saved_arithmetic_of_amounts_in_one_currency_converts_as_its_amounts(self):
		"""Ticket 220 (C1, N2): Amount - Credits, both said in `currency`, is an amount in it: it
		converts at each row's rate, and without convert it is one figure per currency. A column
		whose amounts say their currency in two columns is refused, naming them."""
		from frappe.analytics import columns
		from frappe.analytics.tests.test_saved_columns import save_column

		dataset(
			BILLS,
			["name", "amount", "credits", "currency", "fee", "fee_currency", "bill_date"],
			[(n, a, a / 10, c, 1.0, "USD", d) for n, a, c, d in BILL_ROWS],
			[
				column("name"),
				column("amount", "Currency", options="currency"),
				column("credits", "Currency", options="currency"),
				column("currency"),
				column("fee", "Currency", options="fee_currency"),
				column("fee_currency"),
				column("bill_date", "Date"),
			],
			roles=(ROLE,),
		)
		dataset(RATES, ["from_currency", "to_currency", "date", "exchange_rate"], RATE_ROWS, RATE_COLUMNS)
		try:
			save_column(BILLS, "net", {"arithmetic": "{amount} - {credits}", "format": "currency"})
			save_column(BILLS, "mixed", {"arithmetic": "{amount} - {fee}", "format": "currency"})
			columns.forget()
			result = run(metric(field="net"))
			self.assertAlmostEqual(result["rows"][0][0], sum(in_usd(b) * 0.9 for b in BILL_ROWS), places=6)
			self.assertEqual(result["columns"][0]["currency"], "USD")
			frappe.analytics.engine.check(parse({"version": 2, "metrics": [metric(field="net")]}))
			# not converted: one figure per currency, never one sum of them all
			self.fresh()
			plain = {k: v for k, v in metric(field="net").items() if k != "convert"}
			self.assertEqual(engine_run(plain)["refused"]["currencies"], ["EUR", "INR", "USD"])
			self.fresh()
			by = run(plain, group_by=["currency"])
			self.assertAlmostEqual({r[0]: r[1] for r in by["rows"]}["INR"], (8300 + 8400) * 0.9, places=6)
			# amounts said in two columns have no one rate
			for check in (
				lambda: frappe.analytics.engine.check(
					parse({"version": 2, "metrics": [metric(field="mixed")]})
				),
				lambda: run(metric(field="mixed")),
			):
				self.fresh()
				with self.assertRaisesRegex(frappe.ValidationError, "currency in one column.*fee_currency"):
					check()
				frappe.clear_last_message()
		finally:
			frappe.db.delete("Analytics Column", {"source": BILLS})
			columns.forget()

	def test_a_formula_adding_and_subtracting_amounts_is_an_amount_in_their_currency(self):
		"""Ticket 220 (L4): {a} - {b} of two amounts in USD, its format not said, is an amount in USD;
		a ratio of them is a number."""
		make()
		a, b = metric(), {**metric(), "key": "again"}
		for formula, fieldtype in (("{billed} - {again}", "Currency"), ("{billed} / {again}", "Float")):
			result = frappe.analytics.run({"version": 2, "metrics": [a, b, {"key": "f", "formula": formula}]})
			column = result["columns"][-1]
			self.assertEqual(column["fieldtype"], fieldtype, formula)
			if fieldtype == "Currency":
				self.assertEqual(column["currency"], "USD")

	def test_an_arithmetic_of_amounts_on_a_later_step_is_an_amount_in_their_currency(self):
		"""Ticket 220 (N3): a new column over a step's amounts in USD, its format not said, is an
		amount in USD, as a group and as a value."""
		make()
		spec = {
			"version": 2,
			"steps": {"by": {"metrics": [metric()], "group_by": ["currency"]}},
			"calculated": [{"key": "twice", "arithmetic": "{billed} * 2"}],
			"group_by": ["twice"],
			"metrics": [
				{"key": "n", "aggregate": "count", "step": "by"},
				{"key": "s", "aggregate": "sum", "field": "twice", "step": "by"},
			],
		}
		result = frappe.analytics.run(spec)
		group, _n, total = result["columns"]
		self.assertEqual((group["fieldtype"], group["currency"]), ("Currency", "USD"))
		self.assertEqual((total["fieldtype"], total["currency"]), ("Currency", "USD"))

	def test_a_converted_sum_by_a_titled_link_keeps_its_titles(self):
		"""Ticket 220, C3: the titles of a Link to a Dataset stay on a result converted to one
		currency, whose columns are said again for it (`said_in_each_currency`)."""
		make()
		dataset(
			"DC Payers",
			["name", "payer_name"],
			[("X", "Xavier Ltd"), ("Y", "Yara Inc")],
			[column("name"), column("payer_name")],
			key_column="name",
			title_column="payer_name",
		)
		dataset(
			"DC Payer Bills",
			["name", "amount", "currency", "bill_date", "payer"],
			[("Q1", 100.0, "USD", "2026-01-05", "X"), ("Q2", 8300.0, "INR", "2026-01-10", "Y")],
			[
				column("name"),
				column("amount", "Currency", options="currency"),
				column("currency"),
				column("bill_date", "Date"),
				column("payer", "Link", link_to="Dataset", options="DC Payers"),
			],
			roles=(ROLE,),
		)
		result = run(metric(dataset="DC Payer Bills"), group_by=["payer"])
		self.assertTrue(result.get("convert"))
		[group] = [c for c in result["columns"] if c["kind"] == "group"]
		self.assertEqual(group["titles"], {"X": "Xavier Ltd", "Y": "Yara Inc"})

	def test_another_value_of_a_converting_metric_converts_only_an_amount(self):
		"""Ticket 220, C4: a saved Metric in one currency read as another value keeps its conversion
		for an amount, and reads a date or a number as it is, not refused as no amount."""
		make()
		spec = {k: v for k, v in metric().items() if k != "key"}
		frappe.get_doc(
			{"doctype": "Metric", "metric_name": "DC Billed", "spec": json.dumps({"version": 2, **spec})}
		).insert()
		latest = engine_run({"key": "v", "metric": "DC Billed", "aggregate": "max", "field": "bill_date"})
		self.assertNotIn("convert", latest)
		self.assertEqual(str(latest["rows"][0][0]), "2026-02-20")
		summed = engine_run({"key": "v", "metric": "DC Billed", "aggregate": "sum", "field": "amount"})
		self.assertTrue(summed.get("convert"))
		self.assertAlmostEqual(summed["rows"][0][0], sum(in_usd(b) for b in BILL_ROWS))
