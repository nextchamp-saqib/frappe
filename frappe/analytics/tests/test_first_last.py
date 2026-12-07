# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""`first` and `last` of related records, and a day relative to today in a filter, as
`mvp/central-site-design.md` part 3 reads them: each value against the rows worked out here, as the
reader and as a reader limited to one company."""

import frappe
from frappe.analytics import engine
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import SpecError, dump, parse
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate

COMPANY, CUSTOMER, INVOICE = "FL Company", "FL Customer", "FL Invoice"
ROLE = "FL Reader"
READER = "fl-reader@example.com"  # ROLE, limited to company FL A
OUTSIDER = "fl-outsider@example.com"  # reads customers, not invoices
CUSTOMER_ROLE = "FL Customer Reader"
TODAY = "2026-03-31"
# name, company, signed up (days before TODAY)
CUSTOMERS = [
	("k1", "FL A", 100),
	("k2", "FL A", 60),
	("k3", "FL B", 45),
	("k4", "FL A", 20),
	("k5", "FL B", 90),
]
# invoice name, customer, company, posting date (days before TODAY), amount, status
INVOICES = [
	("i01", "k1", "FL A", 95, 10, "Paid"),
	("i02", "k1", "FL A", 50, 20, "Unpaid"),
	("i03", "k1", "FL B", 99, 30, "Paid"),  # k1's earliest, of a company READER may not read
	("i04", "k2", "FL A", 40, 40, "Paid"),
	("i05", "k2", "FL A", 40, 50, "Paid"),  # a tie with i04: first is the smaller name, last the larger
	("i06", "k2", "FL A", 10, 60, "Unpaid"),
	("i07", "k3", "FL B", 44, 70, "Paid"),
	("i08", "k4", "FL A", 5, 80, "Unpaid"),
	# k5 has none
]


def day(days_before: int) -> str:
	return str(add_days(getdate(TODAY), -days_before))


def _doctype(name, fields, perms, **extra):
	if frappe.db.exists("DocType", name):
		frappe.delete_doc("DocType", name, force=True)
	frappe.db.sql_ddl(f"drop table if exists `tab{name}`")
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "Prompt",
			"fields": fields,
			"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}, *perms],
			**extra,
		}
	).insert()


def link(fieldname, options):
	return {"fieldname": fieldname, "fieldtype": "Link", "options": options, "label": fieldname.title()}


def first_of(customer, field="posting_date", last=False, keep=lambda i: True):
	"""The worked-out answer: the earliest (or latest) kept invoice by date; on one date the smaller
	name is first and the larger last."""
	rows = [i for i in INVOICES if i[1] == customer and keep(i)]
	if not rows:
		return None
	# a date is days before today: the earliest has the most
	rows.sort(key=lambda i: (-i[3], i[0]))
	pick = rows[-1] if last else rows[0]
	return {"posting_date": getdate(day(pick[3])), "amount": pick[4], "name": pick[0]}[field]


class TestFirstLast(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		for role in (ROLE, CUSTOMER_ROLE):
			if not frappe.db.exists("Role", role):
				frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert()
		_doctype(
			COMPANY,
			[{"fieldname": "region", "fieldtype": "Data", "label": "Region"}],
			[{"role": ROLE, "read": 1}],
		)
		_doctype(
			CUSTOMER,
			[
				link("company", COMPANY),
				{"fieldname": "signed_up", "fieldtype": "Date", "label": "Signed Up"},
				{"fieldname": "signed_up_at", "fieldtype": "Datetime", "label": "Signed Up At"},
			],
			[{"role": ROLE, "read": 1}, {"role": CUSTOMER_ROLE, "read": 1}],
		)
		_doctype(
			INVOICE,
			[
				link("customer", CUSTOMER),
				link("company", COMPANY),
				{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
				{"fieldname": "amount", "fieldtype": "Currency", "label": "Amount"},
				{"fieldname": "status", "fieldtype": "Select", "options": "Paid\nUnpaid", "label": "Status"},
			],
			[{"role": ROLE, "read": 1}],
		)
		for name in ("FL A", "FL B"):
			frappe.get_doc({"doctype": COMPANY, "__newname": name, "region": name}).insert()
		for name, company, days in CUSTOMERS:
			frappe.get_doc(
				{
					"doctype": CUSTOMER,
					"__newname": name,
					"company": company,
					"signed_up": day(days),
					# late in the day it was made: a filter on days keeps the whole day
					"signed_up_at": f"{day(days)} 23:30:00",
				}
			).insert()
		for name, customer, company, days, amount, status in INVOICES:
			frappe.get_doc(
				{
					"doctype": INVOICE,
					"__newname": name,
					"customer": customer,
					"company": company,
					"posting_date": day(days),
					"amount": amount,
					"status": status,
				}
			).insert()
		for email, role in ((READER, ROLE), (OUTSIDER, CUSTOMER_ROLE)):
			if frappe.db.exists("User", email):
				frappe.delete_doc("User", email, force=True)
			user = frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": email.split("@")[0]}
			).insert()
			user.add_roles(role, "Desk User")
		frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": COMPANY, "for_value": "FL A"}
		).insert(ignore_permissions=True)
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for user in (READER, OUTSIDER):
			frappe.db.delete("User Permission", {"user": user})
			frappe.delete_doc("User", user, force=True, ignore_missing=True)
		for dt in (INVOICE, CUSTOMER, COMPANY):
			frappe.delete_doc("DocType", dt, force=True, ignore_missing=True)
		for role in (ROLE, CUSTOMER_ROLE):
			frappe.delete_doc("Role", role, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")

	def related(self, key, aggregate="first", field="posting_date", **kw):
		return {
			"key": key,
			"label": key,
			"doctype": INVOICE,
			"link_field": "customer",
			"aggregate": aggregate,
			"field": field,
			**kw,
		}

	def by_customer(self, *related, user="Administrator"):
		frappe.set_user(user)
		keys = [r["key"] for r in related]
		out = page_api.get_rows(
			{
				"version": 2,
				"source": {"doctype": CUSTOMER},
				"columns": ["name", *keys],
				"related": list(related),
			}
		)
		return {r["name"]: tuple(r[k] for k in keys) for r in out["rows"]}

	def test_first_and_last_of_each_customer(self):
		got = self.by_customer(
			self.related("first_date", order_by="posting_date"),
			self.related("first_amount", field="amount", order_by="posting_date"),
			self.related("last_amount", "last", field="amount", order_by="posting_date"),
			self.related(
				"first_paid", field="amount", order_by="posting_date", filters=[["status", "=", "Paid"]]
			),
		)
		expected = {
			c: (
				first_of(c) and str(first_of(c)),
				first_of(c, "amount"),
				first_of(c, "amount", last=True),
				first_of(c, "amount", keep=lambda i: i[5] == "Paid"),
			)
			for c, *_ in CUSTOMERS
		}
		self.assertEqual(got, expected)
		# a tie on the date: the smaller name first (R234), the larger last; none: empty (R235)
		self.assertEqual(got["k2"][1], 40)
		self.assertEqual(got["k5"], (None, None, None, None))
		last_paid = self.by_customer(
			self.related(
				"last_paid",
				"last",
				field="amount",
				order_by="posting_date",
				filters=[["status", "=", "Paid"]],
			)
		)
		self.assertEqual(last_paid["k2"], (50,))

	def test_order_by_is_creation_when_not_said(self):
		# made in the order of INVOICES: k1's first made is i01, its last i03
		got = self.by_customer(
			self.related("first_made", field="amount"), self.related("last_made", "last", field="amount")
		)
		self.assertEqual((got["k1"][0], got["k1"][1]), (10, 30))

	def test_a_count_of_customers_whose_first_paid_invoice_came_within_30_days(self):
		spec = {
			"version": 2,
			"metrics": [
				{
					"key": "n",
					"label": "N",
					"doctype": CUSTOMER,
					"aggregate": "count",
					"filters": [["days_to_pay", "<=", 30], ["signed_up", "<=", {"ago": 30, "unit": "day"}]],
				}
			],
			"related": [
				self.related("first_paid", order_by="posting_date", filters=[["status", "=", "Paid"]])
			],
			"calculated": [{"key": "days_to_pay", "days_between": ["signed_up", "first_paid"]}],
		}
		with self.freeze_time(TODAY):
			got = engine.run(spec)["rows"]
		# k1: 100 days, first paid i03 at 99 (1 day); k2: 60, i04 at 40 (20 days); k3: 45, i07 at 44
		# (1 day); k4 is 20 days old, not yet 30; k5 none
		self.assertEqual(got, [[3]])
		with self.freeze_time(TODAY):
			frappe.set_user(READER)
			# READER reads FL A only: k1's first paid of FL A is i01 at 95 (5 days); k2 the same; k4 young
			self.assertEqual(engine.run(spec)["rows"], [[2]])

	def test_a_reader_gets_the_first_of_the_rows_they_may_read(self):
		related = self.related("first_amount", field="amount", order_by="posting_date")
		got = self.by_customer(related, user=READER)
		# R233: k1's earliest (i03, FL B) is left out for READER, so its first is i01
		self.assertEqual(got, {"k1": (10,), "k2": (40,), "k4": (80,)})
		frappe.set_user(OUTSIDER)
		self.assertRaises(frappe.PermissionError, self.by_customer, related, user=OUTSIDER)

	def test_refusals(self):
		for bad in (
			self.related("x", field=None),
			self.related("x", "count", field=None, order_by="posting_date"),
			self.related("x", order_by="customer.company"),
		):
			with self.subTest(bad=bad), self.assertRaises(SpecError):
				parse(
					{
						"version": 2,
						"metrics": [{"key": "n", "label": "N", "doctype": CUSTOMER, "aggregate": "count"}],
						"related": [{k: v for k, v in bad.items() if v is not None}],
					}
				)
			frappe.clear_last_message()
		# an order that is not a date is refused where the field is known
		with self.assertRaises(frappe.ValidationError):
			self.by_customer(self.related("x", order_by="amount"))
		frappe.clear_last_message()

	def test_a_spec_with_first_dumps_as_written(self):
		body = {
			"version": 2,
			"metrics": [
				{
					"key": "n",
					"label": "N",
					"doctype": CUSTOMER,
					"aggregate": "count",
					"filters": [["signed_up", "<=", {"ago": 4, "unit": "week"}]],
				}
			],
			"related": [self.related("first_paid", "last", order_by="posting_date")],
		}
		self.assertEqual(dump(parse(body)), body)

	def test_a_day_before_today_in_a_filter(self):
		def count(filters):
			return engine.run(
				{
					"version": 2,
					"metrics": [
						{
							"key": "n",
							"label": "N",
							"doctype": CUSTOMER,
							"aggregate": "count",
							"filters": filters,
						}
					],
				}
			)["rows"][0][0]

		with self.freeze_time(TODAY):
			# at least 60 days old: k1, k2 (exactly 60), k5
			self.assertEqual(count([["signed_up", "<=", {"ago": 60, "unit": "day"}]]), 3)
			# on a Datetime, the 60th day before today is in whole: k2 signed up at 23:30 that day
			self.assertEqual(count([["signed_up_at", "<=", {"ago": 60, "unit": "day"}]]), 3)
			self.assertEqual(count([["signed_up_at", "<", {"ago": 60, "unit": "day"}]]), 2)
			self.assertEqual(count([["signed_up_at", ">", {"ago": 60, "unit": "day"}]]), 2)
			self.assertEqual(count([["signed_up", ">=", {"ago": 60, "unit": "day"}]]), 3)
			# three months back from 31 Mar is 31 Dec: k1 (21 Dec) and k5 (31 Dec)
			self.assertEqual(count([["signed_up", "<=", {"ago": 3, "unit": "month"}]]), 2)
			self.assertEqual(count([["signed_up", "<=", {"ago": 8, "unit": "week"}]]), 3)
		# the day moves with today (R236: today is the site's)
		with self.freeze_time(str(add_days(getdate(TODAY), 30))):
			self.assertEqual(count([["signed_up", "<=", {"ago": 60, "unit": "day"}]]), 4)

	def test_at_least_some_days_ago_on_the_date_ends_the_range_there(self):
		spec = {
			"version": 2,
			"metrics": [
				{
					"key": "n",
					"label": "N",
					"doctype": CUSTOMER,
					"aggregate": "count",
					"date_field": "signed_up",
				}
			],
			"filters": [["signed_up", "<=", {"ago": 45, "unit": "day"}]],
			"time": {"range": {"last": 6, "unit": "month"}, "interval": "month"},
		}
		with self.freeze_time(TODAY):
			result = engine.run(spec)
		# ticket 215: March reads no customer 45 days old, so it is left out, not a 0, and February,
		# cut at 14 Feb, says so
		got = {str(r[0])[:7]: r[1] for r in result["rows"]}
		self.assertNotIn("2026-03", got)
		self.assertEqual((got["2025-12"], got["2026-01"], got["2026-02"]), (2, 1, 1))
		self.assertEqual(result["partial"]["last"]["to"], "2026-02-14")
		self.assertEqual(result["covers"]["to"], "2026-02-14")
		# the same as a filter of the value's own, and over any time
		own = {**spec, "filters": []}
		own["metrics"] = [{**spec["metrics"][0], "filters": spec["filters"]}]
		for each in (own, {**spec, "time": {"interval": "month"}}):
			with self.freeze_time(TODAY):
				result = engine.run(each)
			got = {str(r[0])[:7]: r[1] for r in result["rows"]}
			self.assertNotIn("2026-03", got, each)
			self.assertEqual(result["partial"]["last"]["to"], "2026-02-14")

	def test_a_day_before_today_is_refused_where_it_means_nothing(self):
		for bad in (
			["signed_up", "=", {"ago": 3, "unit": "day"}],
			["signed_up", "in", [{"ago": 3, "unit": "day"}]],
			["signed_up", "<=", {"ago": 3, "unit": "hour"}],
			["signed_up", "<=", {"ago": -1, "unit": "day"}],
			["signed_up", "<=", {"ago": 3}],
			["signed_up", "<=", {"ago": 3, "unit": "day", "at": "end"}],
		):
			with self.subTest(bad=bad), self.assertRaises(SpecError):
				parse(
					{
						"version": 2,
						"metrics": [
							{
								"key": "n",
								"label": "N",
								"doctype": CUSTOMER,
								"aggregate": "count",
								"filters": [bad],
							}
						],
					}
				)
			frappe.clear_last_message()

	def test_a_day_before_today_compares_a_date_alone(self):
		# a number or a text compared with a day reads a wrong count, not a refusal, on MariaDB
		spec = {
			"version": 2,
			"metrics": [
				{
					"key": "n",
					"label": "N",
					"doctype": INVOICE,
					"aggregate": "count",
					"filters": [["amount", "<=", {"ago": 3, "unit": "day"}]],
				}
			],
		}
		self.assertRaises(frappe.ValidationError, engine.run, spec)
		frappe.clear_last_message()

	def test_a_relative_day_in_a_rows_list(self):
		with self.freeze_time(TODAY):
			out = page_api.get_rows(
				{
					"version": 2,
					"source": {"doctype": CUSTOMER},
					"columns": ["name"],
					"filters": [["signed_up", "<=", {"ago": 60, "unit": "day"}]],
				}
			)
		self.assertEqual({r["name"] for r in out["rows"]}, {"k1", "k2", "k5"})
