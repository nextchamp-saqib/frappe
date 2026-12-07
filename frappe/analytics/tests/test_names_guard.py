# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

from unittest.mock import patch

import frappe
from frappe.patches.v17_0 import stop_if_analytics_doctype_names_are_taken as guard
from frappe.tests import IntegrationTestCase

SITE_DOCTYPE = "AT Guard Site Chart"


class TestNamesGuard(IntegrationTestCase):
	def test_reads_the_names_from_the_module(self):
		self.assertEqual(
			guard.analytics_doctypes(),
			[
				"Analytics Column",
				"Analytics Source",
				"Chart",
				"Custom Dashboard",
				"Custom Dashboard Item",
				"Dashboard Item",
				"Data Source",
				"Dataset",
				"Dataset Column",
				"Dataset Input",
				"Metric",
			],
		)

	def test_passes_on_a_site_whose_doctypes_are_the_modules_own(self):
		guard.execute()

	def test_stops_on_a_custom_doctype_of_a_new_name(self):
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": SITE_DOCTYPE,
				"module": "Custom",
				"custom": 1,
				"fields": [{"fieldname": "title", "fieldtype": "Data", "label": "Title"}],
				"permissions": [{"role": "System Manager", "read": 1}],
			}
		).insert()
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.delete_doc, "DocType", SITE_DOCTYPE, force=True)

		names = [*guard.analytics_doctypes(), SITE_DOCTYPE]
		with patch.object(guard, "analytics_doctypes", return_value=names):
			with self.assertRaisesRegex(frappe.ValidationError, rf"{SITE_DOCTYPE} \(Custom\)"):
				guard.execute()

	def test_stops_on_a_doctype_of_a_new_name_in_another_module(self):
		with patch.object(guard, "analytics_doctypes", return_value=["ToDo"]):
			with self.assertRaisesRegex(frappe.ValidationError, r"ToDo \(Desk\)"):
				guard.execute()
