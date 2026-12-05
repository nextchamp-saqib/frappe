# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Explore: a ratio inside a spec, a result of an earlier step used before it is saved,
the rows of a source with linked fields and new columns, "compare with the period before", and
saving a chart with the results it builds on. Against small DocTypes of their own, as a user who
is restricted to one company."""

import json
from collections import defaultdict

import frappe
from frappe.analytics.engine import RunOptions, run
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import dump, parse
from frappe.analytics.tests import metric_doc
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_months, get_first_day, getdate, today

COMPANY = "EX Company"
ORDER = "EX Order"
ROLE = "EX Reader"
READER = "ex-reader@example.com"
COMPANIES = {"EX A": "North", "EX B": "South"}
# (company, customer, status, amount, posting days before today, cost)
ORDERS = [
	("EX A", "c1", "Paid", 100, 1, 10),
	("EX A", "c1", "Unpaid", 50, 2, 5),
	("EX A", "c1", "Paid", 300, 40, 30),
	("EX A", "c2", "Paid", 200, 3, 20),
	("EX A", "c2", "Unpaid", 80, 45, 8),
	("EX A", "c3", "Paid", 40, 70, 4),
	("EX B", "c4", "Paid", 70, 1, 7),
	("EX B", "c4", "Unpaid", 500, 35, 50),
	("EX B", "c5", "Paid", 30, 2, 3),
]


def _doctype(name, fields, perms):
	if frappe.db.exists("DocType", name):
		frappe.delete_doc("DocType", name, force=True)
	frappe.db.sql_ddl(f"drop table if exists `tab{name}`")
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "Prompt" if name == COMPANY else "hash",
			"fields": fields,
			"permissions": perms,
		}
	).insert()


def count(rows, **where):
	return sum(1 for r in rows if all(r[k] == v for k, v in where.items()))


class TestExplore(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		if not frappe.db.exists("Role", ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert()
		_doctype(
			COMPANY,
			[{"fieldname": "region", "fieldtype": "Data", "label": "Region"}],
			[{"role": "System Manager", "read": 1, "write": 1, "create": 1}, {"role": ROLE, "read": 1}],
		)
		_doctype(
			ORDER,
			[
				{"fieldname": "company", "fieldtype": "Link", "options": COMPANY, "label": "Company"},
				{"fieldname": "customer", "fieldtype": "Data", "label": "Customer"},
				{"fieldname": "status", "fieldtype": "Data", "label": "Status"},
				{"fieldname": "amount", "fieldtype": "Currency", "label": "Amount"},
				{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
				{"fieldname": "cost", "fieldtype": "Currency", "label": "Cost", "permlevel": 1},
			],
			[
				{"role": "System Manager", "read": 1, "write": 1, "create": 1},
				{"role": "System Manager", "read": 1, "write": 1, "permlevel": 1},
				{"role": ROLE, "read": 1},
			],
		)
		for name, region in COMPANIES.items():
			frappe.get_doc({"doctype": COMPANY, "__newname": name, "region": region}).insert()
		cls.orders = []
		for company, customer, status, amount, days, cost in ORDERS:
			row = dict(
				company=company,
				customer=customer,
				status=status,
				amount=amount,
				posting_date=add_days(today(), -days),
				cost=cost,
			)
			frappe.get_doc({"doctype": ORDER, **row}).insert()
			cls.orders.append(row)
		if frappe.db.exists("User", READER):
			frappe.delete_doc("User", READER, force=True)
		user = frappe.get_doc({"doctype": "User", "email": READER, "first_name": "ex reader"}).insert()
		user.add_roles(ROLE)
		frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": COMPANY, "for_value": "EX A"}
		).insert()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Chart", {"chart_name": ["like", "EX %"]}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		frappe.delete_doc("User", READER, force=True, ignore_missing=True)
		for name in (ORDER, COMPANY):
			frappe.delete_doc("DocType", name, force=True, ignore_missing=True)
		frappe.delete_doc("Role", ROLE, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")

	def a_orders(self):
		return [o for o in self.orders if o["company"] == "EX A"]

	def test_ratio_with_its_own_parts(self):
		frappe.set_user(READER)
		spec = {
			"version": 1,
			"metrics": [
				{
					"label": "Paid share",
					"formula": "{paid} * 100 / {all}",
					"format": "percent",
					"parts": [
						{
							"label": "Paid",
							"doctype": ORDER,
							"aggregate": "count",
							"filters": [["status", "=", "Paid"]],
						},
						{"label": "All", "doctype": ORDER, "aggregate": "count"},
					],
				}
			],
			"group_by": ["customer"],
		}
		result = run(spec)
		self.assertEqual([c["name"] for c in result["columns"]], ["customer", "paid_share"])
		got = {r[0]: r[1] for r in result["rows"]}
		for customer in ("c1", "c2", "c3"):
			mine = [o for o in self.a_orders() if o["customer"] == customer]
			self.assertAlmostEqual(got[customer], count(mine, status="Paid") * 100 / len(mine))
		self.assertNotIn("c4", got)  # the User Permission holds inside the parts
		# a table adds up a column by what made it: never a formula
		self.assertIsNone(result["columns"][1]["aggregate"])

		# the rows behind a part, as the rows panel asks for them
		parts = page_api.get_point_rows(spec, point={"group": {"customer": "c1"}})
		self.assertEqual({p["metric"]: p["value"] for p in parts["parts"]}, {"paid": 2, "all": 3})

	def test_ratio_parts_are_checked(self):
		# a part is no formula, and a formula names only keys it can reach
		for parts in (
			[{"label": "A", "formula": "{b}"}],
			[{"label": "A", "doctype": ORDER, "aggregate": "count"}],
		):
			spec = {"version": 1, "metrics": [{"label": "R", "formula": "{a} / {b}", "parts": parts}]}
			with self.subTest(parts=parts):
				self.assertRaises(frappe.ValidationError, run, spec)

	def test_a_result_used_before_it_is_saved(self):
		frappe.set_user(READER)
		inner = {
			"metrics": [
				{"label": "Orders", "doctype": ORDER, "aggregate": "count"},
				{"label": "Total", "doctype": ORDER, "aggregate": "sum", "field": "amount"},
			],
			"group_by": ["customer"],
		}
		spec = {
			"version": 1,
			"steps": {"EX by customer": inner},
			"metrics": [
				{"label": "Customers", "step": "EX by customer", "aggregate": "count"},
				{"label": "Average total", "step": "EX by customer", "aggregate": "avg", "field": "total"},
			],
			"filters": [["orders", ">=", 2]],  # a filter on a result: customers with two orders or more
		}
		by_customer = defaultdict(list)
		for o in self.a_orders():
			by_customer[o["customer"]].append(o["amount"])
		kept = [sum(v) for v in by_customer.values() if len(v) >= 2]
		result = run(spec)
		[[customers, average]] = result["rows"]
		self.assertEqual([c["aggregate"] for c in result["columns"]], ["count", "avg"])
		self.assertEqual(customers, len(kept))
		self.assertAlmostEqual(average, sum(kept) / len(kept))

		# the result's rows, as Explore shows them before grouping again
		out = page_api.get_rows(
			{
				"version": 1,
				"source": {"step": "EX by customer"},
				"filters": [["orders", ">=", 2]],
				"order_by": [{"by": "total", "order": "asc"}],
				"steps": {"EX by customer": inner},
			}
		)
		self.assertEqual(out["total"], len(kept))
		self.assertEqual([r["total"] for r in out["rows"]], sorted(kept))
		self.assertEqual([c["name"] for c in out["columns"]], ["customer", "orders", "total"])

		# a name that is no result of this query
		self.assertRaises(
			frappe.ValidationError,
			run,
			{"version": 1, "metrics": [{"label": "X", "step": "nothing", "aggregate": "count"}]},
		)

	def test_rows_with_linked_fields_and_related_values(self):
		frappe.set_user(READER)
		out = page_api.get_rows(
			{
				"version": 1,
				"source": {"doctype": ORDER},
				"columns": ["customer", "company.region", "amount"],
				"filters": [["amount", ">=", 100]],
				"order_by": [{"by": "amount", "order": "desc"}],
			},
			limit=2,
		)
		large = sorted((o["amount"] for o in self.a_orders() if o["amount"] >= 100), reverse=True)
		self.assertEqual(out["total"], len(large))
		self.assertEqual([r["amount"] for r in out["rows"]], large[:2])
		self.assertEqual({r["company.region"] for r in out["rows"]}, {"North"})
		labels = {c["name"]: c["label"] for c in out["columns"]}
		self.assertEqual(labels["company.region"], "Company: Region")

		# a new column: a value of each company from the orders that point at it
		def companies(field, key):
			return {
				"version": 1,
				"source": {"doctype": COMPANY},
				"columns": ["name", key],
				"related": [
					{
						"key": key,
						"doctype": ORDER,
						"link_field": "company",
						"aggregate": "sum",
						"field": field,
					}
				],
			}

		out = page_api.get_rows(companies("amount", "total"))
		self.assertEqual(
			{r["name"]: r["total"] for r in out["rows"]}, {"EX A": sum(o["amount"] for o in self.a_orders())}
		)

		# a field the user may not read, directly or inside a related value
		rows = {"version": 1, "source": {"doctype": ORDER}}
		self.assertRaises(frappe.PermissionError, page_api.get_rows, {**rows, "columns": ["cost"]})
		self.assertRaises(frappe.PermissionError, page_api.get_rows, companies("cost", "c2"))
		self.assertRaises(frappe.ValidationError, page_api.get_rows, {**rows, "columns": ["amount; drop"]})

	def test_compare_with_the_period_before(self):
		# on the 1st and the 15th, each with an order that day: the class's orders are days before the
		# real today, so on a 1st none is in this month, and a series without a range ends at its last row
		first = get_first_day(today())
		for day in (first, add_days(first, 14)):
			with self.subTest(day=day), self.freeze_time(day):
				order = frappe.get_doc(
					{"doctype": ORDER, "company": "EX A", "customer": "c1", "amount": 25, "posting_date": day}
				).insert()
				try:
					self.compare_with_the_period_before(day)
				finally:
					frappe.set_user("Administrator")
					frappe.delete_doc(ORDER, order.name, force=True)

	def compare_with_the_period_before(self, day):
		frappe.set_user(READER)
		spec = {
			"version": 1,
			"metrics": [
				{
					"label": "Total",
					"doctype": ORDER,
					"aggregate": "sum",
					"field": "amount",
					"date_field": "posting_date",
				}
			],
			"time": {"interval": "month"},
		}
		result = run(spec, RunOptions(compare_to_date=True))
		last = result["partial"]["last"]
		self.assertEqual((last["period"], last["to"]), (str(get_first_day(day)), str(day)))
		previous = last["previous"]
		start, end = getdate(previous["from"]), getdate(previous["to"])
		self.assertEqual(start, get_first_day(add_months(day, -1)))
		self.assertEqual(end, add_days(start, getdate(day).day - 1))
		expected = sum(o["amount"] for o in self.a_orders() if start <= getdate(o["posting_date"]) <= end)
		self.assertEqual(previous["values"]["total"], expected)

	def chart(self, title, chart_type, spec):
		return frappe.get_doc(
			{"doctype": "Chart", "chart_name": title, "chart_type": chart_type, "spec": json.dumps(spec)}
		).insert()

	def test_a_name_with_an_accent_is_found(self):
		metric = frappe.get_doc(metric_doc("EX Café 5%", {"doctype": ORDER, "aggregate": "count"})).insert()
		self.addCleanup(frappe.delete_doc, "Metric", metric.name, force=True)
		# the chart's spec is stored as JSON escapes it: `Café`
		chart = self.chart("EX Café chart", "Bar", {"version": 1, "metrics": [{"metric": metric.name}]})
		# a Metric in use is not deleted: the chart goes first
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		self.assertEqual(
			page_api.where_used(metric.name)["charts"],
			[
				{
					"name": chart.name,
					"title": "EX Café chart",
					"chart_type": "Bar",
					"owner": "Administrator",
					"owner_name": "Administrator",
					"dashboards": [],
				}
			],
		)

	def test_save_a_chart_with_the_result_it_builds_on(self):
		inner = {
			"metrics": [{"label": "Orders", "doctype": ORDER, "aggregate": "count"}],
			"group_by": ["customer"],
		}
		spec = {
			"version": 1,
			"steps": {"EX step": inner},
			"metrics": [{"label": "Customers", "step": "EX step", "aggregate": "count"}],
			"group_by": ["orders"],
		}
		chart = self.chart("EX Customers by orders", "Bar", spec)
		# stored in its canonical form, its step with it
		stored = json.loads(frappe.db.get_value("Chart", chart.name, "spec"))
		self.assertEqual(stored, dump(parse(spec)))

		# saved again: the same Chart
		chart.chart_type = "Row"
		chart.save()
		self.assertEqual(frappe.db.get_value("Chart", chart.name, "chart_type"), "Row")

		# Explore reads the step back, to show it as the first step
		back = page_api.get_chart(chart.name)
		self.assertEqual(back["title"], "EX Customers by orders")
		self.assertEqual(back["spec"]["steps"], dump(parse(spec))["steps"])
		self.assertEqual(run(back["spec"])["rows"], run(spec)["rows"])
