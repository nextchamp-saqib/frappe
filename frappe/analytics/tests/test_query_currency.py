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
	LINE = "AQC Amount Line"  # a child row of an amount: its currency is read through the parent
	ENTRY = "AQC Entry"  # links to an amount: its amounts are a linked record's
	READER = "aqc-reader@example.com"  # reads level 0 only: not an amount's own currency

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		currencies = frappe.get_all("Currency", filters={"enabled": 1}, pluck="name", limit=2)
		if len(currencies) < 2:
			currencies = frappe.get_all("Currency", pluck="name", order_by="name", limit=2)
		cls.currencies = sorted(currencies)
		for doctype in (cls.ENTRY, cls.DOCTYPE, cls.LINE, cls.LEDGER):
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
				"name": cls.LINE,
				"module": "Core",
				"custom": 1,
				"istable": 1,
				"fields": [
					{
						"fieldname": "line_amount",
						"fieldtype": "Currency",
						"options": f"{cls.LEDGER}:ledger:currency",
						"label": "Line Amount",
					},
					{
						"fieldname": "line_own",
						"fieldtype": "Currency",
						"options": "currency",
						"label": "Line Own",
					},
				],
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
					{"fieldname": "lines", "fieldtype": "Table", "options": cls.LINE, "label": "Lines"},
				],
				"permissions": permissions,
			}
		).insert()
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": cls.ENTRY,
				"module": "Core",
				"custom": 1,
				"autoname": "hash",
				"fields": [
					{"fieldname": "of_amount", "fieldtype": "Link", "options": cls.DOCTYPE, "label": "Of"},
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
						"lines": [{"line_amount": 3, "line_own": 2}],
					}
				)
				.insert()
				.name
			)
			frappe.get_doc({"doctype": cls.ENTRY, "of_amount": cls.amounts[-1]}).insert()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		for doctype in (cls.ENTRY, cls.DOCTYPE, cls.LINE, cls.LEDGER):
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

	# a child row's amount, a linked record's, a top N, a later step (ticket 97)

	def child_metric(self, field="line_amount"):
		return {**self.metric(field), "doctype": self.LINE, "parent_doctype": self.DOCTYPE}

	def linked_metric(self, field="amount"):
		return {**self.metric(f"of_amount.{field}"), "doctype": self.ENTRY}

	def test_a_child_rows_amount_reads_its_currency_through_its_parent(self):
		# the row has no ledger: Desk reads the currency of the parent's, and so does the engine
		result = run({"version": 1, "metrics": [self.child_metric()]})
		currency, amount = result["columns"]
		self.assertEqual(currency["name"], "parent.ledger.currency")
		self.assertEqual(amount["currency_field"], "parent.ledger.currency")
		self.assertEqual(sorted(map(tuple, result["rows"])), [(c, 3) for c in self.currencies])

	def test_a_linked_records_amount_is_one_number_a_currency(self):
		result = run({"version": 1, "metrics": [self.linked_metric()]})
		self.assertEqual(result["columns"][-1]["currency_field"], "of_amount.ledger.currency")
		self.assertEqual(sorted(map(tuple, result["rows"])), [(c, 10) for c in self.currencies])

	def test_a_top_n_ranks_each_currency_alone(self):
		first, second = self.ledgers
		made = [
			frappe.get_doc({"doctype": self.DOCTYPE, "ledger": ledger, "amount": amount}).insert().name
			for ledger, amount in ((first, 20), (second, 15), (first, 1))
		]
		spec = {
			"version": 1,
			"metrics": [{**self.metric(), "key": "amount"}],
			"group_by": ["name"],
			"filters": [["name", "in", made]],
			"order_by": [{"by": "amount", "order": "desc"}],
		}
		try:
			ranked = run(spec)["rows"]
			top = run({**spec, "limit": 1})["rows"]
		finally:
			for name in made:
				frappe.delete_doc(self.DOCTYPE, name, force=True)
		# never 20, 15, 1: a dollar does not rank against a rupee
		self.assertEqual(
			[row[1:] for row in ranked],
			[[self.currencies[0], 20], [self.currencies[0], 1], [self.currencies[1], 15]],
		)
		self.assertEqual([row[1:] for row in top], [[self.currencies[0], 20], [self.currencies[1], 15]])

	def two_steps(self, outer: dict, filters=()):
		return {
			"version": 1,
			"metrics": [
				{
					"key": "total",
					"label": "Total",
					"aggregate": "sum",
					"step": "first",
					"field": "amount",
					"format": "currency",
					**outer,
				}
			],
			"steps": {
				"first": {
					"metrics": [{**self.metric(), "key": "amount"}],
					"group_by": ["name"],
					"filters": list(filters),
				}
			},
		}

	def test_a_step_names_no_currency_its_earlier_step_splits_by(self):
		from frappe.analytics.api import describe_source

		# the earlier step mixes currencies, or a filter leaves one: the answer is the same either way
		for filters in ((), [["ledger", "=", self.ledgers[0]]]):
			spec = self.two_steps({}, filters)
			fields = describe_source({"step": "first"}, spec["steps"])["fields"]
			self.assertEqual([f["fieldname"] for f in fields], ["name", "amount"])
			with self.assertRaisesRegex(frappe.ValidationError, "kept apart by currency"):
				run({**spec, "group_by": ["ledger_currency"]})
			frappe.clear_last_message()

	def test_a_later_steps_amount_splits_by_currency_on_its_own(self):
		result = run(self.two_steps({}))
		self.assertTrue(result["columns"][0]["currency_group"])
		self.assertEqual(sorted(map(tuple, result["rows"])), [(c, 10) for c in self.currencies])
		one = run(self.two_steps({}, [["ledger", "=", self.ledgers[0]]]))
		self.assertEqual(one["columns"][0]["currency"], self.currencies[0])
		self.assertEqual(one["rows"], [[10]])

	def test_the_rows_behind_a_point_of_one_currency_are_that_currencys(self):
		from frappe.analytics.api import get_point_rows

		for metric, path in (
			(self.metric(), "ledger.currency"),
			(self.child_metric(), "parent.ledger.currency"),
		):
			for currency in self.currencies:
				behind = get_point_rows(
					{"version": 1, "metrics": [metric]}, point={"group": {path: currency}}
				)
				self.assertEqual({r[path] for r in behind["rows"]}, {currency})

	def test_a_currency_the_user_may_read_the_link_to_but_not_the_field_of_is_unread(self):
		# the reader may read the line's parent but not its currency (level 1)
		frappe.set_user(self.READER)
		try:
			with self.assertRaisesRegex(frappe.ValidationError, "more than one currency"):
				run({"version": 1, "metrics": [self.child_metric("line_own")]})
			result = run({"version": 1, "metrics": [self.child_metric("line_own")], "group_by": ["parent"]})
		finally:
			frappe.set_user("Administrator")
			frappe.clear_last_message()
		self.assertTrue(result["columns"][-1]["currency_unread"])
		self.assertEqual(sorted(row[-1] for row in result["rows"]), [2, 2])

	def test_a_later_step_adds_no_amounts_of_currencies_the_user_may_not_read(self):
		spec = self.two_steps({})
		spec["steps"]["first"]["metrics"] = [{**self.metric("own_amount"), "key": "amount"}]
		frappe.set_user(self.READER)
		try:
			with self.assertRaisesRegex(frappe.ValidationError, "more than one currency"):
				run(spec)
		finally:
			frappe.set_user("Administrator")
			frappe.clear_last_message()

	def test_a_list_names_the_currency_of_a_linked_records_amount(self):
		from frappe.analytics.api import get_rows

		rows = get_rows(
			{"version": 1, "source": {"doctype": self.ENTRY}, "columns": ["name", "of_amount.amount"]}
		)
		columns = {c["name"]: c for c in rows["columns"]}
		self.assertEqual(columns["of_amount.amount"]["currency_field"], "of_amount.ledger.currency")
		self.assertEqual(sorted(r["of_amount.ledger.currency"] for r in rows["rows"]), self.currencies)

	def test_every_number_over_two_currencies_is_one_a_currency_or_refused(self):
		"""The sweep: every aggregate, on a field of the row, of its parent and of a linked record,
		in one step and in two, with a top N and without, as a user who may and who may not read
		the currency. Each record holds the same amounts, so each currency's answer is one record's."""
		places = {
			# where: (the metric on an amount, its value; on an amount of an unread currency, its value;
			# the field that keeps to the fixture's own records)
			"own": (self.metric, "amount", 10, "own_amount", 5, "name"),
			"child": (self.child_metric, "line_amount", 3, "line_own", 2, "parent"),
			"linked": (self.linked_metric, "amount", 10, "own_amount", 5, "of_amount"),
		}
		aggregates = ("sum", "avg", "min", "max", "share", "formula", "arithmetic")
		for place, (make, field, value, unread_field, unread_value, of) in places.items():
			for aggregate in aggregates:
				for steps in (1, 2):
					for top in (False, True):
						for reads in (True, False):
							case = f"{place} {aggregate} steps={steps} top={top} reads={reads}"
							with self.subTest(case):
								spec, expected = self.sweep_case(
									make,
									field if reads else unread_field,
									value if reads else unread_value,
									aggregate,
									steps,
									top,
									[[of, "in", self.amounts]],
								)
								self.check_sweep_case(spec, expected, reads)

	def sweep_case(self, make, field, value, aggregate, steps, top, filters):
		def number(metric_field, how):
			base = {**make(metric_field), "key": "x", "label": "X"}
			if how == "share":
				return {**base, "show_as": "share_of_total"}, 100
			if how == "formula":
				count = {k: v for k, v in base.items() if k in ("doctype", "parent_doctype")}
				parts = [{**base, "key": "a"}, {**count, "key": "n", "label": "N", "aggregate": "count"}]
				return {
					"key": "x",
					"label": "X",
					"formula": "{a} / {n}",
					"format": "currency",
					"parts": parts,
				}, value
			if how == "arithmetic":
				return {**base, "field": "twice"}, 2 * value
			return {**base, "aggregate": how}, value

		path = make(field)["field"]
		calculated = [
			{"key": "twice", "label": "Twice", "arithmetic": f"{{{path}}} * 2", "format": "currency"}
		]
		ranked = {"group_by": ["name"], "order_by": [{"by": "x", "order": "desc"}], "limit": 1}
		if steps == 1:
			metric, expected = number(field, aggregate)
			spec = {"version": 1, "metrics": [metric], "calculated": calculated, "filters": filters}
			return ({**spec, **ranked} if top else spec), expected
		inner, inner_value = number(field, "sum" if aggregate == "share" else aggregate)
		first = {"metrics": [inner], "calculated": calculated, "group_by": ["name"], "filters": filters}
		outer = {"key": "x", "label": "X", "step": "first", "field": "x", "format": "currency"}
		if aggregate == "share":
			outer, expected = {**outer, "aggregate": "sum", "show_as": "share_of_total"}, 100
		else:
			outer["aggregate"] = aggregate if aggregate in ("avg", "min", "max") else "sum"
			expected = inner_value
		spec = {"version": 1, "metrics": [outer], "steps": {"first": first}}
		return ({**spec, **ranked} if top else spec), expected

	def check_sweep_case(self, spec, expected, reads):
		if reads:
			result = run(spec)
		else:
			frappe.set_user(self.READER)
			try:
				result = run(spec)
			except frappe.ValidationError as refused:
				self.assertIn("currenc", str(refused))
				return
			finally:
				frappe.set_user("Administrator")
				frappe.clear_last_message()
			# each number is one currency's, and they are of two: none stands that adds or ranks them
			self.fail(f"a number of amounts the user may not read the currency of: {result['rows']}")
		names = [c["name"] for c in result["columns"]]
		currency = [i for i, c in enumerate(result["columns"]) if c.get("currency_group")]
		self.assertEqual(len(currency), 1, names)
		self.assertEqual(sorted(row[currency[0]] for row in result["rows"]), self.currencies)
		self.assertEqual([row[-1] for row in result["rows"]], [expected, expected])

	def test_a_later_step_may_filter_to_one_currency(self):
		# what the refusal of two currencies asks for: a filter on the field that says the currency
		spec = self.two_steps({})
		spec["steps"]["first"]["metrics"] = [{**self.metric("own_amount"), "key": "amount"}]
		result = run({**spec, "filters": [["currency", "=", self.currencies[0]]]})
		self.assertEqual(result["rows"], [[self.currencies[0], 5]])

	def test_the_rows_behind_a_point_keep_a_currency_the_spec_groups_by(self):
		from frappe.analytics.api import get_point_rows

		spec = {"version": 1, "metrics": [self.metric()], "group_by": ["ledger.currency"]}
		behind = get_point_rows(spec, point={"group": {"ledger.currency": self.currencies[0]}})
		self.assertIn("ledger.currency", [c["name"] for c in behind["columns"]])
		self.assertEqual({r["ledger.currency"] for r in behind["rows"]}, {self.currencies[0]})
