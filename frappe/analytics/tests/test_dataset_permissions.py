# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""User Permissions on a Dataset: each Link column keeps the rows whose value the reader's User
Permissions on its DocType allow, as `frappe.get_list` limits a DocType's rows, on every path that
reads the Dataset. Invented rows in a plain table of their own, committed so the Dataset's connection
reads them, dropped after."""

import json
from unittest.mock import patch

import frappe
from frappe.analytics import api, datasets
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.result import public
from frappe.analytics.spec import parse_rows
from frappe.analytics.tests.test_dataset import READER, ROLE, delete_datasets, make_users
from frappe.tests import IntegrationTestCase

TABLE = "_test_dsup_rows"
ROWS = "DSUP Rows"
IGNORED = "DSUP Ignored"
FAR = "DSUP Far"
METRIC = "DSUP Amount"
# id, currency, user, amount: a currency that is no record's name (ZZZ), and a row with none
DATA = [
	(1, "USD", "Administrator", 10),
	(2, "EUR", "Administrator", 20),
	(3, "USD", "Guest", 30),
	(4, "ZZZ", "Administrator", 40),
	(5, None, "Administrator", 50),
	(6, "INR", "Guest", 60),
]
COLUMNS = [
	{"fieldname": "id", "label": "ID", "fieldtype": "Int"},
	{"fieldname": "currency", "label": "Currency", "fieldtype": "Link", "options": "Currency"},
	{"fieldname": "user_id", "label": "User", "fieldtype": "Link", "options": "User"},
	{"fieldname": "amount", "label": "Amount", "fieldtype": "Float"},
]


def total(name=ROWS, filters=None) -> float:
	spec = {"version": 2, "metrics": [{"key": "n", "dataset": name, "aggregate": "sum", "field": "amount"}]}
	if filters:
		spec["filters"] = filters
	return frappe.analytics.run(spec)["rows"][0][0] or 0


def ids(name=ROWS) -> list[int]:
	rows = {"version": 2, "source": {"dataset": name}, "columns": ["id"], "order_by": [{"by": "id"}]}
	return [r["id"] for r in page_api.get_rows(rows, limit=100)["rows"]]


class TestUserPermissionsOnADataset(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_users()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		frappe.set_user("Administrator")
		frappe.db.sql_ddl(f"drop table if exists {TABLE}")
		frappe.db.sql_ddl(
			f"create table {TABLE} (id int, currency varchar(3), user_id varchar(140), amount decimal(18,2))"
		)
		for row in DATA:
			frappe.db.sql(f"insert into {TABLE} values (%s, %s, %s, %s)", row)
		frappe.db.commit()
		delete_datasets("DSUP ")
		query = f"select id, currency, user_id, amount from {TABLE}"
		for name, ignore in ((ROWS, 0), (IGNORED, 1)):
			columns = [dict(c) for c in COLUMNS]
			columns[1]["ignore_user_permissions"] = ignore
			frappe.get_doc(
				{
					"doctype": "Dataset",
					"dataset_name": name,
					"query": query,
					"columns": columns,
					"roles": [{"role": ROLE}],
				}
			).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.delete_doc("Metric", METRIC, force=True, ignore_missing=True)
		for name in frappe.get_all("Chart", {"chart_name": ["like", "DSUP %"]}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		delete_datasets("DSUP ")
		frappe.db.sql_ddl(f"drop table if exists {TABLE}")
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		self.fresh()

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("User Permission", {"user": READER}, pluck="name"):
			frappe.delete_doc("User Permission", name, ignore_permissions=True)
		frappe.clear_last_message()

	def fresh(self):
		# a request's reads are kept for its user: a new one reads again
		for key in ("analytics_dataset_read", "analytics_dataset_sources", "analytics_dataset_reads"):
			setattr(frappe.local, key, None)

	def allow(self, doctype: str, value: str, applicable_for: str | None = None):
		user = frappe.session.user
		frappe.set_user("Administrator")
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": READER,
				"allow": doctype,
				"for_value": value,
				"apply_to_all_doctypes": 0 if applicable_for else 1,
				"applicable_for": applicable_for,
			}
		).insert(ignore_permissions=True)
		frappe.set_user(user)
		self.fresh()

	def as_reader(self):
		frappe.set_user(READER)
		self.fresh()

	def test_a_reader_with_no_user_permissions_reads_every_row(self):
		self.as_reader()
		self.assertEqual(total(), 210)
		self.assertEqual(ids(), [1, 2, 3, 4, 5, 6])
		self.assertNotIn("limited_by", frappe.analytics.run(self.spec()))

	def test_one_link_column_keeps_the_allowed_rows_and_those_with_no_value(self):
		self.allow("Currency", "USD")
		self.as_reader()
		# USD's two rows and the one with no currency; EUR, INR and ZZZ (no Currency) are left out
		self.assertEqual(ids(), [1, 3, 5])
		self.assertEqual(total(), 90)
		self.assertEqual(
			frappe.analytics.run(self.spec())["limited_by"],
			[{"dataset": ROWS, "column": "currency", "doctype": "Currency", "values": ["USD"], "count": 1}],
		)

	def test_strict_user_permissions_leave_out_a_row_with_no_value(self):
		self.allow("Currency", "USD")
		with self.change_settings("System Settings", apply_strict_user_permissions=1):
			self.as_reader()
			self.assertEqual(ids(), [1, 3])

	def test_two_link_columns_keep_a_row_that_passes_each(self):
		self.allow("Currency", "USD")
		self.allow("User", "Administrator")
		self.as_reader()
		self.assertEqual(ids(), [1, 5])
		self.assertEqual(total(), 60)
		limits = frappe.analytics.run(self.spec())["limited_by"]
		self.assertEqual(
			[(l["column"], l["values"]) for l in limits],
			[("currency", ["USD"]), ("user_id", ["Administrator"])],
		)

	def test_a_value_that_is_no_records_name_is_left_out(self):
		self.as_reader()
		self.assertIn(4, ids())
		self.allow("Currency", "USD")
		self.allow("Currency", "EUR")
		self.as_reader()
		# ZZZ names no Currency, so no User Permission can allow it: a restricted reader never sees it
		self.assertEqual(ids(), [1, 2, 3, 5])

	def test_a_column_that_ignores_user_permissions_limits_no_one(self):
		self.allow("Currency", "USD")
		self.as_reader()
		self.assertEqual(ids(IGNORED), [1, 2, 3, 4, 5, 6])
		self.assertNotIn("limited_by", frappe.analytics.run(self.spec(IGNORED)))
		self.allow("User", "Administrator")
		self.as_reader()
		self.assertEqual(ids(IGNORED), [1, 2, 4, 5])

	def test_a_user_permission_for_certain_doctypes_limits_a_dataset_too(self):
		self.allow("Currency", "USD", applicable_for="ToDo")
		self.as_reader()
		self.assertEqual(ids(), [1, 3, 5])

	def test_a_system_manager_reads_every_row(self):
		frappe.set_user("Administrator")
		frappe.get_doc("User", READER).add_roles("System Manager")
		self.addCleanup(lambda: frappe.get_doc("User", READER).remove_roles("System Manager"))
		self.allow("Currency", "USD")
		self.as_reader()
		self.assertEqual(total(), 210)

	def test_a_filter_on_a_record_left_out_is_said_not_answered_empty(self):
		self.allow("Currency", "USD")
		self.as_reader()
		spec = self.spec(filters=[["currency", "=", "EUR"]])
		self.assertEqual(
			page_api.query(spec)["not_permitted"],
			[{"metric": "n", "field": "currency", "doctype": "Currency", "value": "EUR"}],
		)
		with self.assertRaisesRegex(frappe.PermissionError, "EUR"):
			frappe.analytics.run(spec)
		rows = {
			"version": 2,
			"source": {"dataset": ROWS},
			"columns": ["id"],
			"filters": [["currency", "=", "EUR"]],
		}
		self.assertTrue(api.list_rows(parse_rows(rows), api.run_options())["not_permitted"])
		# an allowed one reads as it is
		self.assertEqual(total(filters=[["currency", "=", "USD"]]), 40)

	def test_every_path_that_reads_the_dataset_reads_the_same_rows(self):
		from frappe.analytics.flow_tools import insights_query
		from frappe.flow import ToolContext

		frappe.set_user("Administrator")
		metric = frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": METRIC,
				"spec": json.dumps({"version": 2, "dataset": ROWS, "aggregate": "sum", "field": "amount"}),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Metric", metric.name, force=True)
		number = self.chart("DSUP Number", "Number", self.spec())
		grouped = self.chart(
			"DSUP By Currency",
			"Bar",
			{**self.spec(), "group_by": ["currency"]},
		)
		listed = self.chart(
			"DSUP List",
			"List",
			{"version": 2, "source": {"dataset": ROWS}, "columns": ["id", "currency"]},
		)
		self.allow("Currency", "USD")
		self.as_reader()
		self.assertEqual(public(page_api.query(self.spec()))["rows"], [[90.0]])  # Explore
		self.assertEqual(page_api.get_chart_data(number)["result"]["rows"], [[90.0]])  # a card
		self.assertEqual(frappe.analytics.run_chart(number)["rows"], [[90.0]])
		by_currency = dict(map(tuple, frappe.analytics.run_chart(grouped)["rows"]))
		self.assertEqual(by_currency, {"USD": 40.0, None: 50.0})  # a chart
		self.assertEqual(api.get_chart_data(listed)["total"], 3)  # a List, and what its CSV reads
		self.assertEqual(frappe.analytics.run_metric(metric.name)["rows"], [[90.0]])  # a Metric
		self.assertEqual(frappe.analytics.run(self.spec())["rows"], [[90.0]])
		# the rows behind a bar
		behind = page_api.get_point_rows(
			{**self.spec(), "group_by": ["currency"]}, point={"group": {"currency": "USD"}}
		)
		self.assertEqual(sorted(r["id"] for r in behind["rows"]), [1, 3])
		# the values a filter offers are read as a group is
		values = page_api.query({**self.spec(), "group_by": ["currency"]})["rows"]
		self.assertEqual(sorted(str(r[0]) for r in values), ["None", "USD"])
		out = insights_query(spec=self.spec(), ctx=ToolContext(session_id="dsup", agent="Test", user=READER))
		self.assertEqual(out["rows"], [[90.0]])  # Flow
		self.assertEqual(out["limited_by"][0]["dataset"], ROWS)
		# what the foot says it read is what the reader sees
		self.assertEqual(datasets.reads_in_request()[0]["rows"], 3)

	def test_a_dataset_on_a_data_source_is_limited_the_same_way(self):
		frappe.set_user("Administrator")
		far = frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": FAR,
				"query": f"select id, currency, user_id, amount from {TABLE}",
				"columns": [dict(c) for c in COLUMNS],
				"roles": [{"role": ROLE}],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dataset", far.name, force=True)
		# its rows come through a Data Source's connection: here one to this site's database
		far.db_set("data_source", "DSUP Source", update_modified=False)
		frappe.clear_document_cache("Dataset", far.name)
		self.allow("Currency", "USD")
		self.as_reader()
		with (
			patch.object(datasets, "source_connection", lambda name, label: datasets.own_connection()),
			# its kind's read is the framework's, whatever this site's database is (`sources`)
			patch.object(datasets, "source_type", return_value="MariaDB"),
		):
			self.assertEqual(total(FAR), 90)

	def test_a_currency_column_lists_only_the_currencies_of_the_rows_a_reader_sees(self):
		frappe.set_user("Administrator")
		mixed = frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": "DSUP Amounts",
				"query": f"select id, currency, user_id, amount from {TABLE} where currency in ('USD', 'EUR')",
				"columns": [
					COLUMNS[0],
					COLUMNS[1],
					COLUMNS[2],
					{
						"fieldname": "amount",
						"label": "Amount",
						"fieldtype": "Currency",
						"options": "currency",
					},
				],
				"roles": [{"role": ROLE}],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dataset", mixed.name, force=True)
		spec = self.spec(mixed.name)
		self.as_reader()
		# USD and EUR: the sum is refused for a reader who sees both
		with self.assertRaises(frappe.analytics.Refused):
			frappe.analytics.run(spec)
		self.allow("Currency", "USD")
		self.as_reader()
		(column,) = frappe.analytics.run(spec)["columns"]
		self.assertEqual((column["fieldtype"], column["currency"]), ("Currency", "USD"))

	def spec(self, name=ROWS, filters=None) -> dict:
		spec = {
			"version": 2,
			"metrics": [{"key": "n", "dataset": name, "aggregate": "sum", "field": "amount"}],
		}
		return {**spec, "filters": filters} if filters else spec

	def chart(self, title: str, chart_type: str, spec: dict) -> str:
		user = frappe.session.user
		frappe.set_user("Administrator")
		doc = frappe.get_doc(
			{"doctype": "Chart", "chart_name": title, "chart_type": chart_type, "spec": json.dumps(spec)}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", doc.name, force=True)
		frappe.set_user(user)
		return doc.name
