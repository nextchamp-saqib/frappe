# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A desk user with no other role may save a result as a Live Dataset (ticket 225), and nothing
more: no SQL, Table, File, Stored or inputs Dataset, through any door, the Desk form, the REST API
(v1 and v2), `frappe.client`, a rename, or a change to their own result after it is saved. Each is
refused in `validate` (`datasets.only_writers`), not by a screen (ticket 227). Requests go through
the site's own WSGI app, as the user's session."""

import json
from unittest.mock import patch

import frappe
from frappe.analytics.tests.test_dataset import OTHER, delete_datasets, make_users
from frappe.analytics.tests.test_dataset_links import column, dataset
from frappe.tests.test_api import FrappeAPITestCase
from frappe.utils import get_test_client

PREFIX = "DD "
SOURCE, MINE, THEIRS = "DD Source", "DD Mine", "DD Theirs"
SPEC = {
	"version": 2,
	"metrics": [{"key": "n", "dataset": SOURCE, "aggregate": "count"}],
	"group_by": ["region"],
}
SQL = "select name, email from tabUser"
# a Dataset of each kind but a Live result, as a desk user would send it
KINDS = {
	"SQL": {"kind": "SQL", "query": SQL},
	"Table": {"kind": "Table", "table": "tabUser"},
	"File": {"kind": "File", "file": "/private/files/dd-227.csv"},
	"Query over inputs": {
		"kind": "Query",
		"query": "select * from source",
		"inputs": [{"dataset": SOURCE, "alias": "source"}],
	},
	"Stored result": {"spec": json.dumps(SPEC), "refresh": "Stored"},
}


class TestDatasetDoors(FrappeAPITestCase):
	# each request names its session in its own Cookie header, not a jar's
	TEST_CLIENT = get_test_client(use_cookies=False)

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_users()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))

	def setUp(self):
		frappe.set_user("Administrator")
		delete_datasets(PREFIX)
		self.enqueue = self.enterContext(patch("frappe.enqueue"))
		dataset(
			SOURCE,
			["name", "region"],
			[("A", "North"), ("B", "South")],
			[column("name"), column("region")],
			roles=("Desk User",),
		)
		dataset(THEIRS, ["name"], [("A",)], [column("name")])
		frappe.set_user(OTHER)
		frappe.get_doc({"doctype": "Dataset", "dataset_name": MINE, "spec": json.dumps(SPEC)}).insert()
		frappe.set_user("Administrator")
		frappe.db.commit()

	def tearDown(self):
		frappe.set_user("Administrator")
		delete_datasets(PREFIX)
		frappe.db.commit()

	@property
	def other_sid(self) -> str:
		from frappe.auth import CookieManager, LoginManager
		from frappe.utils import set_request

		with patch.object(frappe.local, "request", None, create=True):
			set_request(path="/")
			frappe.local.cookie_manager = CookieManager()
			frappe.local.login_manager = LoginManager()
			frappe.local.login_manager.login_as(OTHER)
			sid = frappe.session.sid
		frappe.set_user("Administrator")
		frappe.db.commit()
		return sid

	def as_other(self, verb, path, data=None):
		return getattr(self, verb)(path, data or {}, headers={"Cookie": f"sid={self.other_sid}"})

	def saved(self, name) -> dict | None:
		frappe.db.rollback()
		return frappe.db.get_value(
			"Dataset", name, ["kind", "query", "table", "file", "spec", "refresh"], as_dict=True
		)

	def refused(self, response, what):
		self.assertIn(
			response.status_code, (403, 417), f"{what}: {response.status_code} {response.text[:300]}"
		)

	def test_the_requests_run_as_the_desk_user(self):
		for _ in range(3):
			response = self.as_other("get", self.method("frappe.auth.get_logged_user"))
			self.assertEqual(response.json["message"], OTHER)

	def test_a_desk_user_saves_a_live_result(self):
		self.assertEqual(
			frappe.db.get_value("Dataset", MINE, ["kind", "refresh", "owner"]), ("Query", "Live", OTHER)
		)

	def test_no_other_kind_through_any_door_that_makes_one(self):
		for kind, fields in KINDS.items():
			name = f"{PREFIX}{kind}"
			doc = {"doctype": "Dataset", "dataset_name": name, "columns": [column("name")], **fields}
			doors = {
				"Desk form": (
					"post",
					self.method("frappe.desk.form.save.savedocs"),
					{"doc": json.dumps(doc), "action": "Save"},
				),
				"REST v1": ("post", "/api/resource/Dataset", doc),
				"REST v2": ("post", "/api/v2/document/Dataset", doc),
				"frappe.client.insert": (
					"post",
					self.method("frappe.client.insert"),
					{"doc": json.dumps(doc)},
				),
				"frappe.client.insert_many": (
					"post",
					self.method("frappe.client.insert_many"),
					{"docs": json.dumps([doc])},
				),
			}
			for door, (verb, path, data) in doors.items():
				with self.subTest(kind=kind, door=door):
					self.refused(self.as_other(verb, path, data), f"{kind} by {door}")
					self.assertIsNone(self.saved(name))

	def test_their_own_result_is_not_turned_into_another_kind(self):
		for kind, fields in KINDS.items():
			change = {"spec": None, **fields} if "spec" not in fields else fields
			doc = {**frappe.get_doc("Dataset", MINE).as_dict(convert_dates_to_str=True), **change}
			doors = {
				"Desk form": (
					"post",
					self.method("frappe.desk.form.save.savedocs"),
					{"doc": json.dumps(doc, default=str), "action": "Save"},
				),
				"REST v1": ("put", f"/api/resource/Dataset/{MINE}", change),
				"REST v2": ("patch", f"/api/v2/document/Dataset/{MINE}", change),
				"frappe.client.save": (
					"post",
					self.method("frappe.client.save"),
					{"doc": json.dumps(doc, default=str)},
				),
				"frappe.client.set_value": (
					"post",
					self.method("frappe.client.set_value"),
					{"doctype": "Dataset", "name": MINE, "fieldname": json.dumps(change)},
				),
			}
			for door, (verb, path, data) in doors.items():
				with self.subTest(kind=kind, door=door):
					self.refused(self.as_other(verb, path, data), f"{kind} by {door}")
					now = self.saved(MINE)
					self.assertEqual(
						(now.kind, now.refresh, now.query, now.table, now.file),
						("Query", "Live", None, None, None),
					)
					self.assertTrue(now.spec)

	def test_a_result_saved_with_sql_beside_its_steps_keeps_no_sql(self):
		"""Its steps are what it reads: SQL, a table or a file sent along is not kept for a later
		writer to run."""
		doc = {
			"doctype": "Dataset",
			"dataset_name": f"{PREFIX}Beside",
			"spec": json.dumps(SPEC),
			"query": SQL,
			"table": "tabUser",
			"file": "/private/files/dd-227.csv",
		}
		response = self.as_other("post", "/api/resource/Dataset", doc)
		self.assertEqual(response.status_code, 200, response.text[:300])
		now = self.saved(f"{PREFIX}Beside")
		self.assertEqual(
			(now.kind, now.refresh, now.query, now.table, now.file), ("Query", "Live", None, None, None)
		)

	def test_a_rename_neither_merges_nor_takes_anothers(self):
		response = self.as_other(
			"post",
			self.method("frappe.client.rename_doc"),
			{"doctype": "Dataset", "old_name": MINE, "new_name": THEIRS, "merge": 1},
		)
		self.refused(response, "merge into a SQL Dataset")
		self.assertEqual(self.saved(THEIRS).kind, "SQL")
		self.assertTrue(self.saved(MINE))
		response = self.as_other(
			"post",
			self.method("frappe.client.rename_doc"),
			{"doctype": "Dataset", "old_name": THEIRS, "new_name": PREFIX + "Taken"},
		)
		self.refused(response, "rename another's SQL Dataset")
		self.assertTrue(self.saved(THEIRS))
		# their own: a rename keeps it what it was
		response = self.as_other(
			"post",
			self.method("frappe.client.rename_doc"),
			{"doctype": "Dataset", "old_name": MINE, "new_name": PREFIX + "Mine 2"},
		)
		self.assertEqual(response.status_code, 200, response.text[:300])
		self.assertEqual(self.saved(PREFIX + "Mine 2").kind, "Query")
		# the form's rename, merging
		response = self.as_other(
			"post",
			self.method("frappe.model.rename_doc.update_document_title"),
			{"doctype": "Dataset", "docname": PREFIX + "Mine 2", "name": THEIRS, "merge": 1},
		)
		self.refused(response, "the form's merge into a SQL Dataset")
		self.assertEqual(self.saved(THEIRS).kind, "SQL")
