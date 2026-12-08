# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A File Dataset: an uploaded private Parquet or CSV file, read by a DuckDB that may open that
one file and no other (`datasets.file_read`)."""

import io
from unittest.mock import patch

import frappe
from frappe.analytics import datasets
from frappe.analytics.engine import run
from frappe.analytics.tests.test_dataset import OTHER, READER, ROLE, make_users
from frappe.tests import IntegrationTestCase

PREFIX = "T226"
STATUSES = ("Paid", "Unpaid", "Return")


def rows(n=300):
	return [(i, f"C{i % 7}", round((i % 97) * 10.5, 2), STATUSES[i % 3]) for i in range(1, n + 1)]


def parquet(data, names=("id", "customer", "amount", "status")) -> bytes:
	import pyarrow as pa
	import pyarrow.parquet as pq

	out = io.BytesIO()
	pq.write_table(pa.table({n: [r[i] for r in data] for i, n in enumerate(names)}), out)
	return out.getvalue()


def csv(data, header="id,Customer Name,amount,status") -> bytes:
	lines = [header] + [",".join(str(v) for v in r) for r in data]
	return ("\n".join(lines) + "\n").encode()


# the Files the tests uploaded, deleted after them
UPLOADED = []


def upload(name: str, content: bytes, is_private: int = 1) -> str:
	doc = frappe.get_doc(
		{"doctype": "File", "file_name": name, "content": content, "is_private": is_private}
	).insert(ignore_permissions=True)
	UPLOADED.append(doc.name)
	return doc.file_url


def make_file_dataset(name: str, file_url: str, roles=(ROLE,), **fields):
	frappe.delete_doc("Dataset", name, force=True, ignore_missing=True)
	return frappe.get_doc(
		{
			"doctype": "Dataset",
			"dataset_name": name,
			"kind": "File",
			"file": file_url,
			"roles": [{"role": r} for r in roles],
			**fields,
		}
	).insert()


def sum_by_status(dataset: str) -> dict:
	result = run(
		{
			"version": 2,
			"metrics": [{"label": "Amount", "dataset": dataset, "aggregate": "sum", "field": "amount"}],
			"group_by": ["status"],
		}
	)
	return {r[0]: round(r[-1], 2) for r in result["rows"]}


def want_by_status(data) -> dict:
	out = {}
	for _i, _c, amount, status in data:
		out[status] = round(out.get(status, 0) + amount, 2)
	return out


class TestFileDataset(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_users()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		frappe.set_user("Administrator")

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Dataset", filters={"name": ["like", f"{PREFIX}%"]}, pluck="name"):
			frappe.delete_doc("Dataset", name, force=True)
		for name in UPLOADED:
			frappe.delete_doc("File", name, force=True, ignore_missing=True, ignore_permissions=True)
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Dataset", filters={"name": ["like", f"{PREFIX}%"]}, pluck="name"):
			frappe.delete_doc("Dataset", name, force=True)
		for key in ("analytics_dataset_read", "analytics_dataset_sources", "analytics_dataset_reads"):
			setattr(frappe.local, key, None)
		self.enqueue = self.enterContext(patch("frappe.enqueue"))

	def tearDown(self):
		frappe.set_user("Administrator")

	def fresh(self):
		for key in ("analytics_dataset_read", "analytics_dataset_sources", "analytics_dataset_reads"):
			setattr(frappe.local, key, None)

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

	def test_a_parquet_file_reads_as_its_rows_say(self):
		data = rows()
		dataset = make_file_dataset(f"{PREFIX} Orders", upload("orders.parquet", parquet(data)))
		self.assertEqual(
			[(c.fieldname, c.fieldtype) for c in dataset.columns],
			[("id", "Int"), ("customer", "Data"), ("amount", "Float"), ("status", "Data")],
		)
		self.assertEqual(dataset.refresh, "Live")
		self.assertIsNone(dataset.query)
		self.assertEqual(sum_by_status(dataset.name), want_by_status(data))
		read = datasets.reads_in_request()[0]
		self.assertEqual(read["rows"], 300)

	def test_a_csv_file_reads_and_its_column_names_become_names_a_spec_can_name(self):
		data = rows(200)
		file_url = upload("orders.csv", csv(data))
		preview = datasets.preview("", kind="File", file=file_url)
		self.assertEqual(preview["left_out"], [])
		self.assertEqual(preview["total"], 200)
		dataset = make_file_dataset(f"{PREFIX} CSV", file_url)
		self.assertEqual([c.fieldname for c in dataset.columns], ["id", "customer_name", "amount", "status"])
		self.assertEqual(sum_by_status(dataset.name), want_by_status(data))
		self.assertEqual(
			datasets.file_column_names(["Customer Name", "customer_name", "2026 Total", "%", "Ünit"]),
			["customer_name", "customer_name_2", "c_2026_total", "column", "nit"],
		)

	def test_a_file_that_is_not_what_its_name_says_is_refused_without_its_path(self):
		with self.refused() as caught:
			make_file_dataset(f"{PREFIX} Binary", upload("binary.csv", bytes(range(256)) * 40))
		said = str(caught.exception)
		self.assertIn("could not be read as a CSV file: upload another", said)
		self.assertNotIn("private/files", said)

	def test_a_public_file_or_one_of_another_kind_is_refused(self):
		with self.refused() as caught:
			make_file_dataset(f"{PREFIX} Public", upload("public.parquet", parquet(rows()), is_private=0))
		self.assertIn("must be private", str(caught.exception))
		with self.refused() as caught:
			make_file_dataset(f"{PREFIX} Text", upload("orders.txt", b"id\n1\n"))
		self.assertIn("is not a Parquet or CSV file", str(caught.exception))
		with self.refused() as caught:
			make_file_dataset(f"{PREFIX} None", None)
		self.assertIn("upload a Parquet or CSV file", str(caught.exception))

	def test_a_new_upload_replaces_it_and_refreshes_the_query_datasets_that_read_it(self):
		dataset = make_file_dataset(f"{PREFIX} Replaced", upload("first.parquet", parquet(rows(30))))
		first = dataset.file
		self.assertTrue(frappe.db.exists("File", {"file_url": first, "attached_to_name": dataset.name}))
		query = frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": f"{PREFIX} Over File",
				"kind": "Query",
				"query": "select status, sum(amount) as amount from o group by status",
				"inputs": [{"dataset": dataset.name, "alias": "o"}],
				"roles": [{"role": ROLE}],
			}
		).insert()
		self.enqueue.reset_mock()
		data = rows(60)
		dataset.file = upload("second.parquet", parquet(data))
		dataset.save()
		frappe.db.commit()
		self.assertFalse(frappe.db.exists("File", {"file_url": first}))
		refreshed = [c.kwargs.get("name") for c in self.enqueue.call_args_list]
		self.assertIn(query.name, refreshed)
		self.fresh()
		self.assertEqual(sum_by_status(dataset.name), want_by_status(data))

	def test_a_new_upload_without_a_declared_column_is_refused_by_its_name(self):
		dataset = make_file_dataset(f"{PREFIX} Columns", upload("orders.parquet", parquet(rows())))
		dataset.file = upload(
			"other.parquet", parquet([(1, "C1", 2.0, "x")], ("id", "customer", "total", "state"))
		)
		with self.refused() as caught:
			dataset.save()
		self.assertIn("gives no column <strong>amount</strong>", str(caught.exception))

	def test_its_rows_stop_at_the_stored_cap(self):
		dataset = make_file_dataset(f"{PREFIX} Cap", upload("orders.parquet", parquet(rows(30))))
		self.fresh()
		with patch.object(datasets, "STORED_MAX_ROWS", 10), self.refused() as caught:
			sum_by_status(dataset.name)
		self.assertIn("more than 10 rows", str(caught.exception))

	def test_only_a_system_manager_makes_one_and_its_roles_gate_the_read(self):
		data = rows()
		dataset = make_file_dataset(f"{PREFIX} Gate", upload("orders.parquet", parquet(data)))
		frappe.set_user(READER)
		self.fresh()
		self.assertEqual(sum_by_status(dataset.name), want_by_status(data))
		self.assertFalse(
			frappe.has_permission("File", "read", frappe.get_doc("File", {"file_url": dataset.file}))
		)
		with self.refused(frappe.PermissionError):
			make_file_dataset(f"{PREFIX} By Reader", dataset.file)
		frappe.set_user(OTHER)
		self.fresh()
		with self.refused(frappe.PermissionError):
			sum_by_status(dataset.name)
