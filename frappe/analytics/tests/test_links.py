# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Links in the engine: linked fields at any depth, related records as a value, child
rows as a source, the same on a result. Each number is checked against plain SQL, as real users."""

from collections import Counter
from unittest.mock import patch

import frappe
from frappe.analytics import api, engine
from frappe.analytics.links import Links
from frappe.analytics.page.insights import api as page_api
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate

GROUP, COMPANY, CUSTOMER = "LK Group", "LK Company", "LK Customer"
INVOICE, ITEM, PAYMENT, NOTE = "LK Invoice", "LK Invoice Item", "LK Payment", "LK Note"
READER_ROLE, GROUP_ROLE, PAYER_ROLE = "LK Reader", "LK Grouper", "LK Payer"
READER = "lk-reader@example.com"  # every role, restricted to company LK A
NARROW = "lk-narrow@example.com"  # LK Reader only: no groups, no payments
OUTSIDER = "lk-outsider@example.com"  # LK Grouper only: no invoices
START = getdate("2026-01-01")

GROUPS = [("P1", None), ("P2", None), ("G1", "P1"), ("G2", "P2"), ("G3", "P1")]
# name, group, company, credit limit, days after START it was made
CUSTOMERS = [
	("c1", "G1", "LK A", 1000, -30),
	("c2", "G2", "LK A", 500, -10),
	("c3", "G3", "LK B", 300, 0),
	("c4", "G1", "LK B", 200, 5),
	("c5", "G2", "LK A", 100, 7),  # no invoices
]
# customer, company, amount, days after START, status, items (item group, amount)
INVOICES = [
	("c1", "LK A", 100, 0, "Paid", [("Tools", 60), ("Services", 40)]),
	("c1", "LK A", 50, 20, "Unpaid", [("Tools", 50)]),
	("c2", "LK A", 300, 40, "Paid", [("Services", 300)]),
	("c2", "LK A", 70, 400, "Unpaid", [("Tools", 70)]),
	("c3", "LK A", 25, 3, "Unpaid", [("Tools", 25)]),  # a company B customer billed by A
	("c3", "LK B", 500, 10, "Paid", [("Services", 200), ("Tools", 300)]),
	("c4", "LK B", 80, 50, "Unpaid", [("Tools", 80)]),
]
# company, customer, amount, days after START
PAYMENTS = [("LK A", "c1", 100, 2), ("LK A", "c1", 20, 30), ("LK A", "c2", 300, 45), ("LK B", "c3", 500, 12)]


def _doctype(name, fields, perms, **extra):
	if frappe.db.exists("DocType", name):
		frappe.delete_doc("DocType", name, force=True)
	frappe.db.sql_ddl(f"drop table if exists `tab{name}`")
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "hash",
			"fields": fields,
			"permissions": perms,
			**extra,
		}
	).insert()


def _user(email, roles):
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True)
	user = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0]}).insert()
	user.add_roles(*roles)


def _perm(*roles):
	return [{"role": "System Manager", "read": 1, "write": 1, "create": 1}] + [
		{"role": r, "read": 1} for r in roles
	]


def sql(query, *args):
	return frappe.db.sql(query, args)


def v1(spec):
	return {"version": 1, **spec}


def run(spec):
	return engine.run(v1(spec))


def get_rows(doctype, columns=(), **kw):
	return page_api.get_rows(v1({"source": {"doctype": doctype}, "columns": list(columns), **kw}))


def link(fieldname, options, label=None):
	return {"fieldname": fieldname, "fieldtype": "Link", "options": options, "label": label or fieldname}


class TestLinks(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		for role in (READER_ROLE, GROUP_ROLE, PAYER_ROLE):
			if not frappe.db.exists("Role", role):
				frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert()
		_doctype(
			GROUP,
			[
				{"fieldname": "title", "fieldtype": "Data", "label": "Title"},
				link("parent_group", GROUP, "Parent"),
			],
			_perm(GROUP_ROLE),
		)
		_doctype(
			COMPANY, [{"fieldname": "region", "fieldtype": "Data", "label": "Region"}], _perm(READER_ROLE)
		)
		_doctype(
			CUSTOMER,
			[
				link("customer_group", GROUP, "Customer Group"),
				link("company", COMPANY, "Company"),
				{"fieldname": "credit_limit", "fieldtype": "Currency", "label": "Credit Limit"},
				{"fieldname": "since", "fieldtype": "Date", "label": "Customer Since"},
			],
			_perm(READER_ROLE),
		)
		_doctype(
			ITEM,
			[
				{"fieldname": "item_group", "fieldtype": "Data", "label": "Item Group"},
				{"fieldname": "amount", "fieldtype": "Currency", "label": "Amount"},
			],
			[],
			istable=1,
		)
		_doctype(
			INVOICE,
			[
				link("customer", CUSTOMER, "Customer"),
				link("company", COMPANY, "Company"),
				{"fieldname": "amount", "fieldtype": "Currency", "label": "Amount"},
				{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
				{"fieldname": "status", "fieldtype": "Select", "options": "Paid\nUnpaid", "label": "Status"},
				{"fieldname": "items", "fieldtype": "Table", "options": ITEM, "label": "Items"},
			],
			_perm(READER_ROLE),
		)
		_doctype(
			PAYMENT,
			[
				link("company", COMPANY, "Company"),
				link("party_type", "DocType", "Party Type"),
				{
					"fieldname": "party",
					"fieldtype": "Dynamic Link",
					"options": "party_type",
					"label": "Party",
				},
				{"fieldname": "paid_amount", "fieldtype": "Currency", "label": "Paid Amount"},
				{"fieldname": "cost", "fieldtype": "Currency", "label": "Cost", "permlevel": 1},
				{"fieldname": "posting_date", "fieldtype": "Date", "label": "Posting Date"},
			],
			[*_perm(PAYER_ROLE), {"role": "System Manager", "read": 1, "write": 1, "permlevel": 1}],
		)
		_doctype(NOTE, [{"fieldname": "text", "fieldtype": "Data", "label": "Text"}], _perm(READER_ROLE))

		for name, parent in GROUPS:
			frappe.get_doc({"doctype": GROUP, "title": name, "parent_group": parent}).insert().rename(
				name, force=True
			)
		for name, region in (("LK A", "North"), ("LK B", "South")):
			frappe.get_doc({"doctype": COMPANY, "region": region}).insert().rename(name, force=True)
		for name, group, company, credit, days in CUSTOMERS:
			frappe.get_doc(
				{
					"doctype": CUSTOMER,
					"customer_group": group,
					"company": company,
					"credit_limit": credit,
					"since": add_days(START, days),
				}
			).insert().rename(name, force=True)
		for customer, company, amount, days, status, items in INVOICES:
			frappe.get_doc(
				{
					"doctype": INVOICE,
					"customer": customer,
					"company": company,
					"amount": amount,
					"posting_date": add_days(START, days),
					"status": status,
					"items": [{"item_group": g, "amount": a} for g, a in items],
				}
			).insert()
		for company, party, amount, days in PAYMENTS:
			frappe.get_doc(
				{
					"doctype": PAYMENT,
					"company": company,
					"party_type": CUSTOMER,
					"party": party,
					"paid_amount": amount,
					"cost": 1,
					"posting_date": add_days(START, days),
				}
			).insert()
		# a payment to another kind of party must not count for a customer of the same name
		frappe.get_doc(
			{"doctype": PAYMENT, "company": "LK A", "party_type": NOTE, "party": "c1", "paid_amount": 9}
		).insert(ignore_links=True)

		_user(READER, [READER_ROLE, GROUP_ROLE, PAYER_ROLE, "Desk User"])
		_user(NARROW, [READER_ROLE, "Desk User"])
		_user(OUTSIDER, [GROUP_ROLE, "Desk User"])
		for user in (READER, NARROW):
			frappe.get_doc(
				{"doctype": "User Permission", "user": user, "allow": COMPANY, "for_value": "LK A"}
			).insert(ignore_permissions=True)
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for user in (READER, NARROW, OUTSIDER):
			frappe.db.delete("User Permission", {"user": user})
			frappe.delete_doc("User", user, force=True, ignore_missing=True)
		for dt in (NOTE, PAYMENT, INVOICE, ITEM, CUSTOMER, COMPANY, GROUP):
			frappe.delete_doc("DocType", dt, force=True, ignore_missing=True)
		for role in (READER_ROLE, GROUP_ROLE, PAYER_ROLE):
			frappe.delete_doc("Role", role, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")

	# helpers

	def metric(self, label="Total", doctype=INVOICE, aggregate="sum", field="amount", **kw):
		m = {"label": label, "doctype": doctype, "aggregate": aggregate, **kw}
		if aggregate != "count":
			m["field"] = field
		return m

	def values(self, result, metric=None):
		names = [c["name"] for c in result["columns"]]
		index = names.index(metric) if metric else len(names) - 1
		dims = [i for i, c in enumerate(result["columns"]) if c["kind"] != "metric"]
		return {tuple(r[i] for i in dims): r[index] for r in result["rows"]}

	def related(self, key, aggregate="count", **related):
		return {"key": key, "label": key, "aggregate": aggregate, **related}

	# 1. a linked field at any depth

	def test_linked_field_two_levels_deep_everywhere(self):
		result = run({"metrics": [self.metric()], "group_by": ["customer.customer_group.parent_group"]})
		expected = sql(
			"""select g.parent_group, sum(i.amount) from `tabLK Invoice` i
			left join `tabLK Customer` c on c.name = i.customer
			left join `tabLK Group` g on g.name = c.customer_group group by 1"""
		)
		self.assertEqual(self.values(result), {(k,): float(v) for k, v in expected})
		column = result["columns"][0]
		self.assertEqual(
			(column["label"], column["path_label"]), ("Parent", "Customer: Customer Group: Parent")
		)
		self.assertEqual(column["options"], GROUP)

		# in a filter, a metric's field and own filters, and a date field
		result = run(
			{
				"metrics": [
					self.metric(
						"Credit",
						field="customer.credit_limit",
						date_field="posting_date",
						filters=[["customer.company.region", "=", "North"]],
					),
					self.metric("Since", aggregate="count", date_field="customer.since"),
				],
				"filters": [["customer.customer_group.parent_group", "=", "P1"]],
				"time": {"interval": "year"},
			}
		)
		credit = sql(
			"""select sum(c.credit_limit) from `tabLK Invoice` i join `tabLK Customer` c on c.name = i.customer
			join `tabLK Group` g on g.name = c.customer_group join `tabLK Company` k on k.name = c.company
			where g.parent_group = 'P1' and k.region = 'North'"""
		)[0][0]
		self.assertEqual(sum(v or 0 for v in self.values(result, "credit").values()), float(credit))
		by_year = Counter(
			str(since.year)
			for (since,) in sql(
				"""select c.since from `tabLK Invoice` i join `tabLK Customer` c on c.name = i.customer
				join `tabLK Group` g on g.name = c.customer_group where g.parent_group = 'P1'"""
			)
		)
		self.assertEqual(
			{k[0][:4]: v for k, v in self.values(result, "since").items() if v},
			dict(by_year),
		)

		# rows: columns and sort through two Links
		out = get_rows(
			INVOICE,
			["name", "customer.customer_group.parent_group", "customer.since"],
			order_by=[{"by": "customer.since", "order": "asc"}],
		)
		self.assertEqual(out["total"], len(INVOICES))
		self.assertEqual(out["rows"][0]["customer.since"], str(add_days(START, -30)))
		self.assertEqual(out["columns"][1]["label"], "Customer: Customer Group: Parent")

	def test_linked_field_permissions(self):
		# READER is restricted to LK A: c3 is a customer of LK B, so the invoice LK A made to c3 counts,
		# with no group (the join reads the customer as the user may)
		frappe.set_user(READER)
		result = run({"metrics": [self.metric(aggregate="count")], "group_by": ["customer.customer_group"]})
		self.assertEqual(self.values(result), {("G1",): 2, ("G2",): 2, (None,): 1})

		# no select on LK Group: its fields cannot be reached, the Link's value still can
		frappe.set_user(NARROW)
		run({"metrics": [self.metric(aggregate="count")], "group_by": ["customer.customer_group"]})
		for spec in (
			{"group_by": ["customer.customer_group.parent_group"]},
			{"filters": [["customer.customer_group.title", "=", "G1"]]},
		):
			self.assertRaises(
				frappe.PermissionError, run, {"metrics": [self.metric(aggregate="count")], **spec}
			)
		self.assertRaises(frappe.PermissionError, get_rows, INVOICE, ["customer.customer_group.title"])
		# a path that is not a Link is refused
		self.assertRaises(
			frappe.ValidationError, run, {"metrics": [self.metric()], "group_by": ["amount.region"]}
		)

	# 2. related records as a value

	def test_related_records_beside_each_customer(self):
		spec = {
			"metrics": [self.metric("Customers", doctype=CUSTOMER, aggregate="count")],
			"group_by": ["name", "payments", "paid", "first_invoice", "invoices"],
			"related": [
				self.related("payments", doctype=PAYMENT, link_field="party"),
				self.related("paid", "sum", doctype=PAYMENT, link_field="party", field="paid_amount"),
				self.related(
					"first_invoice", "min", doctype=INVOICE, link_field="customer", field="posting_date"
				),
				self.related(
					"invoices", doctype=INVOICE, link_field="customer", filters=[["status", "=", "Paid"]]
				),
			],
		}
		got = {k[0]: k[1:] for k in self.values(run(spec))}
		expected = sql(
			"""select c.name,
				(select count(*) from `tabLK Payment` p where p.party = c.name and p.party_type = 'LK Customer'),
				(select coalesce(sum(paid_amount), 0) from `tabLK Payment` p where p.party = c.name and p.party_type = 'LK Customer'),
				(select min(posting_date) from `tabLK Invoice` i where i.customer = c.name),
				(select count(*) from `tabLK Invoice` i where i.customer = c.name and i.status = 'Paid')
			from `tabLK Customer` c"""
		)
		self.assertEqual(got, {n: (p, float(s), str(d) if d else None, i) for n, p, s, d, i in expected})
		self.assertEqual(got["c5"], (0, 0, None, 0))

		# in a filter ("customers with no invoices"), a metric's field, and a formula over two of them
		result = run(
			{
				"metrics": [
					self.metric(
						"None", doctype=CUSTOMER, aggregate="count", filters=[["invoice_count", "=", 0]]
					),
					self.metric("Paid", doctype=CUSTOMER, field="paid_total"),
					{
						"label": "Left",
						"formula": "{billed} - {paid}",
						"parts": [self.metric("Billed", doctype=CUSTOMER, field="billed_total")],
					},
				],
				"related": [
					self.related("invoice_count", doctype=INVOICE, link_field="customer"),
					self.related(
						"paid_total", "sum", doctype=PAYMENT, link_field="party", field="paid_amount"
					),
					self.related(
						"billed_total", "sum", doctype=INVOICE, link_field="customer", field="amount"
					),
				],
			}
		)
		billed = sum(i[2] for i in INVOICES)
		paid = sum(p[2] for p in PAYMENTS)
		self.assertEqual(result["rows"], [[1, paid, billed - paid]])

	def test_grouped_by_a_related_value(self):
		spec = {
			"metrics": [self.metric("N", doctype=CUSTOMER, aggregate="count")],
			"group_by": ["paid_invoices"],
			"related": [
				self.related(
					"paid_invoices", doctype=INVOICE, link_field="customer", filters=[["status", "=", "Paid"]]
				)
			],
		}
		result = run(spec)
		self.assertEqual(self.values(result), {(0,): 2, (1,): 3})
		self.assertEqual(result["columns"][0]["fieldtype"], "Int")

	def test_a_related_value_adds_up_only_the_records_the_query_reaches(self):
		spec = {
			"metrics": [self.metric("N", doctype=CUSTOMER, aggregate="count")],
			"group_by": ["invoices"],
			"related": [self.related("invoices", doctype=INVOICE, link_field="customer")],
			"filters": [["company", "=", "LK A"]],
		}
		sent = []
		real = frappe.db.sql
		with patch.object(frappe.db, "sql", lambda q, *a, **k: sent.append(str(q)) or real(q, *a, **k)):
			result = run(spec)
		expected = sql(
			"""select n, count(*) from (select c.name, (select count(*) from `tabLK Invoice` i
				where i.customer = c.name) n from `tabLK Customer` c where c.company = 'LK A') t group by n"""
		)
		self.assertEqual(self.values(result), {(n,): count for n, count in expected})
		# the summary reads the invoices of those customers alone, not every customer's
		# each database quotes names its own way
		sent = [q.replace("`", "").replace('"', "") for q in sent]
		(summary,) = [q for q in sent if "tabLK Invoice" in q]
		self.assertIn("customer IN (SELECT name FROM tabLK Customer WHERE company=", summary)

	def test_related_through_via_and_rows(self):
		# on each invoice: the first invoice date of the same customer
		related = [
			self.related(
				"first", "min", doctype=INVOICE, link_field="customer", via="customer", field="posting_date"
			)
		]
		out = get_rows(INVOICE, ["name", "customer", "first"], related=related)
		expected = dict(
			sql(
				"""select i.name, (select min(o.posting_date) from `tabLK Invoice` o where o.customer = i.customer)
				from `tabLK Invoice` i"""
			)
		)
		self.assertEqual(
			{r["name"]: r["first"] for r in out["rows"]}, {k: str(v) for k, v in expected.items()}
		)

		# rows behind a point grouped by a related value
		spec = {
			"metrics": [self.metric("N", doctype=CUSTOMER, aggregate="count")],
			"group_by": ["invoices"],
			"related": [self.related("invoices", doctype=INVOICE, link_field="customer")],
		}
		behind = page_api.get_point_rows(v1(spec), point={"group": {"invoices": 2}})
		self.assertEqual({r["name"] for r in behind["rows"]}, {"c1", "c2", "c3"})

	def test_related_with_the_users_permissions(self):
		spec = {
			"metrics": [self.metric("Paid", doctype=CUSTOMER, field="paid_total")],
			"related": [
				self.related("paid_total", "sum", doctype=PAYMENT, link_field="party", field="paid_amount")
			],
			"group_by": ["name"],
		}
		frappe.set_user(READER)
		got = self.values(run(spec))
		# READER sees the customers of LK A and, inside the summary, only the payments of LK A
		expected = sql(
			"""select c.name, (select coalesce(sum(paid_amount), 0) from `tabLK Payment` p
				where p.party = c.name and p.party_type = 'LK Customer' and p.company = 'LK A')
			from `tabLK Customer` c where c.company = 'LK A'"""
		)
		self.assertEqual(got, {(n,): float(v) for n, v in expected})
		# no role on the related DocType: refused, not a zero
		frappe.set_user(NARROW)
		self.assertRaises(frappe.PermissionError, run, spec)

	def test_hostile_related_is_refused(self):
		def refused(exc, **related):
			spec = {
				"metrics": [self.metric("N", doctype=CUSTOMER, aggregate="count")],
				"group_by": ["x"],
				"related": [self.related("x", **related)],
			}
			self.assertRaises(exc, run, spec)

		refused(frappe.ValidationError, doctype=NOTE, link_field="text")  # not a Link
		refused(frappe.ValidationError, doctype=NOTE, link_field="customer")  # no such field
		refused(frappe.ValidationError, doctype=INVOICE, link_field="company")  # a Link to another DocType
		refused(frappe.ValidationError, doctype=INVOICE, link_field="amount; drop table x")
		refused(frappe.ValidationError, doctype="No Such DocType", link_field="customer")
		refused(
			frappe.ValidationError, doctype=INVOICE, link_field="customer", aggregate="sum", field="no_such"
		)
		refused(
			frappe.ValidationError,
			doctype=INVOICE,
			link_field="customer",
			filters=[["customer.company", "=", "LK A"]],
		)
		refused(frappe.ValidationError, doctype=ITEM, link_field="parent")  # not a table of a customer
		frappe.set_user(READER)
		# a field the user cannot read (permlevel 1)
		refused(frappe.PermissionError, doctype=PAYMENT, link_field="party", aggregate="sum", field="cost")

	# 3. what can be reached

	def test_describe_source_lists_related_records(self):
		related = page_api.describe_source({"doctype": INVOICE})["related"]
		self.assertEqual(
			related[0],
			{
				"doctype": ITEM,
				"label": "Items",
				"link_field": "parent",
				"link_label": INVOICE,
				"kind": "child",
			},
		)
		related = page_api.describe_source({"doctype": CUSTOMER})["related"]
		pairs = [(r["doctype"], r["link_field"], r["kind"]) for r in related]
		self.assertIn((INVOICE, "customer", "link"), pairs)
		self.assertIn((PAYMENT, "party", "dynamic"), pairs)
		self.assertEqual(len(pairs), len(set((d, f) for d, f, _k in pairs)))
		frappe.set_user(NARROW)
		pairs = [
			(r["doctype"], r["link_field"])
			for r in page_api.describe_source({"doctype": CUSTOMER})["related"]
		]
		self.assertIn((INVOICE, "customer"), pairs)
		self.assertNotIn((PAYMENT, "party"), pairs)

	# 4. child rows as a source

	def test_child_rows_as_a_source(self):
		lines = self.metric("Lines", doctype=ITEM, parent_doctype=INVOICE)
		result = run({"metrics": [lines], "group_by": ["parent.customer.customer_group", "item_group"]})
		expected = sql(
			"""select c.customer_group, t.item_group, sum(t.amount) from `tabLK Invoice Item` t
			join `tabLK Invoice` i on i.name = t.parent join `tabLK Customer` c on c.name = i.customer group by 1, 2"""
		)
		self.assertEqual(self.values(result), {(g, ig): float(v) for g, ig, v in expected})

		described = page_api.describe_source({"doctype": ITEM})
		self.assertEqual(described["source"]["parent_doctype"], INVOICE)
		self.assertEqual(described["fields"][0]["fieldname"], "parent")
		self.assertIn("parent.customer", {f["fieldname"] for f in described["fields"]})

		# per invoice, the sum of its Services lines
		spec = {
			"metrics": [self.metric("Services", field="services_total")],
			"group_by": ["name"],
			"related": [
				self.related(
					"services_total",
					"sum",
					doctype=ITEM,
					link_field="parent",
					field="amount",
					filters=[["item_group", "=", "Services"]],
				)
			],
		}
		expected = sql(
			"""select i.name, coalesce((select sum(amount) from `tabLK Invoice Item` t
				where t.parent = i.name and t.item_group = 'Services'), 0) from `tabLK Invoice` i"""
		)
		self.assertEqual(self.values(run(spec)), {(n,): float(v) for n, v in expected})

		# the child rows of the documents the user may read, and none without the parent
		frappe.set_user(READER)
		total = run({"metrics": [lines]})["rows"][0][0]
		self.assertEqual(
			total,
			float(
				sql(
					"select sum(t.amount) from `tabLK Invoice Item` t join `tabLK Invoice` i on i.name = t.parent where i.company = 'LK A'"
				)[0][0]
			),
		)
		out = get_rows(ITEM, ["item_group", "parent.customer"])
		self.assertEqual(out["total"], 6)
		frappe.set_user(OUTSIDER)
		self.assertRaises(frappe.PermissionError, run, {"metrics": [lines]})
		self.assertRaises(frappe.PermissionError, get_rows, ITEM, ["item_group"])
		self.assertRaises(frappe.PermissionError, page_api.describe_source, {"doctype": ITEM})

	# 5. the same on a result

	def test_links_on_a_grouped_result(self):
		spec = {
			"steps": {"per_customer": {"metrics": [self.metric("Billed")], "group_by": ["customer"]}},
			"metrics": [
				{"label": "Billed", "step": "per_customer", "aggregate": "sum", "field": "billed"},
				{"label": "Paid", "step": "per_customer", "aggregate": "sum", "field": "paid_total"},
			],
			"group_by": ["customer.customer_group.parent_group"],
			"related": [
				self.related(
					"paid_total",
					"sum",
					doctype=PAYMENT,
					link_field="party",
					via="customer",
					field="paid_amount",
				)
			],
		}
		result = run(spec)
		billed = sql(
			"""select g.parent_group, sum(i.amount) from `tabLK Invoice` i join `tabLK Customer` c on c.name = i.customer
			join `tabLK Group` g on g.name = c.customer_group group by 1"""
		)
		paid = sql(
			"""select g.parent_group, sum(p.paid_amount) from `tabLK Payment` p join `tabLK Customer` c on c.name = p.party
			join `tabLK Group` g on g.name = c.customer_group where p.party_type = 'LK Customer'
			and p.party in (select customer from `tabLK Invoice`) group by 1"""
		)
		self.assertEqual(self.values(result, "billed"), {(k,): float(v) for k, v in billed})
		self.assertEqual(self.values(result, "paid"), {(k,): float(v) for k, v in paid})

	# 6. a number's own conditions act on the number

	def test_count_where_keeps_groups_with_none(self):
		spec = {
			"metrics": [self.metric("Paid", aggregate="count", filters=[["status", "=", "Paid"]])],
			"group_by": ["customer"],
		}
		self.assertEqual(self.values(run(spec)), {("c1",): 1, ("c2",): 1, ("c3",): 1, ("c4",): 0})
		# so "customers with no paid invoice" is one step further
		follow = {
			"steps": {"paid": spec},
			"metrics": [{"label": "N", "step": "paid", "aggregate": "count", "filters": [["paid", "=", 0]]}],
		}
		self.assertEqual(run(follow)["rows"], [[1]])

	# 7. set and not set on a linked field, as on the field's own DocType

	def test_set_on_a_linked_field_reads_the_fields_type(self):
		"""A linked number of 0 is not set, as it is on its own DocType; a linked date is set when it
		holds one; an invoice whose customer is gone has every field of it not set."""
		try:
			frappe.db.set_value(CUSTOMER, "c4", "credit_limit", 0)
			frappe.db.set_value(CUSTOMER, "c2", "since", None)
			frappe.get_doc(
				{"doctype": INVOICE, "customer": "c9", "company": "LK A", "amount": 7, "status": "Paid"}
			).insert(ignore_links=True)

			def invoices(*f):
				return run({"metrics": [self.metric(aggregate="count")], "filters": [list(f)]})["rows"][0][0]

			def customers(*f):
				spec = {"metrics": [self.metric(doctype=CUSTOMER, aggregate="count")], "filters": [list(f)]}
				return run(spec)["rows"][0][0]

			self.assertEqual(customers("credit_limit", "is", "not set"), 1)
			# c4's one invoice and the one of the customer that is gone
			self.assertEqual(invoices("customer.credit_limit", "is", "not set"), 2)
			self.assertEqual(invoices("customer.credit_limit", "is", "set"), 6)
			# c2's two invoices, and the gone customer's
			self.assertEqual(invoices("customer.since", "is", "not set"), 3)
			self.assertEqual(invoices("customer.since", "is", "set"), 5)
			# a date is never compared with '' (Postgres refuses it)
			links = Links(INVOICE)
			criterion = links.criterion("customer.since", links.term("customer.since"), "is", "set")
			self.assertNotIn("''", str(criterion))
		finally:
			frappe.db.rollback()

	def test_contains_on_a_link_reads_the_title_it_shows(self):
		"""`like` on a Link whose DocType shows its title in links matches the title or the ID, and
		`not like` neither; a user who may not read the linked DocType matches the ID alone. Who made a
		record is a Link to User, which shows the full name."""
		try:
			frappe.db.set_value("DocType", GROUP, {"title_field": "title", "show_title_field_in_link": 1})
			frappe.clear_cache(doctype=GROUP)
			frappe.db.set_value(GROUP, "G1", "title", "Tools and Hardware")
			frappe.db.set_value(
				NOTE, frappe.get_doc({"doctype": NOTE, "text": "x"}).insert().name, "owner", READER
			)
			frappe.db.set_value("User", READER, "full_name", "Reena Kapoor")

			def customers(*f):
				spec = {"metrics": [self.metric(doctype=CUSTOMER, aggregate="count")], "filters": [list(f)]}
				return run(spec)["rows"][0][0]

			# c1 and c4 are in G1, by its title; c3 by the ID G3
			self.assertEqual(customers("customer_group", "like", "%hardware%"), 2)
			self.assertEqual(customers("customer_group", "like", "%G3%"), 1)
			self.assertEqual(customers("customer_group", "not like", "%hardware%"), 3)
			self.assertEqual(customers("customer_group", "not like", "%G%"), 0)
			# the rows behind it read the same
			self.assertEqual(
				len(get_rows(CUSTOMER, ["name"], filters=[["customer_group", "like", "%hardware%"]])["rows"]),
				2,
			)

			notes = {"metrics": [self.metric(doctype=NOTE, aggregate="count")]}
			self.assertEqual(run({**notes, "filters": [["owner", "like", "%reena%"]]})["rows"][0][0], 1)
			self.assertEqual(run({**notes, "filters": [["owner", "like", "%lk-reader%"]]})["rows"][0][0], 1)

			# no select on LK Group: the ID alone, not a refusal (c1, of LK A, the one company NARROW sees)
			frappe.set_user(NARROW)
			self.assertEqual(customers("customer_group", "like", "%hardware%"), 0)
			self.assertEqual(customers("customer_group", "like", "%G1%"), 1)
		finally:
			frappe.set_user("Administrator")
			frappe.db.rollback()
			frappe.clear_cache(doctype=GROUP)

	def test_every_number_type_can_be_summed(self):
		for fieldtype in ("Int", "Long Int", "Float", "Currency", "Percent", "Check", "Rating", "Duration"):
			with self.subTest(fieldtype):
				self.assertTrue(api._describe({"fieldname": "x", "fieldtype": fieldtype})["can_aggregate"])
		for fieldtype in ("Data", "Date", "Time", "Link", "Select"):
			with self.subTest(fieldtype):
				self.assertFalse(api._describe({"fieldname": "x", "fieldtype": fieldtype})["can_aggregate"])
