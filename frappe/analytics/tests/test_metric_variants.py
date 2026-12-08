# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Metric narrowed by filters (a variant) and a rate as one Metric (a share): `filters` on a saved
metric and on a formula, spec version 3 (`mvp/defined-once-design.md` D6, D7)."""

import json

import frappe
from frappe.analytics import api
from frappe.analytics.engine import run
from frappe.analytics.page.insights.api import in_words, locked_metrics, search_metrics
from frappe.analytics.spec import (
	CURRENT_VERSION,
	SpecError,
	dump,
	dump_stored_metric,
	parse,
	parse_stored_metric,
)
from frappe.tests import IntegrationTestCase

MARK = "metric variant test"
BASE = "MV Todos"
LOCKED = "MV Errors"
READER = "mv-reader@example.com"
MINE = ["description", "=", MARK]
# (status, priority): 2 Open of 5, 1 Open of the 3 High
TODOS = [("Open", "High"), ("Closed", "High"), ("Closed", "High"), ("Open", "Low"), ("Closed", "Low")]


def metric(name, spec):
	if frappe.db.exists("Metric", name):
		frappe.delete_doc("Metric", name, force=True)
	return frappe.get_doc(
		{"doctype": "Metric", "metric_name": name, "spec": json.dumps({"version": CURRENT_VERSION, **spec})}
	).insert()


def variant(name, base, filters):
	return metric(name, {"metric": base, "filters": filters})


def share(name, base, where, only=None, **kw):
	spec = {
		"formula": "{part} / {whole}",
		"parts": [{"metric": base, "key": "part", "filters": where}, {"metric": base, "key": "whole"}],
		"format": "percent",
		**kw,
	}
	if only:
		spec["filters"] = only
	return metric(name, spec)


def value(*metrics, **spec):
	return run({"version": CURRENT_VERSION, "metrics": list(metrics), **spec})["rows"][0]


class TestMetricVariants(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		for status, priority in TODOS:
			frappe.get_doc(
				{"doctype": "ToDo", "description": MARK, "status": status, "priority": priority}
			).insert()
		metric(BASE, {"doctype": "ToDo", "aggregate": "count", "filters": [MINE]})

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		super().tearDownClass()

	def test_a_saved_metric_narrowed_in_a_chart(self):
		self.assertEqual(value({"metric": BASE}), [5])
		self.assertEqual(value({"metric": BASE, "filters": [["status", "=", "Open"]]}), [2])
		# its key is the Metric's, its label too until the screen names it
		out = run({"version": 3, "metrics": [{"metric": BASE, "filters": [["status", "=", "Open"]]}]})
		self.assertEqual(out["columns"][0]["label"], BASE)
		self.assertEqual(out["columns"][0]["metric"], BASE)

	def test_a_variant_follows_its_base(self):
		v = variant("MV Open", BASE, [["status", "=", "Open"]])
		self.assertEqual(v.type, "Variant")
		self.assertIsNone(v.document_type)
		self.assertEqual(
			json.loads(v.spec), {"version": 3, "metric": BASE, "filters": [["status", "=", "Open"]]}
		)
		self.assertIn(("Metric", BASE), {(s.source_type, s.source) for s in v.sources})
		self.assertEqual(value({"metric": "MV Open"}), [2])
		out = run({"version": 3, "metrics": [{"metric": "MV Open"}]})
		self.assertEqual((out["columns"][0]["label"], out["columns"][0]["metric"]), ("MV Open", "MV Open"))
		# a chart narrows the variant further
		self.assertEqual(value({"metric": "MV Open", "filters": [["priority", "=", "High"]]}), [1])
		# the base changes: the variant follows it
		base = frappe.get_doc("Metric", BASE)
		base.spec = json.dumps(
			{
				"version": 1,
				"doctype": "ToDo",
				"aggregate": "count",
				"filters": [MINE, ["priority", "=", "Low"]],
			}
		)
		base.save()
		try:
			self.assertEqual(value({"metric": "MV Open"}), [1])
		finally:
			base.spec = json.dumps({"version": 1, "doctype": "ToDo", "aggregate": "count", "filters": [MINE]})
			base.save()
		self.assertEqual(in_words(parse_stored_metric(v.spec, v.name)), f"{BASE} where Status is Open")
		found = search_metrics(names=["MV Open"])
		self.assertEqual((found[0]["doctype"], found[0]["words"]), ("ToDo", f"{BASE} where Status is Open"))
		# it is named by what uses it: its base is not deleted from under it
		self.assertRaises(frappe.LinkExistsError, frappe.delete_doc, "Metric", BASE)

	def test_a_variant_of_a_variant_at_most_3_deep_and_no_circle(self):
		variant("MV 1", BASE, [["status", "=", "Closed"]])
		variant("MV 2", "MV 1", [["priority", "=", "High"]])
		variant("MV 3", "MV 2", [["priority", "!=", "Low"]])
		self.assertEqual(value({"metric": "MV 3"}), [2])
		with self.assertRaisesRegex(frappe.ValidationError, "at most 3 Metrics deep"):
			variant("MV 4", "MV 3", [["status", "!=", "Open"]])
		# MV 1 made to narrow MV 3, which narrows it
		one = frappe.get_doc("Metric", "MV 1")
		one.spec = json.dumps({"version": 3, "metric": "MV 3", "filters": [["status", "=", "Closed"]]})
		with self.assertRaisesRegex(frappe.ValidationError, "own metric|narrow itself"):
			one.save()
		with self.assertRaisesRegex(frappe.ValidationError, "narrow itself"):
			variant("MV Self", "MV Self", [["status", "=", "Open"]])
		# a variant without filters is its base
		with self.assertRaisesRegex(SpecError, "no filters"):
			metric("MV Bare", {"metric": BASE})

	def test_a_share_counts_the_same_rows_on_both_sides(self):
		s = share("MV Open %", BASE, [["status", "=", "Open"]])
		self.assertEqual(s.type, "Formula")
		self.assertAlmostEqual(value({"metric": "MV Open %"})[0], 40)
		# "only where" narrows the part and the whole: 1 of the 3 High, not 1 of all 5
		only = share("MV Open High %", BASE, [["status", "=", "Open"]], only=[["priority", "=", "High"]])
		self.assertAlmostEqual(value({"metric": only.name})[0], 100 / 3)
		# a chart's filter on the saved share narrows both sides too
		self.assertAlmostEqual(value({"metric": "MV Open %", "filters": [["priority", "=", "Low"]]})[0], 50)
		self.assertEqual(
			in_words(parse_stored_metric(only.spec, only.name)),
			f"Share of {BASE} where Status is Open, counting only those where Priority is High",
		)
		# Explore says the same greyed under the saved share's value
		[found] = search_metrics(names=[only.name])
		self.assertEqual(found["filter_words"], ["counting only those where Priority is High"])
		[found] = search_metrics(names=["MV Open %"])
		self.assertEqual(found["filter_words"], [])
		# a document's status in its words, as Explore's filter says it, never its number
		variant("MV Submitted", BASE, [["docstatus", "=", 1]])
		[found] = search_metrics(names=["MV Submitted"])
		self.assertEqual(found["filter_words"][-1], "Document Status is Submitted")
		# a share inline in a chart, as Explore writes it, with its own filters
		inline = {
			"key": "s",
			"label": "S",
			"formula": "{p} / {w}",
			"format": "percent",
			"parts": [
				{"metric": BASE, "key": "p", "filters": [["status", "=", "Open"]]},
				{"metric": BASE, "key": "w"},
			],
			"filters": [["priority", "=", "High"]],
		}
		self.assertAlmostEqual(value(inline)[0], 100 / 3)
		# aggregates as parts are narrowed too
		count = {"doctype": "ToDo", "aggregate": "count"}
		own = {
			**inline,
			"parts": [
				{**count, "key": "p", "label": "P", "filters": [MINE, ["status", "=", "Open"]]},
				{**count, "key": "w", "label": "W", "filters": [MINE]},
			],
		}
		self.assertAlmostEqual(value(own)[0], 100 / 3)

	def test_a_formula_filter_on_a_field_a_part_lacks_names_both(self):
		with self.assertRaisesRegex(frappe.ValidationError, "MV Bad.*nope.*its part.*MV Todos"):
			share("MV Bad", BASE, [["status", "=", "Open"]], only=[["nope", "=", 1]])
		with self.assertRaisesRegex(frappe.ValidationError, "MV Bad Variant.*nope.*MV Todos|nope"):
			variant("MV Bad Variant", BASE, [["nope", "=", 1]])
		# a formula with filters names its own parts, never the chart's other values
		with self.assertRaisesRegex(SpecError, "own parts"):
			parse(
				{
					"version": 3,
					"metrics": [
						{"metric": BASE, "key": "b"},
						{
							"key": "f",
							"label": "F",
							"formula": "{b} * 2",
							"filters": [["status", "=", "Open"]],
						},
					],
				}
			)

	def test_the_lock_follows_the_base(self):
		metric(LOCKED, {"doctype": "Error Log", "aggregate": "count"})
		variant("MV Errors Seen", LOCKED, [["seen", "=", 1]])
		share("MV Errors Seen %", LOCKED, [["seen", "=", 1]])
		if not frappe.db.exists("User", READER):
			frappe.get_doc(
				{"doctype": "User", "email": READER, "first_name": "MV", "roles": [{"role": "Desk User"}]}
			).insert()
		specs = [
			parse({"version": 3, "metrics": [{"metric": name}]})
			for name in ("MV Errors Seen", "MV Errors Seen %")
		]
		specs.append(parse({"version": 3, "metrics": [{"metric": LOCKED, "filters": [["seen", "=", 1]]}]}))
		with self.set_user(READER):
			for spec in specs:
				self.assertTrue(api.chart_access(spec), dump(spec))
			# opened locked, a variant keeps no value of its filters and still reads as a variant
			seen = frappe.get_doc("Metric", "MV Errors Seen")
			seen.apply_fieldlevel_read_permissions()
			self.assertEqual(json.loads(seen.spec)["filters"], [["seen", "is", "set"]])
			parse_stored_metric(seen.spec, seen.name)
			# a share too: its part keeps the field it narrows by, not the value
			ratio = frappe.get_doc("Metric", "MV Errors Seen %")
			ratio.apply_fieldlevel_read_permissions()
			self.assertEqual(json.loads(ratio.spec)["parts"][0]["filters"], [["seen", "is", "set"]])
			parse_stored_metric(ratio.spec, ratio.name)
			# its page names the base as locked, not as missing (R277)
			self.assertEqual(locked_metrics([LOCKED, BASE, "MV No Such"]), [LOCKED])
		for spec in specs:
			self.assertEqual(api.chart_access(spec), [])

	def test_old_specs_read_and_dump_as_before(self):
		for old in (
			{"version": 1, "metrics": [{"metric": BASE, "key": "n"}]},
			{
				"version": 2,
				"metrics": [{"metric": BASE, "key": "n", "offset": "previous"}],
				"time": {"interval": "month"},
			},
			{
				"version": 1,
				"metrics": [
					{"key": "f", "label": "F", "formula": "{a} / 2", "parts": [{"metric": BASE, "key": "a"}]}
				],
			},
		):
			self.assertEqual(dump(parse(old)), old)
		stored = {"version": 1, "doctype": "ToDo", "aggregate": "count"}
		self.assertEqual(dump_stored_metric(parse_stored_metric(stored, "X")), stored)
		new = {"version": 3, "metrics": [{"metric": BASE, "key": "n", "filters": [["status", "=", "Open"]]}]}
		self.assertEqual(dump(parse(new)), new)

	def test_the_same_rows_another_value(self):
		"""Ticket 220 (C4): a saved Metric's rows and filters, read as another value: in a chart and
		saved as a Metric, which follows its base's filters."""
		priorities = {
			"metric": BASE,
			"key": "n",
			"label": "Open",
			"aggregate": "count_distinct",
			"field": "priority",
		}
		# 5 ToDos of the base, 2 priorities among them; narrowed to Open, still 2
		self.assertEqual(value(priorities), [2])
		self.assertEqual(value({**priorities, "filters": [["status", "=", "Closed"]]}), [2])
		v = metric("MV Priorities", {"metric": BASE, "aggregate": "count_distinct", "field": "priority"})
		self.assertEqual(
			json.loads(v.spec),
			{"version": 3, "metric": BASE, "aggregate": "count_distinct", "field": "priority"},
		)
		self.assertEqual(value({"metric": "MV Priorities"}), [2])
		self.assertEqual(
			in_words(parse_stored_metric(v.spec, v.name)), f"{BASE}, read as Unique count of Priority"
		)
		# a field is read only with how
		with self.assertRaises(SpecError):
			parse({"version": 3, "metrics": [{"metric": BASE, "aggregate": "sum"}]})
