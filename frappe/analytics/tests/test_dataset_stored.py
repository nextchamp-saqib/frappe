# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Stored Dataset: a refresh writes its rows to a file, and every read takes them from it, with the
reader's role gate and User Permissions applied then; with no file for its definition it reads live;
a failed refresh keeps the rows before it. Invented rows in a plain table of their own, committed so
the Dataset's connection reads them, dropped after. No job runs: `frappe.enqueue` is patched and the
tests call the refresh."""

import datetime
import os
from unittest.mock import patch

import frappe
from frappe.analytics import datasets
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests.test_dataset import (
	NAME,
	ORDER_COLUMNS,
	READER,
	TABLE,
	dataset_doc,
	delete_datasets,
	drop_orders_table,
	make_orders_table,
	make_users,
	order_rows,
)
from frappe.tests import IntegrationTestCase

OTHER_NAME = "DS Stored Other"
RENAMED = "DS Stored Renamed"
SOURCE = "DS Stored Source"


def by_region() -> dict:
	spec = {
		"version": 2,
		"metrics": [{"key": "amount", "dataset": NAME, "aggregate": "sum", "field": "amount"}],
		"group_by": ["region", "currency"],
	}
	return frappe.analytics.run(spec)


def all_rows(name=NAME) -> list:
	rows = {
		"version": 2,
		"source": {"dataset": name},
		"columns": [c["fieldname"] for c in ORDER_COLUMNS],
		"order_by": [{"by": "order_date"}, {"by": "amount"}],
	}
	return page_api.get_rows(rows, limit=100)["rows"]


class TestStoredDataset(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_orders_table()
		make_users()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		delete_datasets()
		frappe.delete_doc("Data Source", SOURCE, force=True, ignore_missing=True)
		frappe.db.commit()
		drop_orders_table()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		self.enqueue = self.enterContext(patch("frappe.enqueue"))
		delete_datasets()
		frappe.db.commit()
		self.fresh()

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("User Permission", {"user": READER}, pluck="name"):
			frappe.delete_doc("User Permission", name, ignore_permissions=True)
		delete_datasets()
		frappe.db.commit()
		for name in (NAME, OTHER_NAME, RENAMED):
			datasets.remove_stored(name)
		frappe.clear_last_message()

	def fresh(self):
		# a request's reads are kept for its user: a new one reads again
		for key in ("analytics_dataset_read", "analytics_dataset_sources", "analytics_dataset_reads"):
			setattr(frappe.local, key, None)

	def as_user(self, user):
		frappe.set_user(user)
		self.fresh()

	def stored(self, name=NAME, **fields):
		doc = frappe.get_doc(dataset_doc(name, refresh="Stored", **fields)).insert()
		frappe.db.commit()
		return doc

	def doc(self, name=NAME):
		return frappe.get_doc("Dataset", name)

	def refresh(self, name=NAME):
		datasets.refresh(name)
		frappe.db.commit()
		self.fresh()

	def asked_refresh(self) -> list[str]:
		return [c.kwargs["name"] for c in self.enqueue.call_args_list]

	def test_a_refresh_then_a_read_equals_the_live_read(self):
		frappe.get_doc(dataset_doc()).insert()
		live, live_rows = by_region(), all_rows()
		self.assertEqual(live["dataset_reads"][0]["stored"], False)
		doc = self.doc()
		doc.refresh = "Stored"
		doc.save()
		frappe.db.commit()
		self.assertEqual(self.asked_refresh(), [NAME])
		self.refresh()
		path = datasets.stored_file(self.doc())
		self.assertTrue(path.startswith(os.path.abspath(frappe.get_site_path("private", "analytics"))))
		self.assertNotIn(os.sep + "files" + os.sep, path)
		with patch.object(datasets, "read_rows", side_effect=AssertionError("read live")):
			stored, stored_rows = by_region(), all_rows()
		self.assertEqual(stored["rows"], live["rows"])
		self.assertEqual(stored["columns"], live["columns"])
		self.assertEqual(stored_rows, live_rows)
		# its DuckDB opens that one file and no other, nor writes one
		import duckdb

		self.fresh()
		con = datasets.source("t196", NAME).con
		for sql in (
			"SELECT * FROM read_csv('/etc/hostname')",
			f"COPY (SELECT 1) TO '{datasets.stored_folder()}/x.parquet'",
		):
			with self.assertRaises(duckdb.PermissionException):
				con.execute(sql)
		doc = self.doc()
		self.assertEqual((doc.refreshed_rows, doc.last_error), (len(order_rows()), None))
		self.assertEqual(
			stored["dataset_reads"], [{"dataset": NAME, "stored": True, "as_of": doc.last_refreshed}]
		)

	def test_a_restricted_reader_sees_only_their_rows_of_the_stored_ones(self):
		self.stored()
		self.refresh()
		frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": "User", "for_value": "Administrator"}
		).insert(ignore_permissions=True)
		self.as_user(READER)
		with patch.object(datasets, "read_rows", side_effect=AssertionError("read live")):
			rows = all_rows()
		self.assertEqual({r["user_id"] for r in rows}, {"Administrator"})
		self.assertEqual(len(rows), sum(1 for r in order_rows() if r[6] == "Administrator"))
		# the same rows as live, for them
		frappe.set_user("Administrator")
		frappe.db.set_value("Dataset", NAME, "refresh", "Live")
		frappe.clear_document_cache("Dataset", NAME)
		self.as_user(READER)
		self.assertEqual(all_rows(), rows)

	def test_with_no_file_yet_it_reads_live_and_asks_for_a_refresh(self):
		self.stored()
		self.enqueue.reset_mock()
		result = by_region()
		self.assertEqual(result["dataset_reads"][0]["stored"], False)
		self.assertEqual(self.asked_refresh(), [NAME])
		self.assertEqual(self.enqueue.call_args.kwargs["queue"], "long")
		self.assertEqual(self.enqueue.call_args.kwargs["job_id"], datasets.refresh_job_id(NAME))

	def test_a_failed_refresh_keeps_the_rows_before_it_and_says_why(self):
		self.stored()
		self.refresh()
		before = self.doc()
		drop_orders_table()
		try:
			self.refresh()
		finally:
			make_orders_table()
		doc = self.doc()
		self.assertTrue(doc.last_error)
		self.assertEqual((doc.last_refreshed, doc.refreshed_rows), (before.last_refreshed, len(order_rows())))
		self.assertTrue(datasets.stored_file(doc))
		result = by_region()
		self.assertEqual(result["dataset_reads"][0]["as_of"], before.last_refreshed)
		read = datasets.reads_in_request()[0]
		self.assertEqual((read["stored"], read["refresh_failed"]), (True, doc.last_error))
		# a reader is not told why: a System Manager is
		self.as_user(READER)
		by_region()
		self.assertNotIn("refresh_failed", datasets.reads_in_request()[0])
		# and a reader asks for no refresh: the schedule retries it
		self.assertEqual(self.asked_refresh(), [NAME])

	def test_past_the_cap_the_refresh_fails_plainly(self):
		self.stored()
		with patch.object(datasets, "STORED_MAX_ROWS", 10):
			self.refresh()
		doc = self.doc()
		self.assertIn("more than 10 rows", doc.last_error)
		self.assertIsNone(datasets.stored_file(doc))
		self.assertEqual(datasets.STORED_MAX_ROWS, 1_000_000)
		self.assertEqual(datasets.MAX_ROWS, 100_000)

	def test_a_changed_query_is_not_served_the_old_file(self):
		self.stored()
		self.refresh()
		old = datasets.stored_file(self.doc())
		doc = self.doc()
		doc.query = doc.query + " where region = 'North'"
		doc.save()
		frappe.db.commit()
		self.assertIsNone(datasets.stored_file(doc))
		self.assertIsNone(doc.last_refreshed)
		self.fresh()
		self.assertEqual({r["region"] for r in all_rows()}, {"North"})
		self.refresh()
		self.assertEqual(datasets.stored_files(NAME), [datasets.stored_file(self.doc())])
		self.assertFalse(os.path.exists(old))
		self.assertEqual({r["region"] for r in all_rows()}, {"North"})

	def test_a_refresh_that_read_a_changed_definition_writes_and_says_nothing(self):
		self.stored()
		read = datasets.dataset_rows

		def changed_while_reading(doc, *args):
			out = read(doc, *args)
			frappe.db.set_value("Dataset", NAME, "query", doc.query + " where region = 'North'")
			return out

		with patch.object(datasets, "dataset_rows", side_effect=changed_while_reading):
			self.refresh()
		doc = self.doc()
		self.assertEqual((doc.last_refreshed, doc.last_error), (None, None))
		self.assertEqual(datasets.stored_files(NAME), [])
		# deleted while reading, likewise
		with patch.object(
			datasets, "dataset_rows", side_effect=lambda *a: (frappe.delete_doc("Dataset", NAME), read(*a))[1]
		):
			self.refresh()
		self.assertEqual(datasets.stored_files(NAME), [])

	def test_a_refresh_asked_while_one_runs_waits_behind_it(self):
		job = type("Job", (), {"get_status": lambda self, refresh=True: "started"})()
		with patch("frappe.utils.background_jobs.get_job", return_value=job):
			datasets.enqueue_refresh(NAME)
		self.assertEqual(self.enqueue.call_args.kwargs["job_id"], datasets.refresh_job_id(NAME) + "::after")
		with patch("frappe.utils.background_jobs.get_job", return_value=None):
			datasets.enqueue_refresh(NAME)
		self.assertEqual(self.enqueue.call_args.kwargs["job_id"], datasets.refresh_job_id(NAME))

	def test_delete_and_rename_take_the_file_along(self):
		self.stored()
		self.refresh()
		frappe.rename_doc("Dataset", NAME, RENAMED)
		frappe.db.commit()
		self.assertEqual(datasets.stored_files(NAME), [])
		self.assertTrue(datasets.stored_file(self.doc(RENAMED)))
		frappe.delete_doc("Dataset", RENAMED)
		frappe.db.commit()
		self.assertEqual(datasets.stored_files(RENAMED), [])
		# switched to Live, its file goes too
		self.stored(OTHER_NAME)
		self.refresh(OTHER_NAME)
		doc = self.doc(OTHER_NAME)
		doc.refresh = "Live"
		doc.save()
		frappe.db.commit()
		self.assertEqual(datasets.stored_files(OTHER_NAME), [])

	def test_a_dataset_on_a_data_source_reads_the_source_only_in_its_refresh(self):
		conf = {"data_source_allowed_hosts": ["127.0.0.1"]}
		with (
			patch.dict(frappe.local.conf, conf),
			patch.object(
				datasets, "source_connection", side_effect=lambda *a: datasets.own_connection()
			) as source,
		):
			frappe.delete_doc("Data Source", SOURCE, force=True, ignore_missing=True)
			frappe.get_doc(
				{
					"doctype": "Data Source",
					"title": SOURCE,
					"enabled": 1,
					"database_type": "MariaDB",
					"host": "127.0.0.1",
					"port": 1,
					"database_name": "far",
					"username": "reader",
					"password": "Never-Shown-196!",
				}
			).insert()
			self.stored(data_source=SOURCE)
			self.refresh()
			source.reset_mock()
			rows = all_rows()
		self.assertEqual(len(rows), len(order_rows()))
		source.assert_not_called()

	def test_the_public_result_says_when_its_rows_are_from(self):
		frappe.get_doc(dataset_doc()).insert()
		self.stored(OTHER_NAME)
		self.refresh(OTHER_NAME)
		before = frappe.utils.now_datetime()
		live = by_region()["dataset_reads"]
		self.assertEqual([(r["dataset"], r["stored"]) for r in live], [(NAME, False)])
		self.assertGreaterEqual(live[0]["as_of"], before - datetime.timedelta(seconds=1))
		# a later read in the same request says only its own Dataset
		spec = {
			"version": 2,
			"metrics": [{"key": "n", "dataset": OTHER_NAME, "aggregate": "count"}],
		}
		other = frappe.analytics.run(spec)["dataset_reads"]
		self.assertEqual(
			other, [{"dataset": OTHER_NAME, "stored": True, "as_of": self.doc(OTHER_NAME).last_refreshed}]
		)

	def test_the_schedule_asks_for_the_refreshes_that_are_due(self):
		self.assertIn("frappe.analytics.datasets.refresh_due", frappe.get_hooks("scheduler_events")["hourly"])
		now = frappe.utils.now_datetime()
		self.stored(NAME, refresh_every="Hourly")
		self.stored(OTHER_NAME, refresh_every="Daily")
		self.stored(RENAMED, refresh_every="Weekly")
		frappe.get_doc(dataset_doc("DS Stored Live")).insert()
		for name in (NAME, OTHER_NAME):
			self.refresh(name)
		frappe.db.set_value("Dataset", NAME, "last_refreshed", now - datetime.timedelta(minutes=55))
		frappe.db.set_value("Dataset", OTHER_NAME, "last_refreshed", now - datetime.timedelta(hours=3))
		self.enqueue.reset_mock()
		datasets.refresh_due()
		# hourly and 55 minutes old: due; daily and 3 hours old: not; weekly with no file: due
		self.assertEqual(sorted(self.asked_refresh()), sorted([NAME, RENAMED]))

	def test_a_shipped_file_says_how_it_refreshes_not_when(self):
		self.stored()
		self.refresh()
		out = self.doc().as_dict()
		self.doc().run_method("before_export", out)
		self.assertEqual((out["refresh"], out["refresh_every"]), ("Stored", "Daily"))
		for key in ("last_refreshed", "refreshed_rows", "refresh_seconds", "last_error"):
			self.assertNotIn(key, out)

	def test_a_save_keeps_what_the_refresh_stored(self):
		self.stored()
		stale = self.doc()  # read before the refresh, saved after it
		self.refresh()
		stale.description = "Orders, stored"
		stale.save()
		doc = self.doc()
		self.assertEqual(doc.refreshed_rows, len(order_rows()))
		self.assertIsNotNone(doc.last_refreshed)

	def test_only_a_system_manager_refreshes_now(self):
		self.stored()
		self.enqueue.reset_mock()
		self.as_user(READER)
		with self.assertRaises(frappe.PermissionError):
			page_api.refresh_dataset(NAME)
		self.assertNotIn("stored", page_api.get_dataset(NAME))
		self.as_user("Administrator")
		with patch.object(datasets, "refreshing", return_value=True):
			state = page_api.refresh_dataset(NAME)
		self.assertEqual(self.asked_refresh(), [NAME])
		self.assertEqual((state["refresh"], state["refreshing"], state["size"]), ("Stored", True, None))
		frappe.get_doc(dataset_doc(OTHER_NAME)).insert()
		with self.assertRaises(frappe.ValidationError):
			page_api.refresh_dataset(OTHER_NAME)
