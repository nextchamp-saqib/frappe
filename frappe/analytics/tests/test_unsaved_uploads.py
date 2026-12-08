# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""An upload to the analytics folder that no saved Data Source or Dataset took is removed after a
day (R373, ticket 227); every other upload is left alone."""

import frappe
from frappe.analytics import datasets
from frappe.tests import IntegrationTestCase

PREFIX = "uu-227-"


class TestUnsavedUploads(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.clean()

	def tearDown(self):
		self.clean()

	def clean(self):
		for name in frappe.get_all("File", {"file_name": ("like", f"{PREFIX}%")}, pluck="name"):
			frappe.delete_doc("File", name, ignore_permissions=True, force=True)
		frappe.db.delete("Dataset", {"name": f"{PREFIX}dataset"})

	def upload(self, name, folder, days_old=2):
		f = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{PREFIX}{name}.csv",
				"content": f"a,b\n{name},2\n".encode(),
				"is_private": 1,
				"folder": folder,
			}
		).insert()
		frappe.db.set_value(
			"File",
			f.name,
			"creation",
			frappe.utils.add_days(frappe.utils.now_datetime(), -days_old),
			update_modified=False,
		)
		return f

	def test_an_unsaved_upload_goes_after_a_day_and_nothing_else(self):
		folder = datasets.uploads_folder()
		self.assertEqual(folder, "Home/Analytics Uploads")
		self.assertEqual(datasets.uploads_folder(), folder)
		old = self.upload("old", folder)
		new = self.upload("new", folder, days_old=0)
		elsewhere = self.upload("elsewhere", "Home")
		# named by a saved Dataset, though not attached to it (saved by another user)
		named = self.upload("named", folder)
		now = frappe.utils.now_datetime()
		table = frappe.qb.DocType("Dataset")
		frappe.qb.into(table).columns(
			"name", "dataset_name", "kind", "file", "creation", "modified", "owner", "modified_by"
		).insert(
			f"{PREFIX}dataset",
			f"{PREFIX}dataset",
			"File",
			named.file_url,
			now,
			now,
			"Administrator",
			"Administrator",
		).run()
		datasets.remove_unsaved_uploads()
		left = set(frappe.get_all("File", {"file_name": ("like", f"{PREFIX}%")}, pluck="name"))
		self.assertNotIn(old.name, left)
		self.assertEqual(left, {new.name, elsewhere.name, named.name})
