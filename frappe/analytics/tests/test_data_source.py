# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Data Source: another MariaDB or Postgres database a Dataset reads, live, through the path a
Dataset on the site's own database takes.

The far databases come from `FRAPPE_TEST_DATA_SOURCES`, a JSON object
`{"MariaDB": {"read": {...}, "write": {...}}, "Postgres": {...}}` whose entries hold a Data Source's
fields (database_type, host, port, database_name, username, password, schema) for an account that
can only read and one that can write, each database holding the table `orders` (100,000 rows) and
`kinds` (one row of awkward types). A kind it does not name is skipped."""

import json
import os
import socket
import threading
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import frappe
from frappe.analytics import datasets
from frappe.analytics.engine import run
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests.test_dataset import OTHER, READER, ROLE, make_users
from frappe.tests import IntegrationTestCase

SOURCES = json.loads(os.environ.get("FRAPPE_TEST_DATA_SOURCES") or "{}")
PREFIX = "T184"


def source_doc(title: str, settings: dict, **fields) -> dict:
	# a far table a test changes is read anew: nothing kept across reads unless a test asks (247)
	return {
		"doctype": "Data Source",
		"title": title,
		"enabled": 1,
		"keep_results": "Not kept",
		**settings,
		**fields,
	}


def make_source(title: str, settings: dict, **fields):
	frappe.delete_doc("Data Source", title, force=True, ignore_missing=True)
	return frappe.get_doc(source_doc(title, settings, **fields)).insert()


def make_dataset(name: str, source: str, roles=(ROLE,), **fields):
	frappe.delete_doc("Dataset", name, force=True, ignore_missing=True)
	return frappe.get_doc(
		{
			"doctype": "Dataset",
			"dataset_name": name,
			"data_source": source,
			"roles": [{"role": r} for r in roles],
			**fields,
		}
	).insert()


def delete_test_docs():
	for doctype in ("Dataset", "Data Source"):
		for name in frappe.get_all(doctype, filters={"name": ["like", f"{PREFIX}%"]}, pluck="name"):
			frappe.delete_doc(doctype, name, force=True)


def direct(settings: dict, sql: str) -> list:
	"""The same SQL run on the far database with its own driver, outside the framework."""
	if settings["database_type"] == "Postgres":
		import psycopg

		with psycopg.connect(
			host=settings["host"],
			port=settings["port"],
			user=settings["username"],
			password=settings["password"],
			dbname=settings["database_name"],
		) as conn:
			return [tuple(r) for r in conn.execute(sql).fetchall()]
	import MySQLdb

	conn = MySQLdb.connect(
		host=settings["host"],
		port=settings["port"],
		user=settings["username"],
		password=settings["password"],
		database=settings["database_name"],
	)
	try:
		cursor = conn.cursor()
		cursor.execute(sql)
		return [tuple(r) for r in cursor.fetchall()]
	finally:
		conn.close()


@contextmanager
def silent_listener():
	"""A port that takes a connection and never says a word, as a host that hangs does."""
	server = socket.socket()
	server.bind(("127.0.0.1", 0))
	server.listen(8)
	held = []
	stop = threading.Event()

	def hold():
		server.settimeout(0.2)
		while not stop.is_set():
			try:
				held.append(server.accept()[0])
			except OSError:
				continue

	thread = threading.Thread(target=hold, daemon=True)
	thread.start()
	try:
		yield server.getsockname()[1]
	finally:
		stop.set()
		thread.join()
		for s in held:
			s.close()
		server.close()


def free_port() -> int:
	with socket.socket() as s:
		s.bind(("127.0.0.1", 0))
		return s.getsockname()[1]


class DataSourceTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_users()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		cls.enterClassContext(patch.dict(frappe.local.conf, {"data_source_allowed_hosts": ["127.0.0.1"]}))
		frappe.set_user("Administrator")
		delete_test_docs()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		delete_test_docs()
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		for key in (
			"analytics_dataset_read",
			"analytics_dataset_sources",
			"analytics_sources_down",
			"analytics_dataset_reads",
		):
			setattr(frappe.local, key, None)

	def tearDown(self):
		frappe.set_user("Administrator")

	def as_user(self, user):
		frappe.set_user(user)
		self.setUp()

	def refused(self, exc=frappe.ValidationError):
		test = self

		class Refused:
			def __enter__(self):
				self.caught = test.assertRaises(exc)
				return self.caught.__enter__()

			def __exit__(self, *a):
				out = self.caught.__exit__(*a)
				frappe.clear_last_message()
				return out

		return Refused()


FAKE = {
	"database_type": "MariaDB",
	"host": "127.0.0.1",
	"port": 1,
	"database_name": "far",
	"username": "reader",
	"password": "Never-Shown-184!",
}


class TestDataSourceRules(DataSourceTestCase):
	"""What holds without a far database: the guard on save, the permissions, the secret."""

	def test_a_private_address_is_refused_unless_the_site_config_lists_it(self):
		with patch.dict(frappe.local.conf, {"data_source_allowed_hosts": []}):
			for host in ("127.0.0.1", "localhost", "10.1.2.3", "192.168.0.5", "169.254.169.254", "::1"):
				with self.refused() as caught:
					make_source(f"{PREFIX} Private", {**FAKE, "host": host})
				self.assertIn("data_source_allowed_hosts", str(caught.exception))
				self.assertIn("private network", str(caught.exception))
			with self.refused() as caught:
				make_source(f"{PREFIX} Nowhere", {**FAKE, "host": "nowhere.invalid"})
			self.assertIn("was not found", str(caught.exception))
			# a global address passes on save; whether it answers is for the test and the read
			make_source(f"{PREFIX} Global", {**FAKE, "host": "93.184.216.34"})
			# turned off, it is not checked
			make_source(f"{PREFIX} Off", {**FAKE, "host": "10.1.2.3"}, enabled=0)
		# listed by its address, or by its name
		with patch.dict(frappe.local.conf, {"data_source_allowed_hosts": ["127.0.0.1"]}):
			make_source(f"{PREFIX} Listed", {**FAKE, "host": "localhost"})
		with patch.dict(frappe.local.conf, {"data_source_allowed_hosts": ["db.internal", "localhost"]}):
			make_source(f"{PREFIX} Named", {**FAKE, "host": "localhost"})
		self.assertEqual(frappe.db.get_value("Data Source", f"{PREFIX} Named", "port"), 1)

	def test_a_read_is_refused_at_a_private_address_too(self):
		make_source(f"{PREFIX} Read Guard", FAKE)
		with patch.dict(frappe.local.conf, {"data_source_allowed_hosts": []}), self.refused() as caught:
			datasets.read_rows("select 1 as one", 10, "Probe", f"{PREFIX} Read Guard")
		self.assertIn("private network", str(caught.exception))

	def test_only_a_system_manager_reads_or_writes_one(self):
		make_source(f"{PREFIX} Perm", FAKE)
		for user in (READER, OTHER):
			self.as_user(user)
			self.assertFalse(frappe.has_permission("Data Source", "read", f"{PREFIX} Perm"))
			with self.refused(frappe.PermissionError):
				frappe.get_list("Data Source")
			with self.refused(frappe.PermissionError):
				frappe.get_doc(source_doc(f"{PREFIX} Theirs", FAKE)).insert()
			with self.refused(frappe.PermissionError):
				frappe.get_doc("Data Source", f"{PREFIX} Perm").get_tables()
			with self.refused(frappe.PermissionError):
				frappe.get_doc("Data Source", f"{PREFIX} Perm").test_connection()

	def test_its_password_is_never_read_back(self):
		secret = FAKE["password"]
		doc = make_source(f"{PREFIX} Secret", FAKE)
		doc.port = 2
		doc.password = secret + "2"
		doc.save(ignore_version=False)
		secret += "2"
		self.assertNotIn(secret, frappe.as_json(frappe.get_doc("Data Source", doc.name).as_dict()))
		with self.refused(frappe.PermissionError):
			frappe.client.get_password("Data Source", doc.name, "password")
		with self.refused(frappe.PermissionError):
			frappe.get_doc("Data Source", doc.name).get_password()
		versions = frappe.get_all(
			"Version", filters={"ref_doctype": "Data Source", "docname": doc.name}, pluck="data"
		)
		self.assertTrue(versions)
		self.assertFalse([v for v in versions if secret in v])
		# a read that fails says why, without the secret
		self.setUp()
		with self.refused() as caught:
			datasets.read_rows("select 1 as one", 10, "Probe", doc.name)
		self.assertIn("nothing answers at", str(caught.exception))
		self.assertNotIn(secret, str(caught.exception))
		self.assertNotIn(secret, frappe.as_json(frappe.local.message_log))
		self.assertNotIn(secret, frappe.db.get_value("Data Source", doc.name, "password") or "")
		# kept encrypted, for its connect
		self.assertEqual(datasets.source_secret(doc.name), secret)

	def test_a_source_that_is_off_or_down_says_so_plainly_and_neutrally_to_a_reader(self):
		make_source(f"{PREFIX} Down", {**FAKE, "port": free_port()})
		make_source(f"{PREFIX} Turned Off", FAKE, enabled=0)
		for name, words in ((f"{PREFIX} Down", "nothing answers at"), (f"{PREFIX} Turned Off", "turned off")):
			self.setUp()
			with self.refused(datasets.SourceError) as caught:
				datasets.read_rows("select 1 as one", 10, "Dataset X", name)
			self.assertIn(words, str(caught.exception))
			self.assertIn(name, str(caught.exception))
			self.as_user(READER)
			with self.refused(datasets.SourceError) as caught:
				datasets.read_rows("select 1 as one", 10, "Dataset X", name)
			said = str(caught.exception)
			self.assertEqual(said, "Dataset X could not be read just now. A System Manager can see why.")
			self.as_user("Administrator")

	def test_a_source_that_hangs_fails_after_the_connect_timeout_once_a_request(self):
		with silent_listener() as port, patch.object(datasets, "CONNECT_TIMEOUT", 1):
			make_source(f"{PREFIX} Hangs", {**FAKE, "port": port})
			with self.refused(datasets.SourceError) as caught:
				datasets.read_rows("select 1 as one", 10, "Dataset X", f"{PREFIX} Hangs")
			self.assertIn("did not answer within 1 seconds", str(caught.exception))
			# the rest of the request does not wait for it again
			with patch.object(datasets, "connect") as connect, self.refused(datasets.SourceError):
				datasets.read_rows("select 1 as one", 10, "Dataset Y", f"{PREFIX} Hangs")
			connect.assert_not_called()

	def test_a_source_a_dataset_reads_is_not_deleted(self):
		make_source(f"{PREFIX} Used", {**FAKE, "port": free_port()}, enabled=1)
		frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": f"{PREFIX} Uses It",
				"query": "select 1 as one",
				"columns": [{"fieldname": "one", "fieldtype": "Int"}],
			}
		).insert()
		frappe.db.set_value("Dataset", f"{PREFIX} Uses It", "data_source", f"{PREFIX} Used")
		with self.refused(frappe.LinkExistsError) as caught:
			frappe.delete_doc("Data Source", f"{PREFIX} Used")
		self.assertIn(f"Dataset {PREFIX} Uses It", str(caught.exception))


class TestDataSourceScreens(DataSourceTestCase):
	"""What the Data Source pages ask of the server (ticket 186)."""

	def test_the_page_never_gets_the_password_and_keeps_it_unless_replaced(self):
		secret = FAKE["password"]
		fields = {k: v for k, v in FAKE.items() if k != "password"}
		out = page_api.save_data_source({"title": f"{PREFIX} Page", **fields}, password=secret)
		self.assertTrue(out["password_kept"])
		self.assertNotIn(secret, frappe.as_json(out))
		self.assertNotIn("password", out)
		# saved again without one: the kept one stays
		out = page_api.save_data_source({**fields, "port": 2, "modified": out["modified"]}, name=out["name"])
		self.assertEqual(out["port"], 2)
		self.assertEqual(datasets.source_secret(out["name"]), secret)
		page_api.save_data_source(
			{**fields, "modified": out["modified"]}, password=secret + "2", name=out["name"]
		)
		self.assertEqual(datasets.source_secret(out["name"]), secret + "2")
		# a page that read it before another save is told so
		with self.refused(frappe.TimestampMismatchError):
			page_api.save_data_source({**fields, "port": 3, "modified": out["modified"]}, name=out["name"])

	def test_a_kept_password_goes_only_to_the_host_it_was_kept_for(self):
		saved = make_source(f"{PREFIX} Kept", {**FAKE, "port": free_port()})
		fields = {k: v for k, v in FAKE.items() if k != "password"}
		sent = []

		def get_db(**kwargs):
			sent.append(kwargs.get("password"))
			db = MagicMock()
			db.connect.side_effect = ConnectionRefusedError()
			return db

		with patch("frappe.database.get_db", side_effect=get_db):
			# tested at another host with no password typed: the kept one is not sent there
			answer = page_api.test_data_source({**fields, "host": "localhost"}, name=saved.name)
			self.assertFalse(answer["ok"])
			self.assertIn("type the password", answer["message"])
			self.assertNotIn(FAKE["password"], sent)
			# with one typed, that one goes
			page_api.test_data_source({**fields, "host": "localhost"}, password="typed", name=saved.name)
			self.assertEqual(sent, ["typed"])
		# saved at another host with no password typed: refused, so no later read sends it there
		modified = str(saved.modified)
		with self.refused() as caught:
			page_api.save_data_source({**fields, "host": "localhost", "modified": modified}, name=saved.name)
		self.assertIn("type the password", str(caught.exception))
		self.assertEqual(frappe.db.get_value("Data Source", saved.name, "host"), FAKE["host"])
		# typed with it: saved
		out = page_api.save_data_source(
			{**fields, "host": "localhost", "modified": modified}, password="new one", name=saved.name
		)
		self.assertEqual(out["host"], "localhost")
		self.assertEqual(datasets.source_secret(saved.name), "new one")

	def test_only_a_system_manager_uses_the_page_api(self):
		make_source(f"{PREFIX} Theirs", FAKE)
		self.as_user(READER)
		for call in (
			lambda: page_api.get_data_sources(),
			lambda: page_api.get_data_source(f"{PREFIX} Theirs"),
			lambda: page_api.save_data_source({"title": f"{PREFIX} Mine", **FAKE}),
			lambda: page_api.test_data_source(FAKE, name=f"{PREFIX} Theirs"),
		):
			with self.refused(frappe.PermissionError):
				call()

	def test_a_source_is_tested_as_typed_and_only_its_saved_settings_keep_the_answer(self):
		saved = make_source(f"{PREFIX} Typed", {**FAKE, "port": free_port()})
		fields = {k: v for k, v in FAKE.items() if k != "password"}
		# as typed, unsaved: nothing answers at a closed port
		answer = page_api.test_data_source({**fields, "port": free_port()}, password="typed")
		self.assertFalse(answer["ok"])
		self.assertTrue(answer["title"].startswith("Nothing answers at"), answer)
		self.assertIn("firewall", answer["detail"])
		self.assertIn("The database said", answer["detail"])
		# a change on the page is tested, and not kept as the saved one's last test
		page_api.test_data_source({**fields, "port": free_port()}, name=saved.name)
		self.assertIsNone(frappe.db.get_value("Data Source", saved.name, "last_checked"))
		# its saved settings: kept
		answer = page_api.test_data_source(
			{**fields, "port": saved.port, "enabled": 1, "ssl_mode": "Off", "schema": None}, name=saved.name
		)
		self.assertFalse(answer["ok"])
		self.assertTrue(frappe.db.get_value("Data Source", saved.name, "last_checked"))
		self.assertIn("nothing answers at", frappe.db.get_value("Data Source", saved.name, "last_error"))
		# a private address names the site config's key
		with patch.dict(frappe.local.conf, {"data_source_allowed_hosts": []}):
			answer = page_api.test_data_source({**fields, "host": "10.1.2.3"}, password="typed")
		self.assertIn("private network", answer["title"])
		self.assertNotIn("data_source_allowed_hosts", answer["title"])
		self.assertIn("data_source_allowed_hosts", answer["detail"])
		# saved from the page, whose port is text: refused for its address, not for the port
		with patch.dict(frappe.local.conf, {"data_source_allowed_hosts": []}), self.refused() as caught:
			page_api.save_data_source(
				{"title": f"{PREFIX} Private", **fields, "host": "10.1.2.3", "port": "3306"}
			)
		self.assertIn("private network", str(caught.exception))

	def test_a_failed_read_says_its_kind_and_links_the_source_for_a_system_manager_only(self):
		make_source(f"{PREFIX} Gone", {**FAKE, "port": free_port()})
		make_source(f"{PREFIX} Off", FAKE, enabled=0)
		for name, kind in (
			(f"{PREFIX} Gone", datasets.SourceUnreachable),
			(f"{PREFIX} Off", datasets.SourceOff),
		):
			self.setUp()
			with self.refused(kind) as caught:
				datasets.read_rows("select 1 as one", 10, "Dataset X", name)
			self.assertIn(f'href="{datasets.source_href(name)}"', str(caught.exception))
			self.as_user(READER)
			with self.refused(kind) as caught:
				datasets.read_rows("select 1 as one", 10, "Dataset X", name)
			self.assertNotIn("href", str(caught.exception))
			self.as_user("Administrator")

	def test_a_rename_moves_the_datasets_that_read_it(self):
		make_source(f"{PREFIX} Old Name", FAKE)
		frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": f"{PREFIX} On It",
				"query": "select 1 as one",
				"columns": [{"fieldname": "one", "fieldtype": "Int"}],
			}
		).insert()
		frappe.db.set_value("Dataset", f"{PREFIX} On It", "data_source", f"{PREFIX} Old Name")
		frappe.get_cached_doc("Dataset", f"{PREFIX} On It")
		frappe.model.rename_doc.update_document_title(
			doctype="Data Source",
			docname=f"{PREFIX} Old Name",
			name=f"{PREFIX} New Name",
			title=f"{PREFIX} New Name",
		)
		self.assertEqual(
			frappe.get_cached_doc("Dataset", f"{PREFIX} On It").data_source, f"{PREFIX} New Name"
		)
		self.assertEqual(
			frappe.db.get_value("Data Source", f"{PREFIX} New Name", "title"), f"{PREFIX} New Name"
		)
		self.assertEqual(page_api.get_data_source(f"{PREFIX} New Name")["datasets"], [f"{PREFIX} On It"])

	def test_its_sidebar_row_and_its_doctype_are_for_a_system_manager_alone(self):
		from frappe.analytics import hide_system_manager_rows

		def rows():
			boot = frappe._dict(
				module_sidebars={
					"Insights": {"items": [{"url": "/desk/insights/data-sources"}, {"url": "/x"}]}
				}
			)
			hide_system_manager_rows(boot)
			return [i["url"] for i in boot.module_sidebars["Insights"]["items"]]

		self.assertEqual(rows(), ["/desk/insights/data-sources", "/x"])
		self.assertNotIn("Data Source", [d["name"] for d in page_api.get_sources()["doctypes"]])
		self.as_user(READER)
		self.assertEqual(rows(), ["/x"])


class SourceKind:
	"""The tests of one kind of far database, mixed into a test case."""

	KIND = None

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if cls.KIND not in SOURCES:
			raise __import__("unittest").SkipTest(f"no {cls.KIND} source in FRAPPE_TEST_DATA_SOURCES")
		cls.read = SOURCES[cls.KIND]["read"]
		cls.write = SOURCES[cls.KIND]["write"]
		cls.source = f"{PREFIX} {cls.KIND}"
		make_source(cls.source, cls.read)
		frappe.db.commit()

	def name(self, what):
		return f"{PREFIX} {self.KIND} {what}"

	def sum_by_status(self, dataset):
		result = run(
			{
				"version": 2,
				"metrics": [{"label": "Amount", "dataset": dataset, "aggregate": "sum", "field": "amount"}],
				"group_by": ["status"],
			}
		)
		return {r[0]: round(r[-1], 2) for r in result["rows"]}

	def test_the_connection_test_says_whether_its_account_can_write(self):
		answer = frappe.get_doc("Data Source", self.source).test_connection()
		self.assertTrue(answer["ok"], answer)
		self.assertTrue(answer["title"].startswith("Connected"), answer)
		self.assertIs(answer["can_write"], False)
		self.assertEqual(frappe.db.get_value("Data Source", self.source, "account_can_write"), 0)
		writer = make_source(self.name("Writer"), self.write)
		answer = writer.test_connection()
		self.assertIs(answer["can_write"], True)
		self.assertIn("can change data", answer["message"])
		self.assertEqual(frappe.db.get_value("Data Source", writer.name, "account_can_write"), 1)
		self.assertIsNone(frappe.db.get_value("Data Source", writer.name, "last_error"))

	def test_a_sql_dataset_grouped_equals_the_same_sql_run_directly(self):
		make_dataset(
			self.name("SQL"), self.source, query="select id, customer, amount, posted, status from orders"
		)
		got = self.sum_by_status(self.name("SQL"))
		want = {
			s: round(float(a), 2)
			for s, a in direct(self.read, "select status, sum(amount) from orders group by status")
		}
		self.assertEqual(got, want)
		self.assertEqual(
			sum(got.values()), round(float(direct(self.read, "select sum(amount) from orders")[0][0]), 2)
		)

	def test_a_sql_dataset_that_starts_with_with_reads(self):
		make_dataset(
			self.name("With"),
			self.source,
			query="with o as (select id, customer, amount, posted, status from orders)\n"
			"select id, customer, amount, posted, status from o",
		)
		want = {
			s: round(float(a), 2)
			for s, a in direct(self.read, "select status, sum(amount) from orders group by status")
		}
		self.assertEqual(self.sum_by_status(self.name("With")), want)

	def test_a_table_dataset_reads_its_declared_columns(self):
		dataset = make_dataset(self.name("Table"), self.source, kind="Table", table="orders")
		self.assertEqual(
			[c.fieldname for c in dataset.columns], ["id", "customer", "amount", "posted", "status"]
		)
		self.assertEqual([c.fieldtype for c in dataset.columns], ["Int", "Data", "Float", "Date", "Data"])
		self.assertIsNone(dataset.query)
		got = self.sum_by_status(dataset.name)
		want = {
			s: round(float(a), 2)
			for s, a in direct(self.read, "select status, sum(amount) from orders group by status")
		}
		self.assertEqual(got, want)
		# only the declared columns are read
		dataset.columns = [c for c in dataset.columns if c.fieldname in ("amount", "status")]
		dataset.save()
		self.setUp()
		self.assertEqual(self.sum_by_status(dataset.name), want)

	def test_the_dataset_roles_are_the_only_read_gate(self):
		make_dataset(
			self.name("Roles"), self.source, query="select status, amount from orders where id <= 300"
		)
		want = self.sum_by_status(self.name("Roles"))
		self.as_user(READER)
		self.assertFalse(frappe.has_permission("Data Source", "read", self.source))
		self.assertEqual(self.sum_by_status(self.name("Roles")), want)
		self.as_user(OTHER)
		with self.refused(frappe.PermissionError):
			self.sum_by_status(self.name("Roles"))
		# an empty list is System Manager only
		self.as_user("Administrator")
		make_dataset(
			self.name("No Roles"),
			self.source,
			roles=(),
			query="select status, amount from orders where id <= 300",
		)
		self.as_user(READER)
		with self.refused(frappe.PermissionError):
			self.sum_by_status(self.name("No Roles"))

	def test_its_reads_stop_at_the_cap_and_the_timeout(self):
		label = "Probe"
		with self.refused() as caught:
			_names, rows = datasets.read_rows(
				"select o.id from orders o cross join orders p where p.id <= 2", 100_001, label, self.source
			)
			datasets.refuse_past_cap(rows, label)
		self.assertRegex(str(caught.exception), r"more than 100\W?000 rows")
		with self.refused() as caught:
			_names, rows = datasets.read_rows(
				"with p as (select id from orders where id <= 2)\nselect o.id from orders o cross join p",
				100_001,
				label,
				self.source,
			)
			datasets.refuse_past_cap(rows, label)
		self.assertRegex(str(caught.exception), r"more than 100\W?000 rows")
		sleep = "select pg_sleep(3) as s" if self.KIND == "Postgres" else "select sleep(3) as s"
		for query in (sleep, f"with w as ({sleep}) select s from w"):
			with patch.object(datasets, "TIMEOUT", 1), self.refused() as caught:
				datasets.read_rows(query, 10, label, self.source)
			self.assertIn("ran longer than 1 seconds", str(caught.exception))

	def test_a_read_runs_in_a_read_only_transaction_even_for_an_account_that_can_write(self):
		writer = make_source(self.name("RO Writer"), self.write)
		db = datasets.source_connection(writer.name, "Probe")
		try:
			with self.refused(Exception), db.read_only():
				db.sql(
					"insert into orders (id, customer, amount, posted, status) values (0, 'x', 1, '2025-01-01', 'Open')"
				)
		finally:
			db.close()
		self.assertEqual(direct(self.read, "select count(*) from orders where id = 0")[0][0], 0)

	def test_a_with_query_that_writes_is_refused_even_for_an_account_that_can_write(self):
		writer = make_source(self.name("With Writer"), self.write)
		for query in (
			"with x as (select 1 as a) delete from orders where id = 1",
			"with d as (delete from orders where id = 1 returning id) select id from d",
			"with x as (select 1 as a) select a from x; delete from orders where id = 1",
		):
			with self.subTest(query), self.refused():
				datasets.read_rows(query, 10, "Probe", writer.name)
		self.assertEqual(direct(self.read, "select count(*) from orders where id = 1")[0][0], 1)

	def test_a_login_refused_a_missing_database_and_ssl_say_so(self):
		cases = [
			({"password": "wrong"}, "refused the login of"),
			({"database_name": "t184_missing"}, ("has no database", "refused the login of")),
		]
		if self.KIND == "Postgres":
			# the local server has no certificate
			cases.append(({"ssl_mode": "Required"}, "SSL connection failed"))
		for change, words in cases:
			self.setUp()
			name = self.name("Broken")
			make_source(name, {**self.read, **change})
			answer = frappe.get_doc("Data Source", name).test_connection()
			self.assertFalse(answer["ok"])
			self.assertTrue(
				any(w in answer["message"] for w in (words if isinstance(words, tuple) else (words,))), answer
			)
			self.assertNotIn(self.read["password"], answer["message"])
			self.assertEqual(
				frappe.db.get_value("Data Source", name, "last_error"), answer["message"].split(": ", 1)[1]
			)
			# the page marks the setting the failure points at
			said = next(
				w for w in (words if isinstance(words, tuple) else (words,)) if w in answer["message"]
			)
			self.assertEqual(
				page_api.get_data_source(name)["error_field"],
				{
					"refused the login of": "password",
					"has no database": "database_name",
					"SSL connection failed": "ssl_mode",
				}[said],
			)
		if self.KIND == "MariaDB":
			# the local server has a certificate: Required encrypts and connects
			make_source(self.name("TLS"), {**self.read, "ssl_mode": "Required"})
			db = datasets.source_connection(self.name("TLS"), "Probe")
			try:
				self.assertTrue(db.sql("show status like 'Ssl_cipher'")[0][1])
			finally:
				db.close()

	def test_a_name_that_resolves_to_a_private_address_after_the_check_is_refused(self):
		"""DNS rebinding: the name's first answer is global, the connection reaches a private address."""
		with (
			patch.dict(frappe.local.conf, {"data_source_allowed_hosts": []}),
			patch.object(datasets, "resolve", return_value=["93.184.216.34"]),
		):
			frappe.db.set_value("Data Source", self.source, "host", "127.0.0.1")
			with self.refused(datasets.SourceError) as caught:
				datasets.read_rows("select 1 as one", 10, "Probe", self.source)
		self.assertIn("<strong>127.0.0.1</strong> is an address of a private network", str(caught.exception))

	def test_its_tables_and_columns_are_listed_for_a_system_manager(self):
		source = frappe.get_doc("Data Source", self.source)
		self.assertEqual(source.get_tables(), ["kinds", "orders"])
		# with the database's estimate of their rows, for the table picker
		rows = {t["name"]: t["rows"] for t in source.get_tables_with_rows()}
		self.assertEqual(sorted(rows), ["kinds", "orders"])
		self.assertTrue(rows["orders"] is None or 50_000 < rows["orders"] < 200_000, rows)
		columns = source.get_columns("orders")
		self.assertEqual([c["name"] for c in columns], ["id", "customer", "amount", "posted", "status"])
		self.assertEqual([c["fieldtype"] for c in columns], ["Int", "Data", "Float", "Date", "Data"])

	def test_types_with_no_fieldtype_are_read_as_text_and_binary_is_refused(self):
		with self.refused() as caught:
			make_dataset(self.name("Kinds"), self.source, kind="Table", table="kinds")
		self.assertIn("column <strong>raw</strong> holds binary values", str(caught.exception))
		columns = "id, price, flag, doc, stamp, wall, mood, took" + (
			", tags, uid" if self.KIND == "Postgres" else ""
		)
		dataset = make_dataset(self.name("Kinds SQL"), self.source, query=f"select {columns} from kinds")
		types = {c.fieldname: c.fieldtype for c in dataset.columns}
		rows = page_api.get_rows(
			{"version": 2, "source": {"dataset": dataset.name}, "columns": list(types)}, limit=5
		)
		row = (
			dict(zip(types, rows["rows"][0], strict=True))
			if isinstance(rows["rows"][0], list)
			else rows["rows"][0]
		)
		self.assertEqual(types["price"], "Float")
		self.assertEqual(types["doc"], "Data")
		self.assertEqual(json.loads(row["doc"]), {"a": 1})
		self.assertEqual(row["mood"], "happy")
		self.assertIn(str(row["took"]), ("1:30:00", "01:30:00"))
		if self.KIND == "Postgres":
			self.assertEqual(types["flag"], "Check")
			self.assertEqual(json.loads(row["tags"]), ["x", "y"])
			self.assertEqual(row["uid"], "6f1c2a3e-9a51-4c5e-8d3f-1f2e3d4c5b6a")
			# a time with a zone, in the site's time zone, without it
			from zoneinfo import ZoneInfo

			from frappe.utils import get_datetime, get_system_timezone

			stamp = get_datetime("2026-06-01 12:00:00").replace(tzinfo=ZoneInfo("UTC"))
			want = stamp.astimezone(ZoneInfo(get_system_timezone())).replace(tzinfo=None)
			self.assertEqual(get_datetime(row["stamp"]), want)


class TestMariaDBSource(SourceKind, DataSourceTestCase):
	KIND = "MariaDB"


class TestPostgresSource(SourceKind, DataSourceTestCase):
	KIND = "Postgres"
