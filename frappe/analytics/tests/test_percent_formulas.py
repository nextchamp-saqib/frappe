# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A formula shown as Percent shows its fraction as a percent, as a spreadsheet does (ticket 215), and
the patch that takes "* 100" out of the formulas saved before."""

import frappe
from frappe.analytics.engine import run
from frappe.patches.v17_0.analytics_percent_formulas_as_fractions import (
	_over_100,
	convert,
	tokens_without_times_100,
	without_times_100,
)
from frappe.tests import IntegrationTestCase

MARK = "percent formula test"


class TestPercentFormulas(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		for status in ("Open", "Closed", "Closed", "Closed"):
			frappe.get_doc({"doctype": "ToDo", "description": MARK, "status": status}).insert()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		super().tearDownClass()

	def value(self, formula, fmt, part_format="number"):
		return run(self.spec(formula, fmt, part_format))["rows"][0][0]

	def spec(self, formula, fmt, part_format="number"):
		count = {"doctype": "ToDo", "aggregate": "count", "format": part_format}
		mine = ["description", "=", MARK]
		return {
			"version": 1,
			"metrics": [
				{
					"key": "f",
					"label": "F",
					"formula": formula,
					"format": fmt,
					"parts": [
						{**count, "key": "open", "label": "Open", "filters": [mine, ["status", "=", "Open"]]},
						{**count, "key": "all", "label": "All", "filters": [mine]},
					],
				}
			],
		}

	def test_a_fraction_shown_as_percent(self):
		self.assertAlmostEqual(self.value("{open} / {all}", "percent"), 25)
		# shown as a number it is the fraction it gives
		self.assertAlmostEqual(self.value("{open} / {all}", "number"), 0.25)
		# values already in percent points keep their points: their difference is points
		self.assertAlmostEqual(self.value("{all} - {open}", "percent", part_format="percent"), 3)
		# an average of a Percent field is in points too (Background Task's progress)
		frappe.get_doc(
			{
				"doctype": "Background Task",
				"task_id": MARK,
				"task_name": MARK,
				"method": "x",
				"user": "Administrator",
				"progress": 40,
			}
		).insert(ignore_permissions=True)
		points = {
			"version": 1,
			"metrics": [
				{
					"key": "f",
					"label": "F",
					"formula": "{p} - 10",
					"format": "percent",
					"parts": [
						{
							"key": "p",
							"label": "P",
							"doctype": "Background Task",
							"aggregate": "avg",
							"field": "progress",
							"filters": [["task_id", "=", MARK]],
						}
					],
				}
			],
		}
		self.assertAlmostEqual(run(points)["rows"][0][0], 30)
		# a formula that names a formula shown as Percent reads its points
		spec = {
			"version": 1,
			"metrics": [
				{**self.spec("{open} / {all}", "percent")["metrics"][0], "key": "rate", "label": "Rate"},
				{"key": "twice", "label": "Twice", "formula": "{rate} * 2"},
			],
		}
		self.assertEqual([round(v, 6) for v in run(spec)["rows"][0]], [25, 50])

	def test_the_patch_takes_times_100_out(self):
		for before, after in (
			("{a} / {b} * 100", "{a} / {b}"),
			("{a} * 100 / {b}", "{a} / {b}"),
			("100 * {a} / {b}", "{a} / {b}"),
			("({b} - {o}) / {b} * 100", "({b} - {o}) / {b}"),
			# * 100 that is not a factor of the whole is not taken out: the whole is divided by 100
			("{a} + {b} * 100", None),
			("{a} / {b}", None),
		):
			self.assertEqual(without_times_100(before), after, before)
		ratio = [{"v": "a"}, {"op": "/"}, {"v": "b"}]
		self.assertEqual(tokens_without_times_100([*ratio, {"op": "*"}, {"n": "100"}]), ratio)
		self.assertEqual(tokens_without_times_100([{"n": "100"}, {"op": "*"}, *ratio]), ratio)
		self.assertIsNone(tokens_without_times_100([{"v": "a"}, {"op": "+"}, {"n": "100"}]))
		self.assertEqual(_over_100("{a} / {b} * 100 - 100"), "({a} / {b} * 100 - 100) / 100")
		self.assertIsNone(_over_100("{a} * 1000 + {x100}"))
		growth = {"formula": "{a} / {b} * 100 - 100", "format": "percent"}
		self.assertTrue(convert(growth, {}, set()))
		self.assertEqual(growth["formula"], "({a} / {b} * 100 - 100) / 100")

		# a chart: the spec's formula, and the panel's formula of that label whose Percent was guessed
		spec = {"metrics": [{"label": "Rate", "formula": "{a} / {b} * 100", "format": "percent"}]}
		panel = {
			"numbers": [{"kind": "formula", "label": "Rate", "tokens": [*ratio, {"op": "*"}, {"n": "100"}]}]
		}
		labels = set()
		self.assertTrue(convert(spec, {}, labels))
		self.assertTrue(convert(panel, {}, labels))
		self.assertEqual(spec["metrics"][0]["formula"], "{a} / {b}")
		self.assertEqual(
			panel["numbers"][0], {"kind": "formula", "label": "Rate", "tokens": ratio, "format": "percent"}
		)
		# a formula shown as a number, or of values in percent, is left
		number = {"formula": "{a} / {b} * 100", "format": "number"}
		points = {"formula": "{a} * 100", "format": "percent", "parts": [{"metric": "P", "key": "a"}]}
		self.assertFalse(convert(number, {}, set()))
		self.assertFalse(convert(points, {"P": "percent"}, set()))
		# a chart's formula over its other values in percent keeps its points
		chart = {
			"metrics": [
				{"key": "x", "formula": "{a} / {b}", "format": "percent"},
				{"key": "d", "formula": "({x} - {y}) * 100", "format": "percent"},
				{"key": "y", "metric": "P"},
			]
		}
		self.assertFalse(convert(chart, {"P": "percent"}, set()))
		# an Explore formula with no label is the spec's "Formula"
		spec = {"metrics": [{"label": "Formula", "formula": "{a} / {b} * 100", "format": "percent"}]}
		panel = {"numbers": [{"kind": "formula", "tokens": [*ratio, {"op": "*"}, {"n": "100"}]}]}
		labels = set()
		self.assertTrue(convert(spec, {}, labels))
		self.assertTrue(convert(panel, {}, labels))
		self.assertEqual(panel["numbers"][0]["tokens"], ratio)
