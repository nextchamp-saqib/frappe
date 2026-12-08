# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The kinds of Data Source (`frappe.analytics.sources`): the registry and its hook, a DuckDB file
(an uploaded private File, or a name in the analytics folder), and ClickHouse, with a fake client
here and against a real server when `ANALYTICS_CLICKHOUSE_URL` names one
(`http://user:password@127.0.0.1:8123/database`, an account that may write, to make its table)."""

import os
import subprocess
import sys
import tempfile
import threading
from unittest import SkipTest
from unittest.mock import MagicMock, patch
from urllib.parse import unquote, urlparse

import frappe
from frappe.analytics import datasets, sources
from frappe.analytics.engine import run
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests.test_data_source import (
	OTHER,
	PREFIX,
	READER,
	DataSourceTestCase,
	delete_test_docs,
	make_dataset,
	make_source,
)
from frappe.analytics.tests.test_dataset import ROLE

ORDERS = """create table orders as select
	i as id,
	'C' || (i % 7) as customer,
	round((i % 97) * 10.5, 2)::decimal(18, 2) as amount,
	date '2026-01-01' + (i % 300)::int as posted,
	['Paid', 'Unpaid', 'Return'][1 + i % 3] as status
	from range(1, 5001) t(i)"""


def make_duckdb(path: str):
	import duckdb

	con = duckdb.connect(path)
	con.execute(ORDERS)
	con.execute("create view paid as select * from orders where status = 'Paid'")
	con.close()


def direct_duckdb(path: str, sql: str) -> list:
	import duckdb

	con = duckdb.connect(path, read_only=True)
	try:
		return con.execute(sql).fetchall()
	finally:
		con.close()


def sum_by_status(dataset: str) -> dict:
	result = run(
		{
			"version": 2,
			"metrics": [{"label": "Amount", "dataset": dataset, "aggregate": "sum", "field": "amount"}],
			"group_by": ["status"],
		}
	)
	return {r[0]: round(r[-1], 2) for r in result["rows"]}


# the Files the tests uploaded, deleted after them
UPLOADED = []


def private_file(name: str, content: bytes, is_private: int = 1):
	doc = frappe.get_doc(
		{"doctype": "File", "file_name": name, "content": content, "is_private": is_private}
	).insert(ignore_permissions=True)
	UPLOADED.append(doc.name)
	return doc


class AppKind(sources.Connector):
	"""A kind an app adds through the hook: reads rows it holds."""

	name = "Test Rows"
	dialect = "none"
	fields = ("host",)
	has_password = False

	def connect(self, settings, secret):
		return object()

	def read(self, con, sql, timeout):
		return ["status", "amount"], [("Paid", 1.5), ("Unpaid", 2.0)]

	def close(self, con):
		pass


class TestKinds(DataSourceTestCase):
	def test_the_registry_holds_four_kinds_and_an_app_adds_one_through_the_hook(self):
		self.assertEqual(list(sources.kinds()), ["MariaDB", "Postgres", "DuckDB", "ClickHouse"])
		listed = {k["name"]: k for k in page_api.get_source_kinds()}
		self.assertEqual(listed["MariaDB"]["default_port"], 3306)
		self.assertNotIn("host", listed["DuckDB"]["fields"])
		hooks = frappe.get_hooks

		def with_app(name=None, *args, **kwargs):
			if name == "analytics_source_kinds":
				return [f"{__name__}.AppKind"]
			return hooks(name, *args, **kwargs)

		with patch.object(frappe, "get_hooks", with_app):
			self.assertIn("Test Rows", sources.kinds())
			source = make_source(f"{PREFIX} App", {"database_type": "Test Rows", "host": "rows"})
			self.assertFalse(source.port)
			make_dataset(f"{PREFIX} App Rows", source.name, query="select status, amount from rows")
			self.assertEqual(sum_by_status(f"{PREFIX} App Rows"), {"Paid": 1.5, "Unpaid": 2.0})
		with self.refused() as caught:
			make_source(f"{PREFIX} No Kind", {"database_type": "Oracle", "host": "x"})
		self.assertIn("is no kind of Data Source", str(caught.exception))

	def test_a_kind_drops_the_settings_it_does_not_take_and_asks_for_those_it_needs(self):
		with self.refused(frappe.MandatoryError) as caught:
			make_source(
				f"{PREFIX} No Host", {"database_type": "MariaDB", "database_name": "x", "username": "u"}
			)
		self.assertIn("give its host", str(caught.exception))
		folder = self.enterContext(tempfile.TemporaryDirectory())
		make_duckdb(os.path.join(folder, "billing.duckdb"))
		with patch.dict(frappe.local.conf, {"analytics_duckdb_folder": folder}):
			source = make_source(
				f"{PREFIX} Dropped",
				{
					"database_type": "DuckDB",
					"file_name": "billing.duckdb",
					"host": "db.example.com",
					"port": 3306,
				},
			)
		self.assertIsNone(source.host)
		self.assertFalse(source.port)


class TestDuckDBFile(DataSourceTestCase):
	def setUp(self):
		super().setUp()
		delete_test_docs()
		self.folder = self.enterContext(tempfile.TemporaryDirectory())
		self.path = os.path.join(self.folder, "billing.duckdb")
		make_duckdb(self.path)
		self.enterContext(patch.dict(frappe.local.conf, {"analytics_duckdb_folder": self.folder}))

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		delete_test_docs()
		for name in UPLOADED:
			frappe.delete_doc("File", name, force=True, ignore_missing=True, ignore_permissions=True)
		frappe.db.commit()
		super().tearDownClass()

	def as_user(self, user):
		frappe.set_user(user)
		DataSourceTestCase.setUp(self)

	def source(self, title="Billing", **settings):
		return make_source(f"{PREFIX} {title}", {"database_type": "DuckDB", **settings})

	def test_a_file_in_the_folder_reads_as_plain_sql_on_it_says(self):
		source = self.source(file_name="billing.duckdb")
		answer = source.test_connection()
		self.assertTrue(answer["ok"], answer)
		self.assertIs(answer["can_write"], False)
		self.assertEqual(answer["detail"], "It is opened read-only: no read can change it.")
		self.assertEqual(source.get_tables(), ["orders", "paid"])
		self.assertEqual(
			[(c["name"], c["fieldtype"]) for c in source.get_columns("orders")],
			[
				("id", "Int"),
				("customer", "Data"),
				("amount", "Float"),
				("posted", "Date"),
				("status", "Data"),
			],
		)
		want = {
			s: round(float(a), 2)
			for s, a in direct_duckdb(self.path, "select status, sum(amount) from orders group by status")
		}
		make_dataset(f"{PREFIX} SQL", source.name, query="select id, amount, status from orders")
		self.assertEqual(sum_by_status(f"{PREFIX} SQL"), want)
		DataSourceTestCase.setUp(self)
		table = make_dataset(f"{PREFIX} Table", source.name, kind="Table", table="orders")
		self.assertEqual([c.fieldtype for c in table.columns], ["Int", "Data", "Float", "Date", "Data"])
		self.assertEqual(sum_by_status(table.name), want)

	def test_an_uploaded_private_file_reads_and_a_public_one_is_refused(self):
		with open(self.path, "rb") as f:
			content = f.read()
		upload = private_file("billing.duckdb", content)
		source = self.source(duckdb_file=upload.file_url)
		make_dataset(f"{PREFIX} Uploaded", source.name, query="select amount, status from paid")
		want = direct_duckdb(self.path, "select sum(amount) from orders where status = 'Paid'")[0][0]
		self.assertEqual(sum_by_status(f"{PREFIX} Uploaded"), {"Paid": round(float(want), 2)})
		public = private_file("public.duckdb", content, is_private=0)
		with self.refused() as caught:
			self.source("Public", duckdb_file=public.file_url)
		self.assertIn("must be private", str(caught.exception))
		with self.refused() as caught:
			self.source("Twice", duckdb_file=upload.file_url, file_name="billing.duckdb")
		self.assertIn("names a file twice", str(caught.exception))
		# a file that is no DuckDB database is refused on save, not on its first read
		with self.refused() as caught:
			self.source(
				"Text", duckdb_file=private_file("notes.duckdb", b"plain words, no database").file_url
			)
		self.assertIn("is not a DuckDB database file", str(caught.exception))

	def test_a_name_outside_the_folder_or_a_link_out_is_refused(self):
		outside = self.enterContext(tempfile.TemporaryDirectory())
		make_duckdb(os.path.join(outside, "other.duckdb"))
		os.symlink(os.path.join(outside, "other.duckdb"), os.path.join(self.folder, "link.duckdb"))
		for name in ("../other.duckdb", f"{outside}/other.duckdb", "link.duckdb", "..", "missing.duckdb"):
			with self.subTest(name=name), self.refused() as caught:
				self.source(file_name=name)
			self.assertIn("Data Source", str(caught.exception))
		with patch.dict(frappe.local.conf, {"analytics_duckdb_folder": None}), self.refused() as caught:
			self.source(file_name="billing.duckdb")
		self.assertIn("this site has no analytics folder", str(caught.exception))

	def test_a_write_another_file_or_an_address_is_refused(self):
		source = self.source(file_name="billing.duckdb")
		for query in (
			"select * from orders; delete from orders",
			"insert into orders select * from orders",
		):
			with self.subTest(query=query), self.refused((frappe.ValidationError, frappe.PermissionError)):
				datasets.read_rows(query, 10, "Probe", source.name)
		for query in (
			"select * from read_csv('/etc/passwd')",
			"select * from read_parquet('https://example.com/x.parquet')",
		):
			with self.subTest(query=query), self.refused() as caught:
				datasets.read_rows(query, 10, "Probe", source.name)
			self.assertIn("reading from an address or another file is not built", str(caught.exception))
		self.assertEqual(direct_duckdb(self.path, "select count(*) from orders")[0][0], 5000)

	def test_a_file_a_writer_holds_is_said_in_words(self):
		source = self.source(file_name="billing.duckdb")
		# another program holds the file open to write, as a job that rewrites it does
		writer = subprocess.Popen(
			[
				sys.executable,
				"-c",
				"import duckdb, sys, time; c = duckdb.connect(sys.argv[1]); print('held', flush=True); time.sleep(60)",
				self.path,
			],
			stdout=subprocess.PIPE,
			text=True,
		)
		try:
			self.assertEqual(writer.stdout.readline().strip(), "held")
			with self.refused(datasets.SourceError) as caught:
				datasets.read_rows("select 1 as one", 1, "Probe", source.name)
		finally:
			writer.kill()
			writer.wait()
		self.assertIn("is being written by another program", str(caught.exception))
		self.assertIn("make the Dataset Stored", str(caught.exception))

	def test_a_read_stops_at_the_timeout(self):
		source = self.source(file_name="billing.duckdb")
		with self.refused(datasets.DatasetTooSlow):
			datasets.read_rows(
				"select count(*) as n from range(100000000000) a", 1, "Probe", source.name, timeout=1
			)

	def test_only_a_system_manager_makes_or_reads_one(self):
		source = self.source(file_name="billing.duckdb")
		make_dataset(f"{PREFIX} Gate", source.name, query="select amount, status from orders")
		want = sum_by_status(f"{PREFIX} Gate")
		self.as_user(READER)
		self.assertFalse(frappe.has_permission("Data Source", "read", source.name))
		with self.refused(frappe.PermissionError):
			page_api.get_source_kinds()
		self.assertEqual(sum_by_status(f"{PREFIX} Gate"), want)
		self.as_user(OTHER)
		with self.refused(frappe.PermissionError):
			sum_by_status(f"{PREFIX} Gate")


class FakeResult:
	def __init__(self, names, rows):
		self.column_names, self.result_rows = names, rows


class TestClickHouseConnector(DataSourceTestCase):
	"""The connector with a fake client: no server here."""

	def settings(self, **more):
		return frappe._dict(
			name=None,
			database_type="ClickHouse",
			host="127.0.0.1",
			port=8123,
			database_name="events",
			username="reader",
			ssl_mode="Required",
			**more,
		)

	def fake_module(self, client):
		module = MagicMock()
		module.get_client.return_value = client
		return patch.dict("sys.modules", {"clickhouse_connect": module}), module

	def test_without_the_extra_it_is_listed_and_refused_in_words(self):
		with patch.dict("sys.modules", {"clickhouse_connect": None}):
			listed = {k["name"]: k for k in page_api.get_source_kinds()}
			self.assertEqual(
				listed["ClickHouse"]["missing"], "needs the clickhouse extra: ask the server's admin"
			)
			with self.refused(datasets.SourceError) as caught:
				datasets.connect(self.settings(), "secret")
			self.assertIn("needs the clickhouse extra", str(caught.exception))

	def test_it_connects_to_the_checked_address_and_reads_read_only_under_the_timeout(self):
		client = MagicMock()
		client.query.return_value = FakeResult(["status", "n"], [("Paid", 2)])
		modules, module = self.fake_module(client)
		with modules:
			con = datasets.connect(self.settings(), "secret")
			kwargs = module.get_client.call_args.kwargs
			self.assertEqual(
				{k: kwargs[k] for k in ("host", "port", "username", "password", "database", "secure")},
				{
					"host": "127.0.0.1",
					"port": 8123,
					"username": "reader",
					"password": "secret",
					"database": "events",
					"secure": True,
				},
			)
			kind = sources.kind("ClickHouse")
			self.assertEqual(kind.read(con, "select 1", 15), (["status", "n"], [("Paid", 2)]))
			self.assertEqual(
				client.query.call_args.kwargs["settings"], {"readonly": 1, "max_execution_time": 15}
			)
			client.query.side_effect = Exception(
				"Code: 164. DB::Exception: reader: Cannot execute query in readonly mode. (READONLY)"
			)
			with self.assertRaises(sources.ReadWrites):
				kind.read(con, "insert into x values (1)", 15)
			client.query.side_effect = Exception(
				"Code: 159. DB::Exception: Timeout exceeded: elapsed 15.1 seconds. (TIMEOUT_EXCEEDED)"
			)
			with self.assertRaises(sources.ReadTooSlow):
				kind.read(con, "select 1", 15)

	def test_a_private_address_is_refused_before_any_client_is_made(self):
		modules, module = self.fake_module(MagicMock())
		with modules, patch.dict(frappe.local.conf, {"data_source_allowed_hosts": []}):
			with self.refused(datasets.SourceAddressRefused):
				datasets.connect(self.settings(), "secret")
		module.get_client.assert_not_called()

	def test_its_grants_say_whether_its_account_can_write(self):
		kind = sources.kind("ClickHouse")
		client = MagicMock()
		for grants, want in (
			(["GRANT SELECT ON events.* TO reader"], False),
			(["GRANT SELECT, INSERT ON events.* TO writer"], True),
			(["GRANT ALTER TABLE ON *.* TO writer"], True),
			(["GRANT SELECT ON events.* TO reader", "GRANT analyst TO reader"], None),
			(["GRANT INSERT ON other.* TO reader"], False),
		):
			client.query.return_value = FakeResult(["grant"], [(g,) for g in grants])
			with self.subTest(grants=grants):
				self.assertIs(kind.account_can_write(client, self.settings()), want)

	def test_names_are_quoted_and_its_types_become_plain_values(self):
		import datetime
		from decimal import Decimal
		from zoneinfo import ZoneInfo

		kind = sources.kind("ClickHouse")
		self.assertEqual(kind.quote("page_views"), '"page_views"')
		client = MagicMock()
		modules, _module = self.fake_module(client)
		with (
			modules,
			patch.object(
				datasets,
				"source_settings",
				return_value=frappe._dict(self.settings() | {"name": "x", "enabled": 1}),
			),
		):
			with (
				patch.object(datasets, "source_type", return_value="ClickHouse"),
				patch.object(datasets, "kept_secret_for", return_value=None),
			):
				self.assertEqual(
					datasets.table_query("x", "events.page_views", ["day", "views"], "Probe"),
					'select "day", "views" from "events"."page_views"',
				)
				client.query.return_value = FakeResult(
					["big", "money", "at", "tags", "attrs", "maybe"],
					[
						(
							2**64 - 1,
							Decimal("12345678901234567890.123456"),
							datetime.datetime(2026, 12, 8, 6, 30, tzinfo=ZoneInfo("UTC")),
							["a", "b"],
							{"k": "v"},
							None,
						)
					],
				)
				names, rows = datasets.read_rows("select 1", 10, "Probe", "x")
		self.assertEqual(names, ["big", "money", "at", "tags", "attrs", "maybe"])
		big, money, at, tags, attrs, maybe = rows[0]
		self.assertEqual(big, str(2**64 - 1))
		self.assertEqual(money, Decimal("12345678901234567890.123456"))
		self.assertIsNone(at.tzinfo)
		self.assertEqual((tags, attrs, maybe), ('["a", "b"]', '{"k": "v"}', None))


class TestClickHouseServer(DataSourceTestCase):
	"""Against a real ClickHouse: skipped without `ANALYTICS_CLICKHOUSE_URL`."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		url = os.environ.get("ANALYTICS_CLICKHOUSE_URL")
		if not url:
			raise SkipTest("no ClickHouse server in ANALYTICS_CLICKHOUSE_URL")
		if sources.kind("ClickHouse").missing():
			raise SkipTest("the clickhouse extra is not installed")
		import clickhouse_connect

		u = urlparse(url)
		cls.settings = {
			"database_type": "ClickHouse",
			"host": u.hostname,
			"port": u.port or 8123,
			"database_name": u.path.strip("/") or "default",
			"username": unquote(u.username or "default"),
			"password": unquote(u.password or ""),
			"ssl_mode": "Off",
		}
		cls.client = clickhouse_connect.get_client(
			host=u.hostname,
			port=u.port or 8123,
			username=cls.settings["username"],
			password=cls.settings["password"],
			database=cls.settings["database_name"],
		)
		cls.client.command("drop table if exists t226_orders")
		cls.client.command(
			"""create table t226_orders (id UInt64, customer LowCardinality(String),
			amount Decimal(18, 2), posted Date, at DateTime64(3, 'UTC'), status Nullable(String),
			tags Array(String)) engine = MergeTree order by id"""
		)
		cls.client.command(
			"""insert into t226_orders select number, concat('C', toString(number % 7)),
			toDecimal64((number % 97) * 10.5, 2), toDate('2026-01-01') + number % 300,
			toDateTime64('2026-01-01 00:00:00', 3, 'UTC') + number, ['Paid', 'Unpaid', 'Return'][1 + number % 3],
			['a'] from numbers(1, 5000)"""
		)

	@classmethod
	def tearDownClass(cls):
		if getattr(cls, "client", None):
			cls.client.command("drop table if exists t226_orders")
		super().tearDownClass()

	def test_a_dataset_on_it_equals_plain_sql_and_writes_are_refused(self):
		source = make_source(f"{PREFIX} ClickHouse", self.settings)
		answer = source.test_connection()
		self.assertTrue(answer["ok"], answer)
		self.assertIn("t226_orders", source.get_tables())
		self.assertEqual(
			{c["name"]: c["fieldtype"] for c in source.get_columns("t226_orders")}["amount"], "Float"
		)
		want = {
			s: round(float(a), 2)
			for s, a in self.client.query(
				"select status, sum(amount) from t226_orders group by status"
			).result_rows
		}
		make_dataset(
			f"{PREFIX} CH SQL", source.name, query="select id, amount, status, tags from t226_orders"
		)
		self.assertEqual(sum_by_status(f"{PREFIX} CH SQL"), want)
		self.setUp()
		table = make_dataset(f"{PREFIX} CH Table", source.name, kind="Table", table="t226_orders")
		self.assertEqual(sum_by_status(table.name), want)
		with self.refused():
			datasets.read_rows("select * from t226_orders; drop table t226_orders", 1, "Probe", source.name)
		with self.refused(datasets.DatasetTooSlow):
			datasets.read_rows(
				"select count() as n from numbers(100000000000) where sleepEachRow(0) = 0",
				1,
				"Probe",
				source.name,
				timeout=1,
			)
		# readonly=1 stops a write in ClickHouse itself, whatever the account may do
		kind = sources.kind("ClickHouse")
		client = datasets.source_connection(source.name, "Probe")
		with self.assertRaises(sources.ReadWrites):
			kind.read(client, "insert into t226_orders (id) values (0)", 15)
		self.assertEqual(self.client.query("select count() from t226_orders").result_rows[0][0], 5000)
		self.assertIs(answer["can_write"], True)

	def test_a_refused_login_and_a_missing_database_say_so(self):
		from frappe.analytics.doctype.data_source.data_source import test

		for change, words in (
			({"username": "t226_nobody", "password": "wrong"}, "refused the login of"),
			({"database_name": "t226_none"}, "has no database"),
		):
			with self.subTest(change=change):
				settings = frappe._dict({**self.settings, "name": None, "title": "Probe"} | change)
				answer = test(settings, settings.password or None)
				self.assertFalse(answer["ok"])
				self.assertIn(words, answer["message"])

	def test_an_account_that_may_only_select_is_said_to_only_read(self):
		self.client.command("drop user if exists t226_reader")
		self.client.command("create user t226_reader identified with no_password")
		self.client.command(f"grant select on {self.settings['database_name']}.t226_orders to t226_reader")
		try:
			source = make_source(
				f"{PREFIX} ClickHouse Reader", {**self.settings, "username": "t226_reader", "password": ""}
			)
			answer = source.test_connection()
			self.assertTrue(answer["ok"], answer)
			self.assertIs(answer["can_write"], False)
		finally:
			self.client.command("drop user if exists t226_reader")
