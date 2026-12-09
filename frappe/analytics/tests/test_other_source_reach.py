"""Which other sources a value can be read from beside a chart's groups (ticket 241): "Of another
DocType…" lists only those that have every field the chart groups by, as the engine asks."""

import frappe
from frappe.analytics.page.insights import api as page_api
from frappe.tests import IntegrationTestCase


class TestOtherSourceReach(IntegrationTestCase):
	def test_a_doctype_is_offered_only_when_it_has_each_group(self):
		names = ["User", "ToDo", "Note"]
		# every DocType has its owner
		self.assertEqual(page_api.sources_grouped_by("DocType", names, ["owner"]), names)
		# only User has a User Type
		self.assertEqual(page_api.sources_grouped_by("DocType", names, ["user_type"]), ["User"])
		# a path through a Link: ToDo's Allocated To is a User
		self.assertEqual(page_api.sources_grouped_by("DocType", names, ["allocated_to.user_type"]), ["ToDo"])
		# nothing to meet: all of them
		self.assertEqual(page_api.sources_grouped_by("DocType", names, []), names)
		# a DocType that is not there is not offered, and does not fail the rest
		self.assertEqual(page_api.sources_grouped_by("DocType", ["No Such 241", "ToDo"], ["owner"]), ["ToDo"])
