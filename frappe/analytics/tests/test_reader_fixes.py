# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Numbers a reader must not misread. A filter value outside the user's User
Permissions is reported, not answered as zero; amounts of several currencies are one row per
currency; a partial last bucket is compared with the same days before it; a child table is read
through its parent; a locked chart is an answer, not a failed request."""

from unittest.mock import patch

import frappe
from frappe.analytics import api, engine
from frappe.analytics.engine import RecordFilter, RunOptions, run
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import parse, parse_rows
from frappe.permissions import add_user_permission
from frappe.share import add as share
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_first_day, get_last_day, getdate

DOCTYPE = "ART Amount"
COMPANY = "ART Company"
ORDER = "ART Order"
LINE = "ART Order Line"
ROLE = "ART Reader"
USER = "art-reader@example.com"
# two companies of their own, each in its own currency
COMPANIES = [("EUR", "ART Euro"), ("USD", "ART Dollar")]


def _drop(name):
	frappe.delete_doc("DocType", name, force=True, ignore_missing=True)
	# deleting a DocType keeps its table and rows
	frappe.db.sql_ddl(f"drop table if exists `tab{name}`")


def _doctype(name, fields, **kw):
	_drop(name)
	permissions = (
		[]
		if kw.get("istable")
		else [
			{"role": "System Manager", "read": 1, "write": 1, "create": 1},
			{"role": ROLE, "read": 1},
		]
	)
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "hash",
			"fields": fields,
			"permissions": permissions,
			**kw,
		}
	).insert()


class TestReaderFixes(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		cls.companies = COMPANIES
		if not frappe.db.exists("Role", ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": ROLE}).insert()
		for name in (DOCTYPE, ORDER, LINE):
			_drop(name)
		_doctype(
			COMPANY,
			[
				{
					"fieldname": "default_currency",
					"fieldtype": "Link",
					"options": "Currency",
					"label": "Currency",
				}
			],
			autoname="Prompt",
		)
		_doctype(
			DOCTYPE,
			[
				{"fieldname": "company", "fieldtype": "Link", "options": COMPANY, "label": "Company"},
				{
					"fieldname": "amount",
					"fieldtype": "Currency",
					"options": f"{COMPANY}:company:default_currency",
					"label": "Amount",
				},
				{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
				# a Link that User Permissions do not limit: each record names the other company
				{
					"fieldname": "paid_by",
					"fieldtype": "Link",
					"options": COMPANY,
					"label": "Paid By",
					"ignore_user_permissions": 1,
				},
			],
		)
		_doctype(LINE, [{"fieldname": "qty", "fieldtype": "Int", "label": "Qty"}], istable=1)
		_doctype(
			ORDER,
			[
				{"fieldname": "company", "fieldtype": "Link", "options": COMPANY, "label": "Company"},
				{"fieldname": "lines", "fieldtype": "Table", "options": LINE, "label": "Lines"},
				{"fieldname": "invoice", "fieldtype": "Link", "options": DOCTYPE, "label": "Invoice"},
			],
		)
		for currency, company in cls.companies:
			frappe.get_doc({"doctype": COMPANY, "__newname": company, "default_currency": currency}).insert()
		# this month's first day, and the same day of last month: a like-for-like pair. The tests that
		# read today freeze it in this month
		cls.this_month = getdate("2026-11-01")
		cls.last_month = get_first_day(add_days(cls.this_month, -1))
		for (_currency, company), (_other, paid_by) in zip(
			cls.companies, reversed(cls.companies), strict=True
		):
			for date, amount in (
				(cls.this_month, 10),
				(cls.last_month, 7),
				(add_days(cls.this_month, -1), 100),
			):
				frappe.get_doc(
					{
						"doctype": DOCTYPE,
						"company": company,
						"amount": amount,
						"posting_date": date,
						"paid_by": paid_by,
					}
				).insert()
		# two lines in the first company's order, one in the other's
		for (_currency, company), lines in zip(cls.companies, (2, 1), strict=True):
			invoice = frappe.get_all(DOCTYPE, {"company": company}, pluck="name", limit=1)[0]
			frappe.get_doc(
				{
					"doctype": ORDER,
					"company": company,
					"lines": [{"qty": 1} for _ in range(lines)],
					"invoice": invoice,
				}
			).insert()
		if frappe.db.exists("User", USER):
			frappe.delete_doc("User", USER, force=True)
		user = frappe.get_doc(
			{"doctype": "User", "email": USER, "first_name": "Reader", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(ROLE)
		add_user_permission(COMPANY, cls.companies[0][1], USER, ignore_permissions=True)
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for name in frappe.get_all("Chart", {"chart_name": "ART Error Logs"}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		frappe.db.delete("User Permission", {"user": USER})
		frappe.delete_doc("User", USER, force=True, ignore_missing=True)
		for name in (DOCTYPE, ORDER, LINE, COMPANY):
			_drop(name)
		frappe.delete_doc("Role", ROLE, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")

	def metric(self):
		return {
			"label": "Amount",
			"doctype": DOCTYPE,
			"aggregate": "sum",
			"field": "amount",
			"format": "currency",
			"date_field": "posting_date",
		}

	def test_a_company_outside_the_users_permissions_is_reported_not_zero(self):
		frappe.set_user(USER)
		other = self.companies[1][1]
		result = run({"version": 1, "metrics": [self.metric()], "filters": [["company", "=", other]]})
		self.assertEqual(result["rows"], [])
		self.assertEqual([(n["field"], n["value"]) for n in result["not_permitted"]], [("company", other)])
		own = run(
			{"version": 1, "metrics": [self.metric()], "filters": [["company", "=", self.companies[0][1]]]}
		)
		self.assertNotIn("not_permitted", own)
		self.assertEqual(own["rows"], [[117]])

	def test_a_filter_on_a_record_the_user_may_not_see_runs_no_query(self):
		frappe.set_user(USER)
		count = {"label": "Count", "doctype": DOCTYPE, "aggregate": "count"}
		spec = {"version": 1, "metrics": [count], "filters": [["company", "=", self.companies[1][1]]]}
		self.assertTrue(run(spec)["not_permitted"])
		# the second time every DocType and User Permission is cached: only a metric's query would run
		with self.assertQueryCount(0):
			self.assertTrue(run(spec)["not_permitted"])
		# nor a scan for an amount's currencies
		amount = {**spec, "metrics": [self.metric()]}
		self.assertTrue(run(amount)["not_permitted"])
		with self.assertQueryCount(0):
			self.assertTrue(run(amount)["not_permitted"])

	def test_a_filter_pushed_into_a_step_on_a_record_the_user_may_not_see_is_reported(self):
		frappe.set_user(USER)
		other = self.companies[1][1]
		steps = {"By Payer": {"metrics": [self.metric()], "group_by": ["paid_by"]}}
		# `company` is not a column of the step: it is read in the step's own query
		result = run(
			{
				"version": 1,
				"metrics": [{"label": "Payers", "step": "By Payer", "aggregate": "count"}],
				"filters": [["company", "=", other]],
				"steps": steps,
			}
		)
		self.assertEqual(result["rows"], [])
		self.assertEqual(
			[(n["metric"], n["field"], n["value"]) for n in result["not_permitted"]],
			[("payers", "company", other)],
		)

	def test_a_link_that_ignores_user_permissions_filters_as_get_list_filters(self):
		frappe.set_user(USER)
		other = self.companies[1][1]
		filters = [["paid_by", "=", other]]
		self.assertEqual(len(frappe.get_list(DOCTYPE, filters=filters)), 3)
		result = run({"version": 1, "metrics": [self.metric()], "filters": filters})
		self.assertNotIn("not_permitted", result)
		self.assertEqual(result["rows"], [[117]])
		# a dashboard's filter, and the rows behind a point, read it alike
		asked = run({"version": 1, "metrics": [self.metric()]}, RunOptions(filters=tuple(filters)))
		self.assertNotIn("not_permitted", asked)
		self.assertEqual(asked["rows"], [[117]])
		listed = api.list_rows(
			parse_rows({"version": 1, "source": {"doctype": DOCTYPE}, "columns": ["name"]}),
			RunOptions(filters=tuple(filters)),
		)
		self.assertNotIn("not_permitted", listed)
		self.assertEqual(listed["total"], 3)
		# a dashboard's filter on a record, through its map
		record = RecordFilter("paid_by", COMPANY, "=", other, fields=((DOCTYPE, "paid_by", None),))
		by_record = run({"version": 1, "metrics": [self.metric()]}, RunOptions(record_filters=(record,)))
		self.assertNotIn("not_permitted", by_record)
		self.assertEqual(by_record["rows"], [[117]])
		# and a step's column keeps the field's rule
		steps = {"By Payer": {"metrics": [self.metric()], "group_by": ["paid_by"]}}
		on_step = {
			"version": 1,
			"metrics": [{"label": "Payers", "step": "By Payer", "aggregate": "count"}],
			"filters": filters,
			"steps": steps,
		}
		stepped = run(on_step)
		self.assertNotIn("not_permitted", stepped)
		self.assertEqual(stepped["rows"], [[1]])
		# so does a step of that step, and a step's column read through a link
		steps["Payers Again"] = {
			"metrics": [{"label": "Payers", "step": "By Payer", "aggregate": "count"}],
			"group_by": ["paid_by"],
		}
		steps["By Invoice Payer"] = {
			"metrics": [{"label": "Orders", "doctype": ORDER, "aggregate": "count"}],
			"group_by": ["invoice.paid_by"],
		}
		# a step names a path's column `invoice_paid_by`
		for step, column in (("Payers Again", "paid_by"), ("By Invoice Payer", "invoice_paid_by")):
			further = run(
				{
					"version": 1,
					"metrics": [{"label": "Rows", "step": step, "aggregate": "count"}],
					"filters": [[column, "=", other]],
					"steps": steps,
				}
			)
			self.assertNotIn("not_permitted", further, step)
			self.assertEqual(further["skipped_filters"], [], step)
			self.assertEqual(further["rows"], [[1]], step)

	def test_a_dashboard_filter_on_a_record_filters_a_chart_on_a_step(self):
		other = self.companies[1][1]
		spec = {
			"version": 1,
			"metrics": [{"label": "Payers", "step": "By Payer", "aggregate": "count"}],
			"steps": {"By Payer": {"metrics": [self.metric()], "group_by": ["paid_by"]}},
		}
		# the dashboard maps the step's DocType, as it maps a chart's own
		self.assertEqual(api.spec_doctypes(parse(spec)), {DOCTYPE})
		record = RecordFilter("paid_by", COMPANY, "=", other, fields=((DOCTYPE, "paid_by", None),))
		with (
			patch.object(frappe.local, "analytics_step_sources", {}, create=True),
			patch.object(engine, "run_step", wraps=engine.run_step) as step_runs,
		):
			result = run(spec, RunOptions(record_filters=(record,)))
		self.assertEqual(step_runs.call_count, 1)
		self.assertEqual(result["skipped_filters"], [])
		self.assertEqual(result["rows"], [[1]])
		# a map with no field for the step's DocType: the step says why it skips the filter
		unmapped = RecordFilter("paid_by", COMPANY, "=", other)
		(skipped,) = run(spec, RunOptions(record_filters=(unmapped,)))["skipped_filters"]
		self.assertEqual((skipped["reason"], skipped["doctype"]), ("record", DOCTYPE))
		# a list of records too
		listed = RecordFilter("paid_by", COMPANY, "in", [other], fields=record.fields)
		self.assertEqual(run(spec, RunOptions(record_filters=(listed,)))["rows"], [[1]])

	def test_amounts_of_two_currencies_are_refused_and_read_one_row_per_currency(self):
		refused = run({"version": 1, "metrics": [self.metric()]})["refused"]
		result = run(refused["ways"][0]["spec"])
		self.assertEqual(result["columns"][1]["currency_field"], "company.default_currency")
		self.assertEqual(
			{row[0]: row[1] for row in result["rows"]}, {c: 117 for c, _company in self.companies}
		)
		# one company: one currency, one row
		one = run(
			{"version": 1, "metrics": [self.metric()], "filters": [["company", "=", self.companies[0][1]]]}
		)
		self.assertEqual(one["rows"], [[117]])
		self.assertEqual(one["columns"][0]["currency"], self.companies[0][0])

	def test_a_partial_last_month_is_compared_with_the_same_days_before(self):
		with self.freeze_time(add_days(self.this_month, 14)):
			last = self.run_this_month()["partial"]["last"]
		self.assertEqual(last["period"], str(self.this_month))
		self.assertEqual(last["to"], str(add_days(self.this_month, 14)))
		previous = last["previous"]
		self.assertEqual(previous["from"], str(self.last_month))
		# the 7 on the first of last month counts, the 100 on its last day is past the 15 days compared
		self.assertEqual(previous["to"], str(add_days(self.last_month, 14)))
		self.assertEqual(previous["values"]["amount"], 7)

	def test_on_a_months_last_day_the_month_is_whole(self):
		with self.freeze_time(get_last_day(self.this_month)):
			self.assertNotIn("partial", self.run_this_month())

	def run_this_month(self):
		this_year = {"calendar": "current", "unit": "year"}
		# called under a frozen day of this month
		return run(
			{
				"version": 1,
				"metrics": [self.metric()],
				"time": {
					"interval": "month",
					"range": this_year,
				},
				"filters": [["company", "=", self.companies[0][1]]],
			},
			RunOptions(compare_to_date=True),
		)

	def test_a_number_on_a_dashboards_period_reads_that_period(self):
		from frappe.analytics.spec import CalendarRange, DateRange

		monthly = {
			"version": 1,
			"metrics": [self.metric()],
			"time": {"interval": "month", "range": {"last": 1, "unit": "year"}},
			"filters": [["company", "=", self.companies[0][1]]],
		}
		today = "2026-11-20"
		self.enterContext(self.freeze_time(today))
		# a range of dates: the number over the whole range, not its last month in it
		days = DateRange(str(self.last_month), today)
		result = run(monthly, RunOptions(time_range=days, compare_to_date=True))
		self.assertEqual(result["rows"], [[117]])
		self.assertEqual(
			result["covers"],
			{"from": str(self.last_month), "to": today, "end": today, "interval": None},
		)
		# a calendar period: one bucket of the period's own unit, today, with nothing in it
		result = run(monthly, RunOptions(time_range=CalendarRange("current", "day"), compare_to_date=True))
		self.assertEqual(result["rows"], [[today, 0]])
		self.assertEqual(result["covers"]["interval"], "day")
		# a chart that is not a Number card keeps its own buckets
		result = run(monthly, RunOptions(time_range=days))
		self.assertEqual(len(result["rows"]), 2)

	def test_a_number_kept_apart_by_company_reads_the_dashboards_period(self):
		"""Critic 6 #2: a Number grouped by company (one figure per currency) read its last month
		under every period the bar picked, so a certified card showed nothing for any of them."""
		from frappe.analytics.spec import DateRange

		by_company = {
			"version": 1,
			"metrics": [self.metric()],
			"group_by": ["company"],
			"time": {"interval": "month", "range": {"last": 1, "unit": "year"}},
		}
		today = "2026-11-20"
		self.enterContext(self.freeze_time(today))
		days = DateRange(str(self.last_month), today)
		result = run(by_company, RunOptions(time_range=days, compare_to_date=True))
		per_company = run(
			{**by_company, "time": {"range": {"from": str(self.last_month), "to": today}}},
			RunOptions(compare_to_date=True),
		)
		self.assertEqual(result["rows"], per_company["rows"])
		self.assertEqual(result["covers"]["interval"], None)
		# without the bar's period it still reads its own last month
		self.assertEqual(run(by_company, RunOptions(compare_to_date=True))["covers"]["interval"], "month")

	def test_an_empty_number_over_time_names_its_last_period(self):
		"""Critic 6 #3: a Number over time with no row at all read as its whole range ("Last 12
		months") where one with rows names its last month: it names the month it reads either way."""
		nothing = {
			"version": 1,
			"metrics": [self.metric()],
			"group_by": ["company"],
			"time": {"interval": "month", "range": {"last": 1, "unit": "year"}},
			"filters": [["company", "=", "ART No Such Company"]],
		}
		self.enterContext(self.freeze_time("2026-11-20"))
		result = run(nothing, RunOptions(compare_to_date=True))
		self.assertEqual(result["rows"], [])
		self.assertEqual(
			result["partial"]["last"], {"period": "2026-11-01", "from": "2026-11-01", "to": "2026-11-20"}
		)
		# a chart that is not a number card says no period of its own
		self.assertNotIn("partial", run(nothing))
		# a range that starts after today reads no period yet: it names none, not this month
		later = {
			**nothing,
			"time": {"interval": "month", "range": {"from": "2027-01-01", "to": "2027-01-31"}},
		}
		self.assertIsNone((run(later, RunOptions(compare_to_date=True)).get("partial") or {}).get("last"))

	def test_a_number_over_time_reads_its_last_period_whatever_its_aggregate(self):
		"""Critic 7 #4: a Number of a sum read this month, empty, and one of an average read the last
		month with rows, so one saved chart and its Explore said two periods."""
		self.enterContext(self.freeze_time("2026-12-05"))
		company = self.companies[0][1]

		def last(aggregate, **spec):
			metric = {**self.metric(), "aggregate": aggregate}
			result = run(
				{
					"version": 1,
					"metrics": [metric],
					"time": {"interval": "month", "range": {"last": 1, "unit": "year"}},
					"filters": [["company", "=", company]],
					**spec,
				},
				RunOptions(compare_to_date=True),
			)
			return result["rows"][-1], result["partial"]["last"]["period"]

		for aggregate in ("sum", "avg"):
			with self.subTest(aggregate):
				row, partial = last(aggregate)
				self.assertEqual(row[0], "2026-12-01")
				self.assertIn(row[-1], (0, None))
				self.assertEqual(partial, "2026-12-01")
				# kept apart by company, each company's row of this month
				row, _ = last(aggregate, group_by=["company"])
				self.assertEqual(row[:2], ["2026-12-01", company])
		# an average with no row in its whole range still reads this month, empty
		row, partial = last("avg", filters=[["company", "=", company], ["amount", ">", 10**9]])
		self.assertEqual((row, partial), (["2026-12-01", None], "2026-12-01"))
		# a chart that is not a number draws the periods with rows only, as before
		metric = {**self.metric(), "aggregate": "avg"}
		chart = run(
			{
				"version": 1,
				"metrics": [metric],
				"time": {"interval": "month", "range": {"last": 1, "unit": "year"}},
				"filters": [["company", "=", company]],
			}
		)
		self.assertEqual(chart["rows"][-1][0], "2026-11-01")

	def test_a_child_table_is_read_through_its_parent(self):
		spec = {
			"version": 1,
			"metrics": [{"label": "Lines", "doctype": LINE, "parent_doctype": ORDER, "aggregate": "count"}],
		}
		self.assertEqual(run(spec)["rows"], [[3]])
		# the parent's User Permissions hold for its lines: only the first company's order
		frappe.set_user(USER)
		self.assertEqual(run(spec)["rows"], [[2]])

	def test_an_average_of_whole_numbers_keeps_its_places_on_every_database(self):
		"""MariaDB gives an average of integers to 4 places (`div_precision_increment`), Postgres and
		SQLite to more: (1 + 1 + 1 + 2 + 2 + 1) / 6 is 1.333333… on each."""
		order = frappe.get_doc(
			{"doctype": ORDER, "company": self.companies[0][1], "lines": [{"qty": q} for q in (2, 2, 1)]}
		).insert()
		try:
			spec = {
				"version": 1,
				"metrics": [
					{
						"label": "Qty",
						"doctype": LINE,
						"parent_doctype": ORDER,
						"aggregate": "avg",
						"field": "qty",
					}
				],
			}
			[[average]] = run(spec)["rows"]
			self.assertAlmostEqual(float(average), 8 / 6, places=9)
		finally:
			order.delete()

	def test_a_saved_chart_on_a_child_table_is_not_locked_to_a_reader_of_its_parent(self):
		spec = {
			"version": 1,
			"metrics": [{"label": "Lines", "doctype": LINE, "parent_doctype": ORDER, "aggregate": "count"}],
		}
		name = frappe.db.get_value("Chart", {"chart_name": "ART Order Lines"}) or (
			frappe.get_doc(
				{
					"doctype": "Chart",
					"chart_name": "ART Order Lines",
					"chart_type": "Number",
					"spec": frappe.as_json(spec),
				}
			)
			.insert()
			.name
		)
		share("Chart", name, USER)
		frappe.set_user(USER)
		self.assertEqual(api.chart_access(parse(spec)), [])
		answer = page_api.get_chart_data(name)
		self.assertNotIn("locked", answer)
		self.assertEqual(answer["result"]["rows"], [[2]])

	def test_a_locked_chart_is_an_answer_and_home_counts_it_alike(self):
		title = "ART Error Logs"
		name = frappe.db.get_value("Chart", {"chart_name": title})
		if not name:
			spec = {
				"version": 1,
				"metrics": [{"label": "Errors", "doctype": "Error Log", "aggregate": "count"}],
			}
			name = (
				frappe.get_doc(
					{
						"doctype": "Chart",
						"chart_name": title,
						"chart_type": "Number",
						"spec": frappe.as_json(spec),
					}
				)
				.insert()
				.name
			)
		frappe.set_user(USER)
		# a Desk User reads the chart, not the Error Log it counts
		self.assertTrue(frappe.has_permission("Chart", "read", name))
		answer = page_api.get_chart_data(name)
		self.assertIn("Error Log", answer["locked"])
		self.assertNotIn("result", answer)
		# Explore opens the chart by the same rule, in plain words: no markup, the real reason
		opened = page_api.get_chart(name)
		self.assertEqual(opened["locked"], answer["locked"])
		self.assertEqual(opened["locked"], "You cannot read Error Log")
		spec = parse(frappe.db.get_value("Chart", name, "spec"))
		self.assertFalse(page_api._spec_checker()(spec))

	def test_a_step_by_month_filtered_on_its_values_is_still_by_month(self):
		"""Ticket 166's finding 1: a filter on a step's values keeps its period a time axis, and the
		rows behind one month are that month's."""
		from frappe.analytics import rows as point_rows

		by_month = {
			"metrics": [
				{"label": "Count", "doctype": DOCTYPE, "aggregate": "count", "date_field": "posting_date"}
			],
			"time": {"interval": "month", "range": {"from": "2026-09-01", "to": "2026-11-30"}},
		}
		spec = {
			"version": 1,
			"metrics": [{"label": "Records", "step": "By Month", "aggregate": "sum", "field": "count"}],
			"group_by": ["period"],
			"filters": [["count", ">", 0]],
			"steps": {"By Month": by_month},
		}
		result = run(spec)
		period = result["columns"][0]
		self.assertEqual((period["kind"], period["interval"]), ("time", "month"))
		self.assertEqual(
			[[str(r[0])[:10], r[1]] for r in result["rows"]], [["2026-10-01", 4], ["2026-11-01", 2]]
		)
		# a chart sends a time point for a time column
		behind = point_rows.rows(spec, {"time": result["rows"][1][0]}, "records")
		self.assertEqual(behind["total"], 1)
		self.assertEqual(str(behind["rows"][0]["period"])[:10], "2026-11-01")

	def test_a_filter_on_a_related_value_is_refused_in_words_for_a_metric_of_another_doctype(self):
		"""Ticket 166's finding 4: a summary of the records that point at one DocType is no field of
		another's rows; the refusal says whose value it is, not how links are joined."""
		spec = {
			"version": 1,
			"metrics": [
				{"label": "Count", "doctype": DOCTYPE, "aggregate": "count"},
				{"label": "Companies", "doctype": COMPANY, "aggregate": "count"},
			],
			"related": [
				{
					"key": "orders",
					"label": "Orders",
					"doctype": ORDER,
					"link_field": "invoice",
					"aggregate": "count",
				}
			],
			"filters": [["orders", ">", 0]],
		}
		with self.assertRaises(frappe.ValidationError) as caught:
			run(spec)
		self.assertIn(
			f"is a value of each {DOCTYPE}, and <strong>Companies</strong> reads {COMPANY}",
			str(caught.exception),
		)
		# saved, and grouped by it, the same words
		with self.assertRaises(frappe.ValidationError) as caught:
			engine.check(parse(spec))
		self.assertIn(
			f"is a value of each {DOCTYPE}, and <strong>Companies</strong> reads {COMPANY}",
			str(caught.exception),
		)
		grouped = {**spec, "filters": [], "group_by": ["orders"]}
		with self.assertRaises(frappe.ValidationError) as caught:
			run(grouped)
		self.assertIn(
			f"is a value of each {DOCTYPE}, and <strong>Companies</strong> reads {COMPANY}",
			str(caught.exception),
		)
		# on its own DocType it filters
		spec["metrics"] = spec["metrics"][:1]
		self.assertEqual(run(spec)["rows"], [[2]])
