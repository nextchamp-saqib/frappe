# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A number shown another way: as a change, a % change, a running total or a share of
the total, with and without a group, each checked against plain SQL."""

from collections import defaultdict
from itertools import pairwise

import frappe
from frappe.analytics.engine import run
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_first_day, getdate

COMPANY, CUSTOMER, INVOICE = "SA Company", "SA Customer", "SA Invoice"
START = getdate("2026-01-01")

# name, company
CUSTOMERS = [("m1", "SA A"), ("m2", "SA A"), ("m3", "SA B"), ("m4", "SA A")]
# customer, company, amount, days after START
INVOICES = [
	("m1", "SA A", 100, 0),
	("m1", "SA A", 50, 0),
	("m1", "SA A", 70, 40),
	("m2", "SA A", 300, 35),
	("m2", "SA B", 40, 70),
	("m3", "SA B", 500, 10),
	("m3", "SA A", 25, 95),
	("m4", "SA A", 80, 65),
]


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
			"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
		}
	).insert()


def link(fieldname, options):
	return {"fieldname": fieldname, "fieldtype": "Link", "options": options, "label": fieldname.title()}


def data(fieldname, fieldtype="Data"):
	return {"fieldname": fieldname, "fieldtype": fieldtype, "label": fieldname.replace("_", " ").title()}


class TestShowAs(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		_doctype(COMPANY, [data("region")])
		_doctype(CUSTOMER, [link("company", COMPANY)])
		_doctype(
			INVOICE,
			[
				link("customer", CUSTOMER),
				link("company", COMPANY),
				data("amount", "Currency"),
				data("posting_date", "Date"),
			],
		)
		for name in ("SA A", "SA B"):
			frappe.get_doc({"doctype": COMPANY, "region": name}).insert().rename(name, force=True)
		for name, company in CUSTOMERS:
			frappe.get_doc({"doctype": CUSTOMER, "company": company}).insert().rename(name, force=True)
		for customer, company, amount, days in INVOICES:
			frappe.get_doc(
				{
					"doctype": INVOICE,
					"customer": customer,
					"company": company,
					"amount": amount,
					"posting_date": add_days(START, days),
				}
			).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for dt in (INVOICE, CUSTOMER, COMPANY):
			frappe.delete_doc("DocType", dt, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def values(self, result):
		dims = [i for i, c in enumerate(result["columns"]) if c["kind"] != "metric"]
		return {tuple(r[i] for i in dims): r[-1] for r in result["rows"]}

	def cells(self):
		"""The amount of each (month, company), summed here, so on every database alike."""
		cells = defaultdict(float)
		for r in frappe.get_all(INVOICE, fields=["posting_date", "company", "amount"]):
			cells[(str(get_first_day(r.posting_date)), r.company)] += r.amount
		return dict(cells)

	def spec(self, show_as=None, **kw):
		metric = {
			"label": "Sales",
			"doctype": INVOICE,
			"aggregate": "sum",
			"field": "amount",
			"date_field": "posting_date",
		}
		if show_as:
			metric["show_as"] = show_as
		return {"version": 1, "metrics": [metric], "time": {"interval": "month"}, **kw}

	def test_show_as_without_a_group(self):
		months = defaultdict(float)
		for (month, _company), amount in self.cells().items():
			months[month] += amount
		order = sorted(months)
		self.assertEqual(order, ["2026-01-01", "2026-02-01", "2026-03-01", "2026-04-01"])

		change = run(self.spec("change"))
		self.assertEqual(
			self.values(change),
			{("2026-01-01",): None, **{(m,): months[m] - months[p] for p, m in pairwise(order)}},
		)
		column = change["columns"][-1]
		# an inline metric's label is the author's: the engine adds nothing to it
		self.assertEqual((column["label"], column["show_as"], column["total"]), ("Sales", "change", None))

		percent = self.values(run(self.spec("percent_change")))
		self.assertAlmostEqual(
			percent[("2026-02-01",)],
			(months["2026-02-01"] - months["2026-01-01"]) * 100 / months["2026-01-01"],
		)
		self.assertIsNone(percent[("2026-01-01",)])

		running = run(self.spec("running_total"))
		self.assertEqual(
			[r[-1] for r in running["rows"]], [sum(months[m] for m in order[: i + 1]) for i in range(4)]
		)
		self.assertEqual(running["columns"][-1]["total"], "last")

		share = self.values(run(self.spec("share_of_total")))
		self.assertAlmostEqual(sum(share.values()), 100)
		self.assertAlmostEqual(share[("2026-01-01",)], months["2026-01-01"] * 100 / sum(months.values()))

		# no time axis: a running total runs along the sort order; a change is refused
		by_customer = run(
			{
				"version": 1,
				"metrics": [dict(self.spec("running_total")["metrics"][0])],
				"group_by": ["customer"],
				"order_by": [{"by": "sales", "order": "desc"}],
			}
		)
		self.assertEqual([r[-1] for r in by_customer["rows"]], [525.0, 865.0, 1085.0, 1165.0])
		with self.assertRaisesRegex(frappe.ValidationError, "time.interval"):
			run({"version": 1, "metrics": self.spec("change")["metrics"]})

	def test_show_as_with_a_group(self):
		cells = self.cells()
		change = self.values(run(self.spec("change", group_by=["company"])))
		# each company is its own series, and its first month has no change
		self.assertEqual(
			change[("2026-02-01", "SA A")], cells[("2026-02-01", "SA A")] - cells[("2026-01-01", "SA A")]
		)
		self.assertIsNone(change[("2026-01-01", "SA A")])
		self.assertIsNone(change[("2026-01-01", "SA B")])
		share = self.values(run(self.spec("share_of_total", group_by=["company"])))
		for month in {m for m, _c in cells}:
			total = sum(v for (m, _c), v in cells.items() if m == month)
			self.assertAlmostEqual(
				sum(v for (m, _c), v in share.items() if m == month and v is not None), 100
			)
			self.assertAlmostEqual(share[(month, "SA A")] or 0, cells.get((month, "SA A"), 0) * 100 / total)
		running = self.values(run(self.spec("running_total", group_by=["company"])))
		self.assertEqual(
			running[("2026-04-01", "SA A")], sum(v for (m, c), v in cells.items() if c == "SA A")
		)
		self.assertEqual(
			running[("2026-04-01", "SA B")], sum(v for (m, c), v in cells.items() if c == "SA B")
		)

	def test_no_change_against_a_period_the_range_cuts(self):
		"""Ticket 215: a range that starts inside its first month holds only some of that month's days,
		so the month after has no change against it, rather than one against a few days."""
		spec = self.spec("percent_change")
		spec["time"]["range"] = {"from": "2026-01-05", "to": "2026-04-30"}
		result = run(spec)
		self.assertEqual(result["partial"]["first"], {"period": "2026-01-01", "from": "2026-01-05"})
		percent = self.values(result)
		self.assertIsNone(percent[("2026-01-01",)])
		self.assertIsNone(percent[("2026-02-01",)])
		# Feb 370 -> Mar 120: the months the range holds whole are compared as before
		self.assertAlmostEqual(percent[("2026-03-01",)], (120 - 370) * 100 / 370)
		# a range that starts on the month's first day cuts nothing
		spec["time"]["range"] = {"from": "2026-01-01", "to": "2026-04-30"}
		self.assertAlmostEqual(self.values(run(spec))[("2026-02-01",)], (370 - 650) * 100 / 650)

	def test_change_counts_a_group_absent_in_a_period_as_0(self):
		"""Ticket 220 (N1): grouped by month and customer in an earlier step, which fills no empty
		period, a customer new in a month changes by all it has and one gone by all it had, so the
		changes of each month add up to the change of the month's total."""
		cells = defaultdict(float)
		for r in frappe.get_all(INVOICE, fields=["posting_date", "amount"]):
			cells[str(get_first_day(r.posting_date))] += r.amount
		months = sorted(cells)
		sales = dict(self.spec()["metrics"][0], key="sales")
		step = {
			"metrics": [sales, dict(sales, key="sales_change", show_as="change")],
			"group_by": ["customer"],
			"time": {"interval": "month"},
		}
		result = run(
			{
				"version": 1,
				"steps": {"by customer": step},
				"metrics": [
					{
						"key": "moved",
						"label": "Moved",
						"aggregate": "sum",
						"field": "sales_change",
						"date_field": "period",
						"step": "by customer",
					}
				],
				"time": {"interval": "month"},
			}
		)
		moved = self.values(result)
		for before, month in pairwise(months):
			self.assertAlmostEqual(moved[(month,)], cells[month] - cells[before])
		# the first month has no month before it: its sum of no changes is empty, not 0 (ticket 221)
		self.assertIsNone(moved[(months[0],)])
		# m1 has bills in Jan and Feb and none in Mar: its Mar row reads 0, changed by all of Feb's
		rows = run({"version": 1, **step})
		by = {(r[0], r[1]): (r[2], r[3]) for r in rows["rows"]}
		self.assertEqual(by[("2026-03-01", "m1")], (0, -70.0))
		# a new customer's first month changes by all it has; the first month of all has no change
		self.assertEqual(by[("2026-02-01", "m2")], (300.0, 300.0))
		self.assertIsNone(by[("2026-01-01", "m1")][1])
		# a ratio has no value for a group gone, not 0, so no change either (220's review)
		ratio = {"key": "ratio", "formula": "{sales} / {sales}", "show_as": "change"}
		rows = run({"version": 1, **step, "metrics": [*step["metrics"], ratio]})
		by = {(r[0], r[1]): r[2:] for r in rows["rows"]}
		self.assertEqual(by[("2026-03-01", "m1")][:2], [0, -70.0])
		self.assertIsNone(by[("2026-03-01", "m1")][2])

	def test_a_value_whose_own_age_rule_cuts_a_period_says_its_last_day(self):
		"""Ticket 220 (N4): beside a value that counts every row, one that counts rows at least 40
		days old counts March only to the 20th; the result says so for that value alone."""
		older = dict(
			self.spec()["metrics"][0],
			key="older",
			filters=[["posting_date", "<", {"ago": 40, "unit": "day"}]],
		)
		spec = self.spec()
		spec["metrics"] = [dict(spec["metrics"][0], key="all"), older]
		with self.freeze_time("2026-04-30"):
			result = run(spec)
		self.assertEqual(result["partial"]["values"], {"older": {"period": "2026-03-01", "to": "2026-03-20"}})
		with self.freeze_time("2026-04-30"):
			# a rule that ends on a period's last day cuts nothing
			older["filters"] = [["posting_date", "<", "2026-04-01"]]
			self.assertNotIn("values", run(spec).get("partial") or {})
