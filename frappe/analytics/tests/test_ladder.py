# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The ladder: groups in ranges, a step over an earlier step's result, and the rows behind a point,
against small DocTypes of their own and as real restricted users."""

from collections import Counter, defaultdict
from unittest.mock import patch

import frappe
from frappe.analytics import api, engine
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests import metric_doc
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_last_day, getdate, today

COMPANY = "AL Company"
ORDER = "AL Order"
RETURN = "AL Return"
READER_ROLE = "AL Reader"
READER = "al-reader@example.com"  # reads orders and returns; a test restricts them to one company
OUTSIDER = "al-outsider@example.com"  # a desk user with no role on the orders
COMPANIES = {"AL A": "North", "AL B": "South"}
START = getdate("2026-01-01")
CUSTOMER_STEP = "AL Customer Orders"
STEPS = {
	CUSTOMER_STEP: {
		"metrics": [{"metric": "AL Orders"}, {"metric": "AL Order Total"}],
		"group_by": ["customer"],
	}
}
ORDERS_METRIC = {"metric": "AL Orders"}

# (company, customer, group, amount, discount, posting days after START, due days after posting, code)
ORDERS = [
	("AL A", "c1", "Retail", 100, 10, 0, 30, " ab-1 "),
	("AL A", "c1", "Retail", 50, None, 3, 10, "Ab-2"),
	("AL A", "c1", "Wholesale", 300, 30, 20, 60, "cd-3"),
	("AL A", "c2", "Wholesale", 200, None, 45, 15, "CD-4"),
	("AL A", "c2", "Retail", 80, 8, 50, 90, "ef-5"),
	("AL A", "c3", "Retail", 40, None, 70, 5, "ef-6"),
	("AL B", "c4", "Retail", 70, 7, 1, 30, "gh-7"),
	("AL B", "c4", "Wholesale", 500, 50, 95, 45, "gh-8"),
	("AL B", "c4", "Retail", 30, None, 96, 30, "ij-9"),
	("AL B", "c5", "Retail", 30, 3, 200, 120, "ij-10"),
	("AL B", "c6", "Wholesale", 1000, 100, 400, 30, "kl-11"),
]
RETURNS = [("AL A", 40, 3), ("AL B", 25, 95)]


def posting(o):
	return add_days(START, o[5])


def due(o):
	return add_days(posting(o), o[6])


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
			"autoname": "hash",
			"title_field": "code" if name == ORDER else None,
			"fields": fields,
			"permissions": perms,
		}
	).insert()


def _user(email, roles):
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True)
	user = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0]}).insert()
	user.add_roles(*roles)


def v1(spec):
	return {"version": 1, **spec}


def run(spec):
	return engine.run(v1(spec))


def _drop(doctype, name):
	frappe.delete_doc(doctype, name, force=True, ignore_missing=True)


class TestLadder(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		cls.cleanup_content()
		if not frappe.db.exists("Role", READER_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": READER_ROLE, "desk_access": 1}).insert()
		_doctype(
			COMPANY,
			[{"fieldname": "region", "fieldtype": "Data", "label": "Region"}],
			[
				{"role": "System Manager", "read": 1, "write": 1, "create": 1},
				{"role": READER_ROLE, "read": 1},
			],
		)
		_doctype(
			ORDER,
			[
				{"fieldname": "company", "fieldtype": "Link", "options": COMPANY, "label": "Company"},
				{"fieldname": "customer", "fieldtype": "Data", "label": "Customer"},
				{"fieldname": "customer_group", "fieldtype": "Data", "label": "Customer Group"},
				{"fieldname": "code", "fieldtype": "Data", "label": "Code"},
				{"fieldname": "amount", "fieldtype": "Currency", "label": "Amount"},
				{"fieldname": "discount", "fieldtype": "Currency", "label": "Discount"},
				{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
				{"fieldname": "due_date", "fieldtype": "Date", "label": "Due Date"},
				{"fieldname": "cost", "fieldtype": "Currency", "label": "Cost", "permlevel": 1},
			],
			[
				{"role": "System Manager", "read": 1, "write": 1, "create": 1},
				{"role": "System Manager", "read": 1, "write": 1, "permlevel": 1},
				{"role": READER_ROLE, "read": 1},
			],
		)
		_doctype(
			RETURN,
			[
				{"fieldname": "company", "fieldtype": "Link", "options": COMPANY, "label": "Company"},
				{"fieldname": "amount", "fieldtype": "Currency", "label": "Amount"},
				{"fieldname": "return_date", "fieldtype": "Date", "label": "Return Date"},
			],
			[
				{"role": "System Manager", "read": 1, "write": 1, "create": 1},
				{"role": READER_ROLE, "read": 1},
			],
		)
		for name, region in COMPANIES.items():
			frappe.get_doc({"doctype": COMPANY, "region": region}).insert().rename(name, force=True)
		for o in ORDERS:
			frappe.get_doc(
				{
					"doctype": ORDER,
					"company": o[0],
					"customer": o[1],
					"customer_group": o[2],
					"amount": o[3],
					"discount": o[4],
					"cost": o[3] / 10,
					"posting_date": posting(o),
					"due_date": due(o),
					"code": o[7],
				}
			).insert()
		for company, amount, days in RETURNS:
			frappe.get_doc(
				{
					"doctype": RETURN,
					"company": company,
					"amount": amount,
					"return_date": add_days(START, days),
				}
			).insert()
		_user(READER, [READER_ROLE, "Desk User"])
		_user(OUTSIDER, ["Desk User"])

		frappe.get_doc(
			metric_doc("AL Orders", {"doctype": ORDER, "aggregate": "count", "date_field": "posting_date"})
		).insert()
		frappe.get_doc(
			metric_doc(
				"AL Order Total",
				{"doctype": ORDER, "aggregate": "sum", "field": "amount", "date_field": "posting_date"},
			)
		).insert()
		frappe.get_doc(
			metric_doc(
				"AL Average",
				{
					"formula": "{al_order_total} / {al_orders}",
					"parts": [
						{"metric": "AL Order Total", "key": "al_order_total"},
						{"metric": "AL Orders", "key": "al_orders"},
					],
				},
			)
		).insert()
		frappe.db.commit()

	@classmethod
	def cleanup_content(cls):
		# a Metric a Chart uses cannot be deleted: the chart goes first
		for name in frappe.get_all("Chart", {"chart_name": "AL Chart"}, pluck="name"):
			_drop("Chart", name)
		for name in ("AL Average", "AL Orders", "AL Order Total"):
			_drop("Metric", name)

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		cls.cleanup_content()
		for user in (READER, OUTSIDER):
			_drop("User", user)
		frappe.db.delete("User Permission", {"user": READER})
		for dt in (ORDER, RETURN, COMPANY):
			_drop("DocType", dt)
		_drop("Role", READER_ROLE)
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		# each test is a request of its own: no step result is kept from the one before
		frappe.local.analytics_step_sources = None

	def tearDown(self):
		frappe.set_user("Administrator")

	# helpers

	def values(self, result, metric):
		names = [c["name"] for c in result["columns"]]
		index = names.index(metric)
		dims = [i for i, c in enumerate(result["columns"]) if c["kind"] != "metric"]
		return {tuple(r[i] for i in dims): r[index] for r in result["rows"]}

	def count(self, **kw):
		return {"label": "N", "doctype": ORDER, "aggregate": "count", "date_field": "posting_date", **kw}

	def on_step(self, label, aggregate="count", **kw):
		return {"label": label, "step": CUSTOMER_STEP, "aggregate": aggregate, **kw}

	def restrict_reader_to(self, company):
		frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": COMPANY, "for_value": company}
		).insert(ignore_permissions=True)
		frappe.db.commit()
		self.addCleanup(self._clear_restrictions)

	def _clear_restrictions(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.db.delete("User Permission", {"user": READER})
		frappe.db.commit()
		frappe.cache.hdel("user_permissions", READER)

	# 1. what a metric reads

	def test_permlevel_field_is_refused(self):
		spec = {"metrics": [self.count(aggregate="sum", field="cost")]}
		frappe.set_user(READER)
		with self.assertRaises(frappe.PermissionError):
			run(spec)
		frappe.set_user("Administrator")
		self.assertAlmostEqual(run(spec)["rows"][0][0], sum(o[3] / 10 for o in ORDERS))

	# 2. a group in ranges

	def test_a_group_in_ranges(self):
		size = {
			"field": "amount",
			"ranges": [
				{"label": "large", "from": 300},
				{"label": "medium", "from": 80},
				{"label": "small", "to": 80},
			],
			"key": "size",
			"label": "Size",
		}
		# a value takes the first range it falls in: 300 is large, 80 is medium
		result = run({"metrics": [self.count()], "group_by": [size]})
		expected = Counter("large" if o[3] >= 300 else "medium" if o[3] >= 80 else "small" for o in ORDERS)
		self.assertEqual(self.values(result, "n"), {(k,): v for k, v in expected.items()})
		self.assertEqual((result["columns"][0]["name"], result["columns"][0]["label"]), ("size", "Size"))

	def test_a_grouping_in_ranges_keeps_the_order_of_its_ranges(self):
		size = {
			"field": "amount",
			"ranges": [
				{"label": "over 300", "from": 300},
				{"label": "80 to 300", "from": 80, "to": 300},
				{"label": "under 80", "to": 80},
			],
		}
		spec = {"metrics": [ORDERS_METRIC], "group_by": [size]}
		self.assertEqual([r[0] for r in run(spec)["rows"]], ["over 300", "80 to 300", "under 80"])
		orders = {
			"field": "al_orders",
			"ranges": [
				{"label": "many", "from": 3},
				{"label": "two", "from": 2, "to": 2},
				{"label": "one", "to": 1},
			],
			"key": "orders",
		}
		on_step = {"metrics": [self.on_step("Customers")], "group_by": [orders], "steps": STEPS}
		self.assertEqual([r[0] for r in run(on_step)["rows"]], ["many", "two", "one"])

	def test_a_value_in_no_range_says_where_it_is_not_that_it_is_not_set(self):
		# critic 5 C-4: credit notes below a grouping "from 0" read "Not Set", though each has an amount
		def rows(*ranges, **kw):
			group = {"field": "amount", "ranges": list(ranges), "key": "size"}
			return [tuple(r) for r in run({"metrics": [self.count()], "group_by": [group], **kw})["rows"]]

		self.assertEqual(rows({"label": "80 and more", "from": 80}), [("Below 80", 5), ("80 and more", 6)])
		self.assertEqual(rows({"label": "up to 80", "to": 80}), [("up to 80", 6), ("Above 80", 5)])
		self.assertEqual(
			rows({"label": "low", "to": 50}, {"label": "high", "from": 300}),
			[("low", 4), ("high", 3), ("In no range", 4)],
		)
		# a start with decimals is written with them
		self.assertEqual(rows({"label": "x", "from": 30.5}), [("Below 30.5", 2), ("x", 9)])
		# never joined to a person's own range of the same name
		self.assertEqual(
			rows({"label": "Below 80", "from": 80}),
			[("Below 80 (outside the ranges)", 5), ("Below 80", 6)],
		)
		# on a step's rows alike
		orders = {"field": "al_orders", "ranges": [{"label": "many", "from": 3}], "key": "orders"}
		on_step = {"metrics": [self.on_step("Customers")], "group_by": [orders], "steps": STEPS}
		self.assertEqual([r[0] for r in run(on_step)["rows"]], ["Below 3", "many"])

	# 3. a step over an earlier step's result

	def test_step_columns(self):
		fields = page_api.describe_source({"step": CUSTOMER_STEP}, steps=STEPS)["fields"]
		self.assertEqual(
			[(f["fieldname"], f["fieldtype"]) for f in fields],
			[("customer", "Data"), ("al_orders", "Int"), ("al_order_total", "Currency")],
		)
		by_company = {
			"AL By Company": {
				"metrics": [ORDERS_METRIC],
				"group_by": ["company"],
				"time": {"interval": "month"},
			}
		}
		fields = page_api.describe_source({"step": "AL By Company"}, steps=by_company)["fields"]
		columns = {f["fieldname"]: f for f in fields}
		self.assertEqual((columns["company"]["fieldtype"], columns["company"]["options"]), ("Link", COMPANY))
		self.assertEqual(columns["period"]["fieldtype"], "Date")
		# a step by the hour keeps the hour
		by_hour = {
			"AL By Hour": {
				"metrics": [
					{
						"key": "n",
						"label": "N",
						"doctype": ORDER,
						"aggregate": "count",
						"date_field": "creation",
					}
				],
				"time": {"interval": "hour"},
			}
		}
		fields = page_api.describe_source({"step": "AL By Hour"}, steps=by_hour)["fields"]
		self.assertEqual({f["fieldname"]: f["fieldtype"] for f in fields}["period"], "Datetime")

	def test_metric_group_in_ranges_and_chart_on_a_step(self):
		per_customer = defaultdict(lambda: [0, 0])
		for o in ORDERS:
			per_customer[o[1]][0] += 1
			per_customer[o[1]][1] += o[3]

		# an aggregate of an aggregate: the average of per-customer totals
		avg = self.on_step("Avg", "avg", field="al_order_total")
		result = run({"metrics": [avg], "steps": STEPS})
		self.assertAlmostEqual(
			result["rows"][0][0], sum(v[1] for v in per_customer.values()) / len(per_customer)
		)

		# a group in ranges over the result: customers by order-count bucket
		bucket = {
			"field": "al_orders",
			"ranges": [{"label": "1-2", "from": 1, "to": 2}, {"label": "3+", "from": 3}],
			"key": "bucket",
		}
		spec = {"metrics": [self.on_step("Customers")], "group_by": [bucket], "steps": STEPS}
		expected = Counter("3+" if v[0] >= 3 else "1-2" for v in per_customer.values())
		self.assertEqual(self.values(run(spec), "customers"), {(k,): v for k, v in expected.items()})

		# a filter after aggregating: customers with more than 2 orders
		spec = {
			"metrics": [self.on_step("Customers")],
			"filters": [["al_orders", ">", 2]],
			"steps": STEPS,
		}
		self.assertEqual(run(spec)["rows"], [[sum(1 for v in per_customer.values() if v[0] > 2)]])

		# a chart
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "AL Chart",
				"chart_type": "Bar",
				"spec": frappe.as_json(v1({"metrics": [avg], "steps": STEPS})),
			}
		).insert()
		data = page_api.get_chart_data(chart.name, {"company": "AL B"})
		b = defaultdict(float)
		for o in ORDERS:
			if o[0] == "AL B":
				b[o[1]] += o[3]
		self.assertAlmostEqual(data["result"]["rows"][0][0], sum(b.values()) / len(b))

	def test_filter_push_down_and_skipped(self):
		total = self.on_step("Avg", "sum", field="al_order_total")
		# company is not a column of the result but a field of the query's source: pushed down
		result = run({"metrics": [total], "filters": [["company", "=", "AL A"]], "steps": STEPS})
		self.assertEqual(result["rows"], [[sum(o[3] for o in ORDERS if o[0] == "AL A")]])
		self.assertEqual(result["skipped_filters"], [])
		# a column of the result: applied over the result
		result = run({"metrics": [total], "filters": [["customer", "=", "c4"]], "steps": STEPS})
		self.assertEqual(result["rows"], [[600]])
		# neither: a filter of the spec is refused, a dashboard's filter is skipped and said so
		with self.assertRaisesRegex(frappe.ValidationError, "does not apply"):
			run({"metrics": [total], "filters": [["return_date", "=", "2026-01-01"]], "steps": STEPS})
		result = page_api.query(
			v1({"metrics": [total], "steps": STEPS}), filters=[["return_date", "=", "2026-01-01"]]
		)
		self.assertEqual(result["rows"], [[sum(o[3] for o in ORDERS)]])
		self.assertEqual(
			result["skipped_filters"], [{"metric": "avg", "filter": ["return_date", "=", "2026-01-01"]}]
		)

	def test_merge_step_metric_with_a_doctype_metric(self):
		spec = {
			"metrics": [
				{
					"label": "Avg per customer",
					"step": "AL Monthly Customers",
					"aggregate": "avg",
					"field": "al_order_total",
					"date_field": "period",
				},
				{"metric": "AL Order Total"},
			],
			"time": {"interval": "month", "range": {"from": "2026-01-01", "to": "2026-03-31"}},
			"steps": {
				"AL Monthly Customers": {
					"metrics": [{"metric": "AL Order Total"}],
					"group_by": ["customer"],
					"time": {"interval": "month"},
				}
			},
		}
		result = run(spec)
		totals, customers = defaultdict(float), defaultdict(set)
		for o in ORDERS:
			if posting(o) <= getdate("2026-03-31"):
				month = posting(o).replace(day=1).isoformat()
				totals[month] += o[3]
				customers[month].add(o[1])
		self.assertEqual(self.values(result, "al_order_total"), {(m,): v for m, v in totals.items()})
		for month in totals:
			per_customer = defaultdict(float)
			for o in ORDERS:
				if posting(o).replace(day=1).isoformat() == month:
					per_customer[o[1]] += o[3]
			expected = sum(per_customer.values()) / len(per_customer)
			self.assertAlmostEqual(self.values(result, "avg_per_customer")[(month,)], expected)

	def test_a_numbers_own_filter_on_a_missing_column_is_refused(self):
		def customers(filters):
			return run({"metrics": [self.on_step("Customers", filters=filters)], "steps": STEPS})["rows"]

		per_customer = Counter(o[1] for o in ORDERS)
		self.assertEqual(
			customers([["al_orders", ">", 1]]), [[sum(1 for n in per_customer.values() if n > 1)]]
		)
		# a name that is not one of the result's columns: before, the filter was dropped and every
		# customer counted
		with self.assertRaisesRegex(frappe.ValidationError, "has no column"):
			customers([["AL_Orders", ">", 1]])

	def test_a_column_shown_another_way_is_labelled_once(self):
		spec = {
			"metrics": [
				{"label": "Orders", "doctype": ORDER, "aggregate": "count", "date_field": "posting_date"},
				{
					"label": "Orders: % Change",
					"doctype": ORDER,
					"aggregate": "count",
					"date_field": "posting_date",
					"show_as": "percent_change",
				},
				{"metric": "AL Orders", "show_as": "change"},
			],
			"time": {"interval": "month"},
		}
		labels = [c["label"] for c in run(spec)["columns"] if c["kind"] == "metric"]
		self.assertEqual(labels, ["Orders", "Orders: % Change", "AL Orders: Change"])

	def test_a_field_grouped_twice_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "grouped by twice"):
			run({"metrics": [ORDERS_METRIC], "group_by": ["customer", "customer"]})

	def test_row_cap(self):
		with patch("frappe.analytics.datasets.MAX_ROWS", 3):
			with self.assertRaisesRegex(frappe.ValidationError, "AL Customer Orders gives more than 3 rows"):
				run({"metrics": [self.on_step("A")], "steps": STEPS})

	def test_a_result_is_capped_in_sql(self):
		with patch("frappe.analytics.datasets.MAX_ROWS", 2):
			with self.assertRaisesRegex(frappe.ValidationError, "gives more than 2 rows"):
				run({"metrics": [ORDERS_METRIC], "group_by": ["customer"]})

	def test_a_limit_on_one_count_is_read_in_sql(self):
		counts = Counter(o[1] for o in ORDERS)
		for direction in ("desc", "asc"):
			spec = {
				"metrics": [ORDERS_METRIC],
				"group_by": ["customer"],
				"order_by": [{"by": "al_orders", "order": direction}],
			}
			every = run(spec)["rows"]
			self.assertEqual(sorted(r[1] for r in every), sorted(counts.values()))
			self.assertEqual(len(every), len(counts))
			top = run({**spec, "limit": 2})["rows"]
			self.assertEqual([r[1] for r in top], [r[1] for r in every[:2]])
		for limit in (0, True, "10"):
			with self.assertRaisesRegex(frappe.ValidationError, "whole number"):
				run({"metrics": [ORDERS_METRIC], "limit": limit})

	def test_source_rows_pages_are_deterministic_and_counted_up_to_a_cap(self):
		def page(start):
			rows = v1({"source": {"doctype": ORDER}, "columns": ["name", "customer"]})
			return page_api.get_rows(rows, start=start, limit=4)

		names = [r["name"] for start in range(0, len(ORDERS), 4) for r in page(start)["rows"]]
		self.assertEqual(len(names), len(ORDERS))
		self.assertEqual(len(set(names)), len(ORDERS))
		self.assertEqual(page(0)["total"], len(ORDERS))
		self.assertFalse(page(0)["total_capped"])
		with patch("frappe.analytics.api.COUNT_UPPER_BOUND", 5):
			self.assertEqual(page(0)["total"], 5)
			self.assertTrue(page(0)["total_capped"])
			# past the cap the count still runs past the page, so a reader can page on
			self.assertGreater(page(4)["total"], 8)

	def test_between_on_a_linked_datetime_keeps_its_last_day(self):
		# the companies were made today: a day's range on their creation reads the whole day
		spec = {"metrics": [ORDERS_METRIC], "filters": [["company.creation", "between", [today(), today()]]]}
		self.assertEqual(run(spec)["rows"], [[len(ORDERS)]])
		spec["filters"] = [["company.creation", "timespan", "today"]]
		self.assertEqual(run(spec)["rows"], [[len(ORDERS)]])

	def test_empty_periods_past_the_cap_are_said_not_filled(self):
		spec = {"metrics": [ORDERS_METRIC], "time": {"interval": "day"}}
		self.assertNotIn("empty_periods_not_filled", run(spec))
		with patch("frappe.analytics.periods.MAX_FILLED_ROWS", 5):
			self.assertTrue(run(spec)["empty_periods_not_filled"])

	# 4. permissions through an earlier step

	def test_a_step_that_reads_itself_is_refused_not_looped(self):
		loop = {"label": "A", "step": "loop", "aggregate": "count"}
		spec = {"metrics": [loop], "steps": {"loop": {"metrics": [loop]}}}
		with self.assertRaisesRegex(frappe.ValidationError, "reads itself"):
			run(spec)

	def test_a_step_runs_with_the_users_permissions(self):
		total = self.on_step("Total", "sum", field="al_order_total")
		self.restrict_reader_to("AL B")
		frappe.set_user(READER)
		result = run({"metrics": [total], "group_by": ["customer"], "steps": STEPS})
		self.assertEqual(self.values(result, "total"), {("c4",): 600, ("c5",): 30, ("c6",): 1000})
		frappe.set_user(OUTSIDER)
		with self.assertRaises(frappe.PermissionError):
			run({"metrics": [total], "steps": STEPS})

	# 6. rows behind a point

	def test_rows_of_a_doctype_metric(self):
		spec = v1(
			{
				"metrics": [ORDERS_METRIC],
				"group_by": ["customer_group"],
				"time": {"interval": "month"},
				"filters": [["company", "=", "AL A"]],
			}
		)
		result = run(spec)
		for (month, group), value in self.values(result, "al_orders").items():
			if not value:
				continue
			out = page_api.get_point_rows(spec, point={"time": month, "group": {"customer_group": group}})
			self.assertEqual(out["total"], value, (month, group))
			self.assertEqual(len(out["rows"]), value)
			# the list view of the same documents: the point's filters, and its own count of them
			filters = out["list_view"]["filters"]
			self.assertEqual(out["list_view"]["doctype"], ORDER)
			self.assertEqual(
				filters,
				[
					[ORDER, "company", "=", "AL A"],
					[ORDER, "posting_date", "between", [month, str(get_last_day(month))]],
					[ORDER, "customer_group", "=", group],
				],
			)
			self.assertEqual(len(frappe.get_list(ORDER, filters=filters, limit=0)), value)
		names = [c["name"] for c in out["columns"]]
		self.assertEqual(names[:3], ["name", "code", "posting_date"])

	def test_rows_without_a_list_view(self):
		# a filter through a Link
		out = page_api.get_point_rows(
			v1({"metrics": [ORDERS_METRIC], "filters": [["company.region", "=", "South"]]})
		)
		self.assertEqual(out["total"], sum(1 for o in ORDERS if o[0] == "AL B"))
		self.assertIsNone(out["list_view"])
		# two conditions on one field
		spec = {"metrics": [self.count(filters=[["amount", ">", 40]])], "filters": [["amount", "<", 500]]}
		out = page_api.get_point_rows(v1(spec))
		self.assertEqual(out["total"], sum(1 for o in ORDERS if 40 < o[3] < 500))
		self.assertEqual(out["total"], run(spec)["rows"][0][0])
		self.assertIsNone(out["list_view"])
		# a group in ranges
		size = {
			"field": "amount",
			"ranges": [{"label": "small", "to": 79}, {"label": "large", "from": 80}],
			"key": "size",
		}
		out = page_api.get_point_rows(
			v1({"metrics": [ORDERS_METRIC], "group_by": [size]}), point={"group": {"size": "small"}}
		)
		self.assertEqual(out["total"], sum(1 for o in ORDERS if o[3] <= 79))
		self.assertIsNone(out["list_view"])

	def test_rows_respect_permissions(self):
		self.restrict_reader_to("AL A")
		frappe.set_user(READER)
		out = page_api.get_point_rows(v1({"metrics": [ORDERS_METRIC]}), limit=100)
		self.assertEqual(out["total"], sum(1 for o in ORDERS if o[0] == "AL A"))
		frappe.set_user(OUTSIDER)
		with self.assertRaises(frappe.PermissionError):
			page_api.get_point_rows(v1({"metrics": [ORDERS_METRIC]}))

	def test_rows_of_a_formula(self):
		spec = v1({"metrics": [{"metric": "AL Average"}], "group_by": ["company"]})
		point = {"group": {"company": "AL B"}}
		out = page_api.get_point_rows(spec, point=point)
		b = [o[3] for o in ORDERS if o[0] == "AL B"]
		self.assertEqual(out["kind"], "formula")
		self.assertEqual(out["metric"], "al_average")
		parts = {p["label"]: p["value"] for p in out["parts"]}
		self.assertEqual(parts, {"AL Order Total": sum(b), "AL Orders": len(b)})
		self.assertAlmostEqual(out["value"], sum(b) / len(b))
		# a part, by the key the formula's answer gives it
		orders = next(p["metric"] for p in out["parts"] if p["label"] == "AL Orders")
		part = page_api.get_point_rows(spec, metric=orders, point=point)
		self.assertEqual(part["total"], len(b))

	def test_rows_of_a_step_metric_drill_further(self):
		bucket = {
			"field": "al_orders",
			"ranges": [{"label": "1-2", "from": 1, "to": 2}, {"label": "3+", "from": 3}],
			"key": "bucket",
		}
		spec = v1(
			{
				"metrics": [self.on_step("Customers", field="al_orders")],
				"group_by": [bucket],
				"steps": STEPS,
			}
		)
		value = self.values(run(spec), "customers")[("3+",)]
		out = page_api.get_point_rows(spec, point={"group": {"bucket": "3+"}})
		self.assertEqual(out["kind"], "step")
		self.assertEqual(out["total"], value)
		self.assertEqual(out["drill"]["metric"], "al_orders")
		row = out["rows"][0]
		self.assertEqual(row["_point"], {"time": None, "group": {"customer": row["customer"]}})
		inner = page_api.get_point_rows(
			out["drill"]["spec"], metric=out["drill"]["metric"], point=row["_point"]
		)
		self.assertEqual(inner["total"], row["al_orders"])
		self.assertEqual({r["customer"] for r in inner["rows"]}, {row["customer"]})
