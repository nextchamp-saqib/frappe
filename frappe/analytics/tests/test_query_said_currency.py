# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A number whose field does not say its currency, said by the spec (`currency`): an amount in
every way a Currency field is. The fixture is the test's own and has ERPNext's `Bin` shape: a stock
value as a Float on a store, whose ledger (a company) says the currency."""

import json

import frappe
from frappe.analytics.engine import run
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import SpecError, dump, parse
from frappe.analytics.tests import metric_doc
from frappe.tests import IntegrationTestCase


class TestSaidCurrency(IntegrationTestCase):
	LEDGER = "AQS Ledger"  # a Company: it holds the currency
	STORE = "AQS Store"  # a Warehouse: it belongs to a ledger
	STOCK = "AQS Stock"  # a Bin: a value as a Float, with no field that says its currency
	READER = "aqs-reader@example.com"  # reads stock, not the store that names its ledger

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		currencies = frappe.get_all("Currency", filters={"enabled": 1}, pluck="name", limit=2)
		if len(currencies) < 2:
			currencies = frappe.get_all("Currency", pluck="name", order_by="name", limit=2)
		cls.currencies = sorted(currencies)
		for doctype in (cls.STOCK, cls.STORE, cls.LEDGER):
			if frappe.db.exists("DocType", doctype):
				frappe.delete_doc("DocType", doctype, force=True)
		if not frappe.db.exists("Role", "AQS Reader"):
			frappe.get_doc({"doctype": "Role", "role_name": "AQS Reader", "desk_access": 1}).insert()
		if not frappe.db.exists("User", cls.READER):
			frappe.get_doc(
				{"doctype": "User", "email": cls.READER, "first_name": "AQS", "send_welcome_email": 0}
			).insert()
		frappe.get_doc("User", cls.READER).add_roles("AQS Reader", "Desk User")
		manager = {"role": "System Manager", "read": 1, "write": 1, "create": 1}
		reader = {"role": "AQS Reader", "read": 1}

		def doctype(name, fields, permissions):
			frappe.get_doc(
				{
					"doctype": "DocType",
					"name": name,
					"module": "Core",
					"custom": 1,
					"autoname": "hash",
					"fields": fields,
					"permissions": permissions,
				}
			).insert()

		doctype(
			cls.LEDGER,
			[{"fieldname": "currency", "fieldtype": "Link", "options": "Currency", "label": "Currency"}],
			[manager],
		)
		doctype(
			cls.STORE,
			[{"fieldname": "ledger", "fieldtype": "Link", "options": cls.LEDGER, "label": "Ledger"}],
			[manager],
		)
		doctype(
			cls.STOCK,
			[
				{"fieldname": "store", "fieldtype": "Link", "options": cls.STORE, "label": "Store"},
				{"fieldname": "stock_value", "fieldtype": "Float", "label": "Stock Value"},
				{"fieldname": "qty", "fieldtype": "Float", "label": "Qty"},
				# a Currency field that does not say its currency, as 61 of ERPNext's do
				{"fieldname": "plain_value", "fieldtype": "Currency", "label": "Plain Value"},
				{"fieldname": "currency", "fieldtype": "Link", "options": "Currency", "label": "Currency"},
				{
					"fieldname": "own_value",
					"fieldtype": "Currency",
					"options": "currency",
					"label": "Own Value",
				},
			],
			[manager, reader],
		)
		cls.ledgers, cls.stores = [], []
		# two stores per ledger: values 10 and 20 in the first currency, 100 and 200 in the second
		for k, currency in enumerate(cls.currencies):
			ledger = frappe.get_doc({"doctype": cls.LEDGER, "currency": currency}).insert().name
			cls.ledgers.append(ledger)
			for value in (10, 20):
				store = frappe.get_doc({"doctype": cls.STORE, "ledger": ledger}).insert().name
				cls.stores.append(store)
				frappe.get_doc(
					{
						"doctype": cls.STOCK,
						"store": store,
						"stock_value": value * 10**k,
						"qty": 2,
						"plain_value": value * 10**k,
						"currency": currency,
						"own_value": 1,
					}
				).insert()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		for doctype in (cls.STOCK, cls.STORE, cls.LEDGER):
			frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	PATH = "store.ledger.currency"

	def value(self, **over):
		return {
			"label": "Stock Value",
			"doctype": self.STOCK,
			"aggregate": "sum",
			"field": "stock_value",
			"currency": self.PATH,
			**over,
		}

	def spec(self, *metrics, **over):
		return {"version": 1, "metrics": list(metrics or [self.value()]), **over}

	def oracle(self, by: str) -> dict:
		"""The sum of stock value per ledger or per currency, read by Python from the records."""
		out = {}
		for row in frappe.get_all(self.STOCK, fields=["store", "stock_value"]):
			ledger = frappe.db.get_value(self.STORE, row.store, "ledger")
			key = ledger if by == "ledger" else frappe.db.get_value(self.LEDGER, ledger, "currency")
			out[key] = out.get(key, 0) + row.stock_value
		return out

	def by_group(self, result, group: str) -> dict:
		at = [c["name"] for c in result["columns"]].index(group)
		return {row[at]: row[-1] for row in result["rows"]}

	def as_reader(self, spec) -> dict:
		frappe.set_user(self.READER)
		try:
			return run(spec)
		finally:
			frappe.set_user("Administrator")

	def ledger_stores(self, k: int) -> list:
		return self.stores[2 * k : 2 * k + 2]

	# the key as the spec reads it

	def test_the_key_round_trips_and_makes_an_amount(self):
		spec = parse(self.spec())
		self.assertEqual((spec.metrics[0].currency, spec.metrics[0].format), (self.PATH, "currency"))
		self.assertEqual(dump(spec)["metrics"][0]["currency"], self.PATH)
		self.assertEqual(parse(self.spec(self.value(currency="USD"))).metrics[0].currency, "USD")

	def test_a_count_a_percent_and_a_steps_value_say_no_currency(self):
		for value, says in (
			(self.value(aggregate="count", field=None), "a count is not an amount"),
			(self.value(format="percent"), "a percent has no currency"),
		):
			with self.assertRaisesRegex(SpecError, says):
				parse(self.spec(value))
		step = {"key": "t", "label": "T", "aggregate": "sum", "step": "s", "field": "v", "currency": "USD"}
		with self.assertRaisesRegex(SpecError, "says its currency in the step"):
			parse(self.spec(step, steps={"s": self.spec()}))

	# one currency, two, and the ways

	def test_one_currency_is_formatted_in_it_with_no_refusal(self):
		result = run(self.spec(filters=[["store", "in", self.ledger_stores(1)]]))
		(column,) = result["columns"]
		self.assertEqual((column["fieldtype"], column["currency"]), ("Currency", self.currencies[1]))
		self.assertEqual(result["rows"], [[300]])

	def test_two_currencies_are_refused_and_each_way_reads_them_apart(self):
		result = run(self.spec())
		self.assertEqual(result["rows"], [])
		refused = result["refused"]
		self.assertEqual(refused["reason"], "several_currencies")
		self.assertEqual(refused["currencies"], self.currencies)
		ways = {w["way"]: w for w in refused["ways"]}
		self.assertEqual(list(ways), ["per_currency", "per_company"])
		self.assertEqual(ways["per_currency"]["spec"]["group_by"], [self.PATH])
		self.assertEqual(ways["per_company"]["spec"]["group_by"], ["store.ledger"])
		per_currency = run(ways["per_currency"]["spec"])
		self.assertEqual(per_currency["columns"][-1]["currency_field"], self.PATH)
		self.assertEqual(self.by_group(per_currency, self.PATH), self.oracle("currency"))
		per_ledger = run(ways["per_company"]["spec"])
		self.assertEqual(per_ledger["columns"][-1]["currency_by"]["field"], "store.ledger")
		self.assertEqual(self.by_group(per_ledger, "store.ledger"), self.oracle("ledger"))

	def test_an_average_is_an_amount_too(self):
		self.assertEqual(
			run(self.spec(self.value(aggregate="avg")))["refused"]["reason"], "several_currencies"
		)
		result = run(self.spec(self.value(aggregate="avg"), group_by=["store.ledger"]))
		self.assertEqual(self.by_group(result, "store.ledger"), {self.ledgers[0]: 15, self.ledgers[1]: 150})

	def test_a_code_says_one_currency_whatever_the_rows(self):
		result = run(self.spec(self.value(currency=self.currencies[0])))
		(column,) = result["columns"]
		self.assertEqual(column["currency"], self.currencies[0])
		self.assertEqual(result["rows"], [[330]])
		with self.assertRaisesRegex(frappe.ValidationError, "is not a currency"):
			run(self.spec(self.value(currency="QQQ")))

	def test_a_field_that_holds_no_currency_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "does not say a currency"):
			run(self.spec(self.value(currency="qty")))
		with self.assertRaisesRegex(frappe.ValidationError, "has no field"):
			run(self.spec(self.value(currency="store.nothing")))

	def test_a_currency_field_that_does_not_say_its_currency_takes_the_key(self):
		self.assertNotIn("refused", run(self.spec(self.value(field="plain_value", currency=None))))
		refused = run(self.spec(self.value(field="plain_value")))["refused"]
		self.assertEqual(refused["currencies"], self.currencies)

	def test_a_field_that_says_its_currency_is_not_said_twice(self):
		from frappe.analytics.engine import check

		spec = self.spec(self.value(field="own_value", currency="USD"))
		with self.assertRaisesRegex(frappe.ValidationError, "says its currency already"):
			check(parse(spec))
		# a spec saved before the field said it runs on the field's own: Customize Form breaks nothing
		self.assertEqual(run(spec)["refused"]["currencies"], self.currencies)

	# permissions

	def test_a_reader_who_may_not_read_the_store_is_refused_even_in_one_currency(self):
		# the framework does not join a DocType the reader may not read: the currencies cannot be
		# counted, so even one store's number does not stand
		for spec in (self.spec(filters=[["store", "in", self.ledger_stores(0)]]), self.spec()):
			result = self.as_reader(spec)
			self.assertEqual(result["rows"], [])
			self.assertNotIn("currencies", result["refused"])
			self.assertIn("may not read", result["refused"]["says"])
			# no way groups by what the reader may not read
			self.assertEqual(result["refused"]["ways"], [])

	# a new column, a Metric, a chart and a step

	def test_a_new_column_over_a_float_is_an_amount_where_it_says_so(self):
		column = {"key": "worth", "label": "Worth", "arithmetic": "{stock_value} * 2", "format": "currency"}
		value = {
			"key": "total",
			"label": "Total",
			"doctype": self.STOCK,
			"aggregate": "sum",
			"field": "worth",
		}
		plain = run(self.spec(value, calculated=[column]))
		self.assertEqual(plain["rows"], [[660]])
		said = run(self.spec(value, calculated=[{**column, "currency": self.PATH}]))
		self.assertEqual(said["refused"]["currencies"], self.currencies)
		# the key alone makes it an amount, as on a value
		alone = {k: v for k, v in column.items() if k != "format"}
		said = run(self.spec(value, calculated=[{**alone, "currency": self.PATH}]))
		self.assertEqual(said["refused"]["currencies"], self.currencies)
		grouped = run(self.spec(value, calculated=[{**column, "currency": self.PATH}], group_by=[self.PATH]))
		self.assertEqual(
			self.by_group(grouped, self.PATH), {c: 2 * v for c, v in self.oracle("currency").items()}
		)

	def test_an_amount_whose_currency_nothing_says_is_given_none(self):
		# not the site's default currency: on a site of two currencies it labels the other's amounts
		# in it (ticket 171, case NC09); only a Currency field whose options say nothing is in the
		# site's currency, as Desk prints it
		worth = {"key": "worth", "label": "Worth", "arithmetic": "{stock_value} * 1", "format": "currency"}
		total = {
			"key": "total",
			"label": "Total",
			"doctype": self.STOCK,
			"aggregate": "sum",
			"field": "worth",
		}
		times_one = {
			"key": "f",
			"label": "F",
			"formula": "{v} * 1",
			"format": "currency",
			"parts": [{**self.value(), "currency": None, "key": "v"}],
		}
		for spec in (
			self.spec(total, calculated=[worth]),
			self.spec(self.value(currency=None, format="currency")),
			self.spec(times_one),
		):
			for result in (run(spec), self.as_reader(spec)):
				self.assertEqual(result["rows"], [[330]])
				column = result["columns"][-1]
				self.assertNotIn("currency", column)
				self.assertEqual((column["fieldtype"], column["format"]), ("Float", "Number"))
		site = frappe.db.get_default("currency")
		column = run(self.spec(self.value(field="plain_value", currency=None)))["columns"][-1]
		self.assertEqual((column["fieldtype"], column.get("currency")), ("Currency", site))
		# an amount that says its currency, over rows that add none: still an amount, in no currency
		none = run(self.spec(self.value(field="own_value", currency=None), filters=[["qty", "=", -1]]))
		self.assertEqual(
			(none["columns"][-1]["fieldtype"], none["columns"][-1].get("currency")), ("Currency", None)
		)

	def test_a_metric_carries_the_key_to_a_chart_and_a_dashboard(self):
		from frappe.analytics import api

		metric = frappe.get_doc(
			metric_doc(
				"AQS Stock Value",
				{"doctype": self.STOCK, "aggregate": "sum", "field": "stock_value", "currency": self.PATH},
			)
		).insert()
		self.addCleanup(frappe.delete_doc, "Metric", metric.name, force=True)
		# an aggregate that says where its currency is read is an amount
		self.assertEqual(json.loads(metric.spec)["format"], "currency")
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "AQS Stock",
				"chart_type": "Number",
				"spec": frappe.as_json({"version": 1, "metrics": [{"metric": metric.name}]}),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": "AQS Dashboard",
				"items": [{"item_type": "Chart", "chart": chart.name, "width": "Half"}],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", dashboard.name, force=True)
		data = page_api.get_chart_data(chart.name, dashboard=dashboard.name)
		self.assertEqual(data["result"]["refused"]["currencies"], self.currencies)
		taken = page_api.get_chart_data(chart.name, dashboard=dashboard.name, way="per_company")["result"]
		self.assertEqual(self.by_group(taken, "store.ledger"), self.oracle("ledger"))
		with self.assertRaisesRegex(frappe.ValidationError, "says its currency already"):
			frappe.get_doc(metric_doc("AQS Own", {**json.loads(metric.spec), "field": "own_value"})).insert()

	def test_a_later_step_reads_the_currency_an_earlier_step_says(self):
		inner = {"metrics": [self.value()], "group_by": ["store.ledger"]}
		outer = {
			"key": "total",
			"label": "Total",
			"aggregate": "sum",
			"step": "first",
			"field": "stock_value",
		}
		refused = run(self.spec(outer, steps={"first": inner}))["refused"]
		self.assertEqual(refused["currencies"], self.currencies)
		apart = run(self.spec(outer, steps={"first": inner}, group_by=["store_ledger"]))
		self.assertEqual(apart["columns"][-1]["currency_by"]["field"], "store_ledger")
		self.assertEqual(self.by_group(apart, "store_ledger"), self.oracle("ledger"))

	def test_describe_source_says_which_currency_fields_say_no_currency(self):
		from frappe.analytics.page.insights.api import describe_source

		fields = {f["fieldname"]: f for f in describe_source({"doctype": self.STOCK})["fields"]}
		self.assertIs(fields["plain_value"]["says_currency"], False)
		self.assertNotIn("says_currency", fields["own_value"])
		# a Float is a number: only a person says it is money
		self.assertNotIn("says_currency", fields["stock_value"])

	def test_the_rows_behind_a_value_print_in_the_currency_it_says(self):
		from frappe.analytics.page.insights.api import get_point_rows

		behind = get_point_rows(self.spec(), point={})
		(column,) = [c for c in behind["columns"] if c["name"] == "stock_value"]
		self.assertEqual((column["fieldtype"], column["currency_field"]), ("Currency", self.PATH))
		self.assertEqual(
			sorted(r[self.PATH] for r in behind["rows"]),
			sorted([self.currencies[0]] * 2 + [self.currencies[1]] * 2),
		)
