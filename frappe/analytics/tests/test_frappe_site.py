# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Data Source that is a Frappe site (ticket 236, F1 to F3): its DocTypes read from its own
tables, Datasets made from them, and the sync that keeps them in step; that they read as the site's
own DocTypes do, and a link from another source's Dataset to them (ticket 237, F5).

The far site is built in the far databases of `FRAPPE_TEST_DATA_SOURCES` (see test_data_source.py)
through their writing account, from this site's own rows of DocType, DocField, Custom Field,
Property Setter, Module Def and Installed Application for six ERPNext DocTypes, with a few rows of
data. Its DocField and DocType tables lack `is_virtual`, as an older far site's may. The tables are
made again before each test and dropped after the class."""

import json
import re

import frappe
from frappe.analytics import datasets, frappe_sites
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests.test_data_source import SOURCES, DataSourceTestCase, make_source
from frappe.analytics.tests.test_dataset import READER, ROLE

PREFIX = "T236"
DOCTYPES = ("Company", "Currency", "Customer Group", "Customer", "Sales Invoice", "Sales Invoice Item")
# what an older far site's metadata tables hold: no `is_virtual` on DocType and DocField
FAR_META = {
	"tabDocType": (
		"name",
		"module",
		"istable",
		"issingle",
		"is_submittable",
		"is_tree",
		"title_field",
		"custom",
		"description",
	),
	"tabDocField": (
		"parent",
		"parenttype",
		"parentfield",
		"idx",
		"fieldname",
		"label",
		"fieldtype",
		"options",
		"hidden",
	),
	"tabCustom Field": (
		"name",
		"dt",
		"idx",
		"fieldname",
		"label",
		"fieldtype",
		"options",
		"hidden",
		"is_virtual",
	),
	"tabProperty Setter": ("name", "doc_type", "doctype_or_field", "field_name", "property", "value"),
	"tabModule Def": ("name", "app_name"),
	"tabInstalled Application": ("app_name", "app_version", "idx"),
}
INTS = ("istable", "issingle", "is_submittable", "is_tree", "custom", "idx", "hidden", "is_virtual")
NUMBERS = ("Currency", "Float", "Percent", "Rating", "Duration")
WHOLE = ("Int", "Check")
ROWS = {
	"Currency": [{"name": "INR"}, {"name": "USD"}],
	"Company": [
		{"name": "Kestrel India", "company_name": "Kestrel India", "default_currency": "INR"},
		{"name": "Kestrel US", "company_name": "Kestrel US", "default_currency": "USD"},
	],
	"Customer Group": [
		{"name": "All Groups", "customer_group_name": "All Groups", "is_group": 1, "lft": 1, "rgt": 6},
		{"name": "Retail", "customer_group_name": "Retail", "lft": 2, "rgt": 3},
		{"name": "Wholesale", "customer_group_name": "Wholesale", "lft": 4, "rgt": 5},
	],
	"Customer": [
		{
			"name": "C-001",
			"customer_name": "Arnav Foods",
			"customer_group": "Retail",
			"customer_type": "Company",
		},
		{
			"name": "C-002",
			"customer_name": "Bayside Co",
			"customer_group": "Wholesale",
			"customer_type": "Company",
		},
		{
			"name": "C-003",
			"customer_name": "Cedar Ltd",
			"customer_group": "Retail",
			"customer_type": "Individual",
		},
	],
	"Sales Invoice": [
		{
			"name": "SINV-1",
			"customer": "C-001",
			"company": "Kestrel India",
			"currency": "INR",
			"grand_total": 100,
			"base_grand_total": 100,
			"posting_date": "2026-11-02",
			"docstatus": 1,
			"status": "Paid",
		},
		{
			"name": "SINV-2",
			"customer": "C-001",
			"company": "Kestrel India",
			"currency": "INR",
			"grand_total": 50,
			"base_grand_total": 50,
			"posting_date": "2026-11-03",
			"docstatus": 1,
			"status": "Unpaid",
		},
		{
			"name": "SINV-3",
			"customer": "C-002",
			"company": "Kestrel US",
			"currency": "USD",
			"grand_total": 20,
			"base_grand_total": 20,
			"posting_date": "2026-11-04",
			"docstatus": 1,
			"status": "Paid",
		},
		{
			"name": "SINV-4",
			"customer": "C-003",
			"company": "Kestrel India",
			"currency": "USD",
			"grand_total": 10,
			"base_grand_total": 830,
			"posting_date": "2026-11-05",
			"docstatus": 1,
			"status": "Paid",
		},
	],
	"Sales Invoice Item": [
		{
			"name": "SII-1",
			"parent": "SINV-1",
			"parenttype": "Sales Invoice",
			"parentfield": "items",
			"idx": 1,
			"item_code": "Tea",
			"qty": 2,
			"rate": 50,
			"amount": 100,
			"base_amount": 100,
		},
		{
			"name": "SII-2",
			"parent": "SINV-3",
			"parenttype": "Sales Invoice",
			"parentfield": "items",
			"idx": 1,
			"item_code": "Tea",
			"qty": 1,
			"rate": 20,
			"amount": 20,
			"base_amount": 20,
		},
		# the same child table under another parent: not a Sales Invoice's row
		{
			"name": "SII-9",
			"parent": "POS-1",
			"parenttype": "POS Invoice",
			"parentfield": "items",
			"idx": 1,
			"item_code": "Tea",
			"qty": 7,
			"rate": 1,
			"amount": 7,
			"base_amount": 7,
		},
	],
}


class FarSite:
	"""The far database, through its writing account and its own driver."""

	def __init__(self, settings: dict, reader: str):
		self.settings, self.reader = settings, reader
		self.pg = settings["database_type"] == "Postgres"

	def run(self, *statements: str, values=None):
		s = self.settings
		if self.pg:
			import psycopg

			with psycopg.connect(
				host=s["host"],
				port=s["port"],
				user=s["username"],
				password=s["password"],
				dbname=s["database_name"],
			) as conn:
				for sql in statements:
					conn.execute(sql, values)
			return
		import MySQLdb

		conn = MySQLdb.connect(
			host=s["host"],
			port=s["port"],
			user=s["username"],
			password=s["password"],
			database=s["database_name"],
		)
		try:
			cursor = conn.cursor()
			for sql in statements:
				cursor.execute(sql, values)
			conn.commit()
		finally:
			conn.close()

	def q(self, name: str) -> str:
		mark = '"' if self.pg else "`"
		return mark + name + mark

	def column_type(self, fieldtype: str) -> str:
		if fieldtype in NUMBERS:
			return "numeric(21, 9)" if self.pg else "decimal(21, 9)"
		if fieldtype in WHOLE:
			return "integer" if self.pg else "int"
		if fieldtype == "Date":
			return "date"
		if fieldtype == "Datetime":
			return "timestamp" if self.pg else "datetime(6)"
		if fieldtype == "Time":
			return "time"
		return "text"

	def create(self, table: str, columns: dict[str, str], rows: list[dict]):
		cols = ", ".join(f"{self.q(c)} {t}" for c, t in columns.items())
		statements = [f"drop table if exists {self.q(table)}", f"create table {self.q(table)} ({cols})"]
		if self.pg:
			statements.append(f"grant select on {self.q(table)} to {self.q(self.reader)}")
		self.run(*statements)
		for r in rows:
			keys = list(r)
			mark = "%s"
			self.run(
				f"insert into {self.q(table)} ({', '.join(self.q(k) for k in keys)}) values ({', '.join(mark for _k in keys)})",
				values=[r[k] for k in keys],
			)

	def drop(self, tables):
		self.run(*(f"drop table if exists {self.q(t)}" for t in tables))


def far_tables() -> list[str]:
	return [*FAR_META, *("tab" + d for d in DOCTYPES), "__Auth"]


def build(far: FarSite):
	"""This site's metadata rows of the six DocTypes, and a few rows of each."""
	text = far.column_type("Data")
	for table, cols in FAR_META.items():
		doctype = table[3:]
		if doctype == "DocType":
			rows = frappe.get_all("DocType", filters={"name": ["in", DOCTYPES]}, fields=list(cols))
		elif doctype == "DocField":
			rows = frappe.get_all(
				"DocField", filters={"parent": ["in", DOCTYPES], "parenttype": "DocType"}, fields=list(cols)
			)
		elif doctype == "Custom Field":
			rows = frappe.get_all("Custom Field", filters={"dt": ["in", DOCTYPES]}, fields=list(cols))
		elif doctype == "Property Setter":
			rows = frappe.get_all(
				"Property Setter", filters={"doc_type": ["in", DOCTYPES]}, fields=list(cols)
			)
		elif doctype == "Module Def":
			modules = {frappe.db.get_value("DocType", d, "module") for d in DOCTYPES}
			rows = frappe.get_all("Module Def", filters={"name": ["in", list(modules)]}, fields=list(cols))
		else:
			rows = frappe.get_all("Installed Application", fields=list(cols))
		types = {c: (far.column_type("Int") if c in INTS else text) for c in cols}
		far.create(table, types, [{k: v for k, v in r.items()} for r in rows])
	for doctype in DOCTYPES:
		meta = frappe.get_meta(doctype)
		columns = {
			"name": text,
			"owner": text,
			"creation": far.column_type("Datetime"),
			"modified": far.column_type("Datetime"),
			"docstatus": far.column_type("Int"),
		}
		if meta.istable:
			columns |= {
				"parent": text,
				"parenttype": text,
				"parentfield": text,
				"idx": far.column_type("Int"),
			}
		for f in meta.fields:
			if f.fieldtype in frappe_sites.NO_VALUE or f.is_virtual:
				continue
			columns[f.fieldname] = far.column_type(f.fieldtype)
		far.create("tab" + doctype, columns, ROWS.get(doctype, []))
	far.create("__Auth", {"name": text}, [])


class FrappeSiteKind:
	KIND = None

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if cls.KIND not in SOURCES:
			raise __import__("unittest").SkipTest(f"no {cls.KIND} source in FRAPPE_TEST_DATA_SOURCES")
		cls.read = SOURCES[cls.KIND]["read"]
		cls.far = FarSite(SOURCES[cls.KIND]["write"], cls.read["username"])
		cls.source = f"{PREFIX} {cls.KIND}"

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		delete_datasets()
		frappe.delete_doc("Data Source", f"{cls.source} Desk", force=True, ignore_missing=True)
		frappe.delete_doc("Data Source", cls.source, force=True, ignore_missing=True)
		frappe.db.commit()
		cls.far.drop(far_tables())
		super().tearDownClass()

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		delete_datasets()
		build(self.far)
		make_source(self.source, self.read)
		frappe_sites.forget_metadata(self.source)
		answer = frappe.get_doc("Data Source", self.source).test_connection()
		self.assertTrue(answer["ok"], answer)

	def ds(self, doctype, parent=None):
		return frappe_sites.dataset_name(self.source, doctype, parent)

	def columns(self, name):
		return {c.fieldname: c for c in frappe.get_doc("Dataset", name).columns}

	def entry(self, name, fieldname):
		return next(
			e for e in frappe_sites.entries_of(frappe.get_doc("Dataset", name)) if e["fieldname"] == fieldname
		)

	# F1

	def test_the_connection_test_finds_a_frappe_site_and_its_apps(self):
		doc = frappe.get_doc("Data Source", self.source)
		self.assertEqual(doc.frappe_site, 1)
		self.assertIn("frappe", doc.site_apps)
		self.assertIn("erpnext", doc.site_apps)
		# the account reads every table, `__Auth` too: the test says so
		answer = doc.test_connection()
		self.assertIn("encrypted secrets", answer["detail"])
		# without its DocField table, it is not one
		self.far.drop(["tabDocField"])
		doc.test_connection()
		self.assertEqual(frappe.db.get_value("Data Source", self.source, "frappe_site"), 0)

	def test_its_metadata_is_merged_as_the_far_site_merges_it_and_an_older_far_site_reads(self):
		"""DocField, then Custom Field, then Property Setter; its tables lack `is_virtual`, which the
		read leaves out instead of failing."""
		self.far.run(
			f"insert into {self.far.q('tabCustom Field')} (name, dt, idx, fieldname, label, fieldtype, options, hidden, is_virtual) values ('Customer-kestrel_tier', 'Customer', 99, 'kestrel_tier', 'Tier', 'Select', 'Gold\nSilver', 0, 0)",
			f"insert into {self.far.q('tabProperty Setter')} (name, doc_type, doctype_or_field, field_name, property, value) values ('Customer-customer_name-label', 'Customer', 'DocField', 'customer_name', 'label', 'Full Name')",
		)
		listed = page_api.get_site_doctypes(self.source, fresh=1)
		names = [d["name"] for d in listed["doctypes"]]
		self.assertEqual(sorted(names), sorted(d for d in DOCTYPES if d != "Sales Invoice Item"))
		invoice = next(d for d in listed["doctypes"] if d["name"] == "Sales Invoice")
		self.assertEqual((invoice["app"], invoice["module"]), ("erpnext", "Accounts"))
		self.assertIn("Sales Invoice Item", [c["name"] for c in invoice["children"]])
		self.assertIn("Customer", invoice["links"])
		meta = frappe_sites.metadata(self.source)
		fields = {f["fieldname"]: f for f in meta["doctypes"]["Customer"]["fields"]}
		self.assertEqual(fields["customer_name"]["label"], "Full Name")
		self.assertEqual(fields["kestrel_tier"]["options"], "Gold\nSilver")

	# F2

	def test_a_picked_doctype_becomes_a_table_dataset_with_the_far_labels_kinds_and_currency(self):
		page_api.make_site_datasets(
			self.source,
			[{"doctype": "Sales Invoice"}, {"doctype": "Sales Invoice Item", "parent": "Sales Invoice"}],
		)
		invoices = self.columns(self.ds("Sales Invoice"))
		local = frappe.get_meta("Sales Invoice")
		self.assertEqual(invoices["posting_date"].label, local.get_field("posting_date").label)
		self.assertEqual(invoices["posting_date"].fieldtype, "Date")
		self.assertEqual(invoices["status"].fieldtype, "Select")
		self.assertIn("Paid", invoices["status"].options.split("\n"))
		self.assertEqual(
			(invoices["grand_total"].fieldtype, invoices["grand_total"].options), ("Currency", "currency")
		)
		# the company's currency, read through the Link in the far database
		self.assertEqual(invoices["base_grand_total"].options, "company_default_currency")
		doc = frappe.get_doc("Dataset", self.ds("Sales Invoice"))
		self.assertEqual((doc.kind, doc.table, doc.key_column), ("Table", "tabSales Invoice", "name"))
		self.assertEqual(doc.roles, [])
		names, rows = datasets.dataset_rows(doc, 100, "x")
		by_name = {r[names.index("name")]: r for r in rows}
		self.assertEqual(by_name["SINV-4"][names.index("company_default_currency")], "INR")
		self.assertEqual(by_name["SINV-3"][names.index("company_default_currency")], "USD")
		# long text and files are left out
		self.assertNotIn("terms", invoices)
		self.assertEqual(self.entry(doc.name, "terms")["state"], "left_out")
		# a Link whose target is not picked stays text, and says what it links to
		self.assertEqual(invoices["customer"].fieldtype, "Data")
		self.assertEqual(self.entry(doc.name, "customer")["options"], "Customer")
		# a child table: only its parent's rows, its amounts in the parent's currency
		items = frappe.get_doc("Dataset", self.ds("Sales Invoice Item", "Sales Invoice"))
		names, rows = datasets.dataset_rows(items, 100, "x")
		self.assertEqual(sorted(r[names.index("name")] for r in rows), ["SII-1", "SII-2"])
		cols = {c.fieldname: c for c in items.columns}
		self.assertEqual(
			(cols["parent"].fieldtype, cols["parent"].options), ("Link", self.ds("Sales Invoice"))
		)
		# its parent's currency, through its Link to the parent's Dataset, as the site reads it
		self.assertEqual(cols["rate"].options, "parent.currency")
		self.assertNotIn("currency", cols)
		result = frappe.analytics.run(
			{
				"version": 2,
				"metrics": [{"key": "n", "dataset": items.name, "aggregate": "sum", "field": "amount"}],
				"group_by": ["parent.currency"],
			}
		)
		self.assertEqual(
			sorted((r[0], float(r[-1])) for r in result["rows"]), [("INR", 100.0), ("USD", 20.0)]
		)

	def test_picking_a_link_target_makes_the_link_and_a_chart_groups_by_its_title(self):
		page_api.make_site_datasets(self.source, [{"doctype": "Sales Invoice"}])
		page_api.make_site_datasets(self.source, [{"doctype": "Customer"}, {"doctype": "Company"}])
		invoices = self.columns(self.ds("Sales Invoice"))
		self.assertEqual((invoices["customer"].fieldtype, invoices["customer"].link_to), ("Link", "Dataset"))
		self.assertEqual(invoices["customer"].options, self.ds("Customer"))
		self.assertEqual(frappe.db.get_value("Dataset", self.ds("Customer"), "title_column"), "customer_name")
		result = frappe.analytics.run(
			{
				"version": 2,
				"metrics": [
					{
						"key": "sales",
						"dataset": self.ds("Sales Invoice"),
						"aggregate": "sum",
						"field": "grand_total",
					}
				],
				"group_by": ["customer", "currency"],
			}
		)
		group = next(c for c in result["columns"] if c["name"] == "customer")
		self.assertEqual(
			group["titles"], {"C-001": "Arnav Foods", "C-002": "Bayside Co", "C-003": "Cedar Ltd"}
		)
		self.assertEqual(
			sorted([r[0], r[1], float(r[-1])] for r in result["rows"]),
			[["C-001", "INR", 150.0], ["C-002", "USD", 20.0], ["C-003", "USD", 10.0]],
		)
		# through the Link, a field of the customer
		result = frappe.analytics.run(
			{
				"version": 2,
				"metrics": [{"key": "n", "dataset": self.ds("Sales Invoice"), "aggregate": "count"}],
				"group_by": ["customer.customer_group"],
			}
		)
		self.assertEqual({r[0]: r[-1] for r in result["rows"]}, {"Retail": 3, "Wholesale": 1})

	# ticket 237: a DocType's Dataset reads as the DocType does on its own site

	def run_sales(self, **more):
		return frappe.analytics.run(
			{
				"version": 2,
				"metrics": [
					{
						"key": "sales",
						"label": "Sales",
						"dataset": self.ds("Sales Invoice"),
						"aggregate": "sum",
						"field": "base_grand_total",
						"format": "currency",
					}
				],
				**more,
			}
		)

	def test_an_amount_says_its_currency_through_the_company_as_on_the_site(self):
		"""`Company:company:default_currency` becomes `company.default_currency` once Company is a
		Dataset: one company's amounts are in its currency, a group by company keeps them apart, and
		together they are refused, as on the site."""
		page_api.make_site_datasets(self.source, [{"doctype": "Sales Invoice"}, {"doctype": "Company"}])
		invoices = self.columns(self.ds("Sales Invoice"))
		self.assertEqual(invoices["base_grand_total"].options, "company.default_currency")
		self.assertNotIn("company_default_currency", invoices)
		one = self.run_sales(filters=[["company", "=", "Kestrel India"]])
		self.assertFalse(one.get("refused"))
		self.assertEqual(one["columns"][-1]["currency"], "INR")
		self.assertEqual(float(one["rows"][0][-1]), 980.0)
		each = self.run_sales(group_by=["company"])
		self.assertFalse(each.get("refused"))
		# each company's number in its own currency, said on its row
		self.assertEqual(
			sorted([r[0], float(r[1]), r[2]] for r in each["rows"]),
			[["Kestrel India", 980.0, "INR"], ["Kestrel US", 20.0, "USD"]],
		)
		with self.assertRaisesRegex(frappe.ValidationError, "adds amounts in"):
			self.run_sales()

	def test_a_status_groups_as_a_select_and_a_hidden_far_field_is_a_column(self):
		page_api.make_site_datasets(self.source, [{"doctype": "Sales Invoice"}])
		result = self.run_sales(group_by=["status"], filters=[["company", "=", "Kestrel India"]])
		self.assertEqual(result["columns"][0]["fieldtype"], "Select")
		hidden = [
			f["fieldname"]
			for f in frappe_sites.metadata(self.source)["doctypes"]["Sales Invoice"]["fields"]
			if f["hidden"] and f["fieldtype"] in frappe_sites.PLAIN
		]
		self.assertTrue(hidden)
		self.assertIn(hidden[0], self.columns(self.ds("Sales Invoice")))

	def test_a_group_of_a_far_tree_holds_the_records_under_it(self):
		page_api.make_site_datasets(
			self.source,
			[{"doctype": "Sales Invoice"}, {"doctype": "Customer"}, {"doctype": "Customer Group"}],
		)
		result = frappe.analytics.run(
			{
				"version": 2,
				"metrics": [{"key": "n", "dataset": self.ds("Sales Invoice"), "aggregate": "count"}],
				"filters": [["customer.customer_group", "descendants of (inclusive)", "All Groups"]],
			}
		)
		self.assertEqual(result["rows"][0][-1], 4)
		result = frappe.analytics.run(
			{
				"version": 2,
				"metrics": [{"key": "n", "dataset": self.ds("Customer"), "aggregate": "count"}],
				"filters": [["customer_group", "descendants of (inclusive)", "Wholesale"]],
			}
		)
		self.assertEqual(result["rows"][0][-1], 1)

	# F5: a link from another source's Dataset

	def tickets(self, customers):
		"""A second source: a plain table of tickets keyed by customer, on another Data Source."""
		text = self.far.column_type("Data")
		self.far.create(
			"t237_tickets",
			{"id": text, "customer": text, "status": text},
			[{"id": f"T-{i}", "customer": c, "status": "Open"} for i, c in enumerate(customers)],
		)
		make_source(f"{self.source} Desk", self.read)
		return frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": f"{PREFIX} Tickets",
				"kind": "Table",
				"data_source": f"{self.source} Desk",
				"table": "t237_tickets",
				"key_column": "id",
				"columns": [
					{"fieldname": "id", "label": "Ticket", "fieldtype": "Data"},
					{"fieldname": "customer", "label": "Customer", "fieldtype": "Data"},
					{"fieldname": "status", "label": "Status", "fieldtype": "Data"},
				],
			}
		).insert()

	def link_tickets(self, doc):
		doc.columns[1].update({"fieldtype": "Link", "link_to": "Dataset", "options": self.ds("Customer")})
		doc.save()

	def test_a_link_to_another_sources_dataset_groups_its_rows_by_the_far_fields(self):
		page_api.make_site_datasets(
			self.source, [{"doctype": "Sales Invoice"}, {"doctype": "Customer"}, {"doctype": "Company"}]
		)
		self.addCleanup(self.far.drop, ["t237_tickets"])
		doc = self.tickets(["C-001", "C-001", "C-002", "C-003", "Walk-in"])
		frappe.clear_messages()
		self.link_tickets(doc)
		self.assertIn("3 of 4", str(frappe.get_message_log()))
		tickets = {"key": "tickets", "label": "Tickets", "dataset": doc.name, "aggregate": "count"}
		result = frappe.analytics.run(
			{"version": 2, "metrics": [tickets], "group_by": ["customer.customer_group"]}
		)
		self.assertEqual({r[0]: r[-1] for r in result["rows"]}, {"Retail": 3, "Wholesale": 1, None: 1})
		# a value of each source meets on the field of the Dataset both link to
		sales = {
			"key": "sales",
			"label": "Sales",
			"dataset": self.ds("Sales Invoice"),
			"aggregate": "sum",
			"field": "base_grand_total",
			"format": "currency",
			"filters": [["company", "=", "Kestrel India"]],
		}
		result = frappe.analytics.run(
			{"version": 2, "metrics": [tickets, sales], "group_by": ["customer.customer_group"]}
		)
		self.assertEqual(
			{r[0]: (r[1], float(r[2] or 0)) for r in result["rows"] if r[0]},
			{"Retail": (3, 980.0), "Wholesale": (1, 0.0)},
		)
		# grouped by a column of each that only shares a name: refused, with words
		with self.assertRaisesRegex(frappe.ValidationError, "Status.* are not linked"):
			frappe.analytics.run({"version": 2, "metrics": [tickets, sales], "group_by": ["status"]})
		# the sync keeps the person's link
		frappe_sites.sync(self.source, fresh=True)
		self.assertEqual(self.columns(doc.name)["customer"].options, self.ds("Customer"))

	def test_a_group_one_source_has_no_rows_for_is_no_value_and_what_cannot_meet_names_both(self):
		page_api.make_site_datasets(
			self.source, [{"doctype": "Sales Invoice"}, {"doctype": "Customer"}, {"doctype": "Company"}]
		)
		self.addCleanup(self.far.drop, ["t237_tickets"])
		doc = self.tickets(["C-001", "C-002", "Walk-in"])
		tickets = {"key": "tickets", "label": "Tickets", "dataset": doc.name, "aggregate": "count"}
		sales = {
			"key": "sales",
			"label": "Sales",
			"dataset": self.ds("Sales Invoice"),
			"aggregate": "sum",
			"field": "base_grand_total",
			"format": "currency",
			"filters": [["company", "=", "Kestrel India"]],
		}

		def run(*group_by, filters=()):
			return frappe.analytics.run(
				{
					"version": 2,
					"metrics": [tickets, sales],
					"group_by": list(group_by),
					"filters": list(filters),
				}
			)

		self.link_tickets(doc)
		# Walk-in is no customer of the far site: its group has a ticket and no sale, which is no
		# value, not 0
		rows = {r[0]: (r[1], r[2]) for r in run("customer.customer_group")["rows"]}
		self.assertEqual(rows[None], (1, None))
		self.assertEqual(rows["Retail"][0], 1)
		# the tickets' Status is not the invoices' Status: it filters the tickets only, and says so
		out = run("customer.customer_group", filters=[["status", "=", "Closed"]])
		self.assertIsNone({r[0]: r[1] for r in out["rows"]}.get("Retail"))
		self.assertEqual({r[0]: r[2] for r in out["rows"]}["Retail"], rows["Retail"][1])
		self.assertIn("other_source", [s.get("reason") for s in out["skipped_filters"]])
		# a field both reach through their links is one thing, and filters both
		out = run("customer.customer_group", filters=[["customer.customer_group", "=", "Retail"]])
		self.assertEqual([r[0] for r in out["rows"]], ["Retail"])
		# a column only one of them reaches
		with self.assertRaisesRegex(
			frappe.ValidationError,
			f"{re.escape(self.ds('Sales Invoice'))}.* does not reach .*Ticket.* of .*{re.escape(doc.name)}",
		):
			run("id")

	def test_a_filter_one_source_has_is_said_on_the_other_value_and_a_date_range_reaches_each_by_its_own_date(
		self,
	):
		page_api.make_site_datasets(
			self.source, [{"doctype": "Sales Invoice"}, {"doctype": "Customer"}, {"doctype": "Company"}]
		)
		self.addCleanup(self.far.drop, ["t239_tickets"])
		text, day = self.far.column_type("Data"), self.far.column_type("Date")
		self.far.create(
			"t239_tickets",
			{"id": text, "customer": text, "status": text, "opened": day},
			[
				{"id": "T-1", "customer": "C-001", "status": "Open", "opened": "2026-11-02"},
				{"id": "T-2", "customer": "C-001", "status": "Closed", "opened": "2026-10-01"},
				{"id": "T-3", "customer": "C-003", "status": "Open", "opened": "2026-11-05"},
			],
		)
		make_source(f"{self.source} Desk", self.read)
		tickets_ds = frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": f"{PREFIX} Dated Tickets",
				"kind": "Table",
				"data_source": f"{self.source} Desk",
				"table": "t239_tickets",
				"key_column": "id",
				"columns": [
					{"fieldname": "id", "label": "Ticket", "fieldtype": "Data"},
					{
						"fieldname": "customer",
						"label": "Customer",
						"fieldtype": "Link",
						"link_to": "Dataset",
						"options": self.ds("Customer"),
					},
					{"fieldname": "status", "label": "Ticket Status", "fieldtype": "Data"},
					{"fieldname": "opened", "label": "Opened", "fieldtype": "Date"},
				],
			}
		).insert()
		tickets = {
			"key": "tickets",
			"label": "Tickets",
			"dataset": tickets_ds.name,
			"aggregate": "count",
			"date_field": "opened",
		}
		sales = {
			"key": "sales",
			"label": "Sales",
			"dataset": self.ds("Sales Invoice"),
			"aggregate": "sum",
			"field": "base_grand_total",
			"format": "currency",
			"date_field": "posting_date",
			"filters": [["company", "=", "Kestrel India"]],
		}

		def run(spec_filters=(), time=None, **options):
			spec = {
				"version": 2,
				"metrics": [tickets, sales],
				"group_by": ["customer.customer_group"],
				"filters": list(spec_filters),
			}
			if time:
				spec["time"] = time
			out = frappe.analytics.run(spec, **options)
			return out, {r[0]: (r[1], float(r[2]) if r[2] is not None else None) for r in out["rows"]}

		# the chart's filter on the tickets' own Status: the sales read every status, and the
		# result names the value, the column's label and the Dataset that has it
		out, rows = run([["status", "=", "Open"]])
		self.assertEqual(rows["Retail"], (2, 980.0))
		self.assertIn(
			{
				"metric": "sales",
				"filter": ["status", "=", "Open"],
				"reason": "other_source",
				"label": "Ticket Status",
				"of": tickets_ds.name,
			},
			out["skipped_filters"],
		)
		# a dashboard's filter on Status is the same: not put on the invoices' own Status, which
		# would empty them, and said
		out, rows = run(filters=[["status", "=", "Open"]])
		self.assertEqual(rows["Retail"], (2, 980.0))
		self.assertIn("other_source", [s.get("reason") for s in out["skipped_filters"]])
		# a date range reaches each value by its own date: Opened for tickets, Posting Date for sales
		out, rows = run(time={"range": {"from": "2026-11-01", "to": "2026-11-03"}})
		self.assertEqual(rows["Retail"], (1, 150.0))
		self.assertFalse(out.get("skipped_filters"))
		out, rows = run(time_range={"from": "2026-11-04", "to": "2026-11-30"})
		self.assertEqual(rows["Retail"], (1, 830.0))
		self.assertFalse(out.get("skipped_filters"))

	def test_a_column_that_names_the_others_records_without_a_link_is_refused_naming_both(self):
		page_api.make_site_datasets(
			self.source, [{"doctype": "Sales Invoice"}, {"doctype": "Customer"}, {"doctype": "Company"}]
		)
		self.addCleanup(self.far.drop, ["t237_tickets"])
		doc = self.tickets(["C-001", "C-002"])
		tickets = {"key": "tickets", "label": "Tickets", "dataset": doc.name, "aggregate": "count"}
		sales = {"key": "sales", "label": "Sales", "dataset": self.ds("Sales Invoice"), "aggregate": "count"}
		with self.assertRaisesRegex(
			frappe.ValidationError,
			f"Customer.* of .*{re.escape(doc.name)}.* is no link to .*{re.escape(self.ds('Customer'))}",
		):
			frappe.analytics.run({"version": 2, "metrics": [tickets, sales], "group_by": ["customer"]})

	def test_a_link_whose_keys_do_not_meet_is_refused_with_how_many_meet(self):
		page_api.make_site_datasets(self.source, [{"doctype": "Customer"}])
		self.addCleanup(self.far.drop, ["t237_tickets"])
		doc = self.tickets(["arnav@example.com", "bayside@example.com", "C-003"])
		with self.assertRaisesRegex(frappe.ValidationError, "Only 1 of 3 .* keys of"):
			self.link_tickets(doc)

	def test_a_new_dataset_is_read_by_system_manager_only_until_a_role_is_granted(self):
		page_api.make_site_datasets(self.source, [{"doctype": "Customer"}])
		name = self.ds("Customer")
		frappe.db.commit()
		frappe.set_user(READER)
		self.assertFalse(datasets.can_read(name))
		with self.assertRaises(frappe.PermissionError):
			frappe.analytics.run(
				{"version": 2, "metrics": [{"key": "n", "dataset": name, "aggregate": "count"}]}
			)
		frappe.clear_last_message()
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Dataset", name)
		doc.append("roles", {"role": ROLE})
		doc.save()
		frappe.set_user(READER)
		self.setUp_locals()
		self.assertTrue(datasets.can_read(name))

	def test_readers_given_on_the_source_read_each_of_its_datasets(self):
		page_api.make_site_datasets(self.source, [{"doctype": "Customer"}, {"doctype": "Currency"}])
		page = page_api.get_data_source(self.source)
		self.assertEqual(page["readers"], ["System Manager"])
		# the far site's last counts, kept for a page that cannot read it now
		self.assertEqual(set(page["last_rows"]), {self.ds("Customer"), self.ds("Currency")})
		if self.KIND == "MariaDB":
			# Postgres has no estimate for a table not yet analysed
			self.assertIsNotNone(page["last_rows"][self.ds("Customer")])
		page = page_api.add_source_readers(self.source, [ROLE])
		self.assertEqual(page["readers"], ["System Manager", ROLE])
		for name in (self.ds("Customer"), self.ds("Currency")):
			self.assertEqual([r.role for r in frappe.get_doc("Dataset", name).roles], [ROLE])
		# given again, nothing doubles
		page_api.add_source_readers(self.source, [ROLE])
		self.assertEqual([r.role for r in frappe.get_doc("Dataset", self.ds("Customer")).roles], [ROLE])
		# one made later takes the source's readers
		page_api.make_site_datasets(self.source, [{"doctype": "Customer Group"}])
		self.assertEqual([r.role for r in frappe.get_doc("Dataset", self.ds("Customer Group")).roles], [ROLE])
		with self.assertRaises(frappe.DoesNotExistError):
			page_api.add_source_readers(self.source, ["No Such Role 241"])
		frappe.clear_last_message()

	def setUp_locals(self):
		for key in (
			"analytics_dataset_read",
			"analytics_dataset_sources",
			"analytics_sources_down",
			"analytics_dataset_reads",
		):
			setattr(frappe.local, key, None)

	# F3

	def test_the_sync_owns_the_far_fields_and_never_what_the_person_set(self):
		page_api.make_site_datasets(
			self.source,
			[{"doctype": "Customer"}, {"doctype": "Sales Invoice"}, {"doctype": "Customer Group"}],
		)
		customers = self.ds("Customer")
		# the person: leaves out a column, grants a role, writes a description
		doc = frappe.get_doc("Dataset", customers)
		doc.columns = [c for c in doc.columns if c.fieldname != "customer_type"]
		doc.append("roles", {"role": ROLE})
		doc.description = "Ours"
		doc.save()
		self.assertEqual(self.entry(customers, "customer_type")["state"], "hidden")
		# a chart that groups by a field the far site will drop
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "T241 Customers by Group",
				"chart_type": "Bar",
				"spec": json.dumps(
					{
						"version": 2,
						"metrics": [{"key": "n", "dataset": customers, "aggregate": "count"}],
						"group_by": ["customer_group"],
					}
				),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", chart.name, force=True)
		self.assertEqual(page_api.get_data_source(self.source)["broken"], [])
		# another Dataset of the source meets a chart's group only where it has the field
		both = [customers, self.ds("Sales Invoice")]
		self.assertEqual(page_api.sources_grouped_by("Dataset", both, ["customer_group"]), both)
		self.assertEqual(page_api.sources_grouped_by("Dataset", both, ["posting_date"]), both[1:])
		# the far site: a label changed, a field added on a narrow and on a wide DocType, a field removed
		q = self.far.q
		self.far.run(
			f"update {q('tabDocField')} set label = 'Bill Date' where parent = 'Sales Invoice' and fieldname = 'posting_date'",
			f"update {q('tabDocField')} set label = 'Kind' where parent = 'Customer' and fieldname = 'customer_type'",
			f"delete from {q('tabDocField')} where parent = 'Customer' and fieldname = 'customer_group'",
			f"insert into {q('tabCustom Field')} (name, dt, idx, fieldname, label, fieldtype, options, hidden, is_virtual) values ('Customer-kestrel_since', 'Customer', 98, 'kestrel_since', 'Since', 'Date', null, 0, 0)",
			f"insert into {q('tabCustom Field')} (name, dt, idx, fieldname, label, fieldtype, options, hidden, is_virtual) values ('Sales Invoice-kestrel_region', 'Sales Invoice', 98, 'kestrel_region', 'Region', 'Data', null, 0, 0)",
			f"alter table {q('tabCustomer')} add column kestrel_since date",
			f"alter table {q('tabSales Invoice')} add column kestrel_region text",
		)
		out = page_api.sync_site(self.source)
		self.assertEqual(out["failed"], {})
		cols = self.columns(customers)
		doc = frappe.get_doc("Dataset", customers)
		# the far site's
		self.assertEqual(self.columns(self.ds("Sales Invoice"))["posting_date"].label, "Bill Date")
		self.assertEqual(cols["kestrel_since"].fieldtype, "Date")
		self.assertNotIn("customer_group", cols)
		self.assertEqual(self.entry(customers, "customer_group")["state"], "gone")
		# a wide DocType's new field is offered, not added
		self.assertNotIn("kestrel_region", self.columns(self.ds("Sales Invoice")))
		self.assertEqual(self.entry(self.ds("Sales Invoice"), "kestrel_region")["state"], "hidden")
		# the person's
		self.assertNotIn("customer_type", cols)
		self.assertEqual(self.entry(customers, "customer_type")["state"], "hidden")
		self.assertEqual(self.entry(customers, "customer_type")["label"], "Kind")
		self.assertEqual([r.role for r in doc.roles], [ROLE])
		self.assertEqual(doc.description, "Ours")
		self.assertIsNotNone(frappe.db.get_value("Data Source", self.source, "metadata_synced_on"))
		# the page says what the sync changed, by Dataset, and the chart the gone field broke
		page = page_api.get_data_source(self.source)
		self.assertEqual(
			page["sync_changes"][customers],
			{"gone": ["Customer Group"], "added": ["Since"], "renamed": [["Customer Type", "Kind"]]},
		)
		self.assertEqual(
			page["sync_changes"][self.ds("Sales Invoice")],
			{"added": ["Region"], "renamed": [["Posting Date", "Bill Date"]]},
		)
		self.assertEqual(
			page["broken"],
			[
				{
					"chart": chart.name,
					"title": chart.chart_name,
					"field": "Customer Group",
					"dataset": customers,
				}
			],
		)
		# who reads them: System Manager, and the role the person granted on one
		self.assertEqual(page["readers"], ["System Manager", ROLE])
		# a chart that reads the gone field says so, in words
		with self.assertRaises(frappe.ValidationError) as caught:
			frappe.analytics.run(
				{
					"version": 2,
					"metrics": [{"key": "n", "dataset": customers, "aggregate": "count"}],
					"group_by": ["customer_group"],
				}
			)
		frappe.clear_last_message()
		self.assertIn("no longer has on Customer", str(caught.exception))
		# a column added back by the person stays
		doc = frappe.get_doc("Dataset", customers)
		doc.append("columns", self.entry(customers, "customer_type")["column"])
		doc.save()
		page_api.sync_site(self.source)
		self.assertIn("customer_type", self.columns(customers))
		# a sync that finds nothing new on the far site clears what the last one said
		self.assertEqual(page_api.get_data_source(self.source)["sync_changes"], {})
		# a person cannot add a column the far DocType does not give
		doc = frappe.get_doc("Dataset", customers)
		doc.append("columns", {"fieldname": "made_up", "label": "Made Up", "fieldtype": "Data"})
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		frappe.clear_last_message()

	def test_the_daily_tick_asks_a_sync_of_a_source_due(self):
		from unittest.mock import patch

		page_api.make_site_datasets(self.source, [{"doctype": "Currency"}])
		frappe.db.set_value("Data Source", self.source, "metadata_synced_on", "2026-01-01 00:00:00")
		with patch("frappe.enqueue") as enqueue:
			frappe_sites.sync_due()
		self.assertIn(self.source, [c.kwargs.get("source") for c in enqueue.call_args_list])
		frappe.db.set_value("Data Source", self.source, "sync_every", "By hand")
		with patch("frappe.enqueue") as enqueue:
			frappe_sites.sync_due()
		self.assertNotIn(self.source, [c.kwargs.get("source") for c in enqueue.call_args_list])


def delete_datasets():
	names = frappe.get_all("Dataset", filters={"data_source": ["like", f"{PREFIX}%"]}, pluck="name")
	if names:
		frappe.db.delete("Dataset Column", {"parenttype": "Dataset", "parent": ["in", names]})
		frappe.db.delete("Has Role", {"parenttype": "Dataset", "parent": ["in", names]})
		frappe.db.delete("Dataset", {"name": ["in", names]})
		for n in names:
			frappe.clear_document_cache("Dataset", n)


class TestMariaDBFrappeSite(FrappeSiteKind, DataSourceTestCase):
	KIND = "MariaDB"


class TestPostgresFrappeSite(FrappeSiteKind, DataSourceTestCase):
	KIND = "Postgres"
