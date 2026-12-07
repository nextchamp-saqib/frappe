# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Currency of Currency metrics, and rolling time ranges."""

from unittest.mock import patch

import frappe
from frappe.analytics.engine import RunOptions, run, totals
from frappe.analytics.periods import range_bounds
from frappe.analytics.spec import RollingRange, parse, parse_range
from frappe.analytics.steps import column_name
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, getdate
from frappe.utils.data import get_first_day


class TestRollingTimespans(IntegrationTestCase):
	def test_rolling_last_year_starts_exactly_a_year_ago(self):
		with self.freeze_time("2026-11-30"):
			start, end = range_bounds(RollingRange(1, "year"))
		self.assertEqual((start, end), (getdate("2025-11-30"), getdate("2026-11-30")))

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
					{
						"fieldname": "base_line_own",
						"fieldtype": "Currency",
						"options": f"{cls.LEDGER}:ledger:currency",
						"label": "Base Line Own",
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
					{
						"fieldname": "base_own_amount",
						"fieldtype": "Currency",
						"options": f"{cls.LEDGER}:ledger:currency",
						"label": "Base Own",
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
						"base_own_amount": 7,
						"plain_amount": 1,
						"lines": [{"line_amount": 3, "line_own": 2, "base_line_own": 4}],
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

	def refused(self, spec) -> dict:
		"""The refusal of a spec that would add amounts of several currencies: no rows, no number."""
		result = run(spec)
		self.assertEqual(result["rows"], [], result)
		self.assertEqual(result["refused"]["reason"], "several_currencies")
		return result["refused"]

	def ways(self, refused) -> dict:
		return {w["way"]: w for w in refused["ways"]}

	def by_group(self, result, group: str) -> dict:
		"""A result's last column by the values of one group."""
		at = [c["name"] for c in result["columns"]].index(group)
		return {row[at]: row[-1] for row in result["rows"]}

	def test_two_currencies_are_refused_with_the_two_ways(self):
		refused = self.refused({"version": 1, "metrics": [{**self.metric(), "key": "amount"}]})
		self.assertEqual(refused["metrics"], ["amount"])
		self.assertEqual(refused["currencies"], self.currencies)
		self.assertTrue(refused["says"].startswith("Amount adds amounts in "), refused["says"])
		ways = self.ways(refused)
		self.assertEqual(list(ways), ["per_currency", "per_company"])

		per_currency = ways["per_currency"]
		self.assertEqual(per_currency["label"], "One number per currency")
		self.assertEqual(per_currency["spec"]["group_by"], ["ledger.currency"])
		result = run(per_currency["spec"])
		currency, amount = result["columns"]
		self.assertTrue(currency["currency_group"])
		self.assertEqual(amount["currency_field"], "ledger.currency")
		self.assertEqual(self.by_group(result, "ledger.currency"), dict.fromkeys(self.currencies, 10))

		per_ledger = ways["per_company"]
		self.assertEqual(per_ledger["label"], "In each ledger's currency")
		self.assertEqual(per_ledger["spec"]["group_by"], ["ledger"])
		self.assertEqual(
			per_ledger["leads_to"],
			f"AQC {self.currencies[0]} in {self.symbol(0)}, AQC {self.currencies[1]} in {self.symbol(1)}",
		)
		sent = []
		real = frappe.db.sql
		with patch.object(frappe.db, "sql", lambda q, *a, **k: sent.append(str(q)) or real(q, *a, **k)):
			result = run(per_ledger["spec"])
		# each ledger's currency is read from the rows of its number, not by a scan of its own
		self.assertFalse([q for q in sent if "DISTINCT" in q.upper()])
		ledger, amount = result["columns"]
		self.assertTrue(ledger["currency_group"])
		self.assertNotIn("currency_field", amount)
		self.assertEqual(
			amount["currency_by"],
			{"field": "ledger", "currencies": dict(zip(self.ledgers, self.currencies, strict=True))},
		)
		self.assertEqual(self.by_group(result, "ledger"), dict.fromkeys(self.ledgers, 10))

	def test_a_refused_result_says_the_currencies_of_a_number_per_ledger(self):
		per_ledger = self.metric(field="amount")
		alone = run({"version": 1, "metrics": [per_ledger], "group_by": ["ledger"]})
		# beside it, amounts in each row's own currency that no group keeps apart
		own = {**self.metric(field="own_amount"), "key": "own", "label": "Own"}
		refused = run({"version": 1, "metrics": [per_ledger, own], "group_by": ["ledger"]})
		self.assertTrue(refused["refused"])
		self.assertEqual(refused["columns"][1], alone["columns"][1])

	def symbol(self, i: int) -> str:
		symbols = [frappe.db.get_value("Currency", c, "symbol") or c for c in self.currencies]
		return symbols[i] if len(set(symbols)) == 2 else self.currencies[i]

	def test_an_amount_in_its_documents_currency_is_read_as_its_twin_in_each_ledger(self):
		spec = {
			"version": 1,
			"metrics": [self.metric("own_amount")],
			"filters": [["name", "in", self.amounts]],
		}
		refused = self.refused(spec)
		ways = self.ways(refused)
		self.assertEqual(ways["per_currency"]["spec"]["group_by"], ["currency"])
		per_ledger = ways["per_company"]
		# named by what it does, as a way that reads no twin is (critic 5 A-3), not by the amount
		self.assertEqual(per_ledger["label"], "In each ledger's currency")
		self.assertIn("reads Base Own in place of Own", per_ledger["changes"])
		self.assertEqual(per_ledger["spec"]["metrics"][0]["field"], "base_own_amount")
		self.assertEqual(self.by_group(run(per_ledger["spec"]), "ledger"), dict.fromkeys(self.ledgers, 7))
		self.assertEqual(
			self.by_group(run(ways["per_currency"]["spec"]), "currency"), dict.fromkeys(self.currencies, 5)
		)

	def test_a_formula_over_amounts_of_two_currencies_is_refused_and_read_apart(self):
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
		ways = self.ways(self.refused(spec))
		result = run(ways["per_currency"]["spec"])
		self.assertEqual(result["columns"][-1]["currency_field"], "ledger.currency")
		self.assertEqual(self.by_group(result, "ledger.currency"), dict.fromkeys(self.currencies, 10))
		self.assertEqual(
			self.by_group(run(ways["per_company"]["spec"]), "ledger"), dict.fromkeys(self.ledgers, 10)
		)

	def formula(self, formula, parts, fmt="currency"):
		return {
			"version": 1,
			"metrics": [{"key": "f", "label": "F", "formula": formula, "format": fmt, "parts": parts}],
		}

	def test_a_formula_of_any_format_adds_no_amounts_of_two_currencies(self):
		parts = [
			{**self.metric(), "key": key, "filters": [["ledger", "=", ledger]]}
			for key, ledger in zip(("a", "b"), self.ledgers, strict=True)
		]
		for fmt in ("number", "percent", "currency"):
			refused = self.refused(self.formula("{a} + {b}", parts, fmt))
			self.assertEqual(refused["currencies"], self.currencies)

	def test_an_amount_is_known_by_its_field_whatever_its_format(self):
		for aggregate in ("sum", "avg", "min", "max"):
			for fmt in (None, "number"):
				metric = {**self.metric(), "key": "amount", "aggregate": aggregate, "format": fmt}
				if fmt is None:
					del metric["format"]
				with self.subTest(aggregate=aggregate, format=fmt):
					refused = self.refused({"version": 1, "metrics": [metric]})
					self.assertEqual(refused["currencies"], self.currencies)
					result = run(self.ways(refused)["per_company"]["spec"])
					amount = result["columns"][-1]
					self.assertEqual(amount["fieldtype"], "Currency")
					self.assertIn("currency_by", amount)

	def test_a_formula_over_amounts_said_to_be_numbers_adds_no_two_currencies(self):
		parts = [
			{**self.metric(), "key": key, "format": "number", "filters": [["ledger", "=", ledger]]}
			for key, ledger in zip(("a", "b"), self.ledgers, strict=True)
		]
		self.refused(self.formula("{a} / {b}", parts, "number"))

	def test_a_tables_total_of_amounts_kept_apart_is_one_total_per_currency(self):
		for way in ("per_currency", "per_company"):
			for aggregate in ("sum", "avg"):
				with self.subTest(way=way, aggregate=aggregate):
					refused = self.refused(
						{
							"version": 1,
							"metrics": [{**self.metric(), "key": "amount", "aggregate": aggregate}],
						}
					)
					spec = parse(self.ways(refused)[way]["spec"])
					result = run(spec)
					self.assertEqual(
						totals(spec, columns=result["columns"])["amount"],
						[{"currency": c, "value": 10} for c in self.currencies],
					)
		# without the columns that say it is kept apart, it is refused: no total at all
		self.assertEqual(totals(spec), {})

	def test_a_tables_total_beside_amounts_kept_apart(self):
		# a second ledger in the first currency: its amounts add into that currency's total, its
		# largest is the largest of the two, and an average over the two is not their total
		ledger = frappe.get_doc(
			{"doctype": self.LEDGER, "ledger_name": "AQC Second", "currency": self.currencies[0]}
		).insert()
		amount = frappe.get_doc({"doctype": self.DOCTYPE, "ledger": ledger.name, "amount": 4}).insert()
		self.addCleanup(frappe.delete_doc, self.LEDGER, ledger.name, force=True)
		self.addCleanup(frappe.delete_doc, self.DOCTYPE, amount.name, force=True)
		metrics = [
			{**self.metric(), "key": key, "aggregate": aggregate}
			for key, aggregate in (("total", "sum"), ("most", "max"), ("mean", "avg"))
		]
		count = {"label": "Count", "doctype": self.DOCTYPE, "aggregate": "count", "key": "n"}
		refused = self.refused({"version": 1, "metrics": [*metrics, count]})
		spec = parse(self.ways(refused)["per_company"]["spec"])
		got = totals(spec, columns=run(spec)["columns"])
		first, second = self.currencies
		self.assertEqual(got["total"], [{"currency": first, "value": 14}, {"currency": second, "value": 10}])
		self.assertEqual(got["most"], [{"currency": first, "value": 10}, {"currency": second, "value": 10}])
		self.assertNotIn("mean", got)
		# a count has no currency: one number, of every row
		self.assertEqual(got["n"], 3)

	def test_two_values_refused_add_in_the_plural(self):
		refused = self.refused(
			{
				"version": 1,
				"metrics": [{**self.metric(), "key": "a"}, {**self.metric(), "key": "b", "label": "More"}],
			}
		)
		self.assertTrue(refused["says"].startswith("Amount and More add amounts in "), refused["says"])

	def test_a_step_is_not_run_to_build_a_query(self):
		from unittest.mock import patch

		from frappe.analytics import engine

		spec = self.two_steps({"aggregate": "max", "format": "number"})
		with patch.object(engine, "run_step", side_effect=AssertionError("a step was run")):
			engine.check(parse(spec))

	def test_a_count_of_amounts_stays_a_count(self):
		metric = {**self.metric(), "key": "n", "aggregate": "count", "format": "number"}
		column = run({"version": 1, "metrics": [metric]})["columns"][0]
		self.assertEqual(column["fieldtype"], "Int")

	def test_a_formula_over_two_currency_paths_is_read_only_in_each_ledgers_currency(self):
		# Base Own is in the ledger's currency, Own in the amount's own: one row of "per currency"
		# would hold one of each, so only "in each ledger's currency" applies, reading Own as Base Own
		spec = self.formula(
			"{a} - {b}",
			[{**self.metric("base_own_amount"), "key": "a"}, {**self.metric("own_amount"), "key": "b"}],
		)
		spec["filters"] = [["name", "in", self.amounts]]
		ways = self.ways(self.refused(spec))
		self.assertEqual(list(ways), ["per_company"])
		self.assertEqual(
			self.by_group(run(ways["per_company"]["spec"]), "ledger"), dict.fromkeys(self.ledgers, 0)
		)
		spec["group_by"] = ["ledger.currency", "currency"]
		self.refused(spec)

	def test_the_rows_behind_a_refused_formula_are_refused(self):
		from frappe.analytics.rows import rows

		spec = self.formula(
			"{a} / {n}",
			[
				{**self.metric(), "key": "a"},
				{"key": "n", "label": "N", "doctype": self.DOCTYPE, "aggregate": "count"},
			],
		)
		out = rows(spec, point={})
		self.assertEqual(out["refused"]["reason"], "several_currencies")
		self.assertNotIn("parts", out)

	def test_a_share_of_two_currencies_is_a_share_within_each(self):
		metric = {**self.metric(), "show_as": "share_of_total"}
		spec = {"version": 1, "metrics": [metric], "group_by": ["name"]}
		for way in self.ways(self.refused(spec)).values():
			self.assertEqual(sorted(row[-1] for row in run(way["spec"])["rows"]), [100, 100])

	def test_a_top_n_of_two_currencies_is_a_top_n_within_each(self):
		spec = {
			"version": 1,
			"metrics": [{**self.metric(), "key": "amount"}],
			"group_by": ["name"],
			"order_by": [{"by": "amount", "order": "desc"}],
			"limit": 1,
		}
		ways = self.ways(self.refused(spec))
		self.assertEqual(
			sorted(row[-2] for row in run(ways["per_currency"]["spec"])["rows"]), self.currencies
		)
		self.assertEqual(sorted(row[-2] for row in run(ways["per_company"]["spec"])["rows"]), self.ledgers)

	def test_a_top_n_with_the_rest_as_other_is_refused_with_ways_that_say_other_goes(self):
		"""Critic 5 C-11: a way that adds a grouping cannot keep the rest as one row, Other, which
		takes one grouping. Kept, the way was no spec and the refusal itself failed with a reason
		about groupings, where the result and its ways should be."""
		spec = {
			"version": 1,
			"metrics": [{**self.metric(), "key": "amount"}],
			"group_by": ["name"],
			"order_by": [{"by": "amount", "order": "desc"}],
			"limit": 1,
			"other": True,
		}
		ways = self.ways(self.refused(spec))
		self.assertEqual(list(ways), ["per_currency", "per_company"])
		for way in ways.values():
			self.assertNotIn("other", way["spec"])
			self.assertIn("the rest as Other", way["changes"])
			self.assertTrue(run(way["spec"])["rows"])

	def test_an_amount_beside_a_number_that_cannot_be_read_apart_has_no_way(self):
		count = {"key": "ledgers", "label": "Ledgers", "doctype": self.LEDGER, "aggregate": "count"}
		refused = self.refused({"version": 1, "metrics": [self.metric(), count]})
		self.assertEqual(refused["ways"], [])
		self.assertTrue(refused["says"].endswith("Filter to one ledger or one currency."), refused["says"])

	def test_rows_of_one_ledger_keep_its_currency(self):
		column = run(
			{"version": 1, "metrics": [self.metric()], "filters": [["ledger", "=", self.ledgers[1]]]}
		)["columns"][0]
		self.assertEqual(column["currency"], self.currencies[1])

	def test_one_currency_grouped_by_its_ledger_says_that_currency(self):
		result = run(
			{
				"version": 1,
				"metrics": [self.metric()],
				"group_by": ["ledger"],
				"filters": [["ledger", "=", self.ledgers[1]]],
			}
		)
		self.assertEqual(result["columns"][-1]["currency"], self.currencies[1])
		self.assertEqual(result["rows"], [[self.ledgers[1], 10]])
		# the group still says it keeps currencies apart, so a screen can leave its one value out
		self.assertNotIn("currency_group", result["columns"][0])
		self.assertTrue(result["columns"][0]["currency_apart"])

	def test_a_step_of_one_currency_kept_apart_by_its_ledger_says_so_as_of_two(self):
		"""Whether a group keeps a step's amounts apart is the spec's, not how many currencies the
		reader's rows hold: one reader is not shown a sum where another is shown one per ledger."""
		for filters in ([], [["ledger", "=", self.ledgers[1]]]):
			spec = self.two_steps({"aggregate": "avg"}, filters=filters, group_by=("name", "ledger"))
			spec["group_by"] = ["ledger"]
			group = run(spec)["columns"][0]
			self.assertEqual(group["name"], "ledger")
			self.assertTrue(group.get("currency_apart"), (filters, group))

	def test_options_that_name_a_field_of_the_row(self):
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

	def as_reader(self, spec) -> dict:
		frappe.set_user(self.READER)
		try:
			return run(spec)
		finally:
			frappe.set_user("Administrator")

	def assert_names_no_currency(self, refused):
		self.assertNotIn("currencies", refused)
		for way in refused["ways"]:
			for currency in self.currencies:
				self.assertNotIn(currency, way["leads_to"] + refused["says"])

	def test_amounts_in_currencies_the_user_may_not_read_are_refused_with_the_ways_they_may_take(self):
		result = self.as_reader({"version": 1, "metrics": [self.metric("own_amount")]})
		refused = result["refused"]
		self.assertEqual(result["rows"], [])
		self.assert_names_no_currency(refused)
		self.assertIn("you may not read the field that says which", refused["says"])
		# one number per currency reads the currency field: only the ledger's way, by its twin
		self.assertEqual([w["way"] for w in refused["ways"]], ["per_company"])
		self.assertEqual(refused["ways"][0]["leads_to"], "A number for each ledger")
		way = self.as_reader(refused["ways"][0]["spec"])
		self.assertEqual(self.by_group(way, "ledger"), dict.fromkeys(self.ledgers, 7))

	def test_amounts_the_user_may_read_neither_way_have_no_way(self):
		# the amount's own currency is at level 1, and a new column over it has no twin to read
		spec = {
			"version": 1,
			"metrics": [{**self.metric("twice")}],
			"calculated": [
				{"key": "twice", "label": "Twice", "arithmetic": "{own_amount} * 2", "format": "currency"}
			],
		}
		refused = self.as_reader(spec)["refused"]
		self.assert_names_no_currency(refused)
		self.assertEqual(refused["ways"], [])

	def test_amounts_in_one_currency_the_user_may_not_read_add_up_and_say_none(self):
		result = self.as_reader(
			{
				"version": 1,
				"metrics": [self.metric("own_amount")],
				"filters": [["name", "=", self.amounts[0]]],
			}
		)
		(column,) = result["columns"]
		self.assertNotIn("currencies", column)
		self.assertNotIn("currency", column)
		self.assertNotIn("currency_field", column)
		# printed as a number, not in the site's currency
		self.assertEqual((column["fieldtype"], column["format"]), ("Float", "Number"))
		self.assertEqual(result["rows"], [[5]])

	def test_groups_each_in_one_currency_the_user_may_not_read_stand(self):
		result = self.as_reader(
			{"version": 1, "metrics": [self.metric("own_amount")], "group_by": ["ledger"]}
		)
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
		refused = self.as_reader(self.unread_plus_read(self.amounts[1]))["refused"]
		self.assert_names_no_currency(refused)
		same = self.as_reader(self.unread_plus_read(self.amounts[0]))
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
		result = self.as_reader(spec)
		(column,) = result["columns"]
		self.assertNotIn("currency", column)
		self.assertEqual((column["fieldtype"], column["format"]), ("Float", "Number"))
		self.assertEqual(result["rows"], [[5]])

	def test_flow_reads_the_refusal_and_its_ways(self):
		from frappe.analytics.flow_tools import insights_query
		from frappe.flow import ToolContext

		context = ToolContext(session_id="aqc-test", agent="Test Agent", user="Administrator")
		out = insights_query(spec={"version": 1, "metrics": [self.metric()]}, ctx=context)
		self.assertEqual(out["rows"], [])
		self.assertEqual([w["way"] for w in out["refused"]["ways"]], ["per_currency", "per_company"])
		way = insights_query(spec=out["refused"]["ways"][0]["spec"], ctx=context)
		currency, amount = way["columns"]
		self.assertTrue(currency["currency_group"])
		# each row's currency, in the public words (`frappe.analytics.result`)
		self.assertEqual(amount["currency_column"], "ledger.currency")
		self.assertEqual(sorted(map(tuple, way["rows"])), [(c, 10) for c in self.currencies])
		by = insights_query(spec=out["refused"]["ways"][1]["spec"], ctx=context)
		# each ledger's currency is a column of its own
		_ledger, amount, codes = by["columns"]
		self.assertEqual(amount["currency_column"], codes["name"])
		self.assertEqual(sorted(r[2] for r in by["rows"]), self.currencies)

	def test_the_public_result_raises_a_refused_number_with_ways_that_run(self):
		spec = {"version": 1, "metrics": [{**self.metric(), "key": "amount"}]}
		with self.assertRaises(frappe.analytics.Refused) as caught:
			frappe.analytics.run(spec)
		frappe.clear_last_message()
		refused = caught.exception
		self.assertIsInstance(refused, frappe.ValidationError)
		self.assertIn("Amount", refused.reason)
		self.assertEqual(
			[w["label"] for w in refused.ways], ["One number per currency", "In each ledger's currency"]
		)
		self.assertIn(refused.ways[0]["label"], str(refused))
		# each way runs as it is: one number per currency, each row saying its own
		per_currency = frappe.analytics.run(refused.ways[0]["spec"])
		_currency, amount = per_currency["columns"]
		self.assertEqual((amount["fieldtype"], amount["currency_column"]), ("Currency", "ledger.currency"))
		self.assertNotIn("currency", amount)
		self.assertEqual(sorted(map(tuple, per_currency["rows"])), [(c, 10) for c in self.currencies])
		# each ledger's own: a column of the code each row's ledger is in
		per_ledger = frappe.analytics.run(refused.ways[1]["spec"], as_dict=True)
		_ledger, amount, codes = per_ledger["columns"]
		self.assertEqual(amount["currency_column"], codes["name"])
		self.assertEqual((codes["fieldtype"], codes["options"]), ("Link", "Currency"))
		self.assertEqual(
			{r["ledger"]: r[codes["name"]] for r in per_ledger["rows"]},
			dict(zip(self.ledgers, self.currencies, strict=True)),
		)
		# the page still gets the refusal as an answer, to show its ways
		from frappe.analytics.page.insights import api as page_api

		self.assertEqual(page_api.query(spec)["refused"]["reason"], "several_currencies")

	def test_an_amount_in_one_currency_says_it(self):
		spec = {
			"version": 1,
			"metrics": [{**self.metric(), "key": "amount"}],
			"filters": [["name", "=", self.amounts[0]]],
		}
		(column,) = frappe.analytics.run(spec)["columns"]
		self.assertEqual((column["fieldtype"], column["currency"]), ("Currency", self.currencies[0]))

	def test_rows_name_where_each_amount_says_its_currency(self):
		from frappe.analytics.page.insights.api import get_point_rows, get_rows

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
		from frappe.analytics.page.insights.api import get_rows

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
		ways = self.ways(self.refused({"version": 1, "metrics": [self.child_metric()]}))
		result = run(ways["per_currency"]["spec"])
		currency, amount = result["columns"]
		self.assertEqual(currency["name"], "parent.ledger.currency")
		self.assertEqual(amount["currency_field"], "parent.ledger.currency")
		self.assertEqual(self.by_group(result, "parent.ledger.currency"), dict.fromkeys(self.currencies, 3))
		self.assertEqual(ways["per_company"]["spec"]["group_by"], ["parent.ledger"])
		self.assertEqual(
			self.by_group(run(ways["per_company"]["spec"]), "parent.ledger"), dict.fromkeys(self.ledgers, 3)
		)

	def test_a_linked_records_amount_is_read_apart_by_its_ledger(self):
		ways = self.ways(self.refused({"version": 1, "metrics": [self.linked_metric()]}))
		result = run(ways["per_currency"]["spec"])
		self.assertEqual(result["columns"][-1]["currency_field"], "of_amount.ledger.currency")
		self.assertEqual(ways["per_company"]["spec"]["group_by"], ["of_amount.ledger"])
		self.assertEqual(
			self.by_group(run(ways["per_company"]["spec"]), "of_amount.ledger"),
			dict.fromkeys(self.ledgers, 10),
		)

	def test_a_top_n_ranks_each_currency_alone(self):
		first, second = self.ledgers
		made = [
			frappe.get_doc({"doctype": self.DOCTYPE, "ledger": ledger, "amount": amount}).insert().name
			for ledger, amount in ((first, 20), (second, 15), (first, 1))
		]
		spec = {
			"version": 1,
			"metrics": [{**self.metric(), "key": "amount"}],
			"group_by": ["name", "ledger.currency"],
			"filters": [["name", "in", made]],
			"order_by": [{"by": "amount", "order": "desc"}],
		}
		try:
			ranked = run(spec)["rows"]
			top = run({**spec, "limit": 1})["rows"]
			over_time = run(
				{
					**spec,
					"metrics": [{**self.metric(), "key": "amount", "date_field": "creation"}],
					"time": {"interval": "year"},
					"limit": 1,
				}
			)["rows"]
			self.refused({**spec, "group_by": ["name"]})
		finally:
			for name in made:
				frappe.delete_doc(self.DOCTYPE, name, force=True)
		# never 20, 15, 1: a dollar does not rank against a rupee
		self.assertEqual(
			[row[1:] for row in ranked],
			[[self.currencies[0], 20], [self.currencies[0], 1], [self.currencies[1], 15]],
		)
		self.assertEqual([row[1:] for row in top], [[self.currencies[0], 20], [self.currencies[1], 15]])
		# over time too: every period of the first N groups of each currency
		self.assertEqual([row[2:] for row in over_time], [[self.currencies[0], 20], [self.currencies[1], 15]])
		self.assertEqual(len({row[0] for row in over_time}), 1)

	def test_a_top_n_ranks_in_the_currency_of_the_value_it_ranks_by(self):
		"""Critic 5 #23: a record whose ranked amount is in one currency and another amount in a
		second ranks with the first currency's records, so "the first 1 in each currency" is one row
		of each, not one of each pair of currencies."""
		first, second = self.ledgers
		c0, c1 = self.currencies
		made = [
			frappe.get_doc(
				{
					"doctype": self.DOCTYPE,
					"ledger": ledger,
					"currency": currency,
					"amount": amount,
					"own_amount": 1,
				}
			)
			.insert()
			.name
			for ledger, currency, amount in ((first, c0, 20), (first, c1, 15), (second, c1, 5))
		]
		self.addCleanup(lambda: [frappe.delete_doc(self.DOCTYPE, n, force=True) for n in made])
		spec = {
			"version": 1,
			"metrics": [{**self.metric(), "key": "amount"}, {**self.metric("own_amount"), "key": "own"}],
			"group_by": ["name", "ledger.currency", "currency"],
			"filters": [["name", "in", made]],
			"order_by": [{"by": "amount", "order": "desc"}],
		}
		ranked = run(spec)["rows"]
		top = run({**spec, "limit": 1})["rows"]
		# ranked by Amount, whose currency is the ledger's: the second record is the first currency's
		self.assertEqual([row[1:4] for row in ranked], [[c0, c0, 20], [c0, c1, 15], [c1, c1, 5]])
		self.assertEqual([row[1:4] for row in top], [[c0, c0, 20], [c1, c1, 5]])

	def test_the_rest_as_other_is_one_number_only_in_one_currency(self):
		"""Ticket 130's Other, by a group that keeps currencies apart: the first N of each currency
		show, and the rest is one row only when its amounts are in one currency."""
		made = []
		for ledger, currency, amount in (("AQC Other A", 0, 30), ("AQC Other B", 1, 40)):
			made.append(
				frappe.get_doc(
					{"doctype": self.LEDGER, "ledger_name": ledger, "currency": self.currencies[currency]}
				).insert()
			)
			made.append(
				frappe.get_doc({"doctype": self.DOCTYPE, "ledger": ledger, "amount": amount}).insert()
			)
		spec = {
			"version": 1,
			"metrics": [{**self.metric(), "key": "amount"}],
			"group_by": ["ledger"],
			"order_by": [{"by": "amount", "order": "desc"}],
			"limit": 1,
			"other": True,
		}
		try:
			# the rest is the first ledger of each currency: ₹ and $ are not one number
			several = run(spec)
			# with the second currency's own ledger left out, the rest is in one currency
			one = run({**spec, "filters": [["ledger", "!=", self.ledgers[1]]]})
		finally:
			for doc in reversed(made):
				frappe.delete_doc(doc.doctype, doc.name, force=True)
		self.assertEqual(self.by_group(several, "ledger"), {"AQC Other A": 30, "AQC Other B": 40})
		self.assertIn("several currencies", several["other_refused"])
		self.assertNotIn("other", several)
		self.assertEqual(self.by_group(one, "ledger"), {"AQC Other A": 30, "AQC Other B": 40, "Other": 10})
		self.assertTrue(one["other"])
		# Other's row says its currency where every other row says its own
		self.assertEqual(one["columns"][1]["currency_by"]["currencies"]["Other"], self.currencies[0])
		# grouped by the currency itself, the first N of each currency is every group: no rest
		by_currency = run(
			{
				**spec,
				"metrics": [{**self.metric("own_amount"), "key": "own"}],
				"group_by": ["currency"],
				"order_by": [{"by": "currency", "order": "asc"}],
			}
		)
		self.assertGreater(len(by_currency["rows"]), 1)
		self.assertNotIn("Other", self.by_group(by_currency, "currency"))
		self.assertNotIn("other", by_currency)

	def test_an_amount_a_period_before_says_each_rows_currency(self):
		"""An amount read a period before, kept apart by its ledger, prints in each ledger's own
		currency, as the amount beside it does (ticket 208's leftover: a $ row read 9,73,345.00)."""
		creation = frappe.db.get_value(self.DOCTYPE, self.amounts[0], "creation")
		before = add_to_date(get_first_day(getdate()), months=-1)
		frappe.db.set_value(self.DOCTYPE, self.amounts[0], "creation", before, update_modified=False)
		metric = {**self.metric(), "date_field": "creation"}
		try:
			result = run(
				{
					"version": 2,
					"metrics": [{**metric, "key": "now"}, {**metric, "key": "then", "offset": "previous"}],
					"group_by": ["ledger"],
					"time": {"interval": "month"},
				}
			)
		finally:
			frappe.db.set_value(self.DOCTYPE, self.amounts[0], "creation", creation, update_modified=False)
		columns = {c["name"]: c for c in result["columns"]}
		by_ledger = dict(zip(self.ledgers, self.currencies, strict=True))
		self.assertEqual(columns["now"]["currency_by"]["currencies"], by_ledger)
		self.assertEqual(columns["then"]["fieldtype"], "Currency")
		# only the first ledger has rows a month before
		self.assertEqual(
			columns["then"]["currency_by"],
			{"field": "ledger", "currencies": {self.ledgers[0]: self.currencies[0]}},
		)

	def two_steps(self, outer: dict, filters=(), group_by=("name",)):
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
					"group_by": list(group_by),
					"filters": list(filters),
				}
			},
		}

	def test_a_steps_rows_say_each_amounts_currency(self):
		"""A later step that only filters shows the earlier step's rows: each amount keeps the column
		that says its currency, so it prints with its own sign and is drawn on its own axis
		(critic 5 A-2)."""
		from frappe.analytics.page.insights.api import get_rows

		for group, says in (("ledger.currency", "currency_field"), ("ledger", "currency_by")):
			spec = self.two_steps({}, group_by=("name", group))
			rows = get_rows(
				{
					"version": 1,
					"source": {"step": "first"},
					"steps": spec["steps"],
					"filters": [["amount", ">", 5]],
				}
			)
			columns = {c["name"]: c for c in rows["columns"]}
			apart = column_name(group)
			self.assertTrue(columns[apart].get("currency_group"), columns[apart])
			if says == "currency_field":
				self.assertEqual(columns["amount"]["currency_field"], apart)
			else:
				self.assertEqual(columns["amount"]["currency_by"]["field"], apart)
				self.assertEqual(
					columns["amount"]["currency_by"]["currencies"],
					dict(zip(self.ledgers, self.currencies, strict=True)),
				)
			self.assertEqual(len(rows["rows"]), 2)
			# with only the amount shown, its rows still say its currency
			only = get_rows(
				{
					"version": 1,
					"source": {"step": "first"},
					"steps": spec["steps"],
					"columns": ["amount"],
					"filters": [["amount", ">", 5]],
				}
			)
			self.assertTrue(all(r.get(apart) for r in only["rows"]), only["rows"])

	def test_a_new_column_over_amounts_of_two_currency_fields_is_one_currency_on_each_row(self):
		"""Amount (its ledger's currency) less Own (the row's own currency): a value in that currency
		on each row where both say the same one, and none where they differ, never ₹ less $
		(critic 5 C-6). Naming a currency is not needed for it, and does not hide the rule."""
		from frappe.analytics.page.insights.api import get_rows

		left = {"key": "left", "label": "Left", "arithmetic": "{amount} - {own_amount}", "format": "currency"}

		def values():
			rows = get_rows(
				{
					"version": 1,
					"source": {"doctype": self.DOCTYPE},
					"columns": ["name", "left"],
					"calculated": [left],
					"filters": [["name", "in", self.amounts]],
				}
			)
			column = next(c for c in rows["columns"] if c["name"] == "left")
			self.assertEqual(column["currency_field"], "ledger.currency")
			return {r["name"]: r["left"] for r in rows["rows"]}

		self.assertEqual(values(), dict.fromkeys(self.amounts, 5))
		# every row in one currency: nothing is left out, nothing said
		whole = {
			"version": 1,
			"calculated": [left],
			"metrics": [{**self.metric("left"), "key": "total"}],
			"group_by": ["ledger"],
			"filters": [["name", "in", self.amounts]],
		}
		self.assertNotIn("left_out", run(whole))
		# the row's own currency is no longer its ledger's: its two amounts do not subtract
		frappe.db.set_value(self.DOCTYPE, self.amounts[0], "currency", self.currencies[1])
		try:
			self.assertEqual(values(), {self.amounts[0]: None, self.amounts[1]: 5})
			# summed per ledger, the row with no value adds nothing
			result = run(
				{
					"version": 1,
					"calculated": [left],
					"metrics": [{**self.metric("left"), "key": "total"}],
					"group_by": ["ledger"],
					"filters": [["name", "in", self.amounts]],
				}
			)
			self.assertEqual(sorted(r[-1] for r in result["rows"]), [0, 5])
			# and the result says the row it leaves out, never silently (critic 5 C-6)
			self.assertEqual(
				result["left_out"],
				[{"metric": "total", "label": "Amount", "doctype": self.DOCTYPE, "rows": 1}],
			)
			# a row whose own currency is not set is left out for that reason, said apart
			frappe.db.set_value(self.DOCTYPE, self.amounts[0], "currency", None)
			result = run({**whole, "metrics": [{**self.metric("left"), "key": "total"}]})
			self.assertEqual(result["left_out"][0]["rows"], 1)
			self.assertEqual(result["left_out"][0]["unset"], 1)
		finally:
			frappe.db.set_value(self.DOCTYPE, self.amounts[0], "currency", self.currencies[0])

	def test_a_first_set_of_amounts_is_in_their_currency_and_none_where_theirs_differ(self):
		"""The first set of Amount (its ledger's currency) and Own (the row's own): an amount in that
		currency on each row where both say one, and no value where they differ, as an arithmetic's
		(critic 5 C-24, a preview on Stock Entry wrote amounts without their currency)."""
		from frappe.analytics.page.insights.api import get_rows

		first = {"key": "first", "label": "First", "first_set": ["amount", "own_amount"]}

		def values():
			rows = get_rows(
				{
					"version": 1,
					"source": {"doctype": self.DOCTYPE},
					"columns": ["name", "amount", "first"],
					"calculated": [first],
					"filters": [["name", "in", self.amounts]],
				}
			)
			column = next(c for c in rows["columns"] if c["name"] == "first")
			self.assertEqual(column["currency_field"], "ledger.currency")
			return {r["name"]: (r["first"], r["amount"]) for r in rows["rows"]}

		self.assertTrue(all(v == a for v, a in values().values()))
		frappe.db.set_value(self.DOCTYPE, self.amounts[0], "currency", self.currencies[1])
		try:
			got = values()
			self.assertIsNone(got[self.amounts[0]][0])
			self.assertEqual(got[self.amounts[1]][0], got[self.amounts[1]][1])
			result = run(
				{
					"version": 1,
					"calculated": [first],
					"metrics": [{**self.metric("first"), "key": "total"}],
					"group_by": ["ledger"],
					"filters": [["name", "in", self.amounts]],
				}
			)
			self.assertEqual(
				result["left_out"],
				[{"metric": "total", "label": "Amount", "doctype": self.DOCTYPE, "rows": 1}],
			)
			# a column over it has no value there either, and the number over that says so too
			twice = {"key": "twice", "label": "Twice", "arithmetic": "{first} * 2", "format": "currency"}
			result = run(
				{
					"version": 1,
					"calculated": [first, twice],
					"metrics": [{**self.metric("twice"), "key": "total"}],
					"group_by": ["ledger"],
					"filters": [["name", "in", self.amounts]],
				}
			)
			self.assertEqual(result["left_out"][0]["rows"], 1)
		finally:
			frappe.db.set_value(self.DOCTYPE, self.amounts[0], "currency", self.currencies[0])

	def test_a_new_column_over_two_currency_fields_takes_only_a_currency_of_its_amounts(self):
		"""A currency named for it must be one of its amounts' (each value is in both), and a column
		over a column that names a code compares that code (review of critic 5 C-6)."""
		from frappe.analytics.page.insights.api import get_rows

		def rows(*calculated):
			return get_rows(
				{
					"version": 1,
					"source": {"doctype": self.DOCTYPE},
					"columns": ["name", calculated[-1]["key"]],
					"calculated": list(calculated),
					"filters": [["name", "in", self.amounts]],
				}
			)

		left = {"key": "left", "label": "Left", "arithmetic": "{amount} - {own_amount}", "format": "currency"}
		# named as one of its amounts: that amount's currency
		named = rows({**left, "currency": "own_amount"})
		self.assertEqual(named["columns"][-1]["currency_field"], "currency")
		# a code its amounts may not be in is refused, not written beside a dollar value
		with self.assertRaises(frappe.ValidationError) as caught:
			rows({**left, "currency": self.currencies[0]})
		self.assertIn("not the one it names", str(caught.exception))
		frappe.clear_last_message()
		# a column over a column in a named code: each row's own currency against that code
		inr = {"key": "inr", "label": "In", "arithmetic": "{amount} * 1", "currency": self.currencies[0]}
		less = {"key": "less", "label": "Less", "arithmetic": "{inr} - {own_amount}", "format": "currency"}
		got = rows(inr, less)
		own = dict(
			frappe.get_all(self.DOCTYPE, {"name": ["in", self.amounts]}, ["name", "currency"], as_list=1)
		)
		self.assertEqual(
			{r["name"]: r["less"] is not None for r in got["rows"]},
			{n: own[n] == self.currencies[0] for n in self.amounts},
		)
		# two codes named on either side: no row makes them one
		usd = {"key": "usd", "label": "Out", "arithmetic": "{amount} * 1", "currency": self.currencies[1]}
		both = {"key": "both", "label": "Both", "arithmetic": "{inr} - {usd}", "format": "currency"}
		with self.assertRaises(frappe.ValidationError) as caught:
			rows(inr, usd, both)
		self.assertIn("adds amounts of two currencies", str(caught.exception))
		frappe.clear_last_message()

	def test_a_condition_on_an_amount_of_two_currencies_is_marked_in_each_currency(self):
		"""A filter or a grouping in ranges over an amount whose rows are in two currencies compares
		each row in its own: the result says which, for every screen and Flow to say "in each
		currency" (critic 5 A-2, the effort owner's pick (a))."""
		from frappe.analytics.page.insights.api import get_rows

		count = {"key": "n", "label": "N", "doctype": self.DOCTYPE, "aggregate": "count"}
		over = ["amount", ">", 0]
		mine = ["name", "in", self.amounts]
		size = {"field": "amount", "key": "size", "ranges": [{"label": "small", "to": 6}]}
		got = run({"version": 1, "metrics": [count], "filters": [over, mine], "group_by": [size]})
		self.assertEqual(got["in_each_currency"], {"filters": ["amount"], "groups": ["size"]})
		# one ledger, one currency: nothing to say
		one = ["ledger", "=", self.ledgers[0]]
		got = run({"version": 1, "metrics": [count], "filters": [over, mine, one], "group_by": [size]})
		self.assertNotIn("in_each_currency", got)
		# a list of the rows
		rows = get_rows(
			{"version": 1, "source": {"doctype": self.DOCTYPE}, "columns": ["name"], "filters": [over, mine]}
		)
		self.assertEqual(rows["in_each_currency"], {"filters": ["amount"]})
		# a later step's rows, filtered by an amount each in its ledger's currency
		spec = self.two_steps({}, group_by=("name", "ledger.currency"))
		rows = get_rows(
			{"version": 1, "source": {"step": "first"}, "steps": spec["steps"], "filters": [over]}
		)
		self.assertEqual(rows["in_each_currency"], {"filters": ["amount"]})
		# a number over that step, filtered alike
		on_step = {
			**spec,
			"metrics": [{"key": "n", "label": "N", "aggregate": "count", "step": "first"}],
			"filters": [over],
		}
		self.assertEqual(run(on_step)["in_each_currency"], {"filters": ["amount"]})

	def test_a_way_of_a_refused_step_fixes_both_steps(self):
		refused = self.refused(self.two_steps({}))
		self.assertEqual(refused["metrics"], ["total"])
		# the refusal names the earlier step's amount
		self.assertTrue(refused["says"].startswith("Amount adds amounts in"), refused["says"])
		ways = self.ways(refused)
		per_currency = ways["per_currency"]["spec"]
		self.assertEqual(per_currency["steps"]["first"]["group_by"], ["name", "ledger.currency"])
		self.assertEqual(per_currency["group_by"], ["ledger_currency"])
		result = run(per_currency)
		self.assertEqual(result["columns"][-1]["currency_field"], "ledger_currency")
		self.assertEqual(self.by_group(result, "ledger_currency"), dict.fromkeys(self.currencies, 10))
		per_ledger = ways["per_company"]["spec"]
		self.assertEqual(per_ledger["steps"]["first"]["group_by"], ["name", "ledger"])
		result = run(per_ledger)
		self.assertEqual(result["columns"][-1]["currency_by"]["field"], "ledger")
		self.assertEqual(self.by_group(result, "ledger"), dict.fromkeys(self.ledgers, 10))

	def test_steps_that_leave_out_the_format_add_no_two_currencies(self):
		spec = self.two_steps({"format": "number"})
		del spec["steps"]["first"]["metrics"][0]["format"]
		self.refused(spec)

	def test_a_later_step_is_offered_the_earlier_steps_currency_and_reads_it_apart(self):
		from frappe.analytics.page.insights.api import describe_source

		spec = self.two_steps({}, group_by=("name", "ledger.currency"))
		fields = describe_source({"step": "first"}, spec["steps"])["fields"]
		self.assertEqual([f["fieldname"] for f in fields], ["name", "ledger_currency", "amount"])
		# summed across it, it is refused with the way that groups by it
		refused = self.refused(spec)
		self.assertEqual([w["spec"]["group_by"] for w in refused["ways"]], [["ledger_currency"]])
		self.assertEqual(
			self.by_group(run({**spec, "group_by": ["ledger_currency"]}), "ledger_currency"),
			dict.fromkeys(self.currencies, 10),
		)
		one = run(self.two_steps({}, [["ledger", "=", self.ledgers[0]]]))
		self.assertEqual(one["columns"][0]["currency"], self.currencies[0])
		self.assertEqual(one["rows"], [[10]])

	def test_the_rows_behind_a_point_of_one_currency_are_that_currencys(self):
		from frappe.analytics.page.insights.api import get_point_rows

		for metric, path in (
			(self.metric(), "ledger.currency"),
			(self.child_metric(), "parent.ledger.currency"),
		):
			for currency in self.currencies:
				behind = get_point_rows(
					{"version": 1, "metrics": [metric], "group_by": [path]}, point={"group": {path: currency}}
				)
				self.assertEqual({r[path] for r in behind["rows"]}, {currency})

	def test_a_currency_the_user_may_read_the_link_to_but_not_the_field_of_is_unread(self):
		# the reader may read the line's parent but not its currency (level 1)
		self.assertEqual(
			self.as_reader({"version": 1, "metrics": [self.child_metric("line_own")]})["rows"], []
		)
		result = self.as_reader(
			{"version": 1, "metrics": [self.child_metric("line_own")], "group_by": ["parent"]}
		)
		self.assertTrue(result["columns"][-1]["currency_unread"])
		self.assertEqual(sorted(row[-1] for row in result["rows"]), [2, 2])

	def test_a_later_step_adds_no_amounts_of_currencies_the_user_may_not_read(self):
		spec = self.two_steps({})
		spec["steps"]["first"]["metrics"] = [{**self.metric("own_amount"), "key": "amount"}]
		refused = self.as_reader(spec)["refused"]
		self.assert_names_no_currency(refused)

	def test_a_list_names_the_currency_of_a_linked_records_amount(self):
		from frappe.analytics.page.insights.api import get_rows

		rows = get_rows(
			{"version": 1, "source": {"doctype": self.ENTRY}, "columns": ["name", "of_amount.amount"]}
		)
		columns = {c["name"]: c for c in rows["columns"]}
		self.assertEqual(columns["of_amount.amount"]["currency_field"], "of_amount.ledger.currency")
		self.assertEqual(sorted(r["of_amount.ledger.currency"] for r in rows["rows"]), self.currencies)

	def test_every_number_over_two_currencies_is_refused_and_each_way_reads_it_apart(self):
		"""The sweep: every aggregate, on a field of the row, of its parent and of a linked record,
		in one step and in two, with a top N and without, as a user who may and who may not read
		the currency. Nothing chosen, each is refused; each way it offers gives each currency's (or
		each ledger's) number. Each record holds the same amounts, so each group's answer is one
		record's: 10 a record, 3 a line; the twins of the unread amounts 7 and 4."""
		places = {
			# where: (the metric on an amount, the field and its value; the field of an unread
			# currency, its twin's value; the field that keeps to the fixture's own records)
			"own": (self.metric, "amount", 10, "own_amount", 7, "name"),
			"child": (self.child_metric, "line_amount", 3, "line_own", 4, "parent"),
			"linked": (self.linked_metric, "amount", 10, "own_amount", 7, "of_amount"),
		}
		aggregates = ("sum", "avg", "min", "max", "share", "formula", "arithmetic")
		for place, (make, field, value, unread_field, twin_value, of) in places.items():
			for aggregate in aggregates:
				for steps in (1, 2):
					for top in (False, True):
						for reads in (True, False):
							case = f"{place} {aggregate} steps={steps} top={top} reads={reads}"
							with self.subTest(case):
								spec, expected = self.sweep_case(
									make,
									field if reads else unread_field,
									aggregate,
									steps,
									top,
									[[of, "in", self.amounts]],
								)
								self.check_sweep_case(spec, expected(value if reads else twin_value), reads)

	def sweep_case(self, make, field, aggregate, steps, top, filters):
		"""A spec, and its number of one record's value (`expected(value)`)."""

		def number(metric_field, how):
			base = {**make(metric_field), "key": "x", "label": "X"}
			if how == "share":
				return {**base, "show_as": "share_of_total"}, lambda v: 100
			if how == "formula":
				count = {k: v for k, v in base.items() if k in ("doctype", "parent_doctype")}
				parts = [{**base, "key": "a"}, {**count, "key": "n", "label": "N", "aggregate": "count"}]
				return {
					"key": "x",
					"label": "X",
					"formula": "{a} / {n}",
					"format": "currency",
					"parts": parts,
				}, lambda v: v
			if how == "arithmetic":
				return {**base, "field": "twice"}, lambda v: 2 * v
			return {**base, "aggregate": how}, lambda v: v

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
			outer, expected = {**outer, "aggregate": "sum", "show_as": "share_of_total"}, lambda v: 100
		else:
			outer["aggregate"] = aggregate if aggregate in ("avg", "min", "max") else "sum"
			expected = inner_value
		spec = {"version": 1, "metrics": [outer], "steps": {"first": first}}
		return ({**spec, **ranked} if top else spec), expected

	def check_sweep_case(self, spec, expected, reads):
		result = run(spec) if reads else self.as_reader(spec)
		self.assertEqual(result["rows"], [], "a number of amounts of two currencies")
		refused = result["refused"]
		ways = self.ways(refused)
		if reads:
			self.assertEqual(refused["currencies"], self.currencies)
			self.assertEqual(list(ways), ["per_currency", "per_company"])
		else:
			self.assert_names_no_currency(refused)
			self.assertNotIn("per_currency", ways)
		for name, way in ways.items():
			result = run(way["spec"]) if reads else self.as_reader(way["spec"])
			apart = [c["name"] for c in result["columns"] if c.get("currency_group")]
			self.assertEqual(len(apart), 1, (name, [c["name"] for c in result["columns"]]))
			by = self.by_group(result, apart[0]) if not result["rows"] or len(result["rows"]) == 2 else {}
			groups = self.currencies if name == "per_currency" else self.ledgers
			self.assertEqual(by, dict.fromkeys(groups, expected), (name, result["rows"]))

	def test_a_later_step_may_filter_to_one_currency(self):
		# what a refusal without a way asks for: a filter on the field that says the currency
		spec = self.two_steps({})
		spec["steps"]["first"]["metrics"] = [{**self.metric("own_amount"), "key": "amount"}]
		result = run({**spec, "filters": [["currency", "=", self.currencies[0]]]})
		self.assertEqual(result["rows"], [[5]])

	def test_the_rows_behind_a_point_keep_a_currency_the_spec_groups_by(self):
		from frappe.analytics.page.insights.api import get_point_rows

		spec = {"version": 1, "metrics": [self.metric()], "group_by": ["ledger.currency"]}
		behind = get_point_rows(spec, point={"group": {"ledger.currency": self.currencies[0]}})
		self.assertIn("ledger.currency", [c["name"] for c in behind["columns"]])
		self.assertEqual({r["ledger.currency"] for r in behind["rows"]}, {self.currencies[0]})

	def test_the_rows_behind_one_currency_of_a_sum_read_apart_are_that_currencys(self):
		"""A card reads an ungrouped sum of two currencies apart, one figure per currency; the rows
		behind one figure are of its currency only (ticket 199)."""
		from frappe.analytics.page.insights.api import get_point_rows, query

		for field in ("own_amount", "amount"):
			spec = {
				"version": 1,
				"metrics": [self.metric(field)],
				"filters": [["name", "in", self.amounts]],
			}
			[key] = [c["name"] for c in query(spec, apart=1)["columns"] if c.get("currency_group")]
			for currency, amount in zip(self.currencies, self.amounts, strict=True):
				behind = get_point_rows(spec, point={"group": {key: currency}})
				self.assertEqual({r["name"] for r in behind["rows"]}, {amount}, (field, key))

	def test_the_rows_behind_a_point_of_one_ledger_are_that_ledgers(self):
		from frappe.analytics.page.insights.api import get_point_rows

		spec = {
			"version": 1,
			"metrics": [self.metric()],
			"group_by": ["ledger"],
			"filters": [["name", "in", self.amounts]],
		}
		behind = get_point_rows(spec, point={"group": {"ledger": self.ledgers[1]}})
		self.assertEqual({r["name"] for r in behind["rows"]}, {self.amounts[1]})

	def test_a_reader_takes_a_way_of_a_saved_chart_for_the_visit_only(self):
		from frappe.analytics.page.insights.api import get_chart_data

		spec = {
			"version": 1,
			"metrics": [self.metric("own_amount")],
			"filters": [["name", "in", self.amounts]],
		}
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "AQC Own",
				"chart_type": "Number",
				"spec": frappe.as_json(spec),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		frappe.set_user(self.READER)
		try:
			refused = get_chart_data(chart.name)["result"]["refused"]
			taken = get_chart_data(chart.name, way="per_company")["result"]
			# a way the reader is not offered is not run
			with self.assertRaisesRegex(frappe.ValidationError, "not a way this chart offers"):
				get_chart_data(chart.name, way="per_currency")
		finally:
			frappe.set_user("Administrator")
			frappe.clear_last_message()
		self.assertEqual([w["way"] for w in refused["ways"]], ["per_company"])
		self.assertEqual(taken["way"], "per_company")
		self.assertEqual(self.by_group(taken, "ledger"), dict.fromkeys(self.ledgers, 7))
		# nothing is saved: the chart still reads the amount ungrouped
		saved = frappe.parse_json(frappe.db.get_value("Chart", chart.name, "spec"))
		self.assertNotIn("group_by", saved)
		self.assertEqual(saved["metrics"][0]["field"], "own_amount")

	def test_a_screen_reads_two_currencies_apart_and_the_engine_still_refuses_them(self):
		from frappe.analytics.page.insights.api import get_chart_data, query

		spec = {
			"version": 1,
			"metrics": [self.metric("own_amount")],
			"filters": [["name", "in", self.amounts]],
		}
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "AQC Apart",
				"chart_type": "Number",
				"spec": frappe.as_json(spec),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		# asked plainly, the sum is refused for every caller (S1)
		self.assertIn("refused", query(spec))
		self.assertIn("refused", get_chart_data(chart.name)["result"])
		# a screen asks for it apart: one number per currency, the first way the engine offers
		for result in (query(spec, apart=1), get_chart_data(chart.name, apart=1)["result"]):
			self.assertEqual(result["way"], "per_currency")
			self.assertNotIn("refused", result)
			self.assertEqual(self.by_group(result, "currency"), dict.fromkeys(self.currencies, 5))
		frappe.set_user(self.READER)
		try:
			# a reader who may not read the currencies reads each ledger's amounts in its own
			mine = get_chart_data(chart.name, apart=1)["result"]
			plain = query(spec)
		finally:
			frappe.set_user("Administrator")
			frappe.clear_last_message()
		self.assertEqual(mine["way"], "per_company")
		self.assertEqual(self.by_group(mine, "ledger"), dict.fromkeys(self.ledgers, 7))
		self.assertIn("refused", plain)
		# with no way to read it apart, the refusal stays
		count = {"key": "ledgers", "label": "Ledgers", "doctype": self.LEDGER, "aggregate": "count"}
		both = query({"version": 1, "metrics": [self.metric(), count]}, apart=1)
		self.assertEqual(both["refused"]["ways"], [])
		self.assertNotIn("way", both)
		# nothing is saved
		self.assertNotIn("group_by", frappe.parse_json(frappe.db.get_value("Chart", chart.name, "spec")))

	def test_a_tables_way_for_the_visit_has_the_engines_totals(self):
		from frappe.analytics.page.insights.api import get_chart_data

		spec = {"version": 1, "metrics": [{**self.metric(), "key": "amount", "aggregate": "avg"}]}
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "AQC Table",
				"chart_type": "Table",
				"spec": frappe.as_json(spec),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		taken = get_chart_data(chart.name, way="per_company")["result"]
		self.assertEqual(taken["totals"]["amount"], [{"currency": c, "value": 10} for c in self.currencies])

	def test_a_share_by_ledger_is_within_each_currency_not_each_ledger(self):
		ledger = frappe.get_doc(
			{"doctype": self.LEDGER, "ledger_name": "AQC third", "currency": self.currencies[0]}
		).insert()
		third = frappe.get_doc({"doctype": self.DOCTYPE, "ledger": ledger.name, "amount": 30}).insert()
		self.addCleanup(frappe.delete_doc, self.LEDGER, ledger.name, force=True)
		self.addCleanup(frappe.delete_doc, self.DOCTYPE, third.name, force=True)
		spec = {
			"version": 1,
			"metrics": [{**self.metric(), "show_as": "share_of_total"}],
			"group_by": ["ledger"],
			"filters": [["name", "in", [*self.amounts, third.name]]],
		}
		shares = self.by_group(run(spec), "ledger")
		# two ledgers in one currency share it; the other currency's ledger is all of its own
		self.assertEqual(shares, {self.ledgers[0]: 25, ledger.name: 75, self.ledgers[1]: 100})
		one = run({**spec, "filters": [["name", "in", [self.amounts[0], third.name]]]})
		self.assertNotIn("currency_group", one["columns"][0])
		self.assertEqual(self.by_group(one, "ledger"), {self.ledgers[0]: 25, ledger.name: 75})

	def test_a_zero_amount_is_in_no_currency_and_an_amount_with_none_is_named(self):
		"""Amount less Own, where Own is 0 and says no currency: the amount, in its currency, as a sum's
		zero adds no currency (critic 6 #2: Grand Total - Advance Paid of every Sales Order). Where
		Own is not 0 and says none, the row has no value, and the number names Own's currency field."""
		from frappe.analytics.page.insights.api import get_rows

		left = {"key": "left", "label": "Left", "arithmetic": "{amount} - {own_amount}", "format": "currency"}
		spec = {
			"version": 1,
			"calculated": [left],
			"metrics": [{**self.metric("left"), "key": "total"}],
			"group_by": ["ledger"],
			"filters": [["name", "in", self.amounts]],
		}

		def values():
			rows = get_rows(
				{
					"version": 1,
					"source": {"doctype": self.DOCTYPE},
					"columns": ["name", "left"],
					"calculated": [left],
					"filters": [["name", "in", self.amounts]],
				}
			)
			return {r["name"]: r["left"] for r in rows["rows"]}

		frappe.db.set_value(self.DOCTYPE, self.amounts[0], {"currency": None, "own_amount": 0})
		try:
			self.assertEqual(values(), {self.amounts[0]: 10, self.amounts[1]: 5})
			result = run(spec)
			self.assertNotIn("left_out", result)
			self.assertEqual(sorted(r[-1] for r in result["rows"]), [5, 10])
			# not 0 and in no currency: left out, and the amount and its currency field are named
			frappe.db.set_value(self.DOCTYPE, self.amounts[0], "own_amount", 3)
			self.assertEqual(values(), {self.amounts[0]: None, self.amounts[1]: 5})
			result = run(spec)
			self.assertEqual(result["left_out"][0]["unset"], 1)
			self.assertEqual(
				result["left_out"][0]["unset_by"], [{"field": "Own", "currency_field": "Currency"}]
			)
			# in another currency than the amount's and 0: the amount still
			frappe.db.set_value(
				self.DOCTYPE, self.amounts[0], {"currency": self.currencies[1], "own_amount": 0}
			)
			self.assertEqual(values(), {self.amounts[0]: 10, self.amounts[1]: 5})
		finally:
			frappe.db.set_value(
				self.DOCTYPE, self.amounts[0], {"currency": self.currencies[0], "own_amount": 5}
			)

	def test_a_group_of_zero_amounts_is_in_its_records_currency(self):
		"""By ledger, a ledger whose amounts are all 0 is in its own currency, not in the other's:
		"$ 0", never a 0 on the ₹ axis (critic 6 #41). The amounts add none, so nothing is refused."""
		frappe.db.set_value(self.DOCTYPE, self.amounts[1], {"amount": 0, "base_own_amount": 0})
		try:
			net = {
				"key": "net",
				"label": "Net",
				"arithmetic": "{amount} - {base_own_amount}",
				"format": "currency",
			}
			for field, calculated in (("amount", []), ("net", [net])):
				result = run(
					{
						"version": 1,
						"calculated": calculated,
						"metrics": [{**self.metric(field), "key": "total"}],
						"group_by": ["ledger"],
						"filters": [["name", "in", self.amounts]],
					}
				)
				self.assertNotIn("refused", result)
				column = next(c for c in result["columns"] if c["name"] == "total")
				self.assertEqual(
					column["currency_by"]["currencies"],
					dict(zip(self.ledgers, self.currencies, strict=True)),
					field,
				)
		finally:
			frappe.db.set_value(self.DOCTYPE, self.amounts[1], {"amount": 10, "base_own_amount": 7})

	def test_the_rows_of_a_refused_step_are_refused_with_its_ways(self):
		"""A filter on a step's Count, then a value of two currencies in that step: its rows are the
		refusal and its ways, never "nothing matches" (critic 6 #1). The query of the same step says
		the same, and the filter's words stay while it is refused (critic 6 #5)."""
		from frappe.analytics.page.insights.api import get_rows, query

		steps = {
			"first": {
				"metrics": [
					{"key": "count", "label": "Count", "doctype": self.DOCTYPE, "aggregate": "count"},
					{**self.metric("own_amount"), "key": "own"},
				],
				"group_by": ["plain_amount"],
				"filters": [["name", "in", self.amounts], ["own_amount", ">", 1]],
			}
		}
		rows = get_rows(
			{
				"version": 1,
				"source": {"step": "first"},
				"steps": steps,
				"columns": ["plain_amount", "count", "own"],
				"filters": [["count", ">", 0]],
			}
		)
		self.assertEqual(rows["rows"], [])
		self.assertEqual(rows["refused"]["step"], "first")
		self.assertTrue(rows["refused"]["ways"])
		self.assertEqual(rows["in_each_currency"], {"filters": ["own_amount"]})
		later = {
			"version": 1,
			"metrics": [
				{"key": "count", "label": "Count", "step": "first", "aggregate": "max", "field": "count"},
				{
					"key": "own",
					"label": "Own",
					"step": "first",
					"aggregate": "max",
					"field": "own",
					"format": "currency",
				},
			],
			"group_by": ["plain_amount"],
			"filters": [["count", ">", 0]],
			"steps": steps,
		}
		result = query(later)
		self.assertTrue(result["refused"]["ways"])
		self.assertEqual(result["in_each_currency"], {"filters": ["own_amount"]})
		# a way taken: the step's rows are its groups, each in its currency
		way = result["refused"]["ways"][0]["spec"]
		taken = get_rows(
			{
				"version": 1,
				"source": {"step": "first"},
				"steps": way["steps"],
				"columns": ["plain_amount", "count", "own"],
				"filters": [["count", ">", 0]],
			}
		)
		self.assertNotIn("refused", taken)
		self.assertEqual(len(taken["rows"]), 2)
		self.assertNotIn("refused", query(way))

	def test_a_filter_on_an_amount_of_two_currencies_says_so_beside_another_filter(self):
		"""Own more than 1 compares each row in its own currency, beside a second filter that keeps
		both currencies, and on a later step too: the words follow the condition (critic 6 #5)."""
		base = {
			"version": 1,
			"metrics": [{"key": "count", "label": "Count", "doctype": self.DOCTYPE, "aggregate": "count"}],
			"filters": [["name", "in", self.amounts], ["own_amount", ">", 1]],
		}
		self.assertEqual(run(base)["in_each_currency"], {"filters": ["own_amount"]})
		narrowed = {**base, "filters": [*base["filters"], ["ledger", "is", "set"]]}
		self.assertEqual(run(narrowed)["in_each_currency"], {"filters": ["own_amount"]})
		later = {
			"version": 1,
			"metrics": [{"key": "c", "label": "C", "step": "first", "aggregate": "max", "field": "count"}],
			"group_by": ["ledger"],
			"filters": [["count", ">", 0]],
			"steps": {"first": {**{k: v for k, v in base.items() if k != "version"}, "group_by": ["ledger"]}},
		}
		self.assertEqual(run(later)["in_each_currency"], {"filters": ["own_amount"]})

	def test_a_sum_of_zero_over_rows_says_it_read_them(self):
		"""A sum of 0 over real rows is an answer, the same 0 over no record is nothing (T3, ticket
		149): the column says which, as `read_rows`, so a card shows "0" or its empty state."""
		zero = {"key": "zero", "label": "Zero", "arithmetic": "{amount} - {amount}"}

		def column(names, metric=None):
			result = run(
				{
					"version": 1,
					"calculated": [zero],
					"metrics": [metric or {**self.metric("zero"), "key": "total"}],
					"filters": [["name", "in", names]],
				}
			)
			return result["rows"][0][-1], next(c for c in result["columns"] if c["name"] == "total")

		value, read = column(self.amounts)
		self.assertEqual((value, read.get("read_rows")), (0, True))
		value, nothing = column(["no such record"])
		self.assertEqual((value, nothing.get("read_rows")), (0, None))
		# a count of none read none
		count = {"key": "total", "label": "Count", "doctype": self.DOCTYPE, "aggregate": "count"}
		self.assertNotIn("read_rows", column(["no such record"], count)[1])

	def test_a_preview_of_a_new_column_says_why_a_row_has_no_value(self):
		"""The new column's first rows say why one is not set, in the words a number over it says
		(ticket 149, critic 6 #2): Own is not 0 and says no currency."""
		from frappe.analytics.page.insights.api import preview_column

		left = {"key": "left", "label": "Left", "arithmetic": "{amount} - {own_amount}", "format": "currency"}
		args = {
			"source": {"doctype": self.DOCTYPE},
			"column": left,
			"filters": [["name", "in", self.amounts]],
		}
		self.assertNotIn("left_out", preview_column(**args))
		frappe.db.set_value(self.DOCTYPE, self.amounts[0], {"currency": None, "own_amount": 3})
		try:
			out = preview_column(**args)
			self.assertEqual(out["left_out"][0]["unset"], 1)
			self.assertEqual(out["left_out"][0]["unset_by"], [{"field": "Own", "currency_field": "Currency"}])
		finally:
			frappe.db.set_value(
				self.DOCTYPE, self.amounts[0], {"currency": self.currencies[0], "own_amount": 5}
			)

	def test_the_amount_a_result_is_said_in_needs_its_currency_and_a_ratio_none(self):
		"""Own less Amount is said in Own's currency, so Own must say one, zero or not; the number
		names it. A ratio of two amounts is in no currency: where Own is 0 it is 1, whatever
		currency Own says (ticket 154 review)."""
		from frappe.analytics.page.insights.api import get_rows

		back = {"key": "back", "label": "Back", "arithmetic": "{own_amount} - {amount}", "format": "currency"}
		ratio = {"key": "ratio", "label": "Ratio", "arithmetic": "({amount} - {own_amount}) / {amount}"}

		def values(column):
			rows = get_rows(
				{
					"version": 1,
					"source": {"doctype": self.DOCTYPE},
					"columns": ["name", column["key"]],
					"calculated": [column],
					"filters": [["name", "in", self.amounts]],
				}
			)
			return {r["name"]: r[column["key"]] for r in rows["rows"]}

		frappe.db.set_value(self.DOCTYPE, self.amounts[0], {"currency": None, "own_amount": 0})
		try:
			self.assertEqual(values(back), {self.amounts[0]: None, self.amounts[1]: -5})
			result = run(
				{
					"version": 1,
					"calculated": [back],
					"metrics": [{**self.metric("back"), "key": "total"}],
					"filters": [["name", "in", self.amounts]],
				}
			)
			self.assertEqual(
				result["left_out"][0]["unset_by"],
				[{"field": "Own", "currency_field": "Currency", "first": True}],
			)
			# its every row left out, it is empty for that reason, not for a filter
			from frappe.analytics.page.insights.api import query

			only = query(
				{
					"version": 1,
					"calculated": [back],
					"metrics": [{**self.metric("back"), "key": "total"}],
					"filters": [["name", "=", self.amounts[0]]],
				}
			)
			self.assertEqual(only["empty"]["cause"], "left_out")
			self.assertEqual(only["empty"]["left_out"][0]["rows"], 1)
			self.assertEqual(values(ratio)[self.amounts[0]], 1)
		finally:
			frappe.db.set_value(
				self.DOCTYPE, self.amounts[0], {"currency": self.currencies[0], "own_amount": 5}
			)

	def test_a_value_with_no_currency_is_read_over_none_of_the_groups_that_keep_others_apart(self):
		"""On a Number card: Amount kept apart by its ledger, Own by its row's currency, and a unique count beside them:
		the count is not read by the grouping that keeps only Own apart, never one per pair of them
		(critic 6 #15). A sum is read by every group, as the rows are."""
		spec = {
			"version": 1,
			"metrics": [
				{**self.metric("amount"), "key": "amount"},
				{**self.metric("own_amount"), "key": "own"},
				{
					"key": "records",
					"label": "Records",
					"doctype": self.DOCTYPE,
					"aggregate": "count_distinct",
					"field": "name",
				},
			],
			"group_by": ["ledger", "currency"],
			"filters": [["name", "in", self.amounts]],
		}
		# a table reads every value by every group: each row's count is that row's
		table = run(spec)
		self.assertNotIn("read_without", {c["name"]: c for c in table["columns"]}["records"])
		result = run(spec, RunOptions(number=True))
		self.assertNotIn("refused", result)
		columns = {c["name"]: c for c in result["columns"]}
		# Own's currency grouping is known before any number is read: the count is read without it.
		# Amount's ledger keeps its currencies apart only once its rows are read (`from_rows`), after
		# the count was read by it: one per ledger, as before
		self.assertEqual(columns["records"]["read_without"], ["currency"])
		self.assertNotIn("read_without", columns["amount"])
		self.assertEqual(sorted(r[-1] for r in result["rows"]), [1, 1])
