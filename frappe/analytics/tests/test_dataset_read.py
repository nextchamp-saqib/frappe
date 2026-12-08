# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Dataset read as a source: what the engine answers over it equals the plain SQL, for a metric,
groups, a time interval, filters, order, rows, a formula, a saved Metric and a step over it; only a
reader with a role on its list reads it, refused as a DocType is; its rows stop at the cap."""

import json
from collections import defaultdict
from unittest.mock import patch

import frappe
from frappe.analytics import api, datasets, engine
from frappe.analytics.engine import RunOptions, run
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import parse, parse_rows
from frappe.analytics.tests.test_dataset import (
	NAME,
	ORDER_COLUMNS,
	OTHER,
	READER,
	TABLE,
	dataset_doc,
	delete_datasets,
	drop_orders_table,
	make_orders_table,
	make_users,
	order_rows,
)
from frappe.flow import ToolContext
from frappe.tests import IntegrationTestCase

MIXED = "DS Mixed"  # amount in each row's currency
METRIC = "DS Order Amount"
# the main Dataset's amount is in one currency, so it adds up across every row
USD_COLUMNS = [{**c, "options": "USD"} if c["fieldname"] == "amount" else c for c in ORDER_COLUMNS]
ROWS = order_rows()  # (order_date, region, channel, amount, qty, currency, user_id)


def amount(label="Amount", aggregate="sum", field="amount", dataset=NAME, **kw) -> dict:
	return {"label": label, "dataset": dataset, "aggregate": aggregate, "field": field, **kw}


def v2(**spec) -> dict:
	return {"version": 2, **spec}


def by_first(result) -> dict:
	return {tuple(r[:-1]): r[-1] for r in result["rows"]}


def plain(sql: str) -> dict:
	"""The same answer, read with plain SQL: each row's groups and its last value."""
	return {tuple(str(v) for v in r[:-1]): float(r[-1]) for r in frappe.db.sql(sql)}


class TestDatasetRead(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_orders_table()
		make_users()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		frappe.set_user("Administrator")
		delete_datasets()
		frappe.get_doc(dataset_doc(columns=USD_COLUMNS)).insert()
		frappe.get_doc(dataset_doc(MIXED)).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.delete_doc("Metric", METRIC, force=True, ignore_missing=True)
		delete_datasets()
		drop_orders_table()
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.local.analytics_dataset_read = None
		frappe.local.analytics_dataset_sources = None

	def tearDown(self):
		frappe.set_user("Administrator")

	def as_user(self, user):
		frappe.set_user(user)
		self.setUp()

	def test_a_sum_by_a_group_equals_the_plain_sql(self):
		result = run(v2(metrics=[amount()], group_by=["region"]))
		want = plain(f"select region, sum(amount) from {TABLE} group by region")
		self.assertEqual({(k[0],): float(v) for k, v in by_first(result).items()}, want)
		self.assertEqual(result["columns"][-1]["currency"], "USD")
		count = run(v2(metrics=[amount("Orders", "count", None)]))
		self.assertEqual(count["rows"], [[len(ROWS)]])

	def test_a_time_interval_puts_each_row_in_its_month(self):
		result = run(v2(metrics=[amount(date_field="order_date")], time={"interval": "month"}))
		want = defaultdict(float)
		for r in ROWS:
			want[r[0].replace(day=1).isoformat()] += r[3]
		got = {str(r[0])[:10]: r[-1] for r in result["rows"] if r[-1]}
		self.assertEqual({k: round(v, 2) for k, v in got.items()}, {k: round(v, 2) for k, v in want.items()})

	def test_filters_order_and_a_limit(self):
		spec = v2(
			metrics=[amount(filters=[["channel", "=", "Online"]])],
			group_by=["region"],
			order_by=[{"by": "amount", "order": "desc"}],
			limit=2,
		)
		result = run(spec)
		want = plain(f"select region, sum(amount) from {TABLE} where channel = 'Online' group by region")
		top = sorted(want.items(), key=lambda kv: -kv[1])[:2]
		self.assertEqual([(r[0], float(r[1])) for r in result["rows"]], [(k[0], v) for k, v in top])
		# a spec's own filter reads the column too
		qty = run(v2(metrics=[amount("Qty", field="qty")], filters=[["qty", ">=", 4]]))
		self.assertEqual(qty["rows"], [[sum(r[4] for r in ROWS if r[4] >= 4)]])

	def test_a_formula_over_two_metrics_of_a_dataset(self):
		result = run(
			v2(
				metrics=[
					{**amount(), "key": "total"},
					{**amount("Orders", "count", None), "key": "orders"},
					{"key": "average", "label": "Average", "formula": "{total} / {orders}"},
				]
			)
		)
		total = sum(r[3] for r in ROWS)
		self.assertAlmostEqual(result["rows"][0][-1], total / len(ROWS))

	def test_a_step_over_a_dataset_step(self):
		"""The months of each region, then their average: a second step reads the first."""
		spec = v2(
			metrics=[
				{"key": "avg", "label": "Avg", "step": "monthly", "aggregate": "avg", "field": "amount"}
			],
			group_by=["region"],
			steps={
				"monthly": {
					"metrics": [{**amount(date_field="order_date"), "key": "amount"}],
					"group_by": ["region"],
					"time": {"interval": "month"},
				}
			},
		)
		months = defaultdict(float)
		for r in ROWS:
			months[(r[1], r[0].month)] += r[3]
		want = defaultdict(list)
		for (region, _month), v in months.items():
			want[region].append(v)
		got = {k[0]: v for k, v in by_first(run(spec)).items()}
		for region, values in want.items():
			self.assertAlmostEqual(got[region], sum(values) / len(values), places=2)

	def test_rows_of_a_dataset(self):
		query = parse_rows(
			v2(
				source={"dataset": NAME},
				columns=["order_date", "region", "amount"],
				filters=[["region", "=", "North"]],
			)
		)
		got = api.list_rows(query, RunOptions(), 0, 100)
		north = [r for r in ROWS if r[1] == "North"]
		self.assertEqual(got["total"], len(north))
		self.assertEqual(sorted(r["amount"] for r in got["rows"]), sorted(r[3] for r in north))
		described = page_api.describe_source({"dataset": NAME})
		names = [f["fieldname"] for f in described["fields"]]
		self.assertIn("amount", names)
		self.assertIn("user_id.full_name", names)

	def test_amounts_in_each_rows_currency_are_kept_apart(self):
		by_currency = run(v2(metrics=[amount(dataset=MIXED)], group_by=["currency"]))
		want = plain(f"select currency, sum(amount) from {TABLE} group by currency")
		self.assertEqual({(k[0],): float(v) for k, v in by_first(by_currency).items()}, want)
		# over both currencies, one figure is refused, as a DocType's amounts are
		with self.assertRaisesRegex(frappe.ValidationError, "currenc"):
			result = run(v2(metrics=[amount(dataset=MIXED)]))
			if result.get("refused"):
				raise frappe.ValidationError(json.dumps(result["refused"]))
		with self.assertRaisesRegex(frappe.ValidationError, "its Currency column"):
			run(v2(metrics=[amount(dataset=MIXED, currency="USD")]))

	def test_a_followed_link_column_reads_the_linked_doctype_as_a_doctypes_link_does(self):
		"""Grouped by a field of the User a Link column names; a sum of a linked value repeats it on
		each row, as a DocType's forward Link does (not U11: a Dataset has no parent rows)."""
		result = run(v2(metrics=[amount()], group_by=["user_id.full_name"]))
		names = dict(
			frappe.get_all(
				"User", {"name": ["in", ["Administrator", "Guest"]]}, ["name", "full_name"], as_list=1
			)
		)
		want = defaultdict(float)
		for r in ROWS:
			want[names[r[6]]] += r[3]
		self.assertEqual(
			{k[0]: round(v, 2) for k, v in by_first(result).items()},
			{k: round(v, 2) for k, v in want.items()},
		)
		fractions = dict(
			frappe.get_all("Currency", fields=["name", "smallest_currency_fraction_value"], as_list=1)
		)
		repeated = run(v2(metrics=[amount("Fraction", field="currency.smallest_currency_fraction_value")]))
		self.assertAlmostEqual(
			repeated["rows"][0][-1], sum(float(fractions[r[5]] or 0) for r in ROWS), places=6
		)

	def test_a_saved_metric_on_a_dataset_saves_and_runs(self):
		frappe.delete_doc("Metric", METRIC, force=True, ignore_missing=True)
		stored = {
			"version": 2,
			"dataset": NAME,
			"aggregate": "sum",
			"field": "amount",
			"date_field": "order_date",
		}
		frappe.get_doc({"doctype": "Metric", "metric_name": METRIC, "spec": json.dumps(stored)}).insert()
		result = run(v2(metrics=[{"metric": METRIC}], group_by=["region"]))
		self.assertAlmostEqual(sum(r[-1] for r in result["rows"]), sum(r[3] for r in ROWS), places=2)
		found = {m["name"]: m for m in page_api.search_metrics("DS Order")}
		self.assertEqual(found[METRIC]["dataset"], NAME)
		self.assertEqual(found[METRIC]["doctypes"], [])
		self.as_user(READER)
		self.assertIn(METRIC, {m["name"] for m in page_api.search_metrics("DS Order")})
		self.as_user(OTHER)
		self.assertNotIn(METRIC, {m["name"] for m in page_api.search_metrics("DS Order")})
		with self.assertRaises(frappe.PermissionError):
			run(v2(metrics=[{"metric": METRIC}]))

	def test_only_a_reader_with_a_role_on_its_list_reads_it(self):
		spec = v2(metrics=[amount()], group_by=["region"])
		admin = run(spec)
		self.as_user(READER)
		self.assertEqual(run(spec)["rows"], admin["rows"])
		self.assertEqual(api.chart_access(parse(spec)), [])
		self.assertIn(NAME, [d["name"] for d in page_api.get_sources()["datasets"]])
		self.as_user(OTHER)
		with self.assertRaisesRegex(frappe.PermissionError, f"Insufficient Permission for .*Dataset {NAME}"):
			run(spec)
		# the lock a chart shows, in the words of a DocType's: "You cannot read Dataset DS Orders"
		denied = api.chart_access(parse(spec))
		self.assertEqual(api._locked_message(denied), f"You cannot read Dataset {NAME}")
		doctype_lock = api._locked_message(
			api.chart_access(
				parse(v2(metrics=[{"label": "N", "doctype": "Data Source", "aggregate": "count"}]))
			)
		)
		self.assertEqual(doctype_lock, "You cannot read Data Source")
		# several, in one sentence (ticket 221)
		self.assertEqual(
			api._locked_message(["Sales Invoice", api.dataset_words("A"), api.dataset_words("B")]),
			"You cannot read Sales Invoice and the Datasets A and B",
		)
		self.assertNotIn(NAME, [d["name"] for d in page_api.get_sources()["datasets"]])
		for door in (
			lambda: page_api.describe_source({"dataset": NAME}),
			lambda: api.list_rows(parse_rows(v2(source={"dataset": NAME})), RunOptions()),
			lambda: datasets.declared(NAME),
		):
			with self.assertRaises(frappe.PermissionError):
				door()
		# a name that is no Dataset is refused the same, to one who cannot read Datasets
		with self.assertRaises(frappe.PermissionError):
			run(v2(metrics=[amount(dataset="DS Nothing")]))

	def test_a_reader_never_gets_the_sql(self):
		self.as_user(READER)
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc("Dataset", NAME).check_permission("read")
		self.assertNotIn(TABLE, json.dumps(page_api.describe_source({"dataset": NAME})))

	def test_a_reader_gets_no_sql_when_the_query_fails(self):
		frappe.db.set_value("Dataset", NAME, "query", f"select order_date, nothing from {TABLE}")
		frappe.clear_document_cache("Dataset", NAME)
		self.addCleanup(frappe.clear_document_cache, "Dataset", NAME)
		self.addCleanup(frappe.db.set_value, "Dataset", NAME, "query", dataset_doc()["query"])
		with self.assertRaisesRegex(frappe.ValidationError, "nothing"):
			run(v2(metrics=[amount()]))
		self.as_user(READER)
		with self.assertRaises(frappe.ValidationError) as caught:
			run(v2(metrics=[amount()]))
		self.assertIn("A System Manager can see why", str(caught.exception))
		self.assertNotIn("nothing", str(caught.exception))
		self.assertNotIn(TABLE, str(caught.exception))

	def test_more_rows_than_the_cap_are_refused(self):
		with patch.object(datasets, "MAX_ROWS", 10):
			with self.assertRaisesRegex(frappe.ValidationError, "more than 10 rows"):
				run(v2(metrics=[amount()]))

	def test_a_column_the_query_no_longer_gives_is_refused_by_name(self):
		frappe.db.set_value("Dataset Column", {"parent": NAME, "fieldname": "qty"}, "fieldname", "quantity")
		frappe.clear_document_cache("Dataset", NAME)
		try:
			with self.assertRaisesRegex(frappe.ValidationError, "no column <strong>quantity</strong>"):
				run(v2(metrics=[amount()]))
		finally:
			frappe.db.set_value(
				"Dataset Column", {"parent": NAME, "fieldname": "quantity"}, "fieldname", "qty"
			)
			frappe.clear_document_cache("Dataset", NAME)
		with self.assertRaisesRegex(frappe.ValidationError, "has no column .*discount"):
			run(v2(metrics=[amount(field="discount")]))

	def test_flows_tools_find_and_query_a_dataset(self):
		from frappe.analytics import flow_tools

		self.as_user(READER)
		ctx = ToolContext(session_id="ds-test", agent="Test Agent", user=READER)
		found = flow_tools.insights_find(search="DS", ctx=ctx)
		self.assertIn(NAME, found["datasets"])
		described = flow_tools.insights_find(dataset=NAME, ctx=ctx)
		self.assertIn("amount", json.dumps(described))
		answer = flow_tools.insights_query(spec=v2(metrics=[amount()]), ctx=ctx)
		self.assertNotIn("error", answer)
		# Explore opens a spec on a Dataset as it opens one on a DocType
		self.assertIn("/desk/insights/explore?spec=", answer["explore"])
		self.as_user(OTHER)
		refused = flow_tools.insights_find(
			dataset=NAME, ctx=ToolContext(session_id="ds-test", agent="Test Agent", user=OTHER)
		)
		self.assertIn("Insufficient Permission", json.dumps(refused))
