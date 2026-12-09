# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The metric engine against its own small DocTypes, as real restricted users."""

import itertools
import json
from collections import defaultdict

import frappe
from frappe.analytics import api, engine, links
from frappe.analytics.engine import RunOptions, run
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import parse_filters
from frappe.analytics.tests import metric_doc
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate
from frappe.utils.data import get_first_day, get_first_day_of_week, get_quarter_start, get_year_start

COMPANY = "AQ Company"
ORDER = "AQ Order"
RETURN = "AQ Return"
READER_ROLE = "AQ Reader"
READER = "aq-reader@example.com"  # reads orders, restricted to company A by a test
OUTSIDER = "aq-outsider@example.com"  # no role on the orders
COMPANIES = {"AQ A": "North", "AQ B": "South"}
START = getdate("2026-01-01")

# (company, group, amount, cost, days after START, customer)
ORDERS = [
	("AQ A", "Retail", 100, 10, 0, "c1"),
	("AQ A", "Retail", 50, 5, 3, "c1"),
	("AQ A", "Wholesale", 300, 30, 20, "c2"),
	("AQ A", "Wholesale", 200, 20, 45, "c3"),
	("AQ B", "Retail", 70, 7, 1, "c4"),
	("AQ B", "Wholesale", 500, 50, 95, "c4"),
	("AQ B", "Retail", 30, 3, 200, "c5"),
	("AQ B", "Wholesale", 1000, 100, 400, "c6"),
]
RETURNS = [("AQ A", 40, 3), ("AQ B", 25, 95), ("AQ B", 5, 120)]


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
			"fields": fields,
			"permissions": perms,
		}
	).insert()


def _drop_chart():
	"""The test's Chart and Dashboard: a Metric a chart uses cannot be deleted."""
	frappe.delete_doc("Dashboard", "AQ Dashboard", force=True, ignore_missing=True)
	for name in frappe.get_all("Chart", filters={"chart_name": "AQ Chart"}, pluck="name"):
		frappe.delete_doc("Chart", name, force=True)


def _user(email, roles):
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True)
	user = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0]}).insert()
	user.add_roles(*roles)


class TestQuery(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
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
				{"fieldname": "customer_group", "fieldtype": "Data", "label": "Customer Group"},
				{"fieldname": "customer", "fieldtype": "Data", "label": "Customer"},
				{"fieldname": "amount", "fieldtype": "Currency", "label": "Amount"},
				{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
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
		for company, group, amount, cost, days, customer in ORDERS:
			frappe.get_doc(
				{
					"doctype": ORDER,
					"company": company,
					"customer_group": group,
					"customer": customer,
					"amount": amount,
					"cost": cost,
					"posting_date": add_days(START, days),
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

		_drop_chart()
		for name in ("AQ Average", "AQ Order Total", "AQ Orders"):
			if frappe.db.exists("Metric", name):
				frappe.delete_doc("Metric", name, force=True)
		frappe.get_doc(
			metric_doc(
				"AQ Order Total",
				{
					"doctype": ORDER,
					"aggregate": "sum",
					"field": "amount",
					"date_field": "posting_date",
					"format": "currency",
				},
			)
		).insert()
		frappe.get_doc(
			metric_doc("AQ Orders", {"doctype": ORDER, "aggregate": "count", "date_field": "posting_date"})
		).insert()
		frappe.get_doc(
			metric_doc(
				"AQ Average",
				{
					"formula": "{aq_order_total} / {aq_orders}",
					"parts": [
						{"metric": "AQ Order Total", "key": "aq_order_total"},
						{"metric": "AQ Orders", "key": "aq_orders"},
					],
				},
			)
		).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		_drop_chart()
		for name in ("AQ Average", "AQ Order Total", "AQ Orders"):
			frappe.delete_doc("Metric", name, force=True, ignore_missing=True)
		for user in (READER, OUTSIDER):
			frappe.delete_doc("User", user, force=True, ignore_missing=True)
		frappe.db.delete("User Permission", {"user": READER})
		for dt in (ORDER, RETURN, COMPANY):
			frappe.delete_doc("DocType", dt, force=True, ignore_missing=True)
		frappe.delete_doc("Role", READER_ROLE, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")

	# helpers

	def inline(
		self, label="Total", aggregate="sum", field="amount", doctype=ORDER, date_field="posting_date", **kw
	):
		return {
			"label": label,
			"doctype": doctype,
			"aggregate": aggregate,
			"field": field,
			"date_field": date_field,
			**kw,
		}

	def as_dict(self, result, metric):
		"""{(dims...): value} of one metric column, by its key."""
		names = [c["name"] for c in result["columns"]]
		index = names.index(metric)
		dims = [i for i, c in enumerate(result["columns"]) if c["kind"] != "metric"]
		return {tuple(r[i] for i in dims): r[index] for r in result["rows"]}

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

	# shape and aggregates

	def test_one_metric(self):
		result = run({"version": 1, "metrics": [{"metric": "AQ Order Total"}]})
		self.assertEqual(result["rows"], [[sum(o[2] for o in ORDERS)]])
		self.assertEqual(
			result["columns"],
			[
				{
					"name": "aq_order_total",
					"label": "AQ Order Total",
					"kind": "metric",
					"fieldtype": "Currency",
					"format": "Currency",
					"precision": 2,
					"aggregate": "sum",
					"metric": "AQ Order Total",
					"currency": frappe.db.get_default("currency"),
				}
			],
		)
		self.assertEqual(result["skipped_filters"], [])
		self.assertEqual(result["drill"]["aq_order_total"]["doctype"], ORDER)

	def test_aggregates_on_one_doctype(self):
		amounts = [o[2] for o in ORDERS]
		result = run(
			{
				"version": 1,
				"metrics": [
					self.inline("Sum"),
					self.inline("Count", "count", None),
					self.inline("Average", "avg"),
					self.inline("Min", "min"),
					self.inline("Max", "max"),
					self.inline("Customers", "count_distinct", "customer"),
				],
			}
		)
		self.assertEqual(
			result["rows"],
			[[sum(amounts), len(amounts), sum(amounts) / len(amounts), min(amounts), max(amounts), 6]],
		)

	def test_group_by_field_and_link(self):
		result = run(
			{"version": 1, "metrics": [self.inline()], "group_by": ["customer_group", "company.region"]}
		)
		expected = defaultdict(float)
		for company, group, amount, *_ in ORDERS:
			expected[(group, COMPANIES[company])] += amount
		self.assertEqual(self.as_dict(result, "total"), dict(expected))
		self.assertEqual(result["columns"][1]["label"], "Region")

	def test_time_intervals(self):
		truncate = {
			"day": lambda d: d,
			"week": get_first_day_of_week,
			"month": get_first_day,
			"quarter": get_quarter_start,
			"year": get_year_start,
		}
		for interval, fn in truncate.items():
			expected = defaultdict(float)
			for o in ORDERS:
				expected[(str(fn(add_days(START, o[4]))),)] += o[2]
			result = run({"version": 1, "metrics": [self.inline()], "time": {"interval": interval}})
			values = self.as_dict(result, "total")
			self.assertEqual({k: v for k, v in values.items() if v}, dict(expected), interval)
			# periods between the first and the last with rows read 0
			self.assertTrue(all(v == 0 for k, v in values.items() if k not in expected), interval)
			self.assertEqual(result["columns"][0]["kind"], "time")
			periods = [r[0] for r in result["rows"]]
			self.assertEqual(periods, sorted(periods))

	def test_weeks_start_on_the_first_day_of_the_week_in_the_data_and_in_the_filled_weeks(self):
		"""The database truncates a date to its week, and `fill_periods` adds the weeks with no rows:
		both start on System Settings' first day of the week, so no week is there twice."""
		spec = {
			"version": 1,
			"metrics": [self.inline()],
			"time": {"interval": "week", "range": {"from": "2026-01-01", "to": "2026-03-31"}},
		}
		for first_day, weekday in (("Monday", 0), ("Sunday", 6), ("Wednesday", 2)):
			with (
				self.subTest(first_day),
				self.change_settings("System Settings", first_day_of_the_week=first_day),
			):
				frappe.clear_cache()
				periods = [getdate(r[0]) for r in run(spec)["rows"]]
				self.assertEqual({p.weekday() for p in periods}, {weekday})
				self.assertEqual(sorted(periods), periods)
				self.assertTrue(all((b - a).days == 7 for a, b in itertools.pairwise(periods)), periods)
				# 1 January 2026 is a Thursday: its week starts before it
				self.assertLessEqual(periods[0], getdate("2026-01-01"))
				self.assertGreater(add_days(periods[0], 7), getdate("2026-01-01"))

	def test_empty_periods_read_zero(self):
		# every month of the range comes back, as Desk's own charts draw it, up to this month: a
		# month that has not come is not a month of nothing
		spec = {
			"version": 1,
			"metrics": [self.inline(), self.inline("Average", "avg")],
			"time": {"interval": "month", "range": {"from": "2026-01-01", "to": "2026-12-31"}},
		}
		with self.freeze_time("2026-11-30"):
			rows = {r[0]: r[1:] for r in run(spec)["rows"]}
			# January to November: December has not come
			self.assertEqual(len(rows), 11)
			self.assertEqual(max(rows), "2026-11-01")
			self.assertEqual(rows["2026-06-01"], [0, None])  # a sum is 0, an average has no value
			self.assertEqual(rows["2026-01-01"][0], 100 + 50 + 300 + 70)
			# with a split, each group gets the empty months too
			spec["group_by"] = ["customer_group"]
			spec["metrics"] = [self.inline()]
			result = run(spec)
			self.assertEqual(len(result["rows"]), 2 * 11)
			# an average alone is not filled
			result = run({**spec, "metrics": [self.inline("Average", "avg")], "group_by": []})
		self.assertEqual(len(result["rows"]), 4)

	def test_a_tables_totals_are_the_spec_without_its_groups(self):
		"""UR11: the total of an average is the average of every row, not a sum of the groups'."""
		from frappe.analytics.engine import totals
		from frappe.analytics.spec import parse

		spec = {
			"version": 1,
			"metrics": [
				self.inline(),
				self.inline("Average", "avg"),
				self.inline("Change", show_as="change"),
			],
			"group_by": ["customer_group"],
			"time": {"interval": "month", "range": {"from": "2026-01-01", "to": "2026-12-31"}},
		}
		# the orders of 2026: the one of 2027 is past the range
		in_2026 = [o[2] for o in ORDERS if add_days(START, o[4]).year == 2026]
		got = totals(parse(spec))
		self.assertEqual(got["total"], sum(in_2026))
		self.assertAlmostEqual(got["average"], sum(in_2026) / len(in_2026))
		total, average = got["total"], got["average"]
		self.assertEqual(page_api.query(spec, totals=1)["totals"], {"total": total, "average": average})
		self.assertNotIn("totals", page_api.query(spec))
		self.assertEqual(
			page_api.query({**spec, "metrics": spec["metrics"][:2], "group_by": [], "time": None}, totals=1)[
				"totals"
			],
			{},
		)
		# a formula over a value shown as a share has no total either, and the rest still do
		share = self.inline("Share", show_as="share_of_total")
		ratio = {"label": "Ratio", "formula": "{total} / {share}"}
		self.assertEqual(totals(parse({**spec, "metrics": [self.inline(), share, ratio]})), {"total": total})
		# under a limit the total is the rows shown, which the table adds itself
		self.assertEqual(totals(parse({**spec, "limit": 2})), {})

	def test_a_change_from_zero_and_a_share_of_a_total_of_zero(self):
		time = {"interval": "month", "range": {"from": "2026-01-01", "to": "2026-04-30"}}

		def shown(how, filters=()):
			spec = {
				"version": 1,
				"metrics": [self.inline(show_as=how)],
				"time": time,
				"filters": list(filters),
			}
			return self.as_dict(run(spec), "total")

		# February has 200, March nothing, April 500
		self.assertEqual(shown("change")[("2026-04-01",)], 500)
		percent = shown("percent_change")
		self.assertEqual(percent[("2026-03-01",)], -100)
		# a percent change from 0 has no value, not an error or an infinity
		self.assertIsNone(percent[("2026-04-01",)])
		# no order matches: each month's share of a total of 0 has no value
		share = shown("share_of_total", filters=[["customer", "=", "nobody"]])
		self.assertEqual(len(share), 4)
		self.assertTrue(all(v is None for v in share.values()), share)

	def test_a_tables_totals_cover_the_days_its_rows_cover(self):
		"""The last 3 months by month, on 30 April, read from 1 January (ticket 221: whole months): the
		rows and the total alike, in the spec and as a dashboard's period."""
		from frappe.analytics.engine import totals
		from frappe.analytics.spec import RollingRange, parse

		last_3_months = {"last": 3, "unit": "month"}
		spec = {
			"version": 1,
			"metrics": [self.inline()],
			"group_by": ["customer_group"],
			"time": {"interval": "month", "range": last_3_months},
		}
		days = [
			o[2] for o in ORDERS if getdate("2026-01-01") <= add_days(START, o[4]) <= getdate("2026-04-30")
		]
		with self.freeze_time("2026-04-30"):
			rows = run(spec)["rows"]
			self.assertEqual(min(r[0] for r in rows), "2026-01-01")
			self.assertEqual(sum(r[2] for r in rows), sum(days))
			self.assertEqual(totals(parse(spec)), {"total": sum(days)})
			by_dashboard = RunOptions(time_range=RollingRange(3, "month"))
			unbounded = parse({**spec, "time": {"interval": "month"}})
			self.assertEqual(totals(unbounded, by_dashboard), {"total": sum(days)})

	def test_timespan_and_date_range(self):
		result = run(
			{
				"version": 1,
				"metrics": [self.inline()],
				"time": {"range": {"from": "2026-01-01", "to": "2026-01-31"}},
			}
		)
		self.assertEqual(result["rows"], [[100 + 50 + 300 + 70]])
		# a calendar range is the previous calendar year, as a between on the date field: on 15 June
		# 2027, every order of 2026 and not the one of February 2027
		with self.freeze_time("2027-06-15"):
			result = run(
				{
					"version": 1,
					"metrics": [self.inline()],
					"time": {"range": {"calendar": "previous", "unit": "year"}},
				}
			)
		self.assertEqual(result["rows"], [[100 + 50 + 300 + 200 + 70 + 500 + 30]])
		self.assertIn(
			["posting_date", "between", ["2026-01-01", "2026-12-31"]],
			[list(f) for f in result["drill"]["total"]["filters"]],
		)

	def test_merge_across_doctypes_and_skipped_filters(self):
		spec = {
			"version": 1,
			"metrics": [
				self.inline("Sales"),
				self.inline("Returns", doctype=RETURN, date_field="return_date"),
			],
			"time": {"interval": "month"},
		}
		filters = [["company", "=", "AQ B"], ["customer_group", "=", "Retail"]]
		# a request's filter a metric cannot take is skipped, and the result says so
		result = run(spec, RunOptions(filters=parse_filters(filters)))
		self.assertEqual(
			result["skipped_filters"], [{"metric": "returns", "filter": ["customer_group", "=", "Retail"]}]
		)
		sales = self.as_dict(result, "sales")
		returns = self.as_dict(result, "returns")
		self.assertEqual(sales[("2026-01-01",)], 70)
		self.assertEqual(sales[("2026-07-01",)], 30)
		# May has a return and no sale: the outer join keeps it, a missing sum is 0
		self.assertEqual(sales[("2026-05-01",)], 0)
		self.assertEqual(returns[("2026-05-01",)], 5)
		self.assertEqual(returns[("2026-04-01",)], 25)
		# the spec's own filters apply to every metric: one a metric cannot take is an error
		with self.assertRaisesRegex(frappe.ValidationError, "does not apply"):
			run({**spec, "filters": filters})

	def test_order_and_limit(self):
		result = run(
			{
				"version": 1,
				"metrics": [self.inline()],
				"group_by": ["customer"],
				"order_by": [{"by": "total", "order": "desc"}],
				"limit": 2,
			}
		)
		self.assertEqual(result["rows"], [["c6", 1000], ["c4", 570]])
		result = run(
			{
				"version": 1,
				"metrics": [self.inline()],
				"group_by": ["customer"],
				"order_by": [{"by": "customer", "order": "asc"}],
				"limit": 1,
			}
		)
		self.assertEqual(result["rows"], [["c1", 150]])

	def test_two_orders_rank_the_rows_the_first_leaves_tied(self):
		"""Ticket 230: a second order ranks the groups the first leaves tied, with a limit and with
		the rest as Other too; a list's rows take two orders as well."""
		two = {
			"version": 1,
			"metrics": [self.inline()],
			"group_by": ["customer_group", "company"],
			"order_by": [{"by": "customer_group", "order": "asc"}, {"by": "total", "order": "desc"}],
		}
		self.assertEqual(
			run(two)["rows"],
			[
				["Retail", "AQ A", 150],
				["Retail", "AQ B", 100],
				["Wholesale", "AQ B", 1500],
				["Wholesale", "AQ A", 500],
			],
		)
		self.assertEqual(
			[r[:2] for r in run({**two, "limit": 3})["rows"]],
			[["Retail", "AQ A"], ["Retail", "AQ B"], ["Wholesale", "AQ B"]],
		)

		# by the count of orders, most first, then by the total, least first: c1 and c4 have two
		# orders each, c5, c3, c2 and c6 one
		ranked = {
			"version": 1,
			"metrics": [self.inline("Orders", "count", None), self.inline()],
			"group_by": ["customer"],
			"order_by": [{"by": "orders", "order": "desc"}, {"by": "total", "order": "asc"}],
		}
		self.assertEqual([r[0] for r in run(ranked)["rows"]], ["c1", "c4", "c5", "c3", "c2", "c6"])
		self.assertEqual([r[0] for r in run({**ranked, "limit": 3})["rows"]], ["c1", "c4", "c5"])
		other = run({**ranked, "limit": 3, "other": True})
		self.assertEqual(other["rows"], [["c1", 2, 150], ["c4", 2, 570], ["c5", 1, 30], ["Other", 3, 1500]])

		out = page_api.get_rows(
			{
				"version": 1,
				"source": {"doctype": ORDER},
				"columns": ["customer_group", "amount"],
				"order_by": [{"by": "customer_group", "order": "asc"}, {"by": "amount", "order": "desc"}],
			},
			limit=20,
		)
		self.assertEqual(
			[(r["customer_group"], r["amount"]) for r in out["rows"]],
			[
				("Retail", 100),
				("Retail", 70),
				("Retail", 50),
				("Retail", 30),
				("Wholesale", 1000),
				("Wholesale", 500),
				("Wholesale", 300),
				("Wholesale", 200),
			],
		)

	def test_a_limit_keeps_its_rows_whatever_their_order(self):
		"""Ticket 234: `rank_by` picks which rows a limit keeps; `order_by` only arranges them, so a
		flip, a second order or a grouping first keeps the same rows. Without `rank_by` the first N
		of `order_by` show, as a spec saved before it reads."""
		from frappe.analytics.spec import SpecError, dump, parse

		# totals: c6 1000, c4 570, c2 300, c3 200, c1 150, c5 30
		top = {
			"version": 1,
			"metrics": [self.inline()],
			"group_by": ["customer"],
			"limit": 3,
			"rank_by": [{"by": "total", "order": "desc"}],
		}
		names = lambda spec: [r[0] for r in run(spec)["rows"]]  # noqa: E731
		self.assertEqual(names({**top, "order_by": [{"by": "total", "order": "desc"}]}), ["c6", "c4", "c2"])
		self.assertEqual(names({**top, "order_by": [{"by": "total", "order": "asc"}]}), ["c2", "c4", "c6"])
		self.assertEqual(
			names({**top, "order_by": [{"by": "customer", "order": "desc"}]}), ["c6", "c4", "c2"]
		)
		self.assertEqual(
			names(
				{
					**top,
					"order_by": [{"by": "customer", "order": "asc"}, {"by": "total", "order": "asc"}],
				}
			),
			["c2", "c4", "c6"],
		)
		# Bottom 3 on purpose, shown high to low
		bottom = {
			**top,
			"rank_by": [{"by": "total", "order": "asc"}],
			"order_by": [{"by": "total", "order": "desc"}],
		}
		self.assertEqual(names(bottom), ["c3", "c1", "c5"])
		# the rest as Other stays last, its number the rest's own
		other = run({**top, "order_by": [{"by": "total", "order": "asc"}], "other": True})
		self.assertEqual(other["rows"], [["c2", 300], ["c4", 570], ["c6", 1000], ["Other", 380]])

		# a count the database ranks and cuts itself: c1 and c4 have two orders each
		counted = {
			"version": 1,
			"metrics": [self.inline("Orders", "count", None)],
			"group_by": ["customer"],
			"limit": 2,
			"rank_by": [{"by": "orders", "order": "desc"}],
			"order_by": [{"by": "customer", "order": "desc"}],
		}
		self.assertEqual(names(counted), ["c4", "c1"])

		# over time: the first N groups of the whole range, whatever order the periods' rows take
		by_year = {
			**top,
			"limit": 2,
			"time": {"interval": "year"},
			"order_by": [{"by": "total", "order": "asc"}],
		}
		self.assertEqual({r[1] for r in run(by_year)["rows"]}, {"c6", "c4"})

		# a spec without rank_by keeps its rows: the first N as ordered, Bottom 3 here
		old = {k: v for k, v in top.items() if k != "rank_by"}
		self.assertEqual(names({**old, "order_by": [{"by": "total", "order": "asc"}]}), ["c5", "c1", "c3"])

		# stored with the version that reads it; a rank_by needs a limit
		self.assertEqual(dump(parse(top))["version"], 5)
		self.assertEqual(dump(parse(old))["version"], 1)
		with self.assertRaises(SpecError):
			parse({k: v for k, v in top.items() if k != "limit"})

	def test_the_rest_as_other_is_its_own_aggregate(self):
		"""Ticket 130: the first N groups, then one row "Other" whose number is the rest's own: an
		average of the rest's records, not of their groups' averages."""
		spec = {
			"version": 1,
			"metrics": [
				self.inline(),
				self.inline("Mean", "avg"),
				self.inline("Firms", "count_distinct", "company"),
			],
			"group_by": ["customer"],
			"order_by": [{"by": "total", "order": "desc"}],
			"limit": 2,
			"other": True,
		}
		result = run(spec)
		self.assertEqual([r[0] for r in result["rows"]], ["c6", "c4", "Other"])
		# c1 100 and 50, c2 300, c3 200, c5 30
		self.assertEqual(result["rows"][2][1:], [680, 136, 2])
		self.assertTrue(result["other"])
		# the grouping's column says which row is the rest, for a chart not to fold it again
		self.assertEqual(result["columns"][0]["other"], "Other")
		# nothing left over: no row
		self.assertEqual(len(run({**spec, "limit": 6})["rows"]), 6)

	def test_a_group_named_other_is_not_the_rest(self):
		"""Ticket 134: a shown group named "Other" keeps its name; the rest's row takes another, and
		the column marks that one."""
		order = frappe.get_doc(
			{
				"doctype": ORDER,
				"company": "AQ A",
				"customer_group": "Retail",
				"customer": "Other",
				"amount": 2000,
				"cost": 1,
				"posting_date": START,
			}
		).insert()
		try:
			spec = {
				"version": 1,
				"metrics": [self.inline()],
				"group_by": ["customer"],
				"order_by": [{"by": "total", "order": "desc"}],
				"limit": 2,
				"other": True,
			}
			result = run(spec)
			self.assertEqual([r[0] for r in result["rows"]], ["Other", "c6", "The rest"])
			self.assertEqual(result["rows"][2][1], 1250)
			self.assertEqual(result["columns"][0]["other"], "The rest")
		finally:
			order.delete()

	def test_a_limit_over_time_takes_the_first_groups_of_the_whole_period(self):
		spec = {
			"version": 1,
			"metrics": [self.inline()],
			"group_by": ["customer"],
			"time": {"interval": "month"},
			"order_by": [{"by": "total", "order": "desc"}],
			"limit": 2,
			"other": True,
		}
		values = self.as_dict(run(spec), "total")
		self.assertEqual({k[1] for k in values}, {"c6", "c4", "Other"})
		self.assertEqual(values[("2026-01-01", "c4")], 70)
		self.assertEqual(values[("2026-01-01", "Other")], 450)
		self.assertEqual(values[("2026-02-01", "Other")], 200)
		without = self.as_dict(run({**spec, "other": False}), "total")
		self.assertEqual({k[1] for k in without}, {"c6", "c4"})

	def test_the_rest_as_other_holds_each_record_once_with_empty_groups(self):
		"""A count, which the database could cut itself, still gets its Other; and the empty group
		(NULL) and an empty text ("") are two groups, each in Other or shown, never both nor neither."""
		made = []
		for customer in (None, None, None, ""):
			doc = frappe.get_doc(
				{
					"doctype": ORDER,
					"company": "AQ A",
					"customer_group": "Retail",
					"amount": 1,
					"posting_date": START,
				}
			).insert()
			made.append(doc.name)
			frappe.qb.update(ORDER).set("customer", customer).where(
				frappe.qb.DocType(ORDER).name == doc.name
			).run()
		self.addCleanup(lambda: [frappe.db.delete(ORDER, n) for n in made])
		count = {**self.inline("Orders", "count", None), "key": "orders"}
		spec = {
			"version": 1,
			"metrics": [count],
			"group_by": ["customer"],
			"order_by": [{"by": "orders", "order": "desc"}],
			"limit": 1,
			"other": True,
		}
		# 12 orders: three with no customer, one with "", eight of c1 to c6
		result = run(spec)
		self.assertEqual(result["rows"], [[None, 3], ["Other", 9]])
		self.assertTrue(result["other"])
		result = run({**spec, "order_by": [{"by": "customer", "values": [""]}]})
		self.assertEqual(result["rows"], [["", 1], ["Other", 11]])

	def test_the_rest_as_other_holds_a_zero_group_once_by_a_number(self):
		"""A grouping by a number: 0 is a value, never the empty group, shown or in Other once."""
		made = [
			frappe.get_doc(
				{"doctype": ORDER, "company": "AQ A", "customer": "c0", "amount": 0, "posting_date": START}
			)
			.insert()
			.name
			for _ in range(3)
		]
		self.addCleanup(lambda: [frappe.db.delete(ORDER, n) for n in made])
		count = {**self.inline("Orders", "count", None), "key": "orders"}
		spec = {
			"version": 1,
			"metrics": [count],
			"group_by": ["amount"],
			"order_by": [{"by": "orders", "order": "desc"}],
			"limit": 1,
			"other": True,
		}
		total = frappe.db.count(ORDER)
		# the three of 0 show, every other order is the rest
		self.assertEqual(run(spec)["rows"], [[0, 3], ["Other", total - 3]])
		# another amount shows, and the three of 0 are in the rest
		result = run({**spec, "order_by": [{"by": "amount", "values": [1000]}]})
		shown = frappe.db.count(ORDER, {"amount": 1000})
		self.assertEqual(result["rows"], [[1000, shown], ["Other", total - shown]])

	def test_the_rest_as_other_is_refused_where_it_is_not_one_number(self):
		base = {"version": 1, "metrics": [self.inline()], "group_by": ["customer"], "limit": 2, "other": True}
		for spec, words in (
			({**base, "limit": None}, "a limit"),
			({**base, "group_by": ["customer", "company"]}, "one grouping"),
			({**base, "metrics": [self.inline(show_as="share_of_total")]}, "share"),
			(
				{
					**base,
					"metrics": [self.inline(show_as="percent_change")],
					"time": {"interval": "month"},
				},
				"a change",
			),
			(
				{
					**base,
					"group_by": [
						{
							"field": "amount",
							"key": "size",
							"ranges": [{"label": "Small", "to": 100}, {"label": "Large", "from": 100}],
						}
					],
				},
				"in ranges",
			),
			(
				{**base, "group_by": [{"field": "_assign", "each": True, "key": "assigned_to"}]},
				"several",
			),
		):
			with self.subTest(words=words), self.assertRaisesRegex(frappe.ValidationError, words):
				run(spec)

	def test_a_filter_on_a_result_takes_the_first_n_of_the_groups_it_keeps(self):
		"""Critic 4 F-1: "Other" is no group of a step, so a step another reads cannot have it (it
		was read as a customer, and a filter kept only it). The first N and the rest are taken on the
		step that filters, from the groups its filter keeps: the rest is their totals added up."""
		by_customer = {"metrics": [self.inline()], "group_by": ["customer"]}
		with self.assertRaisesRegex(frappe.ValidationError, "last step"):
			run(
				{
					"version": 1,
					"metrics": [{"key": "total", "aggregate": "max", "step": "s", "field": "total"}],
					"group_by": ["customer"],
					"steps": {"s": {**by_customer, "limit": 2, "other": True}},
				}
			)
		result = run(
			{
				"version": 1,
				"metrics": [{"key": "total", "aggregate": "sum", "step": "s", "field": "total"}],
				"group_by": ["customer"],
				"filters": [["total", ">", 60]],
				"order_by": [{"by": "total", "order": "desc"}],
				"limit": 2,
				"other": True,
				"steps": {"s": by_customer},
			}
		)
		# c6 1000, c4 570; the rest that is over 60: c2 300, c3 200, c1 150 (c5's 30 is not)
		self.assertEqual(result["rows"], [["c6", 1000], ["c4", 570], ["Other", 650]])
		# a count read again and added up is still a count: whole numbers
		counted = run(
			{
				"version": 1,
				"metrics": [{"key": "orders", "aggregate": "sum", "step": "s", "field": "orders"}],
				"steps": {
					"s": {
						"metrics": [{**self.inline("Orders", "count"), "field": None}],
						"group_by": ["customer"],
					}
				},
			}
		)
		self.assertEqual(counted["rows"], [[8]])
		self.assertEqual((counted["columns"][0]["fieldtype"], counted["columns"][0]["precision"]), ("Int", 0))

	def test_formula(self):
		result = run({"version": 1, "metrics": [{"metric": "AQ Average"}], "group_by": ["company"]})
		values = self.as_dict(result, "aq_average")
		self.assertEqual(values[("AQ A",)], (100 + 50 + 300 + 200) / 4)
		self.assertEqual(values[("AQ B",)], (70 + 500 + 30 + 1000) / 4)
		# its parts are not columns
		self.assertEqual([c["name"] for c in result["columns"]], ["company", "aq_average"])
		# division by zero gives null; a formula names a part's key and another metric's key
		result = run(
			{
				"version": 1,
				"metrics": [
					self.inline("Zero", "count", None, filters=[["customer_group", "=", "Retail"]]),
					{
						"label": "Per Retail Order",
						"formula": "{aq_order_total} / {zero}",
						"parts": [{"metric": "AQ Order Total"}],
					},
				],
				"group_by": ["customer_group"],
			}
		)
		self.assertIsNone(self.as_dict(result, "per_retail_order")[("Wholesale",)])

	def test_formula_cannot_use_itself(self):
		with self.assertRaises(frappe.ValidationError):
			run({"version": 1, "metrics": [{"label": "Loop", "formula": "{loop} + 1"}]})
		with self.assertRaises(frappe.ValidationError):
			run({"version": 1, "metrics": [{"label": "Bad", "formula": "__import__('os')"}]})

	# permissions

	def test_no_read_on_source(self):
		frappe.set_user(OUTSIDER)
		with self.assertRaises(frappe.PermissionError):
			run({"version": 1, "metrics": [{"metric": "AQ Order Total"}]})
		with self.assertRaises(frappe.PermissionError):
			run({"version": 1, "metrics": [self.inline()]})
		self.assertEqual([m.name for m in page_api.search_metrics("AQ")], [])

	def test_explore_offers_the_certified_metrics_with_their_doctype(self):
		"""Explore's first landing lists the certified Metrics (critic 4 F-38), each opened on its DocType."""
		frappe.db.set_value("Metric", "AQ Orders", "certified", 1)
		self.addCleanup(frappe.db.set_value, "Metric", "AQ Orders", "certified", 0)
		offered = [m for m in page_api.get_sources()["metrics"] if m["name"].startswith("AQ ")]
		self.assertEqual(
			offered, [{"name": "AQ Orders", "label": "AQ Orders", "document_type": ORDER, "certified": 1}]
		)

	def test_search_by_doctype_is_not_cut_by_the_limit_first(self):
		"""Metrics of other DocTypes that sort first do not crowd out the ones asked for."""
		others = [
			frappe.get_doc(
				metric_doc(f"AQ 0{i:02d} Returns", {"doctype": RETURN, "aggregate": "count"}, certified=1)
			).insert()
			for i in range(100)
		]
		self.addCleanup(lambda: [frappe.delete_doc("Metric", m.name, force=True) for m in others])
		found = [m.name for m in page_api.search_metrics(doctype=ORDER)]
		self.assertEqual(sorted(found), ["AQ Average", "AQ Order Total", "AQ Orders"])
		self.assertEqual(len(page_api.search_metrics(doctype=RETURN)), 100)

	def test_search_reads_past_a_page_of_metrics_the_user_cannot_compute(self):
		locked = [
			frappe.get_doc(
				metric_doc(f"AQ 0{i:02d} Errors", {"doctype": "Error Log", "aggregate": "count"}, certified=1)
			).insert()
			for i in range(100)
		]
		self.addCleanup(lambda: [frappe.delete_doc("Metric", m.name, force=True) for m in locked])
		frappe.set_user(READER)
		self.assertFalse(links.can_read("Error Log"))
		found = {m.name for m in page_api.search_metrics("AQ")}
		self.assertTrue({"AQ Average", "AQ Order Total", "AQ Orders"} <= found, found)

	def test_user_permission_changes_numbers(self):
		frappe.set_user(READER)
		before = run({"version": 1, "metrics": [{"metric": "AQ Order Total"}]})["rows"]
		self.assertEqual(before, [[sum(o[2] for o in ORDERS)]])
		frappe.set_user("Administrator")
		self.restrict_reader_to("AQ A")
		frappe.set_user(READER)
		after = run({"version": 1, "metrics": [{"metric": "AQ Order Total"}], "group_by": ["company"]})
		self.assertEqual(after["rows"], [["AQ A", 650]])

	def test_strict_user_permissions_leave_out_the_rows_without_the_value(self):
		self.restrict_reader_to("AQ A")
		no_company = frappe.get_doc(
			{"doctype": ORDER, "customer": "c7", "amount": 7, "posting_date": START}
		).insert()
		self.addCleanup(frappe.db.delete, ORDER, no_company.name)
		self.addCleanup(frappe.set_user, "Administrator")
		spec = {"version": 1, "metrics": [self.inline("N", "count", field=None)]}
		a_orders = sum(1 for o in ORDERS if o[0] == "AQ A")
		for strict, expected in ((0, a_orders + 1), (1, a_orders)):
			with (
				self.subTest(strict=strict),
				self.change_settings("System Settings", apply_strict_user_permissions=strict),
			):
				frappe.set_user(READER)
				try:
					self.assertEqual(len(frappe.get_list(ORDER, limit=0)), expected)
					self.assertEqual(run(spec)["rows"], [[expected]])
				finally:
					# change_settings restores the setting as this user
					frappe.set_user("Administrator")

	def test_permlevel_field(self):
		frappe.set_user(READER)
		with self.assertRaises(frappe.PermissionError):
			run({"version": 1, "metrics": [self.inline(field="cost")]})
		with self.assertRaises(frappe.PermissionError):
			run({"version": 1, "metrics": [self.inline()], "group_by": ["cost"]})
		with self.assertRaises(frappe.PermissionError):
			run({"version": 1, "metrics": [self.inline()], "filters": [["cost", ">", 1]]})
		fields = {f["fieldname"] for f in page_api.describe_source({"doctype": ORDER})["fields"]}
		self.assertIn("amount", fields)
		self.assertNotIn("cost", fields)

	# api

	def test_api(self):
		_drop_chart()
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "AQ Chart",
				"chart_type": "Bar",
				"spec": json.dumps(
					{"version": 1, "metrics": [{"metric": "AQ Average"}], "group_by": ["company"]}
				),
			}
		).insert()
		dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": "AQ Dashboard",
				"items": [{"item_type": "Chart", "chart": chart.name, "width": "Half"}],
				"filters_json": json.dumps(
					{
						"version": 1,
						"filters": [
							{
								"label": "Company",
								"fieldname": "company",
								"fieldtype": "Link",
								"options": COMPANY,
							}
						],
					}
				),
			}
		).insert()
		data = page_api.get_chart_data(chart.name, filters=json.dumps({"company": "AQ A"}))
		self.assertEqual(data["chart"]["chart_type"], "Bar")
		self.assertEqual(data["chart"]["title"], "AQ Chart")
		self.assertEqual(data["result"]["rows"], [["AQ A", 162.5]])
		board = page_api.get_dashboard(dashboard.name)
		self.assertEqual(board["items"][0]["chart_doc"]["name"], chart.name)
		used = page_api.where_used("AQ Order Total")
		self.assertEqual(used["metrics"], ["AQ Average"])
		# each chart with its owner and the dashboards it is on: the metric page's Used in asks no more
		self.assertEqual(
			used["charts"],
			[
				{
					"name": chart.name,
					"title": "AQ Chart",
					"chart_type": "Bar",
					"owner": "Administrator",
					"owner_name": "Administrator",
					"dashboards": ["AQ Dashboard"],
				}
			],
		)
		self.assertEqual(used["dashboards"], [{"name": "AQ Dashboard"}])
		self.assertIn("AQ Order Total", [m.name for m in page_api.search_metrics("AQ")])
		source = {f["fieldname"]: f for f in page_api.describe_source({"doctype": ORDER})["fields"]}
		self.assertTrue(source["amount"]["can_aggregate"])
		self.assertFalse(source["docstatus"]["can_aggregate"])
		self.assertTrue(source["posting_date"]["is_date"])
		self.assertTrue(source["company.region"]["can_group"])
