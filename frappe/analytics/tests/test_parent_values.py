# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A child table's rows hold their parent's values once for each row: a sum, an average or a count
of one over the rows would count each parent once a row, so the engine refuses it, with the same
words wherever it is asked. A minimum, a maximum and a unique count read it as the parent holds it,
and a parent's field still groups and filters the rows."""

import json

import frappe
from frappe.analytics import engine
from frappe.analytics.engine import ParentValueError
from frappe.analytics.flow_tools import insights_query
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests import metric_doc
from frappe.flow import ToolContext
from frappe.tests import IntegrationTestCase

# a framework child table with more than one row a parent
ROWS = {"doctype": "Has Role", "parent_doctype": "User"}
WORDS = "is a value of each User, not of its Has Role rows: added up here, it counts once for each row. Add it up on User."


def metric(aggregate, field=None, **extra):
	out = {"key": "v", "label": "Value", **ROWS, "aggregate": aggregate, **extra}
	if field:
		out["field"] = field
	return out


def run(*metrics, **spec):
	return engine.run({"version": 1, "metrics": list(metrics), **spec})["rows"]


class TestParentValues(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))

	def setUp(self):
		frappe.set_user("Administrator")
		self.users = frappe.db.sql(
			"""select u.name, u.simultaneous_sessions, count(*) from `tabUser` u
			join `tabHas Role` r on r.parent = u.name and r.parenttype = 'User'
			group by u.name, u.simultaneous_sessions"""
		)
		# the test is about a parent with several rows: the site has them (every user has roles)
		self.assertTrue(any(n > 1 for _name, _sessions, n in self.users))

	def assertRefused(self, *metrics, **spec):
		with self.assertRaises(ParentValueError) as caught:
			run(*metrics, **spec)
		frappe.clear_last_message()
		self.assertIn(WORDS, frappe.utils.strip_html(str(caught.exception)))

	def test_a_sum_average_or_count_of_a_parent_value_is_refused(self):
		for aggregate in ("sum", "avg", "count"):
			with self.subTest(aggregate):
				self.assertRefused(metric(aggregate, "parent.simultaneous_sessions"))
		# grouped or filtered by the parent, it is refused all the same
		self.assertRefused(
			metric("sum", "parent.simultaneous_sessions"), group_by=["parent.user_type"], limit=5
		)

	def test_a_count_of_the_parent_is_refused(self):
		with self.assertRaises(ParentValueError) as caught:
			run(metric("count", "parent"))
		self.assertIn("The User it belongs to", str(caught.exception))

	def test_a_value_through_the_parents_link_is_refused(self):
		# Contact Phone's rows reach the Contact's user: a value of the Contact, as its own field is
		with self.assertRaises(ParentValueError) as caught:
			run(
				{
					"key": "v",
					"label": "Value",
					"doctype": "Contact Phone",
					"parent_doctype": "Contact",
					"aggregate": "sum",
					"field": "parent.user.simultaneous_sessions",
				}
			)
		self.assertIn("is a value of each Contact, not of its Contact Phone rows", str(caught.exception))

	def test_a_new_column_of_parent_values_is_refused_and_one_of_the_row_is_kept(self):
		calculated = [
			{"key": "twice", "label": "Twice", "arithmetic": "{parent.simultaneous_sessions} * 2"},
			{"key": "again", "label": "Again", "arithmetic": "{twice} + 1"},
			{
				"key": "system",
				"label": "System",
				"if": [{"when": [["parent.user_type", "=", "System User"]], "then": 1}],
				"else": 0,
			},
			{
				"key": "mixed",
				"label": "Mixed",
				"if": [
					{
						"when": [["role", "=", "System Manager"], ["parent.user_type", "=", "System User"]],
						"then": 1,
					}
				],
				"else": 0,
			},
		]
		for key in ("twice", "again", "system"):
			with self.subTest(key):
				self.assertRefused(metric("sum", key), calculated=calculated)
		# a column that reads the row's own value is the row's: added up once a row, as it is
		expected = frappe.db.sql(
			"""select count(*) from `tabHas Role` r join `tabUser` u on u.name = r.parent
			where r.parenttype = 'User' and r.role = 'System Manager' and u.user_type = 'System User'"""
		)[0][0]
		self.assertEqual(run(metric("sum", "mixed"), calculated=calculated)[0][-1], expected)

	def test_a_formula_part_and_a_saved_metric_are_refused(self):
		self.assertRefused(
			{
				"key": "f",
				"label": "Per role",
				"formula": "{a} / {b}",
				"parts": [
					metric("sum", "parent.simultaneous_sessions", key="a", label="A"),
					metric("count", key="b", label="B"),
				],
			}
		)
		stored = {**ROWS, "aggregate": "sum", "field": "parent.simultaneous_sessions"}
		frappe.db.delete("Metric", {"name": "PV Sessions"})
		self.addCleanup(frappe.db.delete, "Metric", {"name": "PV Sessions"})
		# saved now, it is refused with the same words
		with self.assertRaises(ParentValueError):
			frappe.get_doc(metric_doc("PV Sessions", stored)).insert()
		frappe.clear_last_message()
		# saved before the refusal: it is refused where it is read, never answered
		doc = frappe.get_doc(metric_doc("PV Sessions", stored))
		doc.name = "PV Sessions"
		doc.db_insert()
		self.assertRefused({"key": "m", "label": "M", "metric": "PV Sessions"})

	def test_flow_is_told_the_same_words(self):
		out = insights_query(
			spec={"version": 1, "metrics": [metric("sum", "parent.simultaneous_sessions")]},
			ctx=ToolContext(session_id="parent-values-test", agent="Test Agent", user="Administrator"),
		)
		self.assertIn(WORDS, out["error"])
		self.assertNotIn("rows", out)

	def test_a_chart_that_holds_one_is_refused_where_it_is_saved(self):
		chart = {
			"doctype": "Chart",
			"chart_name": "PV Chart",
			"chart_type": "Number",
			"spec": json.dumps({"version": 1, "metrics": [metric("avg", "parent.simultaneous_sessions")]}),
		}
		with self.assertRaises(ParentValueError):
			frappe.get_doc(chart).insert()

	def test_a_minimum_maximum_or_unique_count_of_a_parent_value_is_kept(self):
		sessions = [s for _name, s, _n in self.users]
		self.assertEqual(run(metric("min", "parent.simultaneous_sessions"))[0][-1], min(sessions))
		self.assertEqual(run(metric("max", "parent.simultaneous_sessions"))[0][-1], max(sessions))
		self.assertEqual(
			run(metric("count_distinct", "parent.simultaneous_sessions"))[0][-1], len(set(sessions))
		)
		self.assertEqual(run(metric("count_distinct", "parent"))[0][-1], len(self.users))
		# a count of the rows is the rows'
		self.assertEqual(run(metric("count"))[0][-1], sum(n for _name, _s, n in self.users))

	def test_a_parent_field_still_groups_and_filters_the_rows(self):
		by_type = dict(
			frappe.db.sql(
				"""select u.user_type, count(*) from `tabHas Role` r
				join `tabUser` u on u.name = r.parent where r.parenttype = 'User' group by u.user_type"""
			)
		)
		rows = run(metric("count"), group_by=["parent.user_type"])
		self.assertEqual({r[0]: r[-1] for r in rows}, by_type)
		system = run(metric("count", filters=[["parent.user_type", "=", "System User"]]))[0][-1]
		self.assertEqual(system, by_type.get("System User", 0))

	def test_the_value_picker_gets_the_documents_numbers_with_the_engines_words(self):
		described = page_api.describe_source({"doctype": "Has Role", "parent_doctype": "User"})
		parent = next(f for f in described["fields"] if f["fieldname"] == "parent")
		self.assertEqual(parent["over_rows"]["words"], "{0} " + WORDS)
		self.assertIn("parent.simultaneous_sessions", [f["fieldname"] for f in parent["over_rows"]["fields"]])
		# a source that is no child table has none
		described = page_api.describe_source({"doctype": "User"})
		self.assertFalse(any("over_rows" in f for f in described["fields"]))
