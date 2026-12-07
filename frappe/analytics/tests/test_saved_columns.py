# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A rule about a row, defined once (`mvp/defined-once-design.md`, steps D1, D3 to D5): a new column
on a Dataset's and a later step's rows, made in DuckDB, and an Analytics Column, a new column saved
on its DocType or Dataset and read wherever a field is. Each value against the rows worked out here,
on ticket 209's Bills, Accounts and Partners."""

import datetime
from unittest.mock import patch

import frappe
from frappe.analytics import datasets
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests import test_dataset_links as dl
from frappe.analytics.tests.test_dataset import make_users
from frappe.analytics.tests.test_dataset_links import (
	ACCOUNT,
	ACCOUNT_ROWS,
	ACCOUNTS,
	BILL_ROWS,
	BILLS,
	OUTSIDE_ROLE,
	OUTSIDER,
	PARTNERS,
	worked,
)
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate, today


def run(spec: dict) -> dict:
	return frappe.analytics.run({"version": 2, **spec})


def by(spec: dict) -> dict:
	return {row[0]: row[-1] for row in run(spec)["rows"]}


def bill_rows(columns: list, calculated: list, filters=None) -> dict:
	"""Bills' rows as a list shows them, by name."""
	rows = page_api.get_rows(
		{
			"version": 2,
			"source": {"dataset": BILLS},
			"columns": ["name", *columns],
			"calculated": calculated,
			"filters": filters or [],
		},
		limit=100,
	)["rows"]
	return {r["name"]: r for r in rows}


def days(a: str, b: str) -> int:
	return (getdate(b) - getdate(a)).days


class DatasetLinksFixture(IntegrationTestCase):
	"""Ticket 209's Datasets, made for each test as `TestDatasetLinks` makes them."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_users()
		if not frappe.db.exists("Role", OUTSIDE_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": OUTSIDE_ROLE, "desk_access": 1}).insert()
		if not frappe.db.exists("User", OUTSIDER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": OUTSIDER,
					"first_name": "dl-outsider",
					"send_welcome_email": 0,
					"roles": [{"role": "Desk User"}, {"role": OUTSIDE_ROLE}],
				}
			).insert()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))

	setUp = dl.TestDatasetLinks.setUp
	tearDown = dl.TestDatasetLinks.tearDown
	clean = dl.TestDatasetLinks.clean
	fresh = dl.TestDatasetLinks.fresh
	as_user = dl.TestDatasetLinks.as_user
	chart = dl.TestDatasetLinks.chart


class TestNewColumnsOnRows(DatasetLinksFixture):
	"""D1: the kinds of a DocType's new columns on a Dataset's rows and on a later step's."""

	def test_arithmetic_on_a_datasets_rows(self):
		got = by(
			{
				"metrics": [{"key": "net_sum", "dataset": BILLS, "aggregate": "sum", "field": "net"}],
				"calculated": [{"key": "net", "label": "Net", "arithmetic": "{amount} - 10"}],
				"group_by": ["status"],
			}
		)
		want = {}
		for b in BILL_ROWS:
			want[b[3]] = want.get(b[3], 0) + b[2] - 10
		self.assertEqual(got, want)

	def test_days_between_a_linked_date_and_the_rows_own(self):
		rows = bill_rows(["since"], [{"key": "since", "days_between": ["account.signed_up", "bill_date"]}])
		for b in BILL_ROWS:
			signed = ACCOUNT[b[1]][3] if b[1] in ACCOUNT else None
			self.assertEqual(rows[b[0]]["since"], days(signed, b[4]) if signed else None, b[0])

	def test_a_filter_and_a_group_on_an_if(self):
		calculated = [
			{
				"key": "size",
				"if": [{"when": [["amount", ">=", 50]], "then": "Big"}],
				"else": "Small",
			}
		]
		got = by(
			{
				"metrics": [{"key": "n", "dataset": BILLS, "aggregate": "count"}],
				"calculated": calculated,
				"group_by": ["size"],
				"filters": [["status", "=", "Paid"]],
			}
		)
		paid = [b for b in BILL_ROWS if b[3] == "Paid"]
		self.assertEqual(
			got,
			{
				"Big": sum(1 for b in paid if b[2] >= 50),
				"Small": sum(1 for b in paid if b[2] < 50),
			},
		)
		filtered = by(
			{
				"metrics": [{"key": "n", "dataset": BILLS, "aggregate": "sum", "field": "amount"}],
				"calculated": calculated,
				"group_by": ["status"],
				"filters": [["size", "=", "Big"]],
			}
		)
		self.assertEqual(filtered, worked([b for b in BILL_ROWS if b[2] >= 50], lambda b: b[3]))

	def test_today_is_read_when_the_rows_are_read_on_a_stored_dataset(self):
		"""R261: a column with today in it is computed at read, also on a Stored Dataset's file."""
		self.assertTrue(datasets.stored_file(frappe.get_doc("Dataset", PARTNERS)))
		rows = bill_rows(["age"], [{"key": "age", "days_between": ["bill_date", {"today": True}]}])
		self.assertEqual(rows["B01"]["age"], days("2026-01-10", today()))
		later = datetime.date.fromisoformat(today()) + datetime.timedelta(days=3)
		with patch("frappe.analytics.calculated.today", return_value=str(later)):
			self.fresh()
			rows = bill_rows(["age"], [{"key": "age", "days_between": ["bill_date", {"today": True}]}])
		self.assertEqual(rows["B01"]["age"], days("2026-01-10", str(later)))

	def test_text_and_first_set_on_a_datasets_rows(self):
		rows = bill_rows(
			["who", "region"],
			[
				{"key": "who", "text": "status", "case": "upper"},
				{"key": "region", "first_set": ["account.region"], "else": "None"},
			],
		)
		self.assertEqual(rows["B02"]["who"], "UNPAID")
		self.assertEqual(rows["B09"]["region"], "None")
		self.assertEqual(rows["B03"]["region"], "South")

	def test_a_new_column_on_a_later_steps_rows(self):
		"""Movement's If (213, capability 6): a column on the rows of a step grouped by account."""
		got = by(
			{
				"metrics": [{"key": "accounts", "step": "s", "aggregate": "count"}],
				"steps": {
					"s": {
						"metrics": [
							{"key": "total", "dataset": BILLS, "aggregate": "sum", "field": "amount"}
						],
						"group_by": ["account"],
					}
				},
				"calculated": [
					{
						"key": "kind",
						"if": [{"when": [["total", ">", 100]], "then": "Large"}],
						"else": "Small",
					}
				],
				"group_by": ["kind"],
			}
		)
		totals = worked(BILL_ROWS, lambda b: b[1])
		self.assertEqual(
			got,
			{
				"Large": sum(1 for t in totals.values() if t > 100),
				"Small": sum(1 for t in totals.values() if t <= 100),
			},
		)

	def test_a_column_that_reads_a_missing_column_says_so(self):
		with self.assertRaisesRegex(frappe.ValidationError, "has no field .*credits"):
			bill_rows(["net"], [{"key": "net", "arithmetic": "{amount} - {credits}"}])

	def test_a_preview_on_a_datasets_rows(self):
		out = page_api.preview_column(
			{"dataset": BILLS}, {"key": "net", "arithmetic": "{amount} * 2"}, limit=20
		)
		self.assertNotIn("reason", out)
		self.assertEqual(
			sorted((r["amount"], r["net"]) for r in out["rows"]),
			sorted((b[2], b[2] * 2) for b in BILL_ROWS),
		)
