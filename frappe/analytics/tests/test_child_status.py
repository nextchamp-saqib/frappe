# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A child table's rows are as submitted or cancelled as their document (critic 7 #3): Explore and
a metric count them by the document's status, read from the document, since a row's own copy can
differ from it."""

import frappe
from frappe.analytics import api, engine, flow_tools
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests import metric_doc
from frappe.tests import IntegrationTestCase

ORDER, LINE = "CS Order", "CS Order Line"
# a parent of the same table, first by name, that the reader may not read
LEDGER = "CS Ledger"
ROLE, READER = "CS Reader", "cs-reader@example.com"


def _drop(name):
	frappe.delete_doc("DocType", name, force=True, ignore_missing=True)
	frappe.db.sql_ddl(f"drop table if exists `tab{name}`")


def _doctype(name, fields, **extra):
	_drop(name)
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "hash",
			"fields": fields,
			"permissions": []
			if extra.get("istable")
			else [
				{"role": "System Manager", "read": 1, "write": 1, "create": 1, "submit": 1, "cancel": 1},
				*([{"role": ROLE, "read": 1}] if name == ORDER else []),
			],
			**extra,
		}
	).insert()


def count(filters):
	spec = {
		"version": 1,
		"metrics": [
			{
				"key": "n",
				"label": "Lines",
				"doctype": LINE,
				"parent_doctype": ORDER,
				"aggregate": "count",
				"filters": filters,
			}
		],
	}
	return engine.run(spec)["rows"][0][-1]


class TestChildStatus(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		if not frappe.db.exists("Role", ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert()
		_doctype(LINE, [{"fieldname": "qty", "fieldtype": "Int", "label": "Qty"}], istable=1)
		_doctype(
			ORDER,
			[{"fieldname": "lines", "fieldtype": "Table", "options": LINE, "label": "Lines"}],
			is_submittable=1,
		)

		_doctype(
			LEDGER,
			[{"fieldname": "lines", "fieldtype": "Table", "options": LINE, "label": "Lines"}],
			is_submittable=1,
		)
		frappe.delete_doc("User", READER, force=True, ignore_missing=True)
		frappe.get_doc(
			{"doctype": "User", "email": READER, "first_name": "CS", "send_welcome_email": 0}
		).insert().add_roles(ROLE, "Desk User")

		def order(*qty):
			return frappe.get_doc({"doctype": ORDER, "lines": [{"qty": q} for q in qty]}).insert()

		order(1, 2).submit()  # submitted: 2 lines
		cancelled = order(3)
		cancelled.submit()
		cancelled.cancel()  # cancelled: 1 line
		order(4).discard()  # a discarded draft: the document is 2, its line keeps 0
		order(5)  # a draft: 1 line
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.delete_doc("User", READER, force=True, ignore_missing=True)
		for name in (LEDGER, ORDER, LINE):
			_drop(name)
		frappe.db.commit()
		super().tearDownClass()

	def test_a_rows_status_is_its_documents(self):
		described = page_api.describe_source({"doctype": LINE, "parent_doctype": ORDER})
		fields = {f["fieldname"]: f for f in described["fields"]}
		status = fields["parent.docstatus"]
		self.assertEqual(status["label"], f"{ORDER} \u203a Document Status")
		self.assertNotIn("via", status)
		self.assertTrue(status["can_group"])
		self.assertFalse(status["can_aggregate"])
		# one status, the document's: the row's own copy is not offered beside it
		self.assertNotIn("docstatus", fields)
		# Flow's field list names it, so its skill's filter is no guess
		self.assertTrue(any(f.startswith("parent.docstatus:") for f in flow_tools._describe(LINE)["fields"]))

	def test_a_row_of_a_discarded_draft_keeps_its_own_status(self):
		"""Why the document's status is read, not the row's: `Document.discard` sets the
		document's alone."""
		self.assertEqual(
			frappe.db.sql(
				f"""select p.docstatus, c.docstatus from `tab{LINE}` c join `tab{ORDER}` p on p.name = c.parent
				where c.qty = 4"""
			),
			((2, 0),),
		)

	def test_rows_of_cancelled_documents_are_left_out_by_the_documents_status(self):
		self.assertEqual(count([]), 5)
		# the submitted order's two lines and the draft's one
		self.assertEqual(count([["parent.docstatus", "!=", 2]]), 3)
		self.assertEqual(count([["parent.docstatus", "=", 1]]), 2)

	def test_a_metric_says_whose_status_it_counts_by(self):
		self.assertEqual(
			api.condition_in_words(["parent.docstatus", "!=", 2], LINE),
			# the first parent by name the reader reads the rows through
			f"{LEDGER} \u203a Document Status is not Cancelled",
		)
		self.assertEqual(api.condition_in_words(["docstatus", "=", 1], ORDER), "Document Status is Submitted")

	def test_a_metric_of_a_child_tables_rows_reads_them_through_its_document(self):
		"""A Metric names the document its rows are read through, as a chart's metric does, and says
		whose status it counts by (ticket 163's first pick)."""
		filters = [["parent.docstatus", "!=", 2]]
		metric = frappe.get_doc(
			metric_doc(
				"CS Lines",
				{"doctype": LINE, "parent_doctype": ORDER, "aggregate": "count", "filters": filters},
			)
		).insert()
		self.addCleanup(frappe.delete_doc, "Metric", metric.name, force=True)
		self.assertEqual((metric.type, metric.document_type), ("Aggregate", LINE))
		self.assertEqual(page_api.query({"version": 1, "metrics": [{"metric": metric.name}]})["rows"], [[3]])
		[found] = page_api.search_metrics(names=[metric.name])
		self.assertEqual(found["parent_doctype"], ORDER)
		self.assertEqual(
			found["words"], f"Count of {LINE} rows where {ORDER} \u203a Document Status is not Cancelled"
		)
		self.assertIsNone(page_api.get_metric_lock(metric.name))
		# one that names no document is refused in words when saved, as a chart's metric is
		with self.assertRaises(frappe.ValidationError) as caught:
			frappe.get_doc(metric_doc("CS Lines Alone", {"doctype": LINE, "aggregate": "count"})).insert()
		frappe.clear_last_message()
		self.assertIn("name the one it is read through as parent_doctype", str(caught.exception))

	def test_a_table_opened_without_its_document_is_read_through_one_the_reader_reads(self):
		"""Its first parent by name (CS Ledger) is one the reader may not read: the address with no
		parent, the rows and the panel read it through CS Order, which she reads (critic 7 #3)."""
		frappe.set_user(READER)
		described = page_api.describe_source({"doctype": LINE})
		self.assertEqual(described["source"]["parent_doctype"], ORDER)
		rows = page_api.get_rows({"version": 1, "source": {"doctype": LINE}, "columns": ["qty"]}, limit=50)
		self.assertEqual(rows["total"], 5)
		frappe.set_user("Administrator")
		self.assertEqual(page_api.describe_source({"doctype": LINE})["source"]["parent_doctype"], LEDGER)

	def test_a_value_search_offers_only_metrics_the_steps_filters_apply_to(self):
		"""Explore of the rows, filtered by their document's status, offers no saved metric of a
		DocType that has no such status; one it offers reads under the filter (ticket 184)."""
		lines = frappe.get_doc(
			metric_doc("CS Lines Any", {"doctype": LINE, "parent_doctype": ORDER, "aggregate": "count"})
		).insert()
		orders = frappe.get_doc(metric_doc("CS Orders", {"doctype": ORDER, "aggregate": "count"})).insert()
		for m in (lines, orders):
			self.addCleanup(frappe.delete_doc, "Metric", m.name, force=True)
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(READER)
		names = [lines.name, orders.name]
		self.assertEqual({m["name"] for m in page_api.search_metrics(names=names)}, set(names))
		status = [["parent.docstatus", "!=", 2]]
		self.assertEqual(
			[m["name"] for m in page_api.search_metrics(names=names, filters=status)], [lines.name]
		)
		self.assertEqual(
			page_api.query({"version": 1, "metrics": [{"metric": lines.name}], "filters": status})["rows"],
			[[3]],
		)
		# the parent's own status applies to its own metric
		own = [["docstatus", "!=", 2]]
		self.assertIn(orders.name, [m["name"] for m in page_api.search_metrics(names=names, filters=own)])
		# a step with an "Or…" filter offers its metrics too: an any is a step's filter (ticket 199)
		either = [{"any": [["docstatus", "!=", 2], ["name", "like", "%"]]}]
		self.assertIn(orders.name, [m["name"] for m in page_api.search_metrics(names=names, filters=either)])
		self.assertEqual(
			page_api.query({"version": 1, "metrics": [{"metric": orders.name}], "filters": own})["rows"],
			[[2]],
		)
