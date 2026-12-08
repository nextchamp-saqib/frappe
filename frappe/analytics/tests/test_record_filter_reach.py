# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A dashboard filter on a record reaches every card that holds the record, whenever the card was
added: a DocType with two Links to the record by the one named as the record's DocType is (Sales
Invoice's Company beside Represents Company), a Dataset by its Link column, a Metric over that
Dataset too. A card it cannot reach says so."""

import json

import frappe
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests.test_dataset import delete_datasets
from frappe.tests import IntegrationTestCase

FIRM = "RFR Firm"
INVOICE = "RFR Invoice"
PAYMENT = "RFR Payment"
TWIN = "RFR Twin"
DATASET = "RFR Invoices"
PLAIN = "RFR Amounts"
METRIC = "RFR Invoice Rows"
DASHBOARD = "RFR Dashboard"
A, B = "RFR Alpha", "RFR Beta"
# (firm, the firm it represents): Alpha has 3 invoices, Beta 2; Beta stands for Alpha on one
INVOICES = [(A, None), (A, None), (A, None), (B, A), (B, None)]
PAYMENTS = [A, B, B, B, B]
FILTER = {"label": "Firm", "fieldname": "firm", "fieldtype": "Link", "options": FIRM, "match": "record"}


def table(doctype: str) -> str:
	return f"`tab{doctype}`" if frappe.db.db_type == "mariadb" else f'"tab{doctype}"'


def make_doctype(name, fields, autoname="hash"):
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": autoname,
			"fields": fields,
			"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
		}
	).insert()


def link(fieldname, label):
	return {"fieldname": fieldname, "fieldtype": "Link", "options": FIRM, "label": label}


class TestRecordFilterReach(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		frappe.set_user("Administrator")
		cls.clean()
		make_doctype(
			FIRM, [{"fieldname": "firm_name", "fieldtype": "Data", "label": "Firm Name"}], "field:firm_name"
		)
		make_doctype(INVOICE, [link("rfr_firm", "Firm"), link("represents_firm", "Represents Firm")])
		make_doctype(PAYMENT, [link("firm", "Firm")])
		make_doctype(TWIN, [link("seller", "Seller"), link("buyer", "Buyer")])
		for firm in (A, B):
			frappe.get_doc({"doctype": FIRM, "firm_name": firm}).insert()
		for firm, represents in INVOICES:
			frappe.get_doc({"doctype": INVOICE, "rfr_firm": firm, "represents_firm": represents}).insert()
			frappe.get_doc({"doctype": TWIN, "seller": firm, "buyer": represents}).insert()
		for firm in PAYMENTS:
			frappe.get_doc({"doctype": PAYMENT, "firm": firm}).insert()
		# a Dataset checks its query on a connection of its own: only committed tables and rows
		frappe.db.commit()
		for name, query, columns in (
			(
				DATASET,
				f"select name, rfr_firm from {table(INVOICE)}",
				[
					{"fieldname": "name", "label": "Invoice", "fieldtype": "Link", "options": INVOICE},
					{"fieldname": "rfr_firm", "label": "Firm", "fieldtype": "Link", "options": FIRM},
				],
			),
			(
				PLAIN,
				f"select name from {table(INVOICE)}",
				[{"fieldname": "name", "label": "Invoice", "fieldtype": "Data"}],
			),
		):
			frappe.get_doc(
				{"doctype": "Dataset", "dataset_name": name, "query": query, "columns": columns}
			).insert()
		frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": METRIC,
				"spec": json.dumps({"version": 2, "dataset": DATASET, "aggregate": "count"}),
			}
		).insert()

		def number(title, metric):
			spec = {"version": 2, "metrics": [{"key": "n", "label": title, **metric}]}
			return frappe.get_doc(
				{"doctype": "Chart", "chart_name": title, "chart_type": "Number", "spec": json.dumps(spec)}
			).insert()

		cls.charts = {
			"payments": number("RFR Payments", {"doctype": PAYMENT, "aggregate": "count"}).name,
			"invoices": number("RFR Invoices", {"doctype": INVOICE, "aggregate": "count"}).name,
			"dataset": number("RFR Dataset", {"dataset": DATASET, "aggregate": "count"}).name,
			"metric": number("RFR Metric", {"metric": METRIC}).name,
			"twin": number("RFR Twins", {"doctype": TWIN, "aggregate": "count"}).name,
			"plain": number("RFR Plain", {"dataset": PLAIN, "aggregate": "count"}).name,
		}
		cls.charts["list"] = (
			frappe.get_doc(
				{
					"doctype": "Chart",
					"chart_name": "RFR List",
					"chart_type": "List",
					"spec": json.dumps(
						{"version": 2, "source": {"dataset": DATASET}, "columns": ["name", "rfr_firm"]}
					),
				}
			)
			.insert()
			.name
		)
		# the Dataset reads on a connection of its own: only committed rows
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		cls.clean()
		frappe.db.commit()
		super().tearDownClass()

	@classmethod
	def clean(cls):
		frappe.set_user("Administrator")
		frappe.delete_doc("Dashboard", DASHBOARD, force=True, ignore_missing=True)
		for name in frappe.get_all("Chart", {"chart_name": ["like", "RFR %"]}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		frappe.delete_doc("Metric", METRIC, force=True, ignore_missing=True)
		delete_datasets("RFR ")
		for doctype in (INVOICE, PAYMENT, TWIN, FIRM):
			frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True)
			frappe.db.sql_ddl(f"drop table if exists {table(doctype)}")

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.local.analytics_dataset_read = None
		frappe.local.analytics_dataset_sources = None
		frappe.delete_doc("Dashboard", DASHBOARD, force=True, ignore_missing=True)
		# made with the payments card only, as R416's was
		self.dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": DASHBOARD,
				"items": [{"item_type": "Chart", "chart": self.charts["payments"]}],
				"filters_json": json.dumps({"version": 1, "filters": [FILTER]}),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", DASHBOARD, force=True, ignore_missing=True)

	def card(self, key, value=A) -> dict:
		return page_api.get_chart_data(self.charts[key], filters={"firm": value}, dashboard=DASHBOARD)[
			"result"
		]

	def stored_fields(self) -> dict:
		return json.loads(frappe.db.get_value("Dashboard", DASHBOARD, "filters_json"))["filters"][0]["fields"]

	def test_a_card_added_later_is_reached_by_the_field_named_as_the_record(self):
		self.assertEqual(self.stored_fields(), {PAYMENT: "firm"})
		self.dashboard.add_chart(self.charts["invoices"])
		self.assertEqual(self.stored_fields(), {INVOICE: "rfr_firm", PAYMENT: "firm"})
		for value, want in ((A, 3), (B, 2)):
			result = self.card("invoices", value)
			self.assertEqual(result["skipped_filters"], [])
			self.assertEqual(result["rows"][-1][-1], want)
		self.assertEqual(self.card("payments")["rows"][-1][-1], 1)

	def test_a_map_saved_before_the_card_still_reaches_it(self):
		# a dashboard saved before the rule took the named Link (or imported unchecked) has no entry
		self.dashboard.add_chart(self.charts["invoices"])
		frappe.db.set_value(
			"Dashboard",
			DASHBOARD,
			"filters_json",
			json.dumps({"version": 1, "filters": [{**FILTER, "fields": {PAYMENT: "firm"}}]}),
		)
		frappe.clear_document_cache("Dashboard", DASHBOARD)
		result = self.card("invoices")
		self.assertEqual(result["skipped_filters"], [])
		self.assertEqual(result["rows"][-1][-1], 3)

	def test_a_persons_pick_is_kept_over_the_rule(self):
		self.dashboard.add_chart(self.charts["invoices"])
		self.dashboard.reload()
		self.dashboard.filters_json = json.dumps(
			{"version": 1, "filters": [{**FILTER, "fields": {INVOICE: "represents_firm"}}]}
		)
		self.dashboard.save()
		# a card added after the pick keeps it
		self.dashboard.add_chart(self.charts["dataset"])
		self.assertEqual(self.stored_fields(), {INVOICE: "represents_firm", PAYMENT: "firm"})
		self.assertEqual(self.card("invoices")["rows"][-1][-1], 1)

	def test_a_dataset_card_and_a_metric_over_it_are_reached_by_its_link_column(self):
		for key in ("dataset", "metric"):
			self.dashboard.add_chart(self.charts[key])
			for value, want in ((A, 3), (B, 2)):
				with self.subTest(key=key, value=value):
					result = self.card(key, value)
					self.assertEqual(result["skipped_filters"], [])
					self.assertEqual(result["rows"][-1][-1], want)

	def test_a_list_on_a_dataset_is_reached_by_its_link_column(self):
		self.dashboard.add_chart(self.charts["list"])
		result = self.card("list", B)
		self.assertEqual(result["skipped_filters"], [])
		self.assertEqual({r["rfr_firm"] for r in result["rows"]}, {B})
		self.assertEqual(len(result["rows"]), 2)

	def test_a_card_the_filter_cannot_reach_says_so(self):
		for key in ("twin", "plain"):
			self.dashboard.add_chart(self.charts[key])
		twin = self.card("twin")
		self.assertEqual(
			twin["skipped_filters"],
			[{"metric": "n", "filter": ["firm", "=", A], "doctype": TWIN, "reason": "record"}],
		)
		self.assertEqual(twin["rows"][-1][-1], len(INVOICES))
		plain = self.card("plain")
		self.assertEqual(
			plain["skipped_filters"],
			[{"metric": "n", "filter": ["firm", "=", A], "dataset": PLAIN, "reason": "record"}],
		)
