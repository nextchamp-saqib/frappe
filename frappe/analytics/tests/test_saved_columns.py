# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A rule about a row, defined once (`mvp/defined-once-design.md`, steps D1, D3 to D5): a new column
on a Dataset's and a later step's rows, made in DuckDB, and an Analytics Column, a new column saved
on its DocType or Dataset and read wherever a field is. Each value against the rows worked out here,
on ticket 209's Bills, Accounts and Partners."""

import datetime
from unittest.mock import patch

import frappe
from frappe.analytics import api, columns, datasets
from frappe.analytics.doctype.analytics_column.analytics_column import column_users, columns_list
from frappe.analytics.doctype.analytics_column.analytics_column import save_column as save_column_api
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import parse_stored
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
	region,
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
		"""R278: a column with today in it is computed at read, also on a Stored Dataset's file."""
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


def save_column(source: str, fieldname: str, column: dict, source_type="Dataset", label=None) -> str:
	return (
		frappe.get_doc(
			{
				"doctype": "Analytics Column",
				"source_type": source_type,
				"source": source,
				"label": label or fieldname.replace("_", " ").title(),
				"fieldname": fieldname,
				"column": frappe.as_json(column),
			}
		)
		.insert()
		.name
	)


class SavedColumnsFixture(DatasetLinksFixture):
	def tearDown(self):
		frappe.set_user("Administrator")
		self.clean_columns()
		dl.TestDatasetLinks.tearDown(self)

	def clean_columns(self):
		for name in frappe.get_all("Chart", {"chart_name": ["like", "DL %"]}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		for name in frappe.get_all("Metric", {"metric_name": ["like", "DL %"]}, pluck="name"):
			frappe.delete_doc("Metric", name, force=True)
		frappe.db.delete("Analytics Column", {"source": ("in", [BILLS, ACCOUNTS, PARTNERS, "ToDo"])})
		frappe.db.delete("Analytics Source", {"parenttype": "Analytics Column"})
		columns.forget()

	def net_sums(self, spec_extra=None) -> dict:
		return by(
			{
				"metrics": [{"key": "total", "dataset": BILLS, "aggregate": "sum", "field": "net"}],
				"group_by": ["status"],
				**(spec_extra or {}),
			}
		)


class TestSavedColumns(SavedColumnsFixture):
	"""D3: a column saved on a Dataset or a DocType, a field of it for every chart, Metric and list."""

	def test_a_saved_column_is_a_field_of_its_dataset(self):
		save_column(BILLS, "net", {"arithmetic": "{amount} - 10"})
		want = worked(BILL_ROWS, lambda b: b[3])
		self.assertEqual(
			self.net_sums(), {k: v - 10 * sum(1 for b in BILL_ROWS if b[3] == k) for k, v in want.items()}
		)
		# a list's column, a filter and a group too
		rows = bill_rows(["net"], [], [["net", ">", 50]])
		self.assertEqual(sorted(rows), sorted(b[0] for b in BILL_ROWS if b[2] - 10 > 50))

	def test_a_charts_own_column_of_the_same_key_keeps_its_meaning(self):
		"""R272: an old chart's own column wins in that chart, also when two of its sources each
		save a column of that key."""
		save_column(BILLS, "net", {"arithmetic": "{amount} - 10"})
		own = self.net_sums({"calculated": [{"key": "net", "arithmetic": "{amount} * 2"}]})
		self.assertEqual(own, {k: v * 2 for k, v in worked(BILL_ROWS, lambda b: b[3]).items()})
		save_column(ACCOUNTS, "net", {"text": "region"})
		got = run(
			{
				"metrics": [
					{"key": "b", "dataset": BILLS, "aggregate": "sum", "field": "net"},
					{"key": "a", "dataset": ACCOUNTS, "aggregate": "count"},
				],
				"calculated": [{"key": "net", "arithmetic": "{amount} * 2"}],
			}
		)["rows"]
		self.assertEqual(got[0][0], sum(b[2] * 2 for b in BILL_ROWS))

	def test_a_saved_column_reads_another_and_a_circle_is_refused(self):
		save_column(BILLS, "net", {"arithmetic": "{amount} - 10"})
		save_column(BILLS, "big", {"if": [{"when": [["net", ">=", 40]], "then": "Big"}], "else": "Small"})
		got = by(
			{
				"metrics": [{"key": "n", "dataset": BILLS, "aggregate": "count"}],
				"group_by": ["big"],
			}
		)
		self.assertEqual(got["Big"], sum(1 for b in BILL_ROWS if b[2] - 10 >= 40))
		doc = frappe.get_doc("Analytics Column", f"{BILLS}: net")
		doc.column = frappe.as_json({"if": [{"when": [["big", "=", "Big"]], "then": 1}], "else": 0})
		with self.assertRaisesRegex(frappe.ValidationError, "reads itself"):
			doc.save()

	def test_a_path_to_a_linked_saved_column_that_reads_another(self):
		"""R515, R516: the Accounts' Zone is the first set of their South (an If) and their region; a
		path from the Bills reads it, and a Chart that saves the path is saved, as a query reads it."""
		save_column(ACCOUNTS, "south", {"if": [{"when": [["region", "=", "South"]], "then": "S"}]})
		save_column(ACCOUNTS, "zone", {"first_set": ["south", "region"], "else": "None"})
		bills = {
			"metrics": [{"key": "n", "dataset": BILLS, "aggregate": "sum", "field": "amount"}],
			"group_by": ["account.zone"],
		}

		def zone_of(b):
			# a bill with no account has no zone
			r = region(b)
			return "S" if r == "South" else r

		self.assertEqual(by(bills), worked(BILL_ROWS, zone_of))
		# both, the one read first
		for paths in (["account.south", "account.zone"], ["account.zone", "account.south"]):
			rows = run({**bills, "group_by": paths})["rows"]
			south, zone = (paths.index(p) for p in ("account.south", "account.zone"))
			self.assertEqual({r[zone]: r[-1] for r in rows}, worked(BILL_ROWS, zone_of), paths)
			self.assertEqual({r[zone] for r in rows if r[south] == "S"}, {"S"}, paths)
		self.assertTrue(self.chart(bills))
		self.assertTrue(self.chart({**bills, "group_by": [], "filters": [["account.zone", "=", "S"]]}))

	def test_a_figure_opens_by_a_linked_saved_column(self):
		"""R525: "Open by" offers and takes the Accounts' saved Zone from the Bills, by the rule a
		path reads it (`datasets.path_saved_columns`): the Bills by Zone, as a chart grouped by it."""
		from frappe.analytics import breakdown
		from frappe.analytics.spec import parse

		save_column(
			ACCOUNTS, "zone", {"if": [{"when": [["region", "=", "South"]], "then": "S"}], "else": "N"}
		)
		bills = parse(
			{
				"version": 5,
				"metrics": [{"key": "n", "dataset": BILLS, "aggregate": "sum", "field": "amount"}],
			}
		)
		offered = {c["fieldname"]: c for c in breakdown.columns(bills)}
		self.assertIn("account.zone", offered)
		self.assertEqual(offered["account.zone"]["via"], "account")
		self.assertNotIn("saved_column", offered["account.zone"])
		named = api.dataset_named_field(BILLS, "account.zone")
		self.assertEqual((named["label"], named["can_read"]), ("Account \u203a Zone", True))
		out = breakdown.breakdown(bills, {}, "account.zone")
		self.assertEqual(
			{r[0]: r[1] for r in out["rows"]},
			by(
				{
					"metrics": [{"key": "n", "dataset": BILLS, "aggregate": "sum", "field": "amount"}],
					"group_by": ["account.zone"],
				}
			),
		)

	def test_a_name_the_source_has_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "already has a field .*amount"):
			save_column(BILLS, "amount", {"arithmetic": "{amount} * 2"})

	def test_a_metrics_filter_names_a_saved_column(self):
		save_column(BILLS, "net", {"arithmetic": "{amount} - 10"})
		metric = frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": "DL Big Net",
				"spec": frappe.as_json(
					{
						"version": 2,
						"dataset": BILLS,
						"aggregate": "sum",
						"field": "net",
						"filters": [["net", ">", 50]],
					}
				),
			}
		).insert()
		got = run({"metrics": [{"metric": metric.name}]})["rows"]
		self.assertEqual(got, [[sum(b[2] - 10 for b in BILL_ROWS if b[2] - 10 > 50)]])
		self.assertIn(
			("Analytics Column", f"{BILLS}: net"), [(s.source_type, s.source) for s in metric.sources]
		)

	def test_a_column_in_use_is_not_deleted_and_says_what_uses_it(self):
		"""R270, R271."""
		name = save_column(BILLS, "net", {"arithmetic": "{amount} - 10"})
		chart = self.chart(
			{
				"metrics": [{"key": "total", "dataset": BILLS, "aggregate": "sum", "field": "net"}],
				"group_by": ["status"],
			}
		)
		used = column_users(name)
		self.assertEqual([c["name"] for c in used["charts"]], [chart])
		with self.assertRaises(frappe.LinkExistsError):
			frappe.delete_doc("Analytics Column", name)
		frappe.delete_doc("Chart", chart)
		frappe.delete_doc("Analytics Column", name)
		self.assertFalse(frappe.db.exists("Analytics Column", name))

	def test_an_edit_that_reads_a_new_source_locks_the_charts_that_use_it(self):
		"""The lock: the column's sources are its own, read when a chart is asked, so the charts
		that use it are locked without a save of theirs."""
		name = save_column(BILLS, "where", {"first_set": ["account.region"]})
		chart = self.chart(
			{
				"metrics": [{"key": "n", "dataset": BILLS, "aggregate": "count"}],
				"group_by": ["where"],
			}
		)
		self.as_user(OUTSIDER)
		self.assertEqual(
			api.chart_access(parse_stored(frappe.db.get_value("Chart", chart, "spec"), "Table")), []
		)
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Analytics Column", name)
		doc.column = frappe.as_json({"first_set": ["account.partner.tier"]})
		doc.save()
		self.as_user(OUTSIDER)
		spec = parse_stored(frappe.db.get_value("Chart", chart, "spec"), "Table")
		self.assertEqual(api.chart_access(spec), [api.dataset_words(PARTNERS)])
		self.assertNotIn(chart, frappe.get_list("Chart", pluck="name"))

	def test_the_pickers_list_the_saved_columns_a_reader_may_compute(self):
		"""Columns of Bills, in every picker; not one that reads a Dataset the reader may not read."""
		save_column(BILLS, "net", {"arithmetic": "{amount} - 10"})
		save_column(BILLS, "tier", {"first_set": ["account.partner.tier"]})
		fields = {f["fieldname"]: f for f in page_api.describe_source({"dataset": BILLS})["fields"]}
		self.assertEqual(
			(fields["net"]["saved_column"], fields["net"]["fieldtype"]), (f"{BILLS}: net", "Float")
		)
		self.assertEqual(fields["tier"]["fieldtype"], "Data")
		self.as_user(OUTSIDER)
		fields = {f["fieldname"] for f in page_api.describe_source({"dataset": BILLS})["fields"]}
		self.assertIn("net", fields)
		self.assertNotIn("tier", fields)

	def test_a_dashboard_filter_offers_a_datasets_saved_date_column(self):
		"""D4: + Filter lists a saved column of a card's Dataset, and the filter reaches the card."""
		save_column(BILLS, "billed_on", {"first_set": ["bill_date"]})
		chart = self.chart({"metrics": [{"key": "n", "dataset": BILLS, "aggregate": "count"}]})
		offered = {f["fieldname"]: f for f in page_api.get_dashboard_filter_fields([chart])}
		self.assertEqual(offered["billed_on"]["fieldtype"], "Date")
		got = run(
			{
				"metrics": [{"key": "n", "dataset": BILLS, "aggregate": "count"}],
				"filters": [["billed_on", ">=", "2026-03-01"]],
			}
		)["rows"]
		self.assertEqual(got, [[sum(1 for b in BILL_ROWS if b[4] >= "2026-03-01")]])

	def test_saving_a_key_the_source_has_is_refused_and_a_change_names_the_column(self):
		"""R271, R272: "Save on Bills" never writes over a saved column; a change names it."""
		name = save_column(BILLS, "net", {"arithmetic": "{amount} - 10"})
		with self.assertRaisesRegex(frappe.DuplicateEntryError, "already has a column"):
			save_column_api("Dataset", BILLS, "Net", frappe.as_json({"arithmetic": "{amount} * 2"}), "net")
		self.assertIn("- 10", frappe.db.get_value("Analytics Column", name, "column"))
		save_column_api(
			"Dataset", BILLS, "Net", frappe.as_json({"arithmetic": "{amount} * 2"}), "net", name=name
		)
		self.assertIn("* 2", frappe.db.get_value("Analytics Column", name, "column"))

	def test_an_exact_copy_of_a_saved_column_is_refused_naming_the_one_there(self):
		"""216's ux 2: one column under two names on a source is refused."""
		save_column(BILLS, "net", {"arithmetic": "{amount} - 10"})
		with self.assertRaisesRegex(frappe.DuplicateEntryError, "already has this column as .*Net"):
			save_column_api("Dataset", BILLS, "Net Again", frappe.as_json({"arithmetic": "{amount} - 10"}))
		# another column, or a change of the one there, is not a copy
		save_column_api("Dataset", BILLS, "Net Twice", frappe.as_json({"arithmetic": "{amount} - 20"}))

	def test_a_label_another_column_holds_is_refused_naming_it(self):
		"""R311, ticket 221: a second "Net", or a column named as a field of the source, is refused."""
		save_column(BILLS, "net", {"arithmetic": "{amount} - 10"})
		with self.assertRaisesRegex(frappe.DuplicateEntryError, "already has a column .*Net.*name this one"):
			save_column_api(
				"Dataset", BILLS, "net ", frappe.as_json({"arithmetic": "{amount} - 30"}), "net_2"
			)
		with self.assertRaisesRegex(frappe.DuplicateEntryError, "already has a column .*Amount"):
			save_column_api(
				"Dataset", BILLS, "Amount", frappe.as_json({"arithmetic": "{amount} - 40"}), "amt"
			)

	def test_a_dashboard_filter_on_a_saved_column_is_a_use(self):
		"""R270: a dashboard filtering on it keeps it from being deleted."""
		name = save_column(BILLS, "billed_on", {"first_set": ["bill_date"]})
		chart = self.chart({"metrics": [{"key": "n", "dataset": BILLS, "aggregate": "count"}]})
		dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": f"DL {frappe.generate_hash(length=6)}",
				"filters_json": frappe.as_json(
					{"version": 1, "filters": [{"fieldname": "billed_on", "fieldtype": "Date", "label": "B"}]}
				),
				"items": [{"item_type": "Chart", "chart": chart}],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", dashboard.name, force=True)
		self.assertEqual(column_users(name)["dashboards"], [dashboard.name])
		with self.assertRaisesRegex(frappe.LinkExistsError, "filter"):
			frappe.delete_doc("Analytics Column", name)

	def test_the_columns_list_says_what_uses_each_and_why_one_no_longer_reads(self):
		"""Decision 4 A; R269: a column whose field is gone is kept and marked, in its words."""
		name = save_column(BILLS, "net", {"arithmetic": "{amount} - 10"}, label="Net")
		chart = self.chart({"metrics": [{"key": "t", "dataset": BILLS, "aggregate": "sum", "field": "net"}]})
		[entry] = [c for c in columns_list() if c["name"] == name]
		self.assertEqual(([c["name"] for c in entry["charts"]], entry["problem"]), ([chart], ""))
		self.assertEqual(entry["labels"], {"amount": "amount"} | entry["labels"])
		# its field gone (the Dataset changed under it): marked, not dropped
		frappe.db.set_value("Analytics Column", name, "column", frappe.as_json({"arithmetic": "{gone} - 1"}))
		columns.forget()
		[entry] = [c for c in columns_list() if c["name"] == name]
		self.assertIn("gone", entry["problem"])
		# one that reads a Dataset the reader may not read is not shown them, as in the pickers
		tier = save_column(BILLS, "tier", {"first_set": ["account.partner.tier"]})
		self.as_user(OUTSIDER)
		listed = [c["name"] for c in columns_list()]
		self.assertIn(name, listed)
		self.assertNotIn(tier, listed)

	def test_a_related_columns_words_name_a_saved_column_of_its_rows_by_its_label(self):
		"""Ticket 221: "Bills: Count, Net at least 50", not "net at least 50"."""
		save_column(BILLS, "net", {"arithmetic": "{amount} - 10"}, label="Net")
		related = {
			"related": {
				"aggregate": "count",
				"dataset": BILLS,
				"link_field": "account",
				"filters": [["net", ">=", 50]],
			}
		}
		name = save_column(ACCOUNTS, "big_bills", related, label="Big Bills")
		[entry] = [c for c in columns_list() if c["name"] == name]
		self.assertIn("Net", entry["words"])
		self.assertNotIn("net ", entry["words"])

	def test_a_saved_column_on_a_doctype(self):
		save_column(
			"ToDo",
			"late",
			{"if": [{"when": [["date", "<", "2026-01-01"]], "then": "Late"}], "else": "On time"},
			source_type="DocType",
		)
		frappe.db.delete("ToDo", {"description": ("like", "DL %")})
		for date in ("2025-06-01", "2025-07-01", "2026-03-01"):
			frappe.get_doc({"doctype": "ToDo", "description": f"DL {date}", "date": date}).insert()
		got = by(
			{
				"metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}],
				"filters": [["description", "like", "DL %"]],
				"group_by": ["late"],
			}
		)
		self.assertEqual(got, {"Late": 2, "On time": 1})
		frappe.db.delete("ToDo", {"description": ("like", "DL %")})

	def test_a_standard_metric_or_chart_cannot_name_a_sites_column(self):
		"""R279: an app's file cannot rely on a column one site made."""
		save_column(
			"ToDo",
			"late",
			{"if": [{"when": [["date", "<", "2026-01-01"]], "then": "Late"}]},
			source_type="DocType",
		)
		spec = {"version": 2, "doctype": "ToDo", "aggregate": "count", "filters": [["late", "=", "Late"]]}
		metric = frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": "DL Late",
				"is_standard": 1,
				"module": "Core",
				"spec": frappe.as_json(spec),
			}
		)
		# validate only: a save in developer mode would write the app's file
		with (
			patch.dict(frappe.conf, {"developer_mode": 1}),
			self.assertRaisesRegex(frappe.ValidationError, "names only standard documents.*ToDo: late"),
		):
			metric.set_new_name()
			metric.run_method("validate")
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "DL Late",
				"chart_type": "Number",
				"is_standard": 1,
				"module": "Core",
				"spec": frappe.as_json(
					{
						"version": 2,
						"metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}],
						"group_by": ["late"],
					}
				),
			}
		)
		# validate only: a save in developer mode would write the app's file
		with (
			patch.dict(frappe.conf, {"developer_mode": 1}),
			self.assertRaisesRegex(frappe.ValidationError, "names only standard documents.*ToDo: late"),
		):
			chart.set_new_name()
			chart.run_method("validate")


class TestSavedColumnsInRelatedFilters(SavedColumnsFixture):
	"""D5: a saved column that reads through a link, named by a related value's filter."""

	def test_a_related_count_where_a_column_through_a_link_holds_on_datasets(self):
		"""Day N's shape: on Bills, the days from its account's signing up; on Accounts, the count of
		its Bills in the first 30 days."""
		save_column(BILLS, "day_n", {"days_between": ["account.signed_up", "bill_date"]})
		result = run(
			{
				"metrics": [{"key": "accounts", "dataset": ACCOUNTS, "aggregate": "count"}],
				"related": [
					{
						"key": "early",
						"dataset": BILLS,
						"link_field": "account",
						"aggregate": "count",
						"filters": [["day_n", "between", [0, 30]]],
					}
				],
				"group_by": ["name", "early"],
			}
		)
		self.assertEqual(
			{row[0]: row[1] for row in result["rows"]},
			{
				a[0]: sum(1 for b in BILL_ROWS if b[1] == a[0] and 0 <= days(a[3], b[4]) <= 30)
				for a in ACCOUNT_ROWS
			},
		)

	def test_a_related_value_on_a_column_that_reads_related_rows_is_refused(self):
		"""R274: one level."""
		save_column(
			ACCOUNTS,
			"bills",
			{"related": {"dataset": BILLS, "link_field": "account", "aggregate": "count"}},
		)
		spec = {
			"metrics": [{"key": "partners", "dataset": PARTNERS, "aggregate": "count"}],
			"related": [
				{
					"key": "busy",
					"dataset": ACCOUNTS,
					"link_field": "partner",
					"aggregate": "count",
					"filters": [["bills", ">", 0]],
				}
			],
			"group_by": ["busy"],
		}
		with self.assertRaisesRegex(frappe.ValidationError, "cannot filter on .*reads related records"):
			run(spec)

	def test_a_related_count_where_a_column_through_a_link_holds_on_doctypes(self):
		"""On a DocType, the column is joined inside the related subquery, as the user."""
		save_column(
			"ToDo",
			"days_after",
			{"days_between": ["allocated_to.creation", "date"]},
			source_type="DocType",
		)
		frappe.db.delete("ToDo", {"description": ("like", "DL %")})
		created = getdate(frappe.db.get_value("User", "Administrator", "creation"))
		dates = [created - datetime.timedelta(days=5), created + datetime.timedelta(days=3)]
		for date in dates:
			frappe.get_doc(
				{"doctype": "ToDo", "description": "DL todo", "date": date, "allocated_to": "Administrator"}
			).insert()
		spec = {
			"metrics": [{"key": "users", "doctype": "User", "aggregate": "count"}],
			"filters": [["name", "=", "Administrator"]],
			"related": [
				{
					"key": "after",
					"doctype": "ToDo",
					"link_field": "allocated_to",
					"aggregate": "count",
					"filters": [["days_after", ">=", 0], ["description", "=", "DL todo"]],
				}
			],
			"group_by": ["after"],
		}
		self.assertEqual(by(spec), {1: 1})
		frappe.db.delete("ToDo", {"description": ("like", "DL %")})
