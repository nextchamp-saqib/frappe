# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Currency of Currency metrics, and rolling time ranges."""

import frappe
from frappe.analytics.engine import range_bounds, run
from frappe.analytics.spec import RollingRange, parse_range
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, getdate
from frappe.utils.data import get_first_day


class TestRollingTimespans(IntegrationTestCase):
	def test_rolling_last_year_starts_at_the_period_a_year_ago(self):
		start, end = range_bounds(RollingRange(1, "year"), "month")
		self.assertEqual(getdate(end), getdate())
		self.assertEqual(getdate(start), get_first_day(add_to_date(getdate(), years=-1)))

	def test_rolling_without_interval_starts_exactly_a_year_ago(self):
		start, _end = range_bounds(RollingRange(1, "year"), None)
		self.assertEqual(getdate(start), getdate(add_to_date(getdate(), years=-1)))

	def test_rolling_rejects_an_unknown_unit(self):
		self.assertRaises(frappe.ValidationError, parse_range, {"last": 1, "unit": "decade"})


class TestMixedCurrencies(IntegrationTestCase):
	"""A Currency metric's currency is read where its field's options say, as the formatter reads
	it; amounts in different currencies are one number each, never their sum. The fixture is the test's own: a ledger
	that holds a currency, and amounts whose options name it."""

	DOCTYPE = "AQC Amount"
	LEDGER = "AQC Ledger"
	READER = "aqc-reader@example.com"  # reads level 0 only: not an amount's own currency

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		currencies = frappe.get_all("Currency", filters={"enabled": 1}, pluck="name", limit=2)
		if len(currencies) < 2:
			currencies = frappe.get_all("Currency", pluck="name", order_by="name", limit=2)
		cls.currencies = sorted(currencies)
		for doctype in (cls.DOCTYPE, cls.LEDGER):
			if frappe.db.exists("DocType", doctype):
				frappe.delete_doc("DocType", doctype, force=True)
		if not frappe.db.exists("Role", "AQC Reader"):
			frappe.get_doc({"doctype": "Role", "role_name": "AQC Reader", "desk_access": 1}).insert()
		if not frappe.db.exists("User", cls.READER):
			frappe.get_doc(
				{"doctype": "User", "email": cls.READER, "first_name": "AQC", "send_welcome_email": 0}
			).insert()
		frappe.get_doc("User", cls.READER).add_roles("AQC Reader", "Desk User")
		permissions = [
			{"role": "System Manager", "read": 1, "write": 1, "create": 1},
			{"role": "System Manager", "read": 1, "permlevel": 1},
			{"role": "AQC Reader", "read": 1},
		]
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": cls.LEDGER,
				"module": "Core",
				"custom": 1,
				"autoname": "field:ledger_name",
				"fields": [
					{"fieldname": "ledger_name", "fieldtype": "Data", "label": "Name"},
					{
						"fieldname": "currency",
						"fieldtype": "Link",
						"options": "Currency",
						"label": "Currency",
					},
				],
				"permissions": permissions,
			}
		).insert()
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": cls.DOCTYPE,
				"module": "Core",
				"custom": 1,
				"autoname": "hash",
				"fields": [
					{"fieldname": "ledger", "fieldtype": "Link", "options": cls.LEDGER, "label": "Ledger"},
					{
						"fieldname": "currency",
						"fieldtype": "Link",
						"options": "Currency",
						"label": "Currency",
						"permlevel": 1,
					},
					{
						"fieldname": "amount",
						"fieldtype": "Currency",
						"options": f"{cls.LEDGER}:ledger:currency",
						"label": "Amount",
					},
					{
						"fieldname": "own_amount",
						"fieldtype": "Currency",
						"options": "currency",
						"label": "Own",
					},
					{"fieldname": "plain_amount", "fieldtype": "Currency", "label": "Plain"},
				],
				"permissions": permissions,
			}
		).insert()
		cls.ledgers, cls.amounts = [], []
		for currency in cls.currencies:
			ledger = frappe.get_doc(
				{"doctype": cls.LEDGER, "ledger_name": f"AQC {currency}", "currency": currency}
			).insert()
			cls.ledgers.append(ledger.name)
			cls.amounts.append(
				frappe.get_doc(
					{
						"doctype": cls.DOCTYPE,
						"ledger": ledger.name,
						"currency": currency,
						"amount": 10,
						"own_amount": 5,
						"plain_amount": 1,
					}
				)
				.insert()
				.name
			)

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		for doctype in (cls.DOCTYPE, cls.LEDGER):
			frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def metric(self, field="amount"):
		return {
			"label": "Amount",
			"doctype": self.DOCTYPE,
			"aggregate": "sum",
			"field": field,
			"format": "currency",
		}

	def test_two_currencies_are_never_one_number(self):
		result = run({"version": 1, "metrics": [self.metric()]})
		currency, amount = result["columns"]
		self.assertEqual(currency["name"], "ledger.currency")
		self.assertTrue(currency["currency_group"])
		self.assertEqual(amount["currency_field"], "ledger.currency")
		self.assertEqual(amount["currencies"], self.currencies)
		self.assertNotIn("currency", amount)
		self.assertNotIn("currency_split", result)
		self.assertEqual(sorted(map(tuple, result["rows"])), [(c, 10) for c in self.currencies])

	def test_a_formula_over_amounts_of_two_currencies_is_one_number_each(self):
		spec = {
			"version": 1,
			"metrics": [
				{
					"key": "each",
					"label": "Each",
					"formula": "{amount} / {n}",
					"format": "currency",
					"parts": [
						{**self.metric(), "key": "amount"},
						{"key": "n", "label": "N", "doctype": self.DOCTYPE, "aggregate": "count"},
					],
				}
			],
		}
		result = run(spec)
		self.assertEqual(result["columns"][-1]["currency_field"], "ledger.currency")
		self.assertEqual(sorted(map(tuple, result["rows"])), [(c, 10) for c in self.currencies])

	def test_a_share_of_two_currencies_is_a_share_within_each(self):
		metric = {**self.metric(), "show_as": "share_of_total"}
		result = run({"version": 1, "metrics": [metric], "group_by": ["name"]})
		self.assertEqual(sorted(row[-1] for row in result["rows"]), [100, 100])

	def test_a_top_n_of_two_currencies_is_a_top_n_within_each(self):
		# amounts of two currencies do not rank against each other: the limit keeps N of each
		metric = {**self.metric(), "key": "amount"}
		spec = {
			"version": 1,
			"metrics": [metric],
			"group_by": ["name"],
			"order_by": [{"by": "amount", "order": "desc"}],
			"limit": 1,
		}
		self.assertEqual(sorted(row[-2] for row in run(spec)["rows"]), self.currencies)

	def test_an_amount_of_two_currencies_beside_a_number_that_cannot_split_is_refused(self):
		count = {"key": "ledgers", "label": "Ledgers", "doctype": self.LEDGER, "aggregate": "count"}
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be split by their currency"):
			run({"version": 1, "metrics": [self.metric(), count]})
		frappe.clear_last_message()

	def test_rows_of_one_ledger_keep_its_currency(self):
		column = run(
			{"version": 1, "metrics": [self.metric()], "filters": [["ledger", "=", self.ledgers[1]]]}
		)["columns"][0]
		self.assertEqual(column["currency"], self.currencies[1])
		self.assertNotIn("mixed_currency", column)

	def test_options_that_name_a_field_of_the_row(self):
		column = run({"version": 1, "metrics": [self.metric("own_amount")]})["columns"][-1]
		self.assertEqual(column["currencies"], self.currencies)
		self.assertEqual(column["currency_field"], "currency")
		column = run(
			{
				"version": 1,
				"metrics": [self.metric("own_amount")],
				"filters": [["currency", "=", self.currencies[0]]],
			}
		)["columns"][0]
		self.assertEqual(column["currency"], self.currencies[0])

	def test_a_field_without_options_is_in_the_site_currency(self):
		column = run({"version": 1, "metrics": [self.metric("plain_amount")]})["columns"][0]
		self.assertEqual(column.get("currency"), frappe.db.get_default("currency"))
		self.assertNotIn("mixed_currency", column)

	def test_a_zero_amount_adds_no_currency_to_a_sum(self):
		zero = frappe.get_doc({"doctype": self.DOCTYPE, "ledger": self.ledgers[1], "amount": 0}).insert()
		column = run(
			{
				"version": 1,
				"metrics": [self.metric()],
				"filters": [["name", "in", [self.amounts[0], zero.name]]],
			}
		)["columns"][0]
		self.assertEqual(column["currency"], self.currencies[0])
		self.assertNotIn("mixed_currency", column)

	def test_amounts_in_currencies_the_user_may_not_read_are_never_added(self):
		frappe.set_user(self.READER)
		try:
			with self.assertRaisesRegex(frappe.ValidationError, "more than one currency") as refused:
				run({"version": 1, "metrics": [self.metric("own_amount")]})
		finally:
			frappe.set_user("Administrator")
			frappe.clear_last_message()
		# the refusal names no currency the reader may not read
		for currency in self.currencies:
			self.assertNotIn(currency, str(refused.exception))

	def test_amounts_in_one_currency_the_user_may_not_read_add_up_and_say_none(self):
		frappe.set_user(self.READER)
		try:
			result = run(
				{
					"version": 1,
					"metrics": [self.metric("own_amount")],
					"filters": [["name", "=", self.amounts[0]]],
				}
			)
		finally:
			frappe.set_user("Administrator")
		(column,) = result["columns"]
		self.assertNotIn("currencies", column)
		self.assertNotIn("currency", column)
		self.assertNotIn("currency_field", column)
		# printed as a number, not in the site's currency
		self.assertEqual((column["fieldtype"], column["format"]), ("Float", "Number"))
		self.assertEqual(result["rows"], [[5]])

	def test_groups_each_in_one_currency_the_user_may_not_read_stand(self):
		frappe.set_user(self.READER)
		try:
			result = run({"version": 1, "metrics": [self.metric("own_amount")], "group_by": ["ledger"]})
		finally:
			frappe.set_user("Administrator")
		column = result["columns"][-1]
		self.assertNotIn("currency", column)
		self.assertTrue(column["currency_unread"])
		self.assertEqual(sorted(map(tuple, result["rows"])), [(ledger, 5) for ledger in self.ledgers])

	def unread_plus_read(self, read_amount):
		return {
			"version": 1,
			"metrics": [
				{
					"key": "both",
					"label": "Both",
					"formula": "{own} + {read}",
					"format": "currency",
					"parts": [
						{
							**self.metric("own_amount"),
							"key": "own",
							"filters": [["name", "=", self.amounts[0]]],
						},
						{**self.metric(), "key": "read", "filters": [["name", "=", read_amount]]},
					],
				}
			],
		}

	def test_a_formula_adds_no_amounts_of_another_currency_to_ones_the_user_may_not_read(self):
		frappe.set_user(self.READER)
		try:
			with self.assertRaisesRegex(frappe.ValidationError, "more than one currency"):
				run(self.unread_plus_read(self.amounts[1]))
			same = run(self.unread_plus_read(self.amounts[0]))
		finally:
			frappe.set_user("Administrator")
			frappe.clear_last_message()
		(column,) = same["columns"]
		self.assertNotIn("currency", column)
		self.assertEqual(column["fieldtype"], "Float")
		self.assertEqual(same["rows"], [[15]])

	def test_a_step_of_amounts_the_user_may_not_read_the_currency_of_says_none(self):
		step = "AQC own by ledger"
		spec = {
			"version": 1,
			"metrics": [
				{
					"key": "total",
					"label": "Total",
					"aggregate": "sum",
					"step": step,
					"field": "own",
					"format": "currency",
				}
			],
			"steps": {
				step: {
					"metrics": [{**self.metric("own_amount"), "key": "own"}],
					"group_by": ["ledger"],
					"filters": [["name", "=", self.amounts[0]]],
				}
			},
		}
		frappe.set_user(self.READER)
		try:
			result = run(spec)
		finally:
			frappe.set_user("Administrator")
		(column,) = result["columns"]
		self.assertNotIn("currency", column)
		self.assertEqual((column["fieldtype"], column["format"]), ("Float", "Number"))
		self.assertEqual(result["rows"], [[5]])

	def test_flow_reads_the_currency_of_each_row(self):
		from frappe.analytics.flow_tools import insights_query
		from frappe.flow import ToolContext

		context = ToolContext(session_id="aqc-test", agent="Test Agent", user="Administrator")
		out = insights_query(spec={"version": 1, "metrics": [self.metric()]}, ctx=context)
		currency, amount = out["columns"]
		self.assertTrue(currency["currency_group"])
		self.assertEqual(amount["currency_field"], "ledger.currency")
		self.assertEqual(sorted(map(tuple, out["rows"])), [(c, 10) for c in self.currencies])

	def test_rows_name_where_each_amount_says_its_currency(self):
		from frappe.analytics.api import get_point_rows, get_rows

		frappe.set_user(self.READER)
		try:
			rows = get_rows(
				{
					"version": 1,
					"source": {"doctype": self.DOCTYPE},
					"columns": ["name", "amount", "own_amount", "plain_amount"],
				}
			)
			behind = get_point_rows({"version": 1, "metrics": [self.metric()]}, point={})
		finally:
			frappe.set_user("Administrator")

		for answer in (rows, behind):
			columns = {c["name"]: c for c in answer["columns"]}
			self.assertEqual(columns["amount"]["currency_field"], "ledger.currency")
			self.assertNotIn("ledger.currency", columns)
			currency = {r["name"]: r["ledger.currency"] for r in answer["rows"]}
			self.assertEqual([currency[name] for name in self.amounts], self.currencies)
		# the reader may not read the row's own currency (level 1), and the plain amount names none
		columns = {c["name"]: c for c in rows["columns"]}
		self.assertNotIn("currency_field", columns["own_amount"])
		self.assertNotIn("currency_field", columns["plain_amount"])

	def test_rows_name_a_currency_field_of_the_row_to_a_reader_of_it(self):
		from frappe.analytics.api import get_rows

		rows = get_rows(
			{"version": 1, "source": {"doctype": self.DOCTYPE}, "columns": ["name", "own_amount"]}
		)
		columns = {c["name"]: c for c in rows["columns"]}
		self.assertEqual(columns["own_amount"]["currency_field"], "currency")
		self.assertNotIn("currency", columns)
		currency = {r["name"]: r["currency"] for r in rows["rows"]}
		self.assertEqual([currency[name] for name in self.amounts], self.currencies)
