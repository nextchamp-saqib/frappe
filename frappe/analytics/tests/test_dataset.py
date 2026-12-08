# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Dataset, the document: only a System Manager writes one, through any door; a reader never reads
the document; its SQL only reads, on a connection of its own, under a timeout. Invented rows in a
plain table of their own, committed so the Dataset's connection reads them, dropped after."""

import datetime
import time
from unittest.mock import patch

import frappe
from frappe.analytics import datasets
from frappe.analytics.page.insights import api as page_api
from frappe.flow import ToolContext
from frappe.flow.tools import builtins
from frappe.tests import IntegrationTestCase

TABLE = "_test_dataset_orders"
SEQUENCE = "_test_dataset_seq"
ROLE = "DS Reader"
READER = "ds-reader@example.com"  # Desk User and ROLE
OTHER = "ds-other@example.com"  # Desk User only
NAME = "DS Orders"
REGIONS = ("North", "South", "East")


def order_rows():
	"""40 orders over 2026: a date, a region, a channel, an amount in the row's currency, a quantity
	and the user who took it."""
	start = datetime.date(2026, 1, 1)
	return [
		(
			start + datetime.timedelta(days=9 * i),
			REGIONS[i % 3],
			"Online" if i % 2 else "Store",
			10 * (i + 1) + 0.5,
			i % 5 + 1,
			"USD" if i % 4 else "EUR",
			"Administrator" if i % 3 else "Guest",
		)
		for i in range(40)
	]


def make_orders_table():
	"""The table a Dataset's SQL reads, committed: the Dataset reads on a connection of its own."""
	drop_orders_table()
	frappe.db.sql_ddl(
		f"create table {TABLE} (order_date date, region varchar(20), channel varchar(20),"
		" amount decimal(18,2), qty int, currency varchar(3), user_id varchar(140))"
	)
	for row in order_rows():
		frappe.db.sql(f"insert into {TABLE} values (%s, %s, %s, %s, %s, %s, %s)", row)
	frappe.db.commit()


def drop_orders_table():
	frappe.db.sql_ddl(f"drop table if exists {TABLE}")
	frappe.db.commit()


ORDER_COLUMNS = [
	{"fieldname": "order_date", "label": "Order Date", "fieldtype": "Date"},
	{"fieldname": "region", "label": "Region", "fieldtype": "Data"},
	{"fieldname": "channel", "label": "Channel", "fieldtype": "Select", "options": "Online\nStore"},
	{"fieldname": "amount", "label": "Amount", "fieldtype": "Currency", "options": "currency"},
	{"fieldname": "qty", "label": "Qty", "fieldtype": "Int"},
	{"fieldname": "currency", "label": "Currency", "fieldtype": "Link", "options": "Currency"},
	{"fieldname": "user_id", "label": "User", "fieldtype": "Link", "options": "User"},
]


def dataset_doc(name=NAME, query=None, columns=ORDER_COLUMNS, roles=(ROLE,), **fields) -> dict:
	return {
		"doctype": "Dataset",
		"dataset_name": name,
		"query": query or f"select order_date, region, channel, amount, qty, currency, user_id from {TABLE}",
		"columns": [dict(c) for c in columns],
		"roles": [{"role": r} for r in roles],
		**fields,
	}


def make_users():
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert()
	for user, roles in ((READER, ["Desk User", ROLE]), (OTHER, ["Desk User"])):
		if not frappe.db.exists("User", user):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": user,
					"first_name": user.split("@")[0],
					"send_welcome_email": 0,
					"roles": [{"role": r} for r in roles],
				}
			).insert()


def delete_datasets(prefix="DS "):
	frappe.set_user("Administrator")
	for name in frappe.get_all("Dataset", {"name": ["like", f"{prefix}%"]}, pluck="name"):
		frappe.delete_doc("Dataset", name, force=True)


class TestDatasetDocument(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_orders_table()
		make_users()

	@classmethod
	def tearDownClass(cls):
		delete_datasets()
		drop_orders_table()
		super().tearDownClass()

	def setUp(self):
		delete_datasets()

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_a_system_manager_makes_one_and_its_columns_are_filled_from_its_query(self):
		doc = frappe.get_doc(dataset_doc(columns=())).insert()
		self.assertEqual(doc.name, NAME)
		got = {c.fieldname: (c.label, c.fieldtype) for c in doc.columns}
		self.assertEqual(list(got), [c["fieldname"] for c in ORDER_COLUMNS])
		self.assertEqual(got["qty"], ("Qty", "Int"))
		self.assertEqual(got["user_id"], ("User Id", "Data"))
		if frappe.db.db_type != "sqlite":
			# SQLite gives a date as text: its column is said as Data, for the writer to correct
			self.assertEqual(got["order_date"][1], "Date")
			self.assertEqual(got["amount"][1], "Float")

	def test_a_declared_column_the_query_does_not_give_is_refused_by_name(self):
		columns = [*ORDER_COLUMNS, {"fieldname": "discount", "fieldtype": "Float"}]
		with self.assertRaisesRegex(frappe.ValidationError, "no column <strong>discount</strong>"):
			frappe.get_doc(dataset_doc(columns=columns)).insert()
		# a column the query gives and that is not declared is not read
		doc = frappe.get_doc(dataset_doc(columns=ORDER_COLUMNS[:2])).insert()
		self.assertEqual([c.fieldname for c in doc.columns], ["order_date", "region"])

	def test_a_column_is_named_as_a_spec_can_name_it(self):
		query = f'select region as "Region Name" from {TABLE}'
		if frappe.db.db_type == "mariadb":
			query = f"select region as `Region Name` from {TABLE}"
		with self.assertRaisesRegex(frappe.ValidationError, "not a column name"):
			frappe.get_doc(dataset_doc(query=query, columns=())).insert()

	def test_a_table_saves_with_the_columns_its_screen_was_offered(self):
		# a DocType's table has `_user_tags`: the screen is offered only the columns a spec can name,
		# and saves them (ticket 199: it was offered all, and the save refused `_user_tags`)
		found = datasets.preview("", kind="Table", table="tabRole")
		names = [c["fieldname"] for c in found["columns"]]
		self.assertIn("role_name", names)
		self.assertIn("_user_tags", found["left_out"])
		self.assertNotIn("_user_tags", names)
		doc = frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": "DS Roles",
				"kind": "Table",
				"table": "tabRole",
				"columns": [{k: c[k] for k in ("fieldname", "label", "fieldtype")} for c in found["columns"]],
			}
		).insert()
		self.assertEqual([c.fieldname for c in doc.columns], names)

	def test_a_tables_preview_keeps_each_value_under_its_own_column(self):
		# a field added after `_user_tags` (ToDo's `character`, a later app's field) is drawn with its
		# own values, not those of the column left out before it (ticket 200)
		names = ["name", "_user_tags", "_seen", "character"]
		with patch.object(datasets, "read_rows", return_value=(names, [("T1", None, "[]", "A")])):
			found = datasets.preview("", kind="Table", table="tabToDo")
		self.assertEqual([c["fieldname"] for c in found["columns"]], ["name", "character"])
		self.assertEqual(found["rows"], [["T1", "A"]])

	def test_a_link_names_a_doctype_and_an_amount_says_its_currency(self):
		cases = [
			({"fieldname": "region", "fieldtype": "Link", "options": "Not A DocType"}, "must name a DocType"),
			({"fieldname": "amount", "fieldtype": "Currency"}, "must say its currency"),
			({"fieldname": "amount", "fieldtype": "Currency", "options": "usd"}, "must say its currency"),
		]
		for column, words in cases:
			with self.subTest(words), self.assertRaisesRegex(frappe.ValidationError, words):
				frappe.get_doc(dataset_doc(columns=[ORDER_COLUMNS[0], column])).insert()
		doc = frappe.get_doc(
			dataset_doc(columns=[{"fieldname": "amount", "fieldtype": "Currency", "options": "USD"}])
		).insert()
		self.assertEqual(doc.columns[0].options, "USD")

	def test_no_door_lets_anyone_else_write_one(self):
		doc = frappe.get_doc(dataset_doc()).insert()
		frappe.set_user(READER)
		# its form and its REST API: the DocType's permissions give writes to System Manager only
		doors = {
			"insert": lambda: frappe.get_doc(dataset_doc(name="DS Mine")).insert(),
			"client.insert": lambda: frappe.client.insert(dataset_doc(name="DS Mine")),
			"client.set_value": lambda: frappe.client.set_value("Dataset", NAME, "query", "select 1 as a"),
			"client.save": lambda: frappe.client.save({**doc.as_dict(), "query": "select 1 as a"}),
			"client.delete": lambda: frappe.client.delete("Dataset", NAME),
			# a role row is the Dataset's: changed through it
			"client.set_value role": lambda: frappe.client.set_value(
				"Has Role", doc.roles[0].name, "role", "Guest"
			),
			"insert_doc": lambda: frappe.client.insert_many([dataset_doc(name="DS Mine")]),
			# a door that skips the DocType's permissions still meets the controller's own check
			"ignore_permissions insert": lambda: frappe.get_doc(dataset_doc(name="DS Mine")).insert(
				ignore_permissions=True
			),
			"ignore_permissions save": lambda: self.saved_as_reader(doc.name),
			"ignore_permissions delete": lambda: frappe.delete_doc("Dataset", NAME, ignore_permissions=True),
		}
		for door, write in doors.items():
			with self.subTest(door), self.assertRaises(frappe.PermissionError):
				write()
			frappe.clear_last_message()
		# the Insights page's own save names its DocTypes, and a Dataset is none of them
		with (
			self.change_settings("System Settings", enable_analytics=1),
			self.assertRaisesRegex(frappe.ValidationError, "not saved from the Insights page"),
		):
			page_api.save_as_read("Dataset", NAME, {"query": "select 1 as a"}, doc.modified)
		# Flow's document tools: refused, and nothing written
		for label, tool, args in (
			("create", builtins.create, {"doctype": "Dataset", "records": [dataset_doc(name="DS Mine")]}),
			(
				"update",
				builtins.update,
				{"doctype": "Dataset", "names": [NAME], "values": {"query": "select 1 as a"}},
			),
			(
				"update a role",
				builtins.update,
				{"doctype": "Has Role", "names": [doc.roles[0].name], "values": {"role": "Guest"}},
			),
			("delete", builtins.delete, {"doctype": "Dataset", "names": [NAME]}),
		):
			with self.subTest(label), self.assertRaises(Exception) as refused:
				tool(**args, ctx=ToolContext(session_id="ds-test", agent="Test Agent", user=READER))
			self.assertIsInstance(
				refused.exception.__cause__ or refused.exception, PermissionError | frappe.PermissionError
			)
			frappe.clear_last_message()
		frappe.set_user("Administrator")
		after = frappe.get_doc("Dataset", NAME)
		self.assertEqual(after.query, doc.query)
		self.assertEqual([r.role for r in after.roles], [ROLE])
		self.assertFalse(frappe.db.exists("Dataset", "DS Mine"))

	def saved_as_reader(self, name):
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Dataset", name)
		frappe.set_user(READER)
		doc.query = "select 1 as a"
		doc.save(ignore_permissions=True)

	def test_a_reader_never_reads_the_document(self):
		frappe.get_doc(dataset_doc()).insert()
		for user in (READER, OTHER):
			frappe.set_user(user)
			with self.subTest(user):
				self.assertRaises(frappe.PermissionError, frappe.client.get, "Dataset", NAME)
				# a desk user lists only the Datasets they saved from a chart's steps (ticket 225)
				self.assertEqual(frappe.get_list("Dataset"), [])
				frappe.clear_last_message()

	def test_an_empty_role_list_is_system_manager_only(self):
		frappe.get_doc(dataset_doc(roles=())).insert()
		frappe.get_doc(dataset_doc(name="DS Shared")).insert()
		self.assertTrue(datasets.can_read(NAME))
		frappe.set_user(READER)
		self.assertFalse(datasets.can_read(NAME))
		self.assertTrue(datasets.can_read("DS Shared"))
		self.assertEqual([d.name for d in datasets.readable()], ["DS Shared"])
		frappe.set_user(OTHER)
		self.assertFalse(datasets.can_read("DS Shared"))
		self.assertEqual(datasets.readable(), [])
		# one who may read none is told none exists the way a refusal says it
		with self.assertRaisesRegex(frappe.PermissionError, "Insufficient Permission"):
			datasets.need_read("DS Nowhere")


class TestDatasetSQL(IntegrationTestCase):
	"""What a Dataset's SQL may do: read, once, for a while, a bounded number of rows."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_orders_table()

	@classmethod
	def tearDownClass(cls):
		drop_orders_table()
		super().tearDownClass()

	def rows(self, query, limit=100):
		return datasets.read_rows(query, limit)

	def count(self):
		return frappe.db.sql(f"select count(*) from {TABLE}")[0][0]

	def test_only_a_select_is_run(self):
		for query in (
			f"delete from {TABLE}",
			f"update {TABLE} set qty = 0",
			f"insert into {TABLE} (qty) values (1)",
			f"drop table {TABLE}",
			f"select * from {TABLE} into outfile '/tmp/ds-test'",
			"select password from `__Auth`",
			f"explain analyze delete from {TABLE}",
			"with x as (select 1 as a) select a from x into outfile '/tmp/ds-test'",
			"with x as (select password from `__Auth`) select password from x",
		):
			with self.subTest(query), self.assertRaises(frappe.PermissionError):
				self.rows(query)
			frappe.clear_last_message()
		self.assertEqual(self.count(), 40)

	def test_a_with_query_reads(self):
		names, rows = self.rows(
			f"with big as (select region, qty from {TABLE} where qty > 1)\n"
			"select region, count(*) as n from big group by region order by region"
		)
		want = frappe.db.sql(
			f"select region, count(*) from {TABLE} where qty > 1 group by region order by region"
		)
		self.assertEqual(names, ["region", "n"])
		self.assertEqual([tuple(r) for r in rows], [tuple(r) for r in want])
		# any case, a recursive one too
		names, rows = self.rows(
			"WITH RECURSIVE n(i) AS (select 1 union all select i + 1 from n where i < 10) select i from n"
		)
		self.assertEqual(sorted(r[0] for r in rows), list(range(1, 11)))

	def test_a_with_query_that_writes_is_refused(self):
		for query in (
			f"with x as (select 1 as a) delete from {TABLE}",
			f"with x as (select 1 as a) update {TABLE} set qty = 0",
			f"with x as (select 1 as a) insert into {TABLE} (qty) select a from x",
			# Postgres's data-modifying common table expression
			f"with d as (delete from {TABLE} returning qty) select qty from d",
		):
			with self.subTest(query), self.assertRaises(frappe.ValidationError):
				self.rows(query)
			frappe.clear_last_message()
		self.assertEqual(self.count(), 40)

	def test_one_statement_runs(self):
		with self.assertRaisesRegex(frappe.ValidationError, "the database refused its query"):
			self.rows(f"select qty from {TABLE}; delete from {TABLE}")
		self.assertEqual(self.count(), 40)
		with self.assertRaisesRegex(frappe.ValidationError, "the database refused its query"):
			self.rows(f"with x as (select qty from {TABLE}) select qty from x; delete from {TABLE}")
		self.assertEqual(self.count(), 40)
		# a trailing semicolon and a trailing comment are one statement
		names, rows = self.rows(f"select qty from {TABLE} where qty = 1;\n")
		self.assertEqual((names, len(rows)), (["qty"], 8))
		names, rows = self.rows(f"select qty from {TABLE} -- every order")
		self.assertEqual(len(rows), 40)
		# an unclosed comment would hide the limit on SQLite
		with self.assertRaisesRegex(frappe.ValidationError, "not closed"):
			self.rows(f"select qty from {TABLE}) x /*", limit=5)

	def test_a_select_that_writes_is_refused_by_its_read_only_transaction(self):
		if frappe.db.db_type == "sqlite":
			self.skipTest("SQLite has no sequence; its read-only connection cannot write at all")
		frappe.db.sql_ddl(f"drop sequence if exists {SEQUENCE}")
		frappe.db.sql_ddl(f"create sequence {SEQUENCE}")
		frappe.db.commit()
		self.addCleanup(
			lambda: (frappe.db.sql_ddl(f"drop sequence if exists {SEQUENCE}"), frappe.db.commit())
		)
		bump = (
			f"select nextval('{SEQUENCE}') as n"
			if frappe.db.db_type == "postgres"
			else f"select nextval({SEQUENCE}) as n"
		)
		for query in (bump, f"with b as ({bump}) select n from b"):
			with self.subTest(query), self.assertRaisesRegex(frappe.ValidationError, "only reads") as caught:
				self.rows(query)
			self.assertNotIsInstance(caught.exception, frappe.InReadOnlyMode)
			frappe.clear_last_message()
		# the sequence was not moved: its first value is still to come
		self.assertEqual(frappe.db.sql(bump)[0][0], 1)

	def test_a_query_that_runs_past_the_timeout_is_refused(self):
		# SQLite has no sleep: a count over every 6-tuple of the 40 orders (4 billion) runs for a minute
		pairs = ", ".join(f"{TABLE} t{i}" for i in range(6))
		sleep = {
			"postgres": "select pg_sleep(3) as s",
			"sqlite": f"select count(*) as s from {pairs}",
		}.get(frappe.db.db_type, "select sleep(3) as s")
		for query in (sleep, f"with w as ({sleep}) select s from w"):
			with (
				self.subTest(query),
				patch.object(datasets, "TIMEOUT", 1),
				self.assertRaisesRegex(frappe.ValidationError, "longer than 1"),
			):
				self.rows(query)
			frappe.clear_last_message()

	def test_a_write_request_reads_without_waiting_for_its_own_lock(self):
		"""On SQLite a POST request's transaction holds the writer lock: the Dataset's connection,
		read-only, must not wait for it (a Desk form's save reads the query)."""
		had = getattr(frappe.local, "request", None)
		frappe.local.request = frappe._dict(method="POST")
		try:
			frappe.db.rollback()
			started = time.monotonic()
			_names, rows = self.rows(f"select qty from {TABLE}")
			self.assertEqual(len(rows), 40)
			self.assertLess(time.monotonic() - started, 5)
		finally:
			frappe.local.request = had
			frappe.db.rollback()

	def test_the_database_stops_at_the_limit(self):
		_names, rows = self.rows(f"select qty from {TABLE}", limit=7)
		self.assertEqual(len(rows), 7)
		_names, rows = self.rows(f"with x as (select qty from {TABLE}) select qty from x", limit=7)
		self.assertEqual(len(rows), 7)

	def test_the_callers_transaction_is_untouched(self):
		todo = frappe.get_doc({"doctype": "ToDo", "description": "ds-test uncommitted"}).insert()
		frappe.db.sql(f"insert into {TABLE} (qty) values (99)")
		writes = frappe.db.transaction_writes
		_names, rows = self.rows(f"select qty from {TABLE} where qty = 99")
		# only committed rows are read, and the caller's own writes stay
		self.assertEqual(rows, [])
		self.assertEqual(frappe.db.transaction_writes, writes)
		self.assertTrue(frappe.db.exists("ToDo", todo.name))
		frappe.db.rollback()
		self.assertEqual(self.count(), 40)
