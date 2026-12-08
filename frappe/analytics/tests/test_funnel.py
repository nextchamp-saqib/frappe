# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A funnel: a Chart of type Funnel over its values in order, each the count before it narrowed by one
more condition (`mvp/remaining-gaps-design.md` part 3, ticket 224)."""

import json

import frappe
from frappe.analytics.api import get_chart_data
from frappe.analytics.spec import CURRENT_VERSION, SpecError, keys_at, parse_options, values_at
from frappe.tests import IntegrationTestCase

MARK = "funnel test"
TITLE = "FN Stages"
MINE = ["description", "=", MARK]
# (status, priority, date): 6 ToDos; 4 not Cancelled, 3 of them Open, 1 of those High
TODOS = [
	("Open", "High"),
	("Open", "Low"),
	("Open", "Medium"),
	("Closed", "High"),
	("Cancelled", "High"),
	("Cancelled", "Low"),
]

STAGES = [
	{"key": "all", "label": "All", "doctype": "ToDo", "aggregate": "count"},
	{
		"key": "kept",
		"label": "Kept",
		"doctype": "ToDo",
		"aggregate": "count",
		"filters": [["status", "!=", "Cancelled"]],
	},
	{
		"key": "open",
		"label": "Open",
		"doctype": "ToDo",
		"aggregate": "count",
		"filters": [["status", "!=", "Cancelled"], ["status", "=", "Open"]],
	},
	{
		"key": "high",
		"label": "High",
		"doctype": "ToDo",
		"aggregate": "count",
		"filters": [["status", "!=", "Cancelled"], ["status", "=", "Open"], ["priority", "=", "High"]],
	},
]


def chart(spec, options=None, chart_type="Funnel"):
	if frappe.db.exists("Chart", TITLE):
		frappe.delete_doc("Chart", TITLE, force=True)
	return frappe.get_doc(
		{
			"doctype": "Chart",
			"chart_name": TITLE,
			"chart_type": chart_type,
			"spec": json.dumps(spec),
			**({"options": json.dumps(options)} if options is not None else {}),
		}
	).insert()


class TestFunnel(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.db.delete("ToDo", {"description": MARK})
		for status, priority in TODOS:
			frappe.get_doc(
				{"doctype": "ToDo", "description": MARK, "status": status, "priority": priority}
			).insert()

	@classmethod
	def tearDownClass(cls):
		frappe.db.delete("ToDo", {"description": MARK})
		if frappe.db.exists("Chart", TITLE):
			frappe.delete_doc("Chart", TITLE, force=True)
		super().tearDownClass()

	def spec(self):
		return {"version": CURRENT_VERSION, "metrics": STAGES, "filters": [MINE]}

	def test_a_funnel_is_a_chart_type_whose_options_are_every_types(self):
		self.assertIn("Funnel", values_at("chart.chart_type"))
		self.assertEqual(
			set(keys_at("options.Funnel")),
			{
				*("version", "explore", "title", "description", "x_label", "y_label", "y_min"),
				*("show_values", "show_legend", "show_period"),
			},
		)

	def test_a_funnel_chart_saves_and_reads_each_stage_within_the_one_before(self):
		doc = chart(self.spec(), {"title": "Stages"})
		self.assertEqual(json.loads(doc.options)["title"], "Stages")
		out = get_chart_data(doc.name)
		self.assertEqual([c["name"] for c in out["columns"]], ["all", "kept", "open", "high"])
		self.assertEqual(out["rows"], [[6, 4, 3, 1]])

	def test_an_option_a_funnel_does_not_draw_is_refused_or_put_aside(self):
		with self.assertRaises(SpecError):
			parse_options({"stacked": True}, "Funnel")
		# a Bar's stack goes with the type it was set on when the chart becomes a Funnel
		doc = chart(self.spec(), {"title": "Stages", "stacked": True})
		self.assertEqual(json.loads(doc.options), {"version": 4, "title": "Stages"})
