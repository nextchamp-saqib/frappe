# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Spec v1: every key it reads, every shape it refuses, the upgrade path, and the integrity of the
Metrics a Chart names."""

import json
import os
import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.analytics import engine
from frappe.analytics import spec as spec_module
from frappe.analytics.engine import run
from frappe.analytics.spec import (
	CURRENT_VERSION,
	AggregateMetric,
	CalendarRange,
	DateRange,
	EachGroup,
	FieldGroup,
	Filter,
	FormulaMetric,
	RangeGroup,
	RollingRange,
	SavedMetric,
	SpecError,
	Upgrade,
	dump,
	dump_dashboard_filters,
	dump_options,
	dump_rows,
	dump_stored,
	dump_stored_metric,
	key_of,
	parse,
	parse_dashboard_compare,
	parse_dashboard_filters,
	parse_options,
	parse_rows,
	parse_steps,
	parse_stored,
	parse_stored_metric,
	rename_metric,
	saved_metrics,
)
from frappe.analytics.tests import metric_doc
from frappe.tests import IntegrationTestCase

TODO = {"key": "todos", "label": "ToDos", "doctype": "ToDo", "aggregate": "count"}
# a version this one does not read yet
NEWER = CURRENT_VERSION + 1
MARK = "spec-v1-test"


def v1(**spec):
	return {"version": 1, **spec}


# a spec of each shape the screens and the demo charts save
EXAMPLES = {
	"saved": v1(metrics=[{"metric": "Net Sales"}]),
	"saved with show_as": v1(
		metrics=[{"metric": "Net Sales", "key": "growth", "label": "Growth", "show_as": "percent_change"}],
		time={"interval": "month", "range": {"calendar": "current", "unit": "year"}},
	),
	"aggregate": v1(
		metrics=[
			{
				"key": "net",
				"label": "Net",
				"doctype": "Sales Invoice Item",
				"parent_doctype": "Sales Invoice",
				"aggregate": "sum",
				"field": "net_amount",
				"filters": [["item_group", "in", ["A", "B"]]],
				"date_field": "posting_date",
				"format": "currency",
				"precision": 2,
				"show_as": "share_of_total",
			}
		],
		group_by=["item_code", "customer.territory"],
		filters=[["docstatus", "=", 1], ["posting_date", "timespan", "last 30 days"]],
		order_by=[{"by": "net", "order": "desc"}],
		limit=10,
	),
	"formula": v1(
		metrics=[
			{
				"key": "margin",
				"label": "Margin",
				"formula": "({a} - {b}) * 100 / {a}",
				"parts": [
					{"metric": "Net Sales", "key": "a"},
					{
						"key": "b",
						"label": "Cost",
						"doctype": "Purchase Invoice",
						"aggregate": "sum",
						"field": "x",
					},
				],
				"format": "percent",
			},
			{"metric": "Orders"},
			{"key": "per_order", "label": "Per order", "formula": "{margin} / {orders}"},
		],
		time={"interval": "week", "range": {"last": 12, "unit": "week"}},
	),
	"ranges": v1(
		metrics=[
			{"key": "customers", "label": "Customers", "step": "Orders by customer", "aggregate": "count"}
		],
		group_by=[
			{
				"field": "orders",
				"key": "order_bucket",
				"label": "Orders",
				"ranges": [
					{"label": "None", "to": 0},
					{"label": "1-14", "from": 1, "to": 14},
					{"label": "15+", "from": 15},
				],
			}
		],
		order_by=[{"by": "order_bucket", "order": "asc"}],
		steps={
			"Orders by customer": {
				"metrics": [
					{"key": "orders", "label": "Orders", "doctype": "Sales Order", "aggregate": "count"}
				],
				"group_by": ["customer"],
			}
		},
	),
	"related": v1(
		metrics=[
			{"key": "total", "label": "Total", "doctype": "Customer", "aggregate": "sum", "field": "paid"},
		],
		related=[
			{
				"key": "paid",
				"label": "Paid",
				"doctype": "Payment Entry",
				"link_field": "party",
				"aggregate": "sum",
				"field": "paid_amount",
				"filters": [["docstatus", "=", 1]],
				"via": "customer",
				"parent_doctype": "Payment Entry",
			}
		],
	),
	"dates": v1(metrics=[TODO], time={"range": {"from": "2026-01-01", "to": "2026-03-31"}}),
	"each member": v1(
		metrics=[TODO],
		group_by=[
			{"field": "_assign", "each": True, "key": "assigned_to", "label": "Assigned To"},
			{"field": "_user_tags", "each": True, "key": "tags"},
		],
		time={"range": {"last": 6, "unit": "month", "periods": "to_date"}},
	),
	"hours": v1(
		metrics=[{**TODO, "date_field": "creation"}],
		time={"interval": "hour", "range": {"last": 24, "unit": "hour"}},
	),
	"fiscal year": v1(
		metrics=[TODO], time={"interval": "month", "range": {"calendar": "previous", "unit": "fiscal_year"}}
	),
	"open end": v1(metrics=[TODO], time={"interval": "day", "range": {"from": "2026-01-01"}}),
	"new columns": v1(
		calculated=[
			{
				"key": "market",
				"label": "Market",
				"if": [
					{"when": [["territory", "=", "India"]], "then": "Domestic"},
					{
						"when": [{"any": [["a", "=", 1], {"all": [["b", "=", 2], ["c", "=", 3]]}]}],
						"then": "Near",
					},
				],
				"else": "Export",
			},
			{"key": "age", "label": "Age", "days_between": ["posting_date", {"today": True}]},
			{"key": "app", "label": "App", "first_set": ["sales_partner", "territory"], "else": "Direct"},
			{
				"key": "net",
				"label": "Net",
				"arithmetic": "({grand_total} - {discount_amount}) * {conversion_rate}",
				"format": "currency",
				"precision": 2,
				"currency": "base_net_total",
			},
			{
				"key": "first_word",
				"label": "First word",
				"text": "customer",
				"take": "first_word",
				"case": "lower",
			},
			{"key": "loud", "text": "customer", "case": "upper"},
		],
		metrics=[{**TODO, "aggregate": "avg", "field": "age"}],
		group_by=["market"],
		filters=[{"any": [["status", "=", "Overdue"], ["net", ">", 100000]]}],
	),
	"filters after counting": v1(
		metrics=[{"key": "net", "label": "Net", "step": "by month", "aggregate": "max", "field": "net"}],
		group_by=["period", "customer"],
		filters=[["net", ">", 1000]],
		steps={
			"by month": {
				"metrics": [
					{
						"key": "net",
						"label": "Net",
						"doctype": "Sales Invoice",
						"aggregate": "sum",
						"field": "x",
					}
				],
				"group_by": ["customer"],
				"time": {"interval": "month"},
			}
		},
	),
	# a Dataset beside a DocType, and a step over it
	"dataset": {
		"version": 2,
		"metrics": [
			{
				"key": "amount",
				"label": "Amount",
				"dataset": "Online Orders",
				"aggregate": "sum",
				"field": "amount",
			},
			{"key": "months", "label": "Months", "step": "monthly", "aggregate": "count"},
		],
		"group_by": ["region"],
		"steps": {
			"monthly": {
				"metrics": [
					{
						"key": "amount",
						"label": "Amount",
						"dataset": "Online Orders",
						"aggregate": "sum",
						"field": "amount",
						"date_field": "order_date",
					}
				],
				"group_by": ["region"],
				"time": {"interval": "month"},
			}
		},
	},
}


def refused(test, value, *words):
	"""`parse` refuses `value` with a message holding each of `words`."""
	with test.assertRaises(SpecError) as caught:
		parse(value)
	frappe.clear_last_message()
	for w in words:
		test.assertIn(w, str(caught.exception))
	return str(caught.exception)


class TestSpecKeys(IntegrationTestCase):
	def test_every_example_round_trips(self):
		for name, value in EXAMPLES.items():
			with self.subTest(name):
				spec = parse(value)
				self.assertEqual(parse(dump(spec)), spec)
				self.assertEqual(parse(json.dumps(value)), spec)

	def test_each_member_hours_and_fiscal_years_are_said_one_way(self):
		def group(g):
			return v1(metrics=[TODO], group_by=[g])

		def time_range(r):
			return v1(metrics=[TODO], time={"range": r})

		# the list column as one value is a second way to say each member, which nobody means
		refused(self, group("_assign"), "_assign", "holds a list", '"each": true')
		refused(self, group({"field": "_user_tags", "ranges": [{"label": "a", "to": 1}]}), "holds a list")
		refused(self, group({"field": "status", "each": True}), "each value is for", "_assign", "_user_tags")
		refused(self, group({"field": "_assign", "each": False}), "each must be true")
		refused(self, group({"field": "_assign", "each": True, "ranges": []}), "ranges", "is not a key")
		self.assertEqual(
			parse(group({"field": "_user_tags", "each": True})).group_by, (EachGroup("_user_tags", "tags"),)
		)
		refused(
			self, time_range({"calendar": "current", "unit": "hour"}), "not a calendar period", '"last": 1'
		)
		refused(self, time_range({"last": 2, "unit": "fiscal_year"}), "this one or the last one")
		refused(self, time_range({"last": 2, "unit": "month", "periods": "whole"}), "whole", "to_date")
		refused(self, time_range({"from": "2026-01-01", "periods": "to_date"}), "periods", "is not a key")

	def test_the_last_whole_periods_are_said_in_version_5(self):
		"""R513: the last N whole periods, without the running one, are a rolling range's
		`periods: "complete"`, read from version 5."""
		whole = {"last": 12, "unit": "month", "periods": "complete"}
		spec = parse({**v1(metrics=[TODO], time={"range": whole}), "version": 5})
		self.assertEqual(spec.time.range, RollingRange(12, "month", "complete"))
		self.assertEqual(dump(spec)["time"]["range"], whole)
		self.assertEqual(dump(spec)["version"], 5)

	def test_the_objects_of_each_key(self):
		s = parse(EXAMPLES["aggregate"])
		m = s.metrics[0]
		self.assertIsInstance(m, AggregateMetric)
		self.assertEqual(
			(m.key, m.label, m.doctype, m.parent_doctype, m.aggregate, m.field, m.date_field),
			("net", "Net", "Sales Invoice Item", "Sales Invoice", "sum", "net_amount", "posting_date"),
		)
		self.assertEqual((m.format, m.precision, m.show_as), ("currency", 2, "share_of_total"))
		self.assertEqual(m.filters, (Filter("item_group", "in", ["A", "B"]),))
		self.assertEqual(s.group_by, (FieldGroup("item_code"), FieldGroup("customer.territory")))
		self.assertEqual(s.filters[1], Filter("posting_date", "timespan", "last 30 days"))
		self.assertEqual((s.order_by[0].by, s.order_by[0].order, s.limit), ("net", "desc", 10))

		saved = parse(EXAMPLES["saved"]).metrics[0]
		self.assertEqual(saved, SavedMetric("Net Sales", "net_sales"))
		shown = parse(EXAMPLES["saved with show_as"])
		self.assertEqual(shown.metrics[0], SavedMetric("Net Sales", "growth", "Growth", "percent_change"))
		self.assertEqual(shown.time.range, CalendarRange("current", "year"))
		self.assertEqual(shown.interval, "month")

		f = parse(EXAMPLES["formula"])
		self.assertIsInstance(f.metrics[0], FormulaMetric)
		self.assertEqual([p.key for p in f.metrics[0].parts], ["a", "b"])
		self.assertEqual(f.metrics[1].key, "orders")
		self.assertEqual(f.time.range, RollingRange(12, "week"))
		self.assertEqual(saved_metrics(f), {"Net Sales", "Orders"})

		each = parse(EXAMPLES["each member"])
		self.assertEqual(
			each.group_by,
			(EachGroup("_assign", "assigned_to", "Assigned To"), EachGroup("_user_tags", "tags")),
		)
		self.assertEqual(each.time.range, RollingRange(6, "month", "to_date"))
		self.assertEqual(parse(EXAMPLES["hours"]).time.range, RollingRange(24, "hour"))
		self.assertEqual(parse(EXAMPLES["fiscal year"]).time.range, CalendarRange("previous", "fiscal_year"))

		g = parse(EXAMPLES["ranges"]).group_by[0]
		self.assertIsInstance(g, RangeGroup)
		self.assertEqual(g.key, "order_bucket")
		self.assertEqual(
			[(r.label, r.start, r.end) for r in g.ranges],
			[("None", None, 0), ("1-14", 1, 14), ("15+", 15, None)],
		)
		self.assertEqual(
			parse(EXAMPLES["ranges"]).steps["Orders by customer"].group_by, (FieldGroup("customer"),)
		)

		r = parse(EXAMPLES["related"]).related[0]
		self.assertEqual(
			(r.key, r.doctype, r.link_field, r.aggregate, r.field, r.via, r.parent_doctype),
			("paid", "Payment Entry", "party", "sum", "paid_amount", "customer", "Payment Entry"),
		)
		self.assertEqual(parse(EXAMPLES["dates"]).range, DateRange("2026-01-01", "2026-03-31"))
		self.assertEqual(parse(EXAMPLES["open end"]).range, DateRange("2026-01-01", None))

	def test_defaults(self):
		s = parse(v1(metrics=[{"label": "Open ToDos", "doctype": "ToDo", "aggregate": "count"}]))
		m = s.metrics[0]
		# the key from the label, the format a number, a count reads no field
		self.assertEqual((m.key, m.format, m.field), ("open_todos", "number", None))
		g = parse(v1(metrics=[TODO], group_by=[{"field": "priority", "ranges": [{"label": "a", "to": 1}]}]))
		self.assertEqual(g.group_by[0].key, "priority_range")
		self.assertEqual(parse(v1(metrics=[TODO], order_by=[{"by": "todos"}])).order_by[0].order, "asc")
		# a dump writes the defaults away
		self.assertEqual(
			dump(s),
			v1(
				metrics=[
					{"key": "open_todos", "label": "Open ToDos", "doctype": "ToDo", "aggregate": "count"}
				]
			),
		)

	def test_a_key_is_made_from_a_label(self):
		self.assertEqual(key_of("Net Sales"), "net_sales")
		self.assertEqual(key_of("Sum of Grand Total: % change"), "sum_of_grand_total_change")
		self.assertEqual(key_of("2026 sales"), "v_2026_sales")
		self.assertEqual(key_of("…"), "value")
		self.assertEqual(len(key_of("x" * 100)), 64)

	def test_operators_and_their_values(self):
		for f in (
			["a", "=", 1],
			["a", "!=", "x"],
			["a", "<", 1.5],
			["a", ">=", 0],
			["a", "in", ["x", 1]],
			["a", "not in", ["x"]],
			["a", "like", "%x%"],
			["a", "not like", "x%"],
			["a", "is", "set"],
			["a", "is", "not set"],
			["a", "between", ["2026-01-01", "2026-02-01"]],
			["a", "timespan", "this quarter"],
			["a", "=", None],
			["link.field", "=", True],
			["a", "IN", ["x"]],
		):
			with self.subTest(f):
				parse(v1(metrics=[TODO], filters=[f]))


class TestSpecRefusals(IntegrationTestCase):
	def test_the_shape_of_a_spec(self):
		refused(self, "not json", "must be JSON")
		refused(self, [], "must be an object")
		refused(self, {"metrics": [TODO]}, '"version": 1')
		# said as the panel says it, never "metrics needs at least 1"
		refused(self, v1(), "The query has no value to show: add one, such as Count")
		refused(
			self,
			v1(metrics=[TODO], steps={"Sales Invoice by Customer": {"metrics": []}}),
			"The step <strong>Sales Invoice by Customer</strong> has no value to show",
		)
		refused(self, v1(metrics=[TODO] * 21), "at most 20")
		refused(self, v1(metrics=TODO), "metrics must be a list")
		refused(self, v1(metrics=[TODO], extra=1), "extra", "Use one of")
		self.assertIsNone(spec_module.loads("  "))

	def test_the_review_probes_are_refused_by_name(self):
		refused(self, v1(metrics=[TODO], filter=[["a", "=", 1]]), "filter", "is not a key of a query")
		refused(
			self, v1(metrics=[{**TODO, "showas": "change"}]), "metrics[0].showas", "is not a key of a metric"
		)
		refused(self, v1(metrics=[TODO], time={"range": {"calendar": "next", "unit": "decade"}}), "'next'")
		refused(self, v1(metrics=[TODO], filters=[["a", "timespan", "next decade"]]), "'next decade'")
		# a child table's filter of four, as Desk writes one: refused, the spec names the field
		refused(
			self, v1(metrics=[TODO], filters=[["ToDo", "status", "=", "Open"]]), "[field, operator, value]"
		)

	def test_a_new_column_and_an_any_are_refused_in_words(self):
		def c(**k):
			return v1(metrics=[TODO], calculated=[{"key": "x", "label": "X", **k}])

		def chain(n):
			return [{"key": f"k{i}", "text": f"k{i - 1}" if i else "d"} for i in range(n)]

		for value, words in (
			(c(text="a", first_set=["a"]), "needs exactly one of if, days_between"),
			(c(), "needs exactly one of"),
			(v1(metrics=[TODO], calculated=chain(3)), "3"),
			(v1(metrics=[TODO], calculated=chain(4)), "more than 3 deep"),
			(
				v1(metrics=[TODO], calculated=[{"key": "a", "text": "b"}, {"key": "b", "text": "d"}]),
				"not made before it",
			),
			(
				v1(metrics=[TODO], calculated=[{"key": "a", "text": "b"}, {"key": "a", "text": "d"}]),
				"used twice",
			),
			(v1(metrics=[TODO], calculated=[{"key": f"k{i}", "text": "a"} for i in range(21)]), "at most 20"),
			(c(days_between=[{"today": True}, {"today": True}]), "both ends are today"),
			(c(arithmetic="1 + 2"), "names no field"),
			(c(arithmetic="{a} ** 2"), "Invalid formula"),
			(c(**{"if": [{"when": [["a", "=", 1]], "then": "x"}], "else": 2}), "give text and a number"),
			(c(**{"if": [{"when": [["a", "=", 1]], "then": "x"}], "else": ""}), "leave out else for Not set"),
			(c(period="d", interval="month"), "a period column is for a list"),
			(c(first_set=list("abcdef")), "at most 5"),
			(c(text="a", take="last_word"), "first_word"),
			(
				v1(metrics=[TODO], filters=[{"all": [["a", "=", 1], ["b", "=", 1]]}]),
				"all is for inside an any",
			),
			(
				v1(metrics=[TODO], filters=[{"any": [{"any": [["a", "=", 1]]}, ["b", "=", 1]]}]),
				"an any inside an any",
			),
			(v1(metrics=[TODO], filters=[{"any": [["a", "=", 1]]}]), "needs at least 2"),
			(
				v1(
					metrics=[TODO],
					related=[
						{
							"key": "r",
							"doctype": "ToDo",
							"link_field": "x",
							"aggregate": "count",
							"filters": [{"any": [["a", "=", 1], ["b", "=", 1]]}],
						}
					],
				),
				"[field, operator, value]",
			),
		):
			with self.subTest(words):
				if words == "3":
					parse(value)  # three deep is allowed
				else:
					refused(self, value, words)
		with self.assertRaises(SpecError) as caught:
			parse_rows(
				{
					"version": 1,
					"source": {"doctype": "ToDo"},
					"columns": ["name"],
					"calculated": [{"key": "p", "period": "d", "interval": "decade"}],
				}
			)
		frappe.clear_last_message()
		self.assertIn("'decade'", str(caught.exception))

	def test_the_keys_of_the_old_format_say_what_replaced_them(self):
		for old, new in (
			("time_interval", "time.interval"),
			("timespan", "time.range"),
			("datasets", "steps"),
			("calculated_fields", "group in ranges"),
			("compare_to_date", "request option"),
			("parent_doctype", "parent_doctype"),
			("keep", "not a key of this version"),
		):
			with self.subTest(old):
				refused(self, v1(metrics=[TODO], **{old: 1}), old, new)
		refused(self, v1(metrics=["Net Sales"]), '{"metric": "Net Sales"}')

	def test_metrics(self):
		refused(self, v1(metrics=[{"metric": ""}]), "metrics[0].metric must be a text")
		refused(self, v1(metrics=[{"metric": "A", "field": "x"}]), "metrics[0].field", "a saved metric")
		refused(self, v1(metrics=[{"metric": "A", "key": "Bad Key"}]), "metrics[0].key must be lower-case")
		refused(self, v1(metrics=[{"metric": "A", "label": "a {b}"}]), "cannot hold braces")
		refused(self, v1(metrics=[{"metric": "A", "show_as": "delta"}]), "'delta'", "show_as")
		refused(self, v1(metrics=[{**TODO, "aggregate": "Sum"}]), "'Sum'", "aggregate")
		refused(self, v1(metrics=[{**TODO, "aggregate": "sum"}]), "metrics[0].field must be a field name")
		refused(self, v1(metrics=[{**TODO, "field": "a b", "aggregate": "sum"}]), "'a b'")
		refused(self, v1(metrics=[{**TODO, "step": "x"}]), "needs one of doctype, step and dataset")
		refused(
			self,
			v1(metrics=[{k: v for k, v in TODO.items() if k != "doctype"}]),
			"needs one of doctype, step and dataset",
		)
		refused(self, v1(metrics=[{"aggregate": "count", "doctype": "ToDo"}]), "needs a key or a label")
		refused(
			self,
			v1(
				metrics=[{"key": "n", "step": "s", "parent_doctype": "X", "aggregate": "count"}],
				steps={"s": {"metrics": [TODO]}},
			),
			"a step has no parent_doctype",
		)
		refused(self, v1(metrics=[{**TODO, "format": "Currency"}]), "'Currency'", "format")
		refused(self, v1(metrics=[{**TODO, "precision": 10}]), "precision must be a whole number from 0 to 9")
		refused(self, v1(metrics=[{**TODO, "precision": True}]), "precision must be a whole number")
		refused(self, v1(metrics=[{**TODO, "label": "x" * 141}]), "longer than 140")
		refused(self, v1(metrics=[{**TODO, "show_as": "change"}]), "give time.interval")
		refused(self, v1(metrics=[TODO, TODO]), "the key", "todos", "used twice")

	def test_the_reviews_second_probes(self):
		a = {"key": "a", "label": "A", "formula": "{b} + 1"}
		b = {"key": "b", "label": "B", "formula": "{a} + 1"}
		refused(self, v1(metrics=[a, b]), "names itself through")
		# a chain without a loop is a formula of formulas
		parse(
			v1(
				metrics=[
					TODO,
					{"key": "x", "label": "X", "formula": "{todos} * 2"},
					{**a, "formula": "{x} + 1"},
				]
			)
		)
		# a result column is named by its key: a metric's cannot be a group's or the time axis's
		refused(self, v1(metrics=[{**TODO, "key": "status"}], group_by=["status"]), "status", "used twice")
		refused(
			self, v1(metrics=[{**TODO, "key": "period"}], time={"interval": "month"}), "period", "used twice"
		)
		parse(v1(metrics=[{**TODO, "key": "period"}]))
		part = {
			"key": "r",
			"label": "R",
			"formula": "{p}",
			"parts": [{**TODO, "key": "p", "show_as": "running_total"}],
		}
		refused(self, v1(metrics=[part]), "a part of a formula has no show_as")
		refused(self, v1(metrics=[{**TODO, "key": "_total"}]), "must be lower-case")
		refused(self, v1(metrics=[TODO], time={"range": {"from": "2026-13-45"}}), "YYYY-MM-DD")
		refused(self, v1(metrics=[TODO], time={"range": {"from": "2026-02-30"}}), "YYYY-MM-DD")
		ranges = {"field": "n", "ranges": [{"label": "a", "to": float("nan")}]}
		refused(self, v1(metrics=[TODO], group_by=[ranges]), "must be a number")
		refused(
			self,
			v1(metrics=[TODO], group_by=[{**ranges, "ranges": [{"label": "a", "from": float("inf")}]}]),
			"must be a number",
		)

	def test_formulas(self):
		f = {
			"key": "r",
			"label": "R",
			"formula": "{a} / {b}",
			"parts": [{**TODO, "key": "a"}, {**TODO, "key": "b"}],
		}
		parse(v1(metrics=[f]))
		refused(self, v1(metrics=[{**f, "formula": "{a} ** {b}"}]), "Invalid formula")
		refused(self, v1(metrics=[{**f, "formula": "max({a}, {b})"}]), "Invalid formula")
		refused(self, v1(metrics=[{**f, "formula": "{a} / "}]), "Invalid formula")
		refused(self, v1(metrics=[{**f, "formula": "{a} / {c}"}]), "names", "c", "not a key")
		refused(self, v1(metrics=[{**f, "formula": "{r} + 1"}]), "names itself")
		refused(self, v1(metrics=[{**f, "parts": [f]}]), "a part of a formula cannot be a formula")
		refused(
			self, v1(metrics=[{**f, "parts": [{**TODO, "key": f"p{i}"} for i in range(11)]}]), "at most 10"
		)
		refused(self, v1(metrics=[{**f, "doctype": "ToDo"}]), "doctype", "a formula")
		refused(
			self,
			v1(metrics=[{k: v for k, v in f.items() if k not in ("key", "label")}]),
			"needs a key or a label",
		)
		# a part's key and a metric's key are one namespace
		refused(self, v1(metrics=[f, {**TODO, "key": "a"}]), "the key", "used twice")

	def test_groups(self):
		ranges = {"field": "n", "ranges": [{"label": "a", "to": 1}]}
		refused(self, v1(metrics=[TODO], group_by=["a b"]), "group_by[0]")
		refused(self, v1(metrics=[TODO], group_by=[1]), "must be an object")
		refused(self, v1(metrics=[TODO], group_by=["a"] * 6), "at most 5")
		refused(self, v1(metrics=[TODO], group_by=["a", "a"]), "grouped by twice")
		refused(self, v1(metrics=[TODO], group_by=[{**ranges, "ranges": []}]), "ranges needs at least 1")
		refused(
			self,
			v1(metrics=[TODO], group_by=[{**ranges, "ranges": [{"label": "a"}]}]),
			"needs from, to or both",
		)
		refused(
			self,
			v1(metrics=[TODO], group_by=[{**ranges, "ranges": [{"label": "a", "from": 2, "to": 1}]}]),
			"ends before it starts",
		)
		refused(
			self,
			v1(metrics=[TODO], group_by=[{**ranges, "ranges": [{"label": "a", "from": "1"}]}]),
			"must be a number",
		)
		refused(
			self, v1(metrics=[TODO], group_by=[{**ranges, "ranges": [{"from": 1}]}]), "label must be a text"
		)
		refused(
			self,
			v1(
				metrics=[TODO],
				group_by=[{**ranges, "ranges": [{"label": "a", "to": 1}, {"label": "a", "from": 2}]}],
			),
			"two ranges of one label",
		)
		refused(
			self,
			v1(
				metrics=[TODO],
				group_by=[{**ranges, "ranges": [{"label": str(i), "to": i} for i in range(21)]}],
			),
			"at most 20",
		)
		refused(
			self,
			v1(metrics=[TODO], group_by=[{**ranges, "expression": "x"}]),
			"expression",
			"a group in ranges",
		)
		refused(self, v1(metrics=[TODO], group_by=[{**ranges, "key": "todos"}]), "todos", "used twice")

	def test_time(self):
		refused(self, v1(metrics=[TODO], time={}), "needs an interval, a range or both")
		refused(self, v1(metrics=[TODO], time={"interval": "Monthly"}), "'Monthly'")
		refused(self, v1(metrics=[TODO], time={"range": "this year"}), "time.range must be an object")
		refused(self, v1(metrics=[TODO], time={"range": {"last": 0, "unit": "day"}}), "from 1 to 1000")
		refused(self, v1(metrics=[TODO], time={"range": {"last": 1, "unit": "decade"}}), "'decade'")
		refused(
			self,
			v1(metrics=[TODO], time={"range": {"last": 1, "unit": "day", "to": "x"}}),
			"time.range.to",
			"rolling range",
		)
		refused(self, v1(metrics=[TODO], time={"range": {"calendar": "current"}}), "None", "unit")
		refused(self, v1(metrics=[TODO], time={"range": {}}), "needs from, to or both")
		refused(self, v1(metrics=[TODO], time={"range": {"from": "01-01-2026"}}), "YYYY-MM-DD")
		refused(
			self,
			v1(metrics=[TODO], time={"range": {"from": "2026-02-01", "to": "2026-01-01"}}),
			"ends before it starts",
		)
		refused(self, v1(metrics=[TODO], time={"range": {"rolling": "Last Year"}}), "rolling", "a range")

	def test_filters(self):
		refused(self, v1(metrics=[TODO], filters={"a": 1}), "filters must be a list")
		refused(self, v1(metrics=[TODO], filters=[["a", "=="]]), "[field, operator, value]")
		refused(self, v1(metrics=[TODO], filters=[["a", "~", 1]]), "'~'")
		refused(self, v1(metrics=[TODO], filters=[["a;drop", "=", 1]]), "a;drop")
		refused(self, v1(metrics=[TODO], filters=[["a", "in", []]]), "needs at least 1")
		refused(self, v1(metrics=[TODO], filters=[["a", "in", [[1]]]]), "a text, a number or empty")
		refused(self, v1(metrics=[TODO], filters=[["a", "between", [1]]]), "needs at least 2")
		refused(self, v1(metrics=[TODO], filters=[["a", "is", "empty"]]), "'empty'")
		refused(self, v1(metrics=[TODO], filters=[["a", "like", ""]]), "must be a text")
		refused(self, v1(metrics=[TODO], filters=[["a", "=", {"x": 1}]]), "a text, a number or empty")
		refused(self, v1(metrics=[{**TODO, "filters": [["a", "=="]]}]), "metrics[0].filters[0]")

	def test_related(self):
		r = {
			"key": "paid",
			"doctype": "Payment Entry",
			"link_field": "party",
			"aggregate": "sum",
			"field": "x",
		}
		parse(v1(metrics=[TODO], related=[r]))
		refused(self, v1(metrics=[TODO], related=[{**r, "key": None}]), "related[0].key")
		refused(self, v1(metrics=[TODO], related=[{**r, "aggregate": "value"}]), "'value'")
		refused(
			self, v1(metrics=[TODO], related=[{**r, "field": None}]), "related[0].field must be a field name"
		)
		refused(
			self, v1(metrics=[TODO], related=[{**r, "field": "a.b"}]), "a field of the related DocType itself"
		)
		refused(
			self,
			v1(metrics=[TODO], related=[{**r, "link_field": "a.b"}]),
			"a field of the related DocType itself",
		)
		refused(self, v1(metrics=[TODO], related=[{**r, "on": "x"}]), "related[0].on", "a related value")
		refused(self, v1(metrics=[TODO], related=[r, r]), "paid", "used twice")
		refused(self, v1(metrics=[TODO], related=[{**r, "key": "todos"}]), "todos", "used twice")
		refused(self, v1(metrics=[TODO], related=[r] * 11), "at most 10")

	def test_order_and_limit(self):
		refused(self, v1(metrics=[TODO], order_by={"by": "todos"}), "order_by must be a list")
		refused(self, v1(metrics=[TODO], order_by=[{"by": ""}]), "must name a column")
		refused(self, v1(metrics=[TODO], order_by=[{"by": "todos", "order": "DESC"}]), "'DESC'")
		refused(self, v1(metrics=[TODO], order_by=[{"by": "Net Sales"}]), "not a column of the result")
		# the time axis is a column only with an interval
		refused(self, v1(metrics=[TODO], order_by=[{"by": "period"}]), "not a column")
		parse(v1(metrics=[TODO], time={"interval": "month"}, order_by=[{"by": "period"}]))
		refused(self, v1(metrics=[TODO], order_by=[{"by": "todos"}] * 6), "at most 5")
		own = {"by": "status", "values": ["Open", "Closed"]}
		parse(v1(metrics=[TODO], group_by=["status"], order_by=[own]))
		refused(self, v1(metrics=[TODO], order_by=[{**own, "by": "todos"}]), "is a number")
		refused(
			self,
			v1(metrics=[TODO], time={"interval": "month"}, order_by=[{**own, "by": "period"}]),
			"the time axis runs in its order",
		)
		ranges = {"field": "priority", "key": "band", "ranges": [{"label": "Low", "to": 1}]}
		refused(
			self,
			v1(metrics=[TODO], group_by=[ranges], order_by=[{**own, "by": "band"}]),
			"keeps the order of its ranges",
		)
		refused(self, v1(metrics=[TODO], group_by=["status"], order_by=[{**own, "values": []}]), "at least 1")
		refused(
			self,
			v1(metrics=[TODO], group_by=["status"], order_by=[{**own, "values": ["Open", "Open"]}]),
			"names a value twice",
		)
		refused(
			self,
			v1(metrics=[TODO], group_by=["status"], order_by=[{**own, "values": [["Open"]]}]),
			"a text, a number or empty",
		)
		with self.assertRaises(SpecError) as caught:
			parse_rows({**ROWS_EXAMPLES["doctype"], "order_by": [{"by": "item_code", "values": ["A"]}]})
		frappe.clear_last_message()
		self.assertIn("a list sorts by a column", str(caught.exception))
		refused(self, v1(metrics=[TODO], limit=0), "limit must be a whole number from 1 to 100000")
		refused(self, v1(metrics=[TODO], limit=100_001), "limit must be a whole number")
		refused(self, v1(metrics=[TODO], limit="10"), "limit must be a whole number")

	def test_steps(self):
		on = {"key": "n", "label": "N", "step": "s", "aggregate": "count"}
		refused(self, v1(metrics=[on]), "s", "is not a step of this query")
		refused(self, v1(metrics=[on], steps=[]), "must be an object of a step's name")
		refused(self, v1(metrics=[on], steps={"s": {"metrics": [TODO], "version": 1}}), 'steps["s"].version')
		refused(self, v1(metrics=[on], steps={"s": {"metrics": [TODO], "steps": {}}}), 'steps["s"].steps')
		refused(self, v1(metrics=[on], steps={"s": {"metrics": [on]}}), "reads itself")
		refused(self, v1(metrics=[on], steps={"x" * 141: {"metrics": [TODO]}}), "longer than 140")
		chain = {f"s{i}": {"metrics": [{**on, "step": f"s{i + 1}"}]} for i in range(4)}
		chain["s4"] = {"metrics": [TODO]}
		refused(self, v1(metrics=[{**on, "step": "s0"}], steps=chain), "nest more than 3 deep")
		# a step nobody reads is still checked
		refused(
			self, v1(metrics=[TODO], steps={"s": {"metrics": [{**on, "step": "t"}]}}), "t", "is not a step"
		)

	def test_a_dataset_is_named_beside_a_doctype(self):
		amount = {"key": "a", "label": "A", "dataset": "Orders", "aggregate": "sum", "field": "amount"}
		spec = parse({"version": CURRENT_VERSION, "metrics": [amount]})
		self.assertEqual(spec.metrics[0].dataset, "Orders")
		self.assertEqual(dump(spec), {"version": 2, "metrics": [amount]})
		refused(self, v1(metrics=[{**amount, "doctype": "ToDo"}]), "needs one of doctype, step and dataset")
		refused(
			self,
			v1(metrics=[{**amount, "step": "s"}], steps={"s": {"metrics": [TODO]}}),
			"needs one of doctype, step and dataset",
		)
		refused(self, v1(metrics=[{**amount, "parent_doctype": "ToDo"}]), "a Dataset has no parent_doctype")
		refused(self, v1(metrics=[{**amount, "currency": "USD"}]), "says its currency in its Currency column")
		refused(self, v1(metrics=[{**amount, "dataset": ""}]), "dataset must be a text")
		rows = parse_rows({"version": 2, "source": {"dataset": "Orders"}})
		self.assertEqual(rows.source.dataset, "Orders")
		self.assertEqual(dump_rows(rows), {"version": 2, "source": {"dataset": "Orders"}})
		with self.assertRaisesRegex(SpecError, "needs one of doctype, step and dataset"):
			parse_rows({"version": 2, "source": {"dataset": "Orders", "doctype": "ToDo"}})
		frappe.clear_last_message()
		# a saved Metric reads a Dataset as it reads a DocType
		stored = {"version": 2, "dataset": "Orders", "aggregate": "count"}
		self.assertEqual(dump_stored_metric(parse_stored_metric(stored, "Orders Count")), stored)
		# what names no Dataset is still stored at version 1, which every earlier site reads
		self.assertEqual(dump(parse(v1(metrics=[TODO])))["version"], 1)
		self.assertEqual(dump_rows(parse_rows(ROWS_EXAMPLES["doctype"]))["version"], 1)

	def test_rows_and_steps_sent_alone(self):
		rows = parse_rows(
			v1(
				source={"doctype": "Sales Invoice Item", "parent_doctype": "Sales Invoice"},
				columns=["item_code", "parent.customer"],
				filters=[["qty", ">", 1]],
				order_by=[{"by": "item_code", "order": "desc"}],
			)
		)
		self.assertEqual(rows.source.parent_doctype, "Sales Invoice")
		self.assertEqual(rows.columns, ("item_code", "parent.customer"))
		for bad, words in (
			(v1(source={}), "needs one of doctype, step and dataset"),
			(v1(source={"doctype": "A", "step": "s"}), "needs one of doctype, step and dataset"),
			(v1(source={"step": "s"}), "is not a step"),
			(v1(source={"doctype": "A"}, columns=["a b"]), "columns[0]"),
			(v1(source={"doctype": "A"}, related=[EXAMPLES["related"]["related"][0]] * 2), "used twice"),
			(v1(source={"doctype": "A"}, group_by=["a"]), "a rows query"),
			({"source": {"doctype": "A"}}, "version"),
		):
			with self.subTest(bad), self.assertRaises(SpecError) as caught:
				parse_rows(bad)
			frappe.clear_last_message()
			self.assertIn(words, str(caught.exception))
		self.assertEqual(set(parse_steps({"s": {"metrics": [TODO]}})), {"s"})
		with self.assertRaises(SpecError):
			parse_steps({"s": {"metrics": [{"key": "n", "step": "t", "aggregate": "count"}]}})
		frappe.clear_last_message()


class TestSpecVersions(IntegrationTestCase):
	def test_a_newer_or_unknown_version_is_refused(self):
		refused(self, {"version": NEWER, "metrics": [TODO]}, f"version {NEWER}", "newer")
		refused(self, {"version": 0, "metrics": [TODO]}, "version 0 cannot be read")
		refused(self, {"version": "1", "metrics": [TODO]}, "whole number")
		refused(self, {"version": True, "metrics": [TODO]}, "whole number")

	def test_an_older_version_is_upgraded_one_version_at_a_time(self):
		"""A made-up version 0 that called `time` `when`, and a version 2 that is this one; the
		parser reads both through `UPGRADES`."""
		seen = []

		def from_0(value):
			seen.append(0)
			value["time"] = value.pop("when")
			return value

		def from_1(value):
			seen.append(1)
			return value

		with (
			patch.dict(spec_module.UPGRADES["query"], {0: Upgrade(from_0), 1: Upgrade(from_1)}),
			patch.object(spec_module, "CURRENT_VERSION", 2),
		):
			old = {"version": 0, "metrics": [TODO], "when": {"interval": "month"}}
			spec = parse(old)
			self.assertEqual(seen, [0, 1])
			self.assertEqual(spec.interval, "month")
			# what the caller sent is not changed
			self.assertIn("when", old)
			# nothing it holds is newer than version 1, so version 1 still reads it
			self.assertEqual(dump(spec)["version"], 1)

	def test_every_case_reads_as_this_version(self):
		"""Each spec of `cases/*.json`, as its Chart stores it: read, stored again, and read the same."""
		from frappe.analytics.tests.test_cases import load_cases

		cases = load_cases()
		self.assertTrue(cases)
		for case in cases:
			for entry in case["specs"]:
				with self.subTest(case["id"], spec=entry["name"]):
					stored = parse_stored(entry["spec"], entry["chart_type"])
					again = dump_stored(stored, entry["chart_type"])
					self.assertEqual(again["version"], 1)
					self.assertEqual(parse_stored(again, entry["chart_type"]), stored)


# a rows query and a chart's options of each shape, as `dump_rows` and `dump_options` write them
ROWS_EXAMPLES = {
	"doctype": {
		"version": 1,
		"source": {"doctype": "Sales Invoice Item", "parent_doctype": "Sales Invoice"},
		"columns": ["item_code", "parent.customer"],
		"filters": [["docstatus", "=", 1]],
		"related": [
			{"key": "notes", "label": "Notes", "doctype": "Note", "link_field": "item", "aggregate": "count"}
		],
		"order_by": [{"by": "item_code", "order": "desc"}],
	},
	"new columns": {
		"version": 1,
		"source": {"doctype": "Sales Order"},
		"columns": [
			"name",
			"order_month",
			"order_hour",
			"order_day",
			"order_week",
			"order_quarter",
			"order_year",
		],
		"calculated": [
			{"key": "order_month", "label": "Month", "period": "transaction_date", "interval": "month"},
			{"key": "order_hour", "period": "creation", "interval": "hour"},
			{"key": "order_day", "period": "creation", "interval": "day"},
			{"key": "order_week", "period": "creation", "interval": "week"},
			{"key": "order_quarter", "period": "creation", "interval": "quarter"},
			{"key": "order_year", "period": "creation", "interval": "year"},
		],
		"filters": [{"any": [["status", "=", "Closed"], ["order_month", "=", "2026-03-01"]]}],
		"order_by": [{"by": "order_month", "order": "asc"}],
	},
	"list": {
		"version": 1,
		"source": {"doctype": "ToDo"},
		"columns": ["name", "status"],
		"date_field": "date",
		"time": {"range": {"last": 3, "unit": "month"}},
		"limit": 100,
	},
	"step": {
		"version": 1,
		"source": {"step": "by customer"},
		"steps": {"by customer": {"metrics": [TODO], "group_by": ["owner"], "limit": 5}},
	},
	"dataset": {"version": 2, "source": {"dataset": "Online Orders"}, "columns": ["region", "amount"]},
}
# what the Chart tab writes on every type
CHART_TAB = {
	"title": "Sales",
	"description": "Net of returns",
	"x_label": "Month",
	"y_label": "Net",
	"y_min": 0,
	"show_values": True,
	"show_legend": False,
	"show_period": False,
	"explore": {"steps": [], "at": 0},
}
OPTIONS_EXAMPLES = {
	"Bar": {
		"version": 1,
		**CHART_TAB,
		"stacked": "percent",
		"color": "#2490ef",
		"palette": "sequential",
		"max_series": 5,
		"series": {"net": {"type": "bar", "color": "green"}, "share": {"type": "line", "axis": "y2"}},
		"reference_lines": [{"value": 25000000, "label": "Target"}],
		"axis_to_range_end": True,
	},
	"Row": {
		"version": 1,
		**CHART_TAB,
		"stacked": "percent",
		"color": "red",
		"palette": "categorical",
		"max_series": 3,
		"series": {"net": {"color": "light_blue"}},
		"reference_lines": [{"value": 3}],
	},
	"Line": {
		"version": 1,
		**CHART_TAB,
		"color": "red",
		"palette": "diverging",
		"max_series": 3,
		"y_min": 10.5,
		"area": True,
		"stacked": "percent",
		"series": {"net": {"type": "area", "axis": "y"}},
		"reference_lines": [{"value": 0.5, "label": "Half"}, {"value": 1}],
		"axis_to_range_end": False,
	},
	"Donut": {"version": 1, **CHART_TAB, "palette": "sequential", "max_series": 4, "shape": "half"},
	# a funnel draws what every type draws, nothing of its own (ticket 224)
	"Funnel": {"version": 4, **CHART_TAB},
	"Number": {"version": 1, **CHART_TAB, "color": "green", "sparkline": False},
	"Table": {
		"version": 5,
		**CHART_TAB,
		"totals": False,
		"color_scale": {"net": "sequential", "share": "diverging"},
		"across": "period",
		"total_column": True,
		"filter_row": True,
		"trend": ["net"],
	},
	"List": {
		"version": 1,
		"title": "Open",
		"description": "Mine",
		"show_period": False,
		"explore": {"steps": [], "at": 0},
	},
}
# what reaches the places EXAMPLES do not
MORE_EXAMPLES = {
	"n periods back, the first related, a day before today": {
		"version": 2,
		"metrics": [
			{**TODO, "date_field": "date", "offset": {"periods": 3}},
			{**TODO, "key": "c", "date_field": "date", "show_as": "change", "compare": {"periods": 2}},
		],
		"time": {"interval": "month"},
		"filters": [["date", "<=", {"ago": 30, "unit": "day"}]],
		"related": [
			{
				"key": "first_note",
				"label": "First Note",
				"doctype": "Note",
				"link_field": "title",
				"aggregate": "first",
				"field": "title",
				"order_by": "notify_on_every_login",
			}
		],
	},
	"a count of a dataset's rows that point here": {
		"version": 2,
		"metrics": [{"key": "n", "dataset": "Accounts", "aggregate": "count"}],
		"related": [{"key": "bills", "dataset": "Bills", "link_field": "account", "aggregate": "count"}],
	},
	"calendar": v1(
		metrics=[
			{**TODO, "date_field": "date", "precision": 1, "format": "percent", "show_as": "running_total"}
		],
		time={"interval": "quarter", "range": {"calendar": "previous", "unit": "quarter"}},
		filters=[["date", "is", "set"]],
	),
	"own order": v1(
		metrics=[TODO],
		group_by=["status"],
		order_by=[{"by": "status", "values": ["Open", None, "Closed"], "order": "desc"}],
	),
	"the rest as other": v1(metrics=[TODO], group_by=["status"], limit=3, other=True),
	# the rows a limit keeps, ranked apart from the order they show in (ticket 234)
	"ranked apart from its order": {
		"version": 5,
		"metrics": [TODO],
		"group_by": ["status"],
		"order_by": [{"by": "status", "order": "asc"}],
		"limit": 3,
		"rank_by": [{"by": "todos", "order": "desc"}],
	},
	# a number whose field does not say its currency, said where it is read
	"said currency": v1(
		metrics=[
			{**TODO, "aggregate": "sum", "field": "stock_value", "format": "currency", "currency": "INR"}
		]
	),
	"years": v1(
		metrics=[
			{"metric": "Net Sales", "show_as": "change"},
			{"key": "f", "label": "F", "formula": "{net_sales} * 2", "precision": 0, "show_as": "change"},
		],
		time={"interval": "year", "range": {"last": 2, "unit": "year"}},
	),
	# a balance, a year before and a change against it (ticket 193)
	"balances": {
		"version": 2,
		"metrics": [
			{**TODO, "aggregate": "sum", "field": "priority", "date_field": "date", "over_time": "to_date"},
			{**TODO, "key": "before", "date_field": "date", "offset": "year"},
			{**TODO, "key": "change", "date_field": "date", "compare": "year", "show_as": "change"},
			{"metric": "Net Sales", "offset": "previous"},
			{"key": "growth", "metric": "Net Sales", "compare": "previous", "show_as": "percent_change"},
			{"key": "f", "label": "F", "formula": "{net_sales} * 2", "compare": "year", "show_as": "change"},
		],
		"time": {"interval": "month"},
	},
}
# a Number card's change against a year before
NUMBER_AGAINST_A_YEAR = {"version": 2, "compare": "year"}


# what `Dashboard.filters_json` stores
DASHBOARD_FILTERS = {"version": 1, "filters": [{"label": "Company", "fieldname": "company"}]}
# a dashboard whose Number cards all compare with a year before (32 B)
DASHBOARD_COMPARE = {"version": 2, "filters": [], "compare": "year"}


def places_read(read, value) -> set[str]:
	"""The places and values of `KEY_VERSIONS` that `read(value)` meets."""
	seen = set()
	token = spec_module._seen.set(seen)
	try:
		read(value)
	finally:
		spec_module._seen.reset(token)
	return seen


# what a Metric stores, of each shape
STORED_METRICS = {
	"stored aggregate": {"version": 1, "doctype": "ToDo", "aggregate": "count", "good_direction": "higher"},
	# another Metric narrowed (a variant), and a share of one, "only where" on both sides (ticket 217)
	"stored variant": {"version": 3, "metric": "Net Sales", "filters": [["status", "=", "Paid"]]},
	# the same rows, another value (ticket 220, C4)
	"stored other value": {"version": 3, "metric": "Net Sales", "aggregate": "sum", "field": "grand_total"},
	"stored share": {
		"version": 3,
		"formula": "{p} / {w}",
		"parts": [
			{"metric": "Net Sales", "key": "p", "filters": [["status", "=", "Paid"]]},
			{"metric": "Net Sales", "key": "w"},
		],
		"format": "percent",
		"filters": [["is_return", "=", 0]],
	},
	"stored formula": {
		"version": 1,
		"formula": "{a} / 2",
		"parts": [{"metric": "Net Sales", "key": "a"}],
		"good_direction": "lower",
	},
	"stored balance": {
		"version": 2,
		"doctype": "ToDo",
		"aggregate": "count",
		"date_field": "date",
		"over_time": "to_date",
	},
	"stored on a dataset": {
		"version": 2,
		"dataset": "Online Orders",
		"aggregate": "sum",
		"field": "amount",
		"date_field": "order_date",
	},
	"stored in one currency": {
		"version": 2,
		"dataset": "Online Orders",
		"aggregate": "sum",
		"field": "amount",
		"date_field": "order_date",
		"convert": {"to": "USD", "rates": {"dataset": "Rates"}},
	},
	"stored in one currency from a DocType of rates": {
		"version": 2,
		"doctype": "Sales Invoice",
		"aggregate": "sum",
		"field": "base_net_total",
		"date_field": "posting_date",
		"convert": {"to": "USD", "rates": {"doctype": "Currency Exchange"}},
	},
	# ticket 223: a level stated for each month, read at each period's last month with rows
	"a snapshot by month": {
		"version": 4,
		"doctype": "Sales Invoice",
		"aggregate": "sum",
		"field": "base_net_total",
		"date_field": "posting_date",
		"over_time": "snapshot",
		"grain": "month",
	},
}


def every_reader():
	"""Each example with what reads it."""
	for name, value in {**EXAMPLES, **MORE_EXAMPLES}.items():
		yield name, parse, value
	for name, value in ROWS_EXAMPLES.items():
		yield name, parse_rows, value
	for chart_type, value in OPTIONS_EXAMPLES.items():
		yield chart_type, lambda v, t=chart_type: parse_options(v, t), value
	# what a Chart of each type holds
	yield "stored list", lambda v: parse_stored(v, "List"), ROWS_EXAMPLES["doctype"]
	yield "stored bar", lambda v: parse_stored(v, "Bar"), EXAMPLES["saved"]
	yield "dashboard filters", parse_dashboard_filters, DASHBOARD_FILTERS
	yield "dashboard compare", parse_dashboard_compare, DASHBOARD_COMPARE
	yield "number against a year", lambda v: parse_options(v, "Number"), NUMBER_AGAINST_A_YEAR
	# the column a click opens a figure by (R493)
	for chart_type in ("Bar", "Row", "Line", "Donut", "Table", "Number"):
		yield (
			f"{chart_type} opened by",
			lambda v, t=chart_type: parse_options(v, t),
			{"version": 5, "drill_by": "customer.territory"},
		)
	# what a Metric holds
	for name, value in STORED_METRICS.items():
		yield name, lambda v: parse_stored_metric(v, "N"), value


class TestTheVersionOnSave(IntegrationTestCase):
	"""A stored value's version is the lowest version of Frappe that reads it (`KEY_VERSIONS`)."""

	def test_the_readers_read_only_the_table(self):
		reached = set()
		for name, read, value in every_reader():
			for place in places_read(read, value):
				reached.add(place)
				with self.subTest(name, place=place), patch.dict(spec_module.KEY_VERSIONS):
					del spec_module.KEY_VERSIONS[place]
					self.assertRaises(SpecError, read, value)
					frappe.clear_last_message()
		keys = {p for p in spec_module.KEY_VERSIONS if "=" not in p}
		self.assertEqual(sorted(keys - reached), [], "a key no example reads")
		choices = {p.split("=")[0] for p in spec_module.KEY_VERSIONS if "=" in p}
		self.assertEqual(sorted(choices - {p.split("=")[0] for p in reached if "=" in p}), [])
		# every value of a choice, read or not by an example, is accepted only with its entry
		for pair in (p for p in spec_module.KEY_VERSIONS if "=" in p):
			place, value = pair.split("=", 1)
			with self.subTest(pair):
				self.assertEqual(spec_module._choice(value, place, "x"), value)
				with patch.dict(spec_module.KEY_VERSIONS), self.assertRaises(SpecError):
					del spec_module.KEY_VERSIONS[pair]
					spec_module._choice(value, place, "x")
				frappe.clear_last_message()

	def test_rows_and_options_round_trip(self):
		for name, value in ROWS_EXAMPLES.items():
			with self.subTest(name):
				self.assertEqual(dump_rows(parse_rows(value)), value)
		for chart_type, value in OPTIONS_EXAMPLES.items():
			with self.subTest(chart_type):
				self.assertEqual(dump_options(parse_options(value, chart_type), chart_type), value)
				# options stored before they had a version are version 1
				unversioned = {k: v for k, v in value.items() if k != "version"}
				self.assertEqual(parse_options(json.dumps(unversioned), chart_type), unversioned)
		colors = {"version": 1, "palette": ["red", "#2490ef"]}
		self.assertEqual(dump_options(parse_options(colors, "Donut"), "Donut"), colors)
		self.assertEqual(parse_options("", "Bar"), {})
		self.assertEqual(dump_options({"version": 1}, "Bar"), {})

	def test_dump_writes_the_lowest_version(self):
		"""Under a next version that adds the hour, a new timespan and a palette: what uses none of
		them is still stored as version 1, which every site reads."""
		added = dict.fromkeys(
			("time.interval=hour", "filter.timespan=last 3 days", "options.Bar.palette=warm"), NEWER
		)
		with as_next_version(added):
			hourly = v1(metrics=[TODO], time={"interval": "hour"})
			self.assertEqual(dump(parse(v1(metrics=[TODO], time={"interval": "day"})))["version"], 1)
			self.assertEqual(dump(parse(hourly))["version"], NEWER)
			self.assertEqual(dump(parse({**hourly, "version": NEWER}))["version"], NEWER)
			# a newer value inside a step is newer too
			stepped = v1(
				metrics=[{"key": "n", "label": "N", "step": "s", "aggregate": "count"}],
				steps={"s": {"metrics": [TODO], "time": {"interval": "hour"}}},
			)
			self.assertEqual(dump(parse(stepped))["version"], NEWER)
			rows = ROWS_EXAMPLES["doctype"]
			self.assertEqual(dump_rows(parse_rows(rows))["version"], 1)
			recent = {**rows, "filters": [["creation", "timespan", "last 3 days"]]}
			self.assertEqual(dump_rows(parse_rows(recent))["version"], NEWER)
			self.assertEqual(dump_options({"palette": "sequential"}, "Bar")["version"], 1)
			self.assertEqual(dump_options({"palette": "warm"}, "Bar")["version"], NEWER)

	def test_an_upgrade_runs_once(self):
		"""Each registered upgrade turns its example into the one it says, stores it above the
		version it upgrades from, and does not run on what it wrote; one that only lets a version be
		read as it is changes nothing. A made-up next version of each kind shows the test catches an
		upgrade whose `writes` misses a place."""
		weekly = v1(metrics=[TODO], time={"interval": "week"})
		made_up = {
			"query": (
				"time.interval=iso_week",
				lambda v: {**v, "time": {**v["time"], "interval": "iso_week"}},
				weekly,
				{**weekly, "version": NEWER, "time": {"interval": "iso_week"}},
			),
			"rows": (
				"order.order=descending",
				lambda v: {**v, "order_by": [{**o, "order": "descending"} for o in v["order_by"]]},
				ROWS_EXAMPLES["doctype"],
				{
					**ROWS_EXAMPLES["doctype"],
					"version": NEWER,
					"order_by": [{"by": "item_code", "order": "descending"}],
				},
			),
			"options": (
				"options.Bar.palette=blues",
				lambda v: {**v, "palette": "blues"},
				{"palette": "sequential"},
				{"version": NEWER, "palette": "blues"},
			),
		}
		for kind, upgrades in spec_module.UPGRADES.items():
			for n, upgrade in upgrades.items():
				with self.subTest(kind, version=n):
					self.assertTrue(check_upgrade(kind, n, upgrade))
		for kind, (place, rewrite, before, after) in made_up.items():
			with self.subTest(kind):
				calls = []

				def counted(value, rewrite=rewrite):
					calls.append(1)
					return rewrite(value)

				upgrade = Upgrade(counted, writes=(place,), before=before, after=after)
				with as_next_version({place: NEWER}, {kind: upgrade}):
					self.assertTrue(check_upgrade(kind, CURRENT_VERSION, upgrade))
					self.assertEqual(len(calls), 1)
				# the same upgrade with its place left at version 1: stored as 1, upgraded again
				with as_next_version({place: 1}, {kind: upgrade}):
					self.assertFalse(check_upgrade(kind, CURRENT_VERSION, upgrade))

	def test_released_versions_are_frozen(self):
		"""No entry at or below a released version differs from that version's snapshot."""
		path = frappe.get_app_path("frappe", "analytics", "versions.json")
		if not os.path.exists(path):
			self.skipTest("no version has been released")
		with open(path) as f:
			released = {int(v): set(places) for v, places in json.load(f).items()}
		last = max(released)
		for place, version in spec_module.KEY_VERSIONS.items():
			if version <= last:
				with self.subTest(place):
					self.assertIn(place, released[version])
		for version, places in released.items():
			for place in places:
				self.assertEqual(spec_module.KEY_VERSIONS.get(place), version, place)

	def test_a_newer_value_is_refused_by_what_this_version_cannot_read(self):
		message = refused(self, {"version": NEWER, "metrics": [TODO], "pivot": []}, "newer version")
		self.assertIn("<strong>pivot</strong> is not a key of a query", message)
		self.assertNotIn("Use one of", message)
		refused(
			self, {"version": NEWER, "metrics": [TODO]}, f"version {NEWER}", f"reads up to {CURRENT_VERSION}"
		)
		for value, words in (
			({"version": NEWER, "show_values": "always"}, "options.show_values must be true or false"),
			({"version": NEWER, "trend_line": True}, "options.trend_line"),
		):
			with self.subTest(words), self.assertRaises(SpecError) as caught:
				parse_options(value, "Bar")
			frappe.clear_last_message()
			self.assertIn("This chart's drawing was made by a newer version of Frappe", str(caught.exception))
			self.assertIn(words, str(caught.exception))

	def test_a_series_colour_is_a_name_the_chart_draws(self):
		"""The colours `options.series` stores are chart_config.js's SERIES_COLORS, in its order."""
		source = (
			Path(frappe.get_app_path("frappe")) / "analytics/page/insights/chart/chart_config.js"
		).read_text()
		block = source.split("export const SERIES_COLORS = [")[1].split("]")[0]
		self.assertEqual(re.findall(r'"([a-z_]+)"', block), list(spec_module.values_at("chart_series.color")))

	def test_the_chart_tab_knows_the_keys_each_type_draws(self):
		"""The Chart tab drops, on a change of type, what the new type does not draw: its list is
		this table's."""
		source = (
			Path(frappe.get_app_path("frappe")) / "analytics/page/insights/builder_shell/chart_options.js"
		).read_text()
		block = source.split("// OPTION_KEYS:start")[1].split("// OPTION_KEYS:end")[0]
		block = block[block.index("{") : block.rindex("}") + 1]
		tab = json.loads(
			re.sub(
				r",(\s*[}\]])",
				r"\1",
				re.sub(r'([{,]\s*)([A-Za-z*]+|"\*"):', lambda m: f'{m[1]}"{m[2].strip(chr(34))}":', block),
			)
		)
		for chart_type in ("Number", "Line", "Bar", "Row", "Donut", "Funnel", "Table"):
			with self.subTest(chart_type):
				self.assertEqual(
					set(tab["*"]) | set(tab[chart_type]), set(spec_module.keys_at(f"options.{chart_type}"))
				)

	def test_the_chart_cases_options_read(self):
		"""The Chart tab's cases (ticket 103) store their options as the reader takes them."""
		cases = Path(frappe.get_app_path("frappe")) / "analytics/tests/cases"
		for case_id, name in (
			("DK16", "main"),
			("UR36", "main"),
			("UR38", "area"),
			("UR38", "table"),
			("RP-C4", "main"),
		):
			entry = next(
				e for e in json.loads((cases / f"{case_id}.json").read_text())["specs"] if e["name"] == name
			)
			with self.subTest(f"{case_id}/{name}"):
				self.assertEqual(
					parse_options(entry["chart_options"], entry["chart_type"]), entry["chart_options"]
				)

	def test_the_options_reader_refuses_what_its_type_does_not_draw(self):
		for value, chart_type, words in (
			({"limit": 5}, "Bar", "use max_series"),
			({"stacked": "normalized"}, "Bar", "is not a value of options.stacked"),
			({"stacked": True}, "Donut", "is not a key of a Donut chart's options"),
			({"series": {"net": {"type": "pie"}}}, "Bar", "is not a value of options.series.net.type"),
			(
				{"series": {"net": {"axis": "y2"}}},
				"Row",
				"a Row chart draws each series as a bar on one axis",
			),
			(
				{"series": {"net": {"type": "line"}}},
				"Row",
				"a Row chart draws each series as a bar on one axis",
			),
			({"series": {"Net": {"type": "bar"}}}, "Bar", "must be lower-case letters"),
			({"series": {"net": {"mark": "bar"}}}, "Line", "options.series.net.mark"),
			({"series": {"net": {"color": "#00ff00"}}}, "Bar", "is not a value of options.series.net.color"),
			({"reference_lines": [{"label": "Target"}]}, "Bar", "options.reference_lines[0] needs a value"),
			({"reference_lines": [{"value": "a lot"}]}, "Bar", "must be a number"),
			({"reference_lines": [{"value": 1}] * 6}, "Line", "takes at most 5"),
			({"reference_lines": []}, "Line", "needs at least 1"),
			({"shape": "pie"}, "Donut", "is not a value of options.shape"),
			({"totals": "yes"}, "Table", "must be true or false"),
			({"total_column": 1}, "Table", "must be true or false"),
			({"across": "Status"}, "Table", "must be lower-case letters"),
			({"across": "status"}, "Bar", "is not a key of a Bar chart's options"),
			({"color_scale": {"net": "warm"}}, "Table", "'warm'"),
			({"filter_row": "yes"}, "Table", "must be true or false"),
			({"filter_row": True}, "Bar", "is not a key of a Bar chart's options"),
			({"trend": "net"}, "Table", "must be a list"),
			({"trend": []}, "Table", "needs at least 1"),
			({"trend": ["Net"]}, "Table", "must be lower-case letters"),
			({"trend": ["net", "net"]}, "Table", "names a value twice"),
			({"trend": ["net"]}, "Line", "is not a key of a Line chart's options"),
			({"area": True}, "Bar", "is not a key of a Bar chart's options"),
			({"max_series": 5}, "Number", "is not a key of a Number chart's options"),
			({"palette": "warm"}, "Donut", "'warm'"),
			({"colors": ["red"]}, "Bar", "options.colors"),
			({"version": 1, "explore": []}, "Bar", "options.explore must be an object"),
			({"explore": {"steps": {}}}, "Bar", "options.explore.steps must be a list"),
			({"explore": {"steps": [{}], "at": 1}}, "Bar", "options.explore.at"),
			({"explore": {"steps": [], "spec": {}}}, "Bar", "is not a key of options.explore"),
			({"title": "x"}, "Pie", "is not a chart type"),
			("[1]", "Bar", "must be an object"),
			("{", "Bar", "valid JSON"),
		):
			with self.subTest(value), self.assertRaises(SpecError) as caught:
				parse_options(value, chart_type)
			frappe.clear_last_message()
			self.assertIn(words, str(caught.exception))


def as_next_version(places: dict, upgrades: dict | None = None):
	"""A made-up next version: `places` at their versions, `upgrades` by kind from this version (the
	others read as they are)."""
	from contextlib import ExitStack

	stack = ExitStack()
	stack.enter_context(patch.object(spec_module, "CURRENT_VERSION", NEWER))
	stack.enter_context(patch.dict(spec_module.KEY_VERSIONS, places))
	stack.enter_context(
		patch.dict(
			spec_module.UPGRADES,
			{
				kind: {
					**done,
					CURRENT_VERSION: (upgrades or {}).get(kind) or Upgrade(spec_module.as_it_is),
				}
				for kind, done in spec_module.UPGRADES.items()
			},
		)
	)
	return stack


def check_upgrade(kind: str, n: int, upgrade: Upgrade) -> bool:
	"""The upgrade gives its `after` from its `before`, stores it above version n, and reading
	what it wrote does not run it again. One that writes nothing lets version n be read as it is:
	its example reads and is stored the same."""
	read, write = {
		"query": (parse, dump),
		"rows": (parse_rows, dump_rows),
		"options": (lambda v: parse_options(v, "Bar"), lambda o: dump_options(o, "Bar")),
		"dashboard_filters": (parse_dashboard_filters, dump_dashboard_filters),
		"metric": (
			lambda v: parse_stored_metric(v, "Example"),
			lambda m: dump_stored_metric(m),
		),
	}[kind]
	if any(spec_module.KEY_VERSIONS.get(place) != n + 1 for place in upgrade.writes):
		return False
	after = write(read(upgrade.before))
	if not upgrade.writes:
		return upgrade.rewrite(dict(upgrade.before)) == upgrade.before and after == upgrade.after
	if after != upgrade.after or after["version"] <= n:
		return False
	calls = []
	original = spec_module.UPGRADES[kind][n]
	spec_module.UPGRADES[kind][n] = Upgrade(lambda v: calls.append(1) or original.rewrite(v), *original[1:])
	try:
		read(after)
	finally:
		spec_module.UPGRADES[kind][n] = original
	return not calls


def _metric(name, spec):
	if frappe.db.exists("Metric", name):
		frappe.delete_doc("Metric", name, force=True)
	return frappe.get_doc(metric_doc(name, spec)).insert()


def _formula(formula: str, *names: str, **more) -> dict:
	"""A formula over saved Metrics, each named in `formula` by its key, `{a}`, `{b}`..."""
	return {
		"formula": formula,
		"parts": [{"metric": n, "key": k} for n, k in zip(names, "abcdef", strict=False)],
		**more,
	}


def _parts(name) -> list[str]:
	return [p["metric"] for p in json.loads(frappe.db.get_value("Metric", name, "spec"))["parts"]]


class TestMetricIntegrity(IntegrationTestCase):
	"""A Metric in use cannot be deleted, and a rename leaves every chart, formula and dashboard
	that names it working."""

	OLD, NEW, FORMULA = "Spec Test Open ToDos", "Spec Test Open Tasks", "Spec Test Share Open"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))

	def setUp(self):
		frappe.set_user("Administrator")
		for name in (self.OLD, self.NEW, self.FORMULA, "Spec Test All ToDos", "Spec Test Loop"):
			if frappe.db.exists("Metric", name):
				frappe.db.delete("Metric", name)
		frappe.db.delete("ToDo", {"description": MARK})
		for status in ("Open", "Open", "Closed"):
			frappe.get_doc(
				{"doctype": "ToDo", "description": MARK, "status": status, "date": "2026-01-15"}
			).insert()
		todos = {"doctype": "ToDo", "aggregate": "count", "date_field": "date"}
		_metric(self.OLD, {**todos, "filters": [["status", "=", "Open"], ["description", "=", MARK]]})
		_metric("Spec Test All ToDos", {**todos, "filters": [["description", "=", MARK]]})
		_metric(self.FORMULA, _formula("{a} / {b}", self.OLD, "Spec Test All ToDos", format="percent"))
		# as an object with show_as, inside a formula's parts, and in a step
		self.chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "Spec test chart",
				"chart_type": "Line",
				"spec": json.dumps(
					v1(
						metrics=[
							{"metric": self.OLD, "key": "open", "label": "Open", "show_as": "running_total"},
							{
								"key": "left",
								"label": "Left",
								"formula": "{all} - {o}",
								"parts": [
									{"metric": "Spec Test All ToDos", "key": "all"},
									{"metric": self.OLD, "key": "o"},
								],
							},
							{
								"key": "most",
								"label": "Most",
								"step": "by day",
								"aggregate": "max",
								"field": "n",
							},
						],
						order_by=[{"by": "open", "order": "desc"}],
						steps={
							"by day": {
								"metrics": [{"metric": self.OLD, "key": "n"}],
								"time": {"interval": "day"},
							}
						},
					)
				),
			}
		).insert()
		self.dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": f"Spec test board {frappe.generate_hash(length=6)}",
				"items": [{"item_type": "Chart", "chart": self.chart.name, "width": "Full"}],
			}
		).insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.delete_doc("Dashboard", self.dashboard.name, force=True)
		frappe.delete_doc("Chart", self.chart.name, force=True)
		for name in (self.FORMULA, self.OLD, self.NEW, "Spec Test All ToDos"):
			if frappe.db.exists("Metric", name):
				frappe.db.delete("Metric", name)
		frappe.db.delete("ToDo", {"description": MARK})

	def values(self, chart):
		result = run(frappe.get_doc("Chart", chart).spec)
		return {c["name"]: [r[i] for r in result["rows"]] for i, c in enumerate(result["columns"])}

	def test_a_metric_in_use_cannot_be_deleted(self):
		with self.assertRaises(frappe.LinkExistsError) as caught:
			frappe.delete_doc("Metric", self.OLD)
		frappe.clear_last_message()
		self.assertIn(self.FORMULA, str(caught.exception))
		self.assertIn("Spec test chart", str(caught.exception))
		self.assertTrue(frappe.db.exists("Metric", self.OLD))
		from frappe.analytics.page.insights.api import where_used

		used = where_used(self.OLD)
		self.assertEqual(used["metrics"], [self.FORMULA])
		self.assertEqual(used["dashboards"], [{"name": self.dashboard.name}])
		self.assertEqual(
			[(c["name"], c["title"]) for c in used["charts"]], [(self.chart.name, "Spec test chart")]
		)
		self.assertNotIn("unread", used)
		# a chart the user may not read is counted, so the Delete confirm says the Metric is in use
		# though it cannot name that chart (critic 6 #28)
		from unittest.mock import patch

		real = frappe.has_permission
		with patch.object(
			frappe, "has_permission", lambda doctype, *a, **k: doctype != "Chart" and real(doctype, *a, **k)
		):
			used = where_used(self.OLD)
		self.assertEqual((used["charts"], used["unread"]), ([], 1))
		# once nothing names it, it goes
		frappe.delete_doc("Metric", self.FORMULA)
		frappe.delete_doc("Chart", self.chart.name, force=True)
		self.dashboard.reload()
		frappe.delete_doc("Metric", self.OLD)
		self.assertFalse(frappe.db.exists("Metric", self.OLD))

	def test_a_list_on_a_step_is_a_user_of_its_metric_and_renamed_with_it(self):
		rows = {
			"version": 1,
			"source": {"step": "by status"},
			"columns": ["status", "n"],
			"steps": {"by status": {"metrics": [{"metric": self.OLD, "key": "n"}], "group_by": ["status"]}},
		}
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "Spec test list",
				"chart_type": "List",
				"spec": json.dumps(rows),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		with self.assertRaises(frappe.LinkExistsError) as caught:
			frappe.delete_doc("Metric", self.OLD)
		frappe.clear_last_message()
		self.assertIn("Spec test list", str(caught.exception))
		frappe.rename_doc("Metric", self.OLD, self.NEW)
		chart.reload()
		self.assertEqual(saved_metrics(parse_stored(chart.spec, "List")), {self.NEW})
		self.assertEqual(json.loads(chart.spec)["steps"]["by status"]["metrics"][0]["key"], "n")

	def test_a_rename_rewrites_every_reference_and_breaks_nothing(self):
		before = self.values(self.chart.name)
		self.assertEqual(before["open"], [2])
		frappe.rename_doc("Metric", self.OLD, self.NEW)

		self.assertEqual(_parts(self.FORMULA), [self.NEW, "Spec Test All ToDos"])
		spec = parse(frappe.db.get_value("Chart", self.chart.name, "spec"))
		self.assertEqual(saved_metrics(spec), {self.NEW, "Spec Test All ToDos"})
		# keys stay, so the sort and the result columns are as they were
		self.assertEqual([m.key for m in spec.metrics], ["open", "left", "most"])
		self.assertEqual(spec.metrics[0].show_as, "running_total")
		self.assertEqual(self.values(self.chart.name), before)
		self.assertAlmostEqual(run(v1(metrics=[{"metric": self.FORMULA}]))["rows"][0][0], 200 / 3)
		# the dashboard still shows the chart
		from frappe.analytics.page.insights.api import get_chart_data

		data = get_chart_data(self.chart.name, dashboard=self.dashboard.name)
		self.assertNotIn("locked", data)
		self.assertEqual(data["result"]["rows"][0][0], 2)
		self.assertEqual(json.loads(json.dumps(data["chart"]["spec"]))["metrics"][0]["metric"], self.NEW)
		from frappe.analytics.page.insights.api import where_used

		self.assertEqual(where_used(self.OLD), {"metrics": [], "charts": [], "dashboards": []})
		self.assertEqual(len(where_used(self.NEW)["charts"]), 1)

	def test_a_name_with_pattern_and_json_characters_is_found_where_used(self):
		# charts and formulas are found by LIKE on their text: %, _ and a backslash are matched as
		# themselves, and a quote, a backslash or é as a spec's JSON spells them
		odd = 'Spec Test 50% _ "é" \\ ToDos'
		frappe.rename_doc("Metric", self.OLD, odd)
		self.addCleanup(frappe.db.delete, "Metric", odd)
		self.assertEqual(_parts(self.FORMULA), [odd, "Spec Test All ToDos"])
		spec = parse(frappe.db.get_value("Chart", self.chart.name, "spec"))
		self.assertEqual(saved_metrics(spec), {odd, "Spec Test All ToDos"})
		from frappe.analytics.page.insights.api import where_used

		used = where_used(odd)
		self.assertEqual(used["metrics"], [self.FORMULA])
		self.assertEqual([c["name"] for c in used["charts"]], [self.chart.name])
		self.assertEqual(self.values(self.chart.name)["open"], [2])

	def test_a_rename_reaches_the_explore_steps_kept_with_a_chart(self):
		explore = {
			"steps": [
				{"numbers": [{"kind": "saved", "name": self.OLD}, {"kind": "field", "aggregate": "Count"}]}
			],
			"at": 0,
		}
		frappe.db.set_value(
			"Chart", self.chart.name, "options", json.dumps({"explore": explore, "palette": ["red"]})
		)
		frappe.rename_doc("Metric", self.OLD, self.NEW)
		options = json.loads(frappe.db.get_value("Chart", self.chart.name, "options"))
		self.assertEqual(options["explore"]["steps"][0]["numbers"][0], {"kind": "saved", "name": self.NEW})
		self.assertEqual(options["palette"], ["red"])

	def test_a_rename_rewrites_a_chart_whose_options_this_version_cannot_read(self):
		newer = json.dumps({"version": NEWER, "show_values": "always"})
		frappe.db.set_value("Chart", self.chart.name, "options", newer)
		frappe.rename_doc("Metric", self.OLD, self.NEW)
		self.assertIn(self.NEW, frappe.db.get_value("Chart", self.chart.name, "spec"))
		self.assertEqual(frappe.db.get_value("Chart", self.chart.name, "options"), newer)

	def test_a_spec_changed_without_its_explore_steps_drops_them(self):
		chart = frappe.get_doc("Chart", self.chart.name)
		chart.options = json.dumps({"explore": {"steps": [{"numbers": []}]}, "palette": ["red"]})
		chart.save()
		self.assertIn("explore", json.loads(chart.options))
		# the form or the API changes the spec only: Explore reopens it from the spec
		chart.spec = json.dumps(v1(metrics=[{"metric": self.OLD}]))
		chart.save()
		self.assertEqual(json.loads(chart.options), {"version": 1, "palette": ["red"]})

	def test_a_saved_metric_is_stored_by_its_own_name(self):
		chart = frappe.get_doc("Chart", self.chart.name)
		chart.spec = json.dumps(v1(metrics=[{"metric": self.OLD.lower()}]))
		if frappe.db.db_type != "mariadb":
			# names are case-sensitive here: a name in another case names no Metric
			with self.assertRaises(frappe.DoesNotExistError):
				chart.save()
			frappe.clear_last_message()
			return
		# MariaDB finds a name in another case: the chart keeps the Metric's own
		chart.save()
		self.assertEqual(saved_metrics(parse(chart.spec)), {self.OLD})
		from frappe.analytics.page.insights.api import where_used

		self.assertEqual(len(where_used(self.OLD)["charts"]), 1)

	def test_a_merge_that_would_make_a_formula_name_itself_is_refused(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			frappe.rename_doc("Metric", self.OLD, self.FORMULA, merge=True)
		frappe.clear_last_message()
		self.assertIn("name itself", str(caught.exception))
		self.assertTrue(frappe.db.exists("Metric", self.OLD))

	def test_a_chart_this_version_cannot_read_locks_only_its_card(self):
		other = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "Spec test unreadable",
				"chart_type": "Number",
				"spec": json.dumps(v1(metrics=[{"metric": self.OLD}])),
			}
		).insert()
		self.dashboard.append("items", {"item_type": "Chart", "chart": other.name, "width": "Half"})
		self.dashboard.save()
		frappe.db.set_value("Chart", other.name, "spec", json.dumps({"version": NEWER, "metrics": []}))
		frappe.clear_document_cache("Chart", other.name)
		from frappe.analytics.page.insights.api import get_dashboard, get_dashboard_filter_fields

		try:
			board = get_dashboard(self.dashboard.name)
			locked = {i["chart"]: bool(i.get("locked")) for i in board["items"]}
			self.assertEqual(locked, {self.chart.name: False, other.name: True})
			self.assertEqual(board["usable"], 1)
			self.assertIsInstance(get_dashboard_filter_fields([self.chart.name, other.name]), list)
		finally:
			self.dashboard.reload()
			self.dashboard.items = [i for i in self.dashboard.items if i.chart != other.name]
			self.dashboard.save()
			frappe.db.delete("Chart", other.name)

	def test_adding_a_chart_to_a_dashboard_is_refused_while_insights_is_off(self):
		board = frappe.get_doc("Dashboard", self.dashboard.name)
		self.assertEqual(board.add_chart(self.chart.name), {"added": False})
		with self.change_settings("System Settings", enable_analytics=0):
			with self.assertRaises(frappe.PermissionError):
				board.add_chart(self.chart.name)
		frappe.clear_last_message()

	def test_rename_metric_names_only_saved_metrics(self):
		spec = parse(EXAMPLES["formula"])
		renamed = rename_metric(spec, "Net Sales", "Revenue")
		self.assertEqual(saved_metrics(renamed), {"Revenue", "Orders"})
		self.assertEqual(dump(renamed)["metrics"][0]["parts"][0], {"metric": "Revenue", "key": "a"})
		# a saved metric named by its key keeps the key it had
		self.assertEqual(
			dump(rename_metric(parse(EXAMPLES["saved"]), "Net Sales", "Revenue"))["metrics"],
			[{"metric": "Revenue", "key": "net_sales"}],
		)

	def test_a_metric_stores_a_metric_of_the_spec(self):
		"""A Metric stores the spec's metric or formula with its version; its name is its key and
		label, and it reads back as it was written."""
		stored = {
			"version": 1,
			"doctype": "ToDo",
			"aggregate": "count",
			"filters": [["status", "=", "Open"]],
			"date_field": "date",
			"precision": 1,
			"good_direction": "lower",
		}
		m = parse_stored_metric(json.dumps(stored), "Open ToDos")
		self.assertEqual(
			(m.key, m.label, m.name, m.good_direction), ("open_todos", "Open ToDos", "Open ToDos", "lower")
		)
		self.assertEqual(dump_stored_metric(m), stored)
		formula = {
			"version": 1,
			"formula": "{open} * 100 / {all}",
			"parts": [{"metric": "Open ToDos", "key": "open"}, {"metric": "All ToDos", "key": "all"}],
			"format": "percent",
		}
		self.assertEqual(dump_stored_metric(parse_stored_metric(formula, "Share Open")), formula)
		# a child table's rows, read through the parent named
		child = {"version": 1, "doctype": "Has Role", "parent_doctype": "User", "aggregate": "count"}
		self.assertEqual(parse_stored_metric(child, "Roles").parent_doctype, "User")

	def test_a_stored_metric_refuses_what_its_document_or_its_use_says(self):
		count = {"version": 1, "doctype": "ToDo", "aggregate": "count"}
		for value, words in (
			({**count, "label": "x"}, "its name is its key and its label"),
			({**count, "show_as": "change"}, "a chart that uses it says how it is shown"),
			({"version": 3, "metric": "Open ToDos"}, "with no filters"),
			({"version": 1, "formula": "{a}", "parts": [{**TODO, "key": "a"}]}, "names saved Metrics"),
			({"version": 1, "formula": "{a} + {b}", "parts": [{"metric": "X", "key": "a"}]}, "no part has"),
			({"doctype": "ToDo", "aggregate": "count"}, "needs its version"),
			({**count, "version": NEWER}, "made by a newer version of Frappe"),
		):
			with self.subTest(value), self.assertRaises(SpecError) as caught:
				parse_stored_metric(value, "N")
			frappe.clear_last_message()
			self.assertIn(words, str(caught.exception))

	def test_a_metric_document_is_its_spec_and_what_lists_filter_by(self):
		m = engine.load_metric(self.OLD)
		self.assertEqual(
			(m.key, m.label, m.doctype, m.aggregate, m.date_field, m.name),
			("spec_test_open_todos", self.OLD, "ToDo", "count", "date", self.OLD),
		)
		f = engine.load_metric(self.FORMULA)
		self.assertEqual(f.formula, "{a} / {b}")
		self.assertEqual([p.metric for p in f.parts], [self.OLD, "Spec Test All ToDos"])
		self.assertEqual(f.format, "percent")
		# set from the spec on every save, whatever was sent
		doc = frappe.get_doc("Metric", self.OLD)
		self.assertEqual((doc.type, doc.document_type), ("Aggregate", "ToDo"))
		doc.update({"type": "Formula", "document_type": "User"})
		doc.save()
		self.assertEqual((doc.type, doc.document_type), ("Aggregate", "ToDo"))
		formula = frappe.get_doc("Metric", self.FORMULA)
		self.assertEqual((formula.type, formula.document_type), ("Formula", None))
		# stored in one canonical form
		self.assertEqual(json.loads(doc.spec)["version"], 1)

	def test_a_metric_of_a_newer_version_is_refused_by_name(self):
		frappe.db.set_value(
			"Metric",
			self.OLD,
			"spec",
			json.dumps({"version": NEWER, "doctype": "ToDo", "aggregate": "median"}),
		)
		frappe.clear_document_cache("Metric", self.OLD)
		with self.assertRaises(SpecError) as caught:
			engine.load_metric(self.OLD)
		frappe.clear_last_message()
		self.assertIn("made by a newer version of Frappe", str(caught.exception))

	def test_the_metric_form_refuses(self):
		todo = {"doctype": "ToDo"}
		for spec, words in (
			({**todo, "aggregate": "sum"}, "field must be a field name"),
			({**todo, "aggregate": "sum", "field": "nope"}, "has no field"),
			({**todo, "aggregate": "count", "filters": {"a": 1}}, "must be a list"),
			({**todo, "aggregate": "count", "parent_doctype": "User"}, "not a child table"),
			(_formula("{a} + 1", "Spec Test Bad"), "its own metric"),
			(_formula("{a} + 1", "No Such Metric"), "does not exist"),
			(_formula("{a} ** 2", self.OLD), "Invalid formula"),
		):
			with self.subTest(spec), self.assertRaises(frappe.ValidationError) as caught:
				frappe.get_doc(metric_doc("Spec Test Bad", spec)).insert()
			frappe.clear_last_message()
			self.assertIn(words, str(caught.exception))
		with self.assertRaises(frappe.ValidationError) as caught:
			frappe.get_doc({"doctype": "Metric", "metric_name": "Spec Test Bad"}).insert()
		frappe.clear_last_message()
		self.assertIn("needs a spec", str(caught.exception))

	def test_a_formula_cannot_reach_its_own_metric_through_another(self):
		loop = _metric("Spec Test Loop", _formula("{a} + 1", self.FORMULA))
		try:
			formula = frappe.get_doc("Metric", self.FORMULA)
			formula.spec = json.dumps({"version": 1, **_formula("{a} * 2", loop.name)})
			with self.assertRaises(frappe.ValidationError) as caught:
				formula.save()
			frappe.clear_last_message()
			self.assertIn("its own metric", str(caught.exception))
		finally:
			frappe.db.delete("Metric", loop.name)

	def test_a_formula_cannot_name_itself_in_another_case(self):
		doc = frappe.get_doc("Metric", self.OLD)
		doc.spec = json.dumps({"version": 1, **_formula("{a} + 1", self.OLD.lower())})
		with self.assertRaises(frappe.ValidationError) as caught:
			doc.save()
		frappe.clear_last_message()
		# where names differ by case (SQLite, Postgres) the other case is no Metric at all
		self.assertRegex(str(caught.exception), "its own metric|does not exist")


class TestChartDocument(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.delete("ToDo", {"description": MARK})
		for day in ("2026-01-01", "2026-02-01", "2026-03-01"):
			frappe.get_doc({"doctype": "ToDo", "description": MARK, "date": day}).insert()

	def tearDown(self):
		frappe.db.delete("ToDo", {"description": MARK})
		frappe.db.delete("Chart", {"chart_name": ["like", "Spec doc test%"]})

	def chart(self, spec, title="Spec doc test", **fields):
		return frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": title,
				"chart_type": "Number",
				"spec": spec if isinstance(spec, str) else json.dumps(spec),
				**fields,
			}
		).insert()

	def test_a_name_is_made_and_the_title_is_a_field(self):
		a = self.chart(v1(metrics=[TODO]), title="  Spec doc test  ")
		b = self.chart(v1(metrics=[TODO]))
		self.assertNotEqual(a.name, b.name)
		self.assertNotIn("Spec", a.name)
		self.assertEqual(a.chart_name, "Spec doc test")
		meta = frappe.get_meta("Chart")
		self.assertEqual(meta.title_field, "chart_name")
		self.assertTrue(meta.track_changes)
		self.assertFalse(meta.allow_rename)
		self.assertFalse(meta.has_field("query"))

	def test_a_chart_saved_with_ranges_that_hold_one_value_twice_is_refused(self):
		"""Ranges that share more than an end are refused where a chart is saved, in the ranges
		editor's words, so Flow and the API meet it; ranges that only touch stand, and a query of
		such a spec still reads first-wins (ticket 149's overlap, ticket 154)."""

		def spec(ranges):
			return v1(
				metrics=[{"key": "days", "label": "Days", "step": "by day", "aggregate": "count"}],
				group_by=[{"field": "todos", "key": "size", "label": "ToDos", "ranges": ranges}],
				steps={
					"by day": {
						"metrics": [TODO],
						"group_by": ["date"],
						"filters": [["description", "=", MARK]],
					}
				},
			)

		overlap = [{"label": "Few", "to": 2}, {"label": "Some", "from": 1, "to": 5}]
		with self.assertRaises(frappe.ValidationError) as caught:
			self.chart(spec(overlap))
		frappe.clear_last_message()
		self.assertIn("ranges 1 and 2 both hold 1:", str(caught.exception))
		self.assertIn("a value can be in one range only", str(caught.exception))
		# touching ranges stand
		c = self.chart(spec([{"label": "Few", "to": 1}, {"label": "Some", "from": 1, "to": 5}]))
		# one saved before the rule saves again with its ranges as they were, sent in any form; its
		# ranges changed, not
		from frappe.analytics.spec import dump_stored, parse

		c.db_set("spec", frappe.as_json(dump_stored(parse(spec(overlap)), "Number"), indent=1))
		c.reload()
		c.spec = json.dumps(spec(overlap))
		c.save()
		c.spec = json.dumps(spec([*overlap, {"label": "Many", "from": 5}]))
		with self.assertRaises(frappe.ValidationError):
			c.save()
		frappe.clear_last_message()
		# a query of it reads first-wins: each day's one ToDo is Few
		from frappe.analytics.engine import run

		got = run(spec(overlap))
		self.assertEqual({tuple(r) for r in got["rows"]}, {("Few", 3)})

	def test_the_stored_spec_is_canonical_and_checked(self):
		messy = {"metrics": [{"aggregate": "count", "label": "ToDos", "doctype": "ToDo"}], "version": 1}
		c = self.chart(messy)
		self.assertEqual(
			json.loads(c.spec),
			v1(metrics=[{"key": "todos", "label": "ToDos", "doctype": "ToDo", "aggregate": "count"}]),
		)
		for spec, words in (
			("", "spec"),
			({"metrics": [TODO]}, "version"),
			(v1(metrics=[{**TODO, "doctype": "No Such DocType"}]), "No Such DocType"),
			(v1(metrics=[{**TODO, "aggregate": "sum", "field": "no_such_field"}]), "no_such_field"),
			(v1(metrics=[{"metric": "No Such Metric"}]), "No Such Metric"),
		):
			with self.subTest(spec), self.assertRaises(frappe.ValidationError) as caught:
				self.chart(spec)
			frappe.clear_last_message()
			self.assertIn(words, str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			self.chart(v1(metrics=[TODO]), options="[1]")
		frappe.clear_last_message()

	def test_a_chart_this_version_cannot_read_is_locked_with_the_reason(self):
		"""A chart a newer Frappe saved (here its spec or its options set to version 2 in the
		database) is locked wherever it shows, with what this version cannot read, and opens again
		once it reads it."""
		from frappe.analytics.page.insights.api import (
			_chart_counts,
			_spec_checker,
			get_chart,
			get_chart_data,
			get_dashboard,
		)

		c = self.chart(v1(metrics=[TODO]), chart_type="Bar", options=json.dumps({"color": "red"}))
		board = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": f"Spec doc test {frappe.generate_hash(length=6)}",
				"items": [{"item_type": "Chart", "chart": c.name, "width": "Full"}],
			}
		).insert()
		stored = {"spec": c.spec, "options": c.options}
		try:
			for field, value, reason in (
				(
					"spec",
					{"version": NEWER, "metrics": [TODO], "pivot": []},
					"This query was made by a newer version of Frappe: pivot is not a key of a query",
				),
				(
					"options",
					{"version": NEWER, "show_values": "always"},
					"This chart's drawing was made by a newer version of Frappe: options.show_values must be true or false",
				),
			):
				with self.subTest(field):
					frappe.db.set_value("Chart", c.name, field, json.dumps(value))
					frappe.clear_document_cache("Chart", c.name)
					self.assertEqual(get_chart_data(c.name)["locked"], reason)
					self.assertEqual(get_chart(c.name)["locked"], reason)
					dashboard = get_dashboard(board.name)
					self.assertEqual(dashboard["items"][0]["locked"], reason)
					# the dashboard's own lock says what access to ask for; none would open this
					self.assertNotIn("locked", dashboard)
					# home counts it as the dashboard does
					self.assertEqual(_chart_counts([board.name], _spec_checker())[board.name]["usable"], 0)
					frappe.db.set_value("Chart", c.name, field, stored[field])
					frappe.clear_document_cache("Chart", c.name)
			self.assertNotIn("locked", get_chart_data(c.name))
			self.assertNotIn("locked", get_chart(c.name))
			self.assertEqual(_chart_counts([board.name], _spec_checker())[board.name]["usable"], 1)
		finally:
			frappe.delete_doc("Dashboard", board.name, force=True)

	def test_a_standard_chart_this_version_cannot_read_imports_and_is_locked(self):
		"""`bench migrate` imports an app's standard Chart without `validate`: one of a newer version
		is stored as it is, and locked when read."""
		from frappe.analytics.page.insights.api import get_chart_data
		from frappe.modules.import_file import import_doc

		newer = {"version": NEWER, "metrics": [TODO], "pivot": []}
		import_doc(
			{
				"doctype": "Chart",
				"name": "spec-doc-test-standard",
				"chart_name": "Spec doc test standard",
				"chart_type": "Number",
				"spec": json.dumps(newer),
			}
		)
		self.assertEqual(json.loads(frappe.db.get_value("Chart", "spec-doc-test-standard", "spec")), newer)
		self.assertIn("newer version of Frappe", get_chart_data("spec-doc-test-standard")["locked"])

	def test_a_standard_chart_of_a_type_this_version_does_not_draw_is_stored_and_locked(self):
		"""The type a newer version adds does not stop `bench migrate` either: `import_doc` checks no
		Select, and the chart is locked by its type when read."""
		from frappe.analytics.page.insights.api import get_chart_data
		from frappe.modules.import_file import import_doc

		name = "spec-doc-test-standard-type"
		self.addCleanup(frappe.delete_doc, "Chart", name, force=True, ignore_missing=True)
		import_doc(
			{
				"doctype": "Chart",
				"name": name,
				"chart_name": "Spec doc test standard type",
				"chart_type": "Sankey",
				"spec": json.dumps({"version": NEWER, "metrics": [TODO]}),
			}
		)
		self.assertEqual(frappe.db.get_value("Chart", name, "chart_type"), "Sankey")
		locked = get_chart_data(name)["locked"]
		self.assertIn("newer version of Frappe", locked)
		self.assertIn("is not a value of chart_type", locked)

	def test_a_new_chart_type_leaves_the_options_only_the_old_one_draws(self):
		bar = {"stacked": "percent", "series": {"todos": {"type": "line"}}, "y_label": "N"}
		c = self.chart(v1(metrics=[TODO]), chart_type="Bar", options=json.dumps(bar))
		c.chart_type = "Line"
		c.save()
		self.assertEqual(json.loads(c.options), {"version": 1, **bar})
		c.chart_type = "Donut"
		c.save()
		self.assertEqual(json.loads(c.options), {"version": 1, "y_label": "N"})
		# a key no type draws is still refused
		c.chart_type = "Bar"
		c.options = json.dumps({"stacked": True, "trend_line": True})
		self.assertRaises(SpecError, c.save)
		frappe.clear_last_message()

	def test_the_stored_options_are_canonical_and_checked(self):
		c = self.chart(v1(metrics=[TODO]), chart_type="Bar", options=json.dumps({"stacked": True}))
		self.assertEqual(json.loads(c.options), {"version": 1, "stacked": True})
		for options, words in (
			({"limit": 5}, "use max_series"),
			({"stacked": "all"}, "is not a value of options.stacked"),
			({"trend_line": True}, "is not a key of a Bar chart's options"),
			({"version": NEWER, "max_series": 5}, "newer version of Frappe"),
		):
			with self.subTest(options), self.assertRaises(SpecError) as caught:
				self.chart(v1(metrics=[TODO]), chart_type="Bar", options=json.dumps(options))
			frappe.clear_last_message()
			self.assertIn(words, str(caught.exception))

	def test_a_range_with_only_a_start_counts_from_it(self):
		marked = [["description", "=", MARK]]

		def count(r):
			spec = v1(metrics=[{**TODO, "date_field": "date", "filters": marked}], time={"range": r})
			return run(spec)["rows"][0][0]

		self.assertEqual(count({"from": "2026-02-01"}), 2)
		self.assertEqual(count({"to": "2026-02-01"}), 2)
		self.assertEqual(count({"from": "2026-01-02", "to": "2026-02-28"}), 1)
		self.assertEqual(count({"from": "2027-01-01"}), 0)

	def test_a_group_in_ranges_includes_both_ends_and_the_first_wins(self):
		marked = [["description", "=", MARK]]
		spec = v1(
			metrics=[{"key": "n", "label": "N", "step": "per day", "aggregate": "count"}],
			group_by=[
				{
					"field": "nope",
					"key": "bucket",
					"ranges": [
						{"label": "1st", "to": 1},
						{"label": "1st again", "from": 1, "to": 1},
						{"label": "later", "from": 2},
					],
				}
			],
			steps={"per day": {"metrics": [TODO], "group_by": ["date"], "filters": marked}},
		)
		# a range reads a column of the step, by its key
		with self.assertRaises(frappe.ValidationError):
			run(spec)
		frappe.clear_last_message()
		spec["group_by"][0]["field"] = "todos"
		# each day has one ToDo: every row reads 1, which both of the first two ranges hold
		self.assertEqual(run(spec)["rows"], [["1st", 3]])


class TestListChartsAndChartTypes(IntegrationTestCase):
	"""A List chart holds a rows query; a Chart's type is read through the table like any value."""

	def refused_stored(self, value, chart_type, *words):
		with self.assertRaises(SpecError) as caught:
			parse_stored(value, chart_type)
		frappe.clear_last_message()
		for w in words:
			self.assertIn(w, str(caught.exception))

	def test_a_list_holds_rows_and_every_other_type_a_query(self):
		rows = ROWS_EXAMPLES["list"]
		self.assertEqual(dump_stored(parse_stored(rows, "List"), "List"), rows)
		self.assertEqual(
			dump_stored(parse_stored(EXAMPLES["saved"], "Bar"), "Bar"), dump(parse(EXAMPLES["saved"]))
		)
		self.refused_stored(EXAMPLES["saved"], "List", "holds a list of rows")
		self.refused_stored(rows, "Table", "is a List chart")

	def test_a_lists_period_and_limit(self):
		rows = ROWS_EXAMPLES["list"]
		parsed = parse_stored(rows, "List")
		self.assertEqual(
			(parsed.date_field, parsed.range, parsed.limit), ("date", RollingRange(3, "month"), 100)
		)
		self.refused_stored({**rows, "time": {"interval": "month"}}, "List", "a list has no time axis")
		without = {k: v for k, v in rows.items() if k != "date_field"}
		self.refused_stored(without, "List", "needs date_field")
		self.refused_stored({**rows, "limit": 0}, "List", "from 1 to 100000")
		self.refused_stored({**rows, "limit": 100_001}, "List", "from 1 to 100000")

	def test_a_chart_type_a_newer_version_adds_is_refused_as_newer(self):
		self.refused_stored(EXAMPLES["saved"], "Sankey", "is not a value of chart_type")
		self.refused_stored(
			{**EXAMPLES["saved"], "version": NEWER}, "Sankey", "made by a newer version of Frappe"
		)
		with as_next_version({"chart.chart_type=List": NEWER}):
			# a List of the next version is stored at it, a Bar of the same spec at 1
			self.assertEqual(
				dump_stored(parse_stored(ROWS_EXAMPLES["list"], "List"), "List")["version"], NEWER
			)
			self.assertEqual(dump_stored(parse_stored(EXAMPLES["saved"], "Bar"), "Bar")["version"], 1)
		with patch.dict(spec_module.KEY_VERSIONS):
			# a site whose version has no List refuses a list as a newer one
			del spec_module.KEY_VERSIONS["chart.chart_type=List"]
			self.refused_stored(
				{**ROWS_EXAMPLES["list"], "version": NEWER}, "List", "made by a newer version"
			)
