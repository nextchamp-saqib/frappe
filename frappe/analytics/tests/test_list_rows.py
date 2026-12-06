# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Chart or a Metric the user may not compute is not a row of their list queries: its stored values
name records of sources they may not read (ticket 201). `frappe.client.get_list`, Desk's list and
report, `get_value`, `get_count` and link search leave it out; a single read still opens it locked,
and the page's own lists still show it, marked locked and without its values."""

import json

import frappe
import frappe.client
import frappe.desk.reportview
import frappe.desk.search
import frappe.share
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests import metric_doc
from frappe.tests import IntegrationTestCase

PREFIX = "LR201"
ROLE = "LR201 Reader"
TABLE = "_test_lr201_rows"
DATASET = "LR201 Rows"
NONE = "lr201-none@example.com"  # Desk User: reads their own ToDos, no Error Log, no Dataset
UP = "lr201-up@example.com"  # as NONE, with a User Permission on Role
FULL = "lr201-full@example.com"  # System Manager: reads everything
SECRET = f"{PREFIX} Secret Method"


class TestListRows(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))
		frappe.set_user("Administrator")
		if not frappe.db.exists("Role", ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert()
		for user, roles in (
			(NONE, ["Desk User"]),
			(UP, ["Desk User"]),
			(FULL, ["Desk User", "System Manager"]),
		):
			if not frappe.db.exists("User", user):
				frappe.get_doc(
					{
						"doctype": "User",
						"email": user,
						"first_name": user.split("@")[0],
						"send_welcome_email": 0,
					}
				).insert()
			frappe.get_doc("User", user).add_roles(*roles)
		if not frappe.db.exists("User Permission", {"user": UP, "allow": "Role"}):
			frappe.get_doc(
				{"doctype": "User Permission", "user": UP, "allow": "Role", "for_value": "Desk User"}
			).insert()
		frappe.db.sql_ddl(f"drop table if exists {TABLE}")
		frappe.db.sql_ddl(f"create table {TABLE} (id int, amount decimal(18,2))")
		frappe.db.sql(f"insert into {TABLE} values (1, 10), (2, 20)")
		frappe.db.commit()
		if not frappe.db.exists("Dataset", DATASET):
			frappe.get_doc(
				{
					"doctype": "Dataset",
					"dataset_name": DATASET,
					"query": f"select id, amount from {TABLE}",
					"columns": [
						{"fieldname": "id", "label": "ID", "fieldtype": "Int"},
						{"fieldname": "amount", "label": "Amount", "fieldtype": "Float"},
					],
					"roles": [{"role": ROLE}],
				}
			).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.delete_doc("Dataset", DATASET, force=True, ignore_missing=True)
		frappe.db.delete("User Permission", {"user": UP})
		frappe.db.sql_ddl(f"drop table if exists {TABLE}")
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		errors = {"key": "n", "doctype": "Error Log", "aggregate": "count"}
		todos = {"key": "t", "doctype": "ToDo", "aggregate": "count"}
		self.metric = frappe.get_doc(
			metric_doc(f"{PREFIX} Errors", {"doctype": "Error Log", "aggregate": "count"})
		).insert()
		self.addCleanup(frappe.delete_doc, "Metric", self.metric.name, force=True)
		self.charts = {
			# a filter value names a record of a source the user may not read
			"errors": self.chart({"metrics": [errors], "filters": [["method", "=", SECRET]]}),
			# a source the user reads, filtered on a record their User Permissions hide
			"todos": self.chart({"metrics": [todos], "filters": [["role", "=", "System Manager"]]}),
			# two sources, one the user may not read
			"both": self.chart({"metrics": [todos, errors], "filters": [["owner", "=", SECRET]]}, "Table"),
			"metric": self.chart({"metrics": [{"key": "m", "metric": self.metric.name}]}),
			"dataset": self.chart({"metrics": [{"key": "d", "dataset": DATASET, "aggregate": "count"}]}),
		}

	def chart(self, spec: dict, chart_type: str = "Number") -> str:
		doc = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": f"{PREFIX} {frappe.generate_hash(length=6)}",
				"chart_type": chart_type,
				"spec": json.dumps({"version": 2, **spec}),
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", doc.name, force=True)
		return doc.name

	def ours(self, doctype="Chart") -> dict[str, set[str]]:
		"""What each list call gives the session user of this test's rows."""
		title = {"Chart": "chart_name", "Metric": "metric_name"}[doctype]
		like = [[title, "like", f"{PREFIX}%"]]
		frappe.local.form_dict = frappe._dict(
			doctype=doctype, fields=json.dumps(["name", "spec"]), filters=json.dumps(like), page_length=0
		)
		report = frappe.desk.reportview.get()
		found = frappe.desk.search.search_link(doctype, PREFIX, page_length=100)
		return {
			"get_list": {
				r.name for r in frappe.client.get_list(doctype, ["name", "spec"], like, limit_page_length=0)
			},
			"reportview": {r[0] for r in report["values"]} if report else set(),
			"get_value": {
				n
				for n in self.all(doctype)
				if frappe.client.get_value(doctype, ["name", "spec"], {"name": n})
			},
			"search_link": {r["value"] for r in found},
		}

	def all(self, doctype):
		return set(self.charts.values()) if doctype == "Chart" else {self.metric.name}

	def test_a_chart_the_user_may_not_compute_is_no_row_of_their_lists(self):
		readable = {self.charts["todos"]}
		for user, listed in (
			(NONE, readable),
			# User Permissions limit the rows a chart counts, not whether it opens: as the page
			(UP, readable),
			(FULL, self.all("Chart")),
		):
			with self.set_user(user):
				for call, names in self.ours().items():
					self.assertEqual(names, listed, (user, call))
				like = [["chart_name", "like", f"{PREFIX}%"]]
				self.assertEqual(frappe.client.get_count("Chart", like), len(listed), user)
				if user != FULL:
					# no row of a list names the secret
					self.assertNotIn(
						SECRET, json.dumps(frappe.get_list("Chart", fields=["spec"], filters=like))
					)

	def test_a_metric_the_user_may_not_compute_is_no_row_of_their_lists(self):
		with self.set_user(NONE):
			for call, names in self.ours("Metric").items():
				self.assertEqual(names, set(), call)
		with self.set_user(FULL):
			for call, names in self.ours("Metric").items():
				self.assertEqual(names, {self.metric.name}, call)

	def test_a_single_read_and_the_pages_lists_still_show_it_locked(self):
		errors = self.charts["errors"]
		with self.set_user(NONE):
			# the form and REST GET of one chart open it, without its values (ticket 200)
			self.assertNotIn(SECRET, frappe.as_json(frappe.read_doc("Chart", errors)))
			self.assertNotIn(SECRET, frappe.as_json(frappe.client.get("Chart", errors)))
			rows = page_api.get_list(
				"Chart", fields=["name", "spec", "options"], filters=[["chart_name", "like", f"{PREFIX}%"]]
			)
			self.assertEqual({r.name for r in rows}, self.all("Chart"))
			self.assertEqual({r.name for r in rows if not r.locked}, {self.charts["todos"]})
			self.assertNotIn(SECRET, json.dumps(rows, default=str))
			self.assertEqual(
				[
					r.name
					for r in page_api.get_list("Metric", fields=["name", "spec"])
					if r.name == self.metric.name
				],
				[self.metric.name],
			)

	def test_a_chart_keeps_what_it_reads_on_every_save(self):
		chart = frappe.get_doc("Chart", self.charts["both"])
		self.assertEqual(
			[(s.source_type, s.source) for s in chart.sources],
			[("DocType", "ToDo"), ("DocType", "Error Log")],
		)
		chart.spec = json.dumps(
			{"version": 2, "metrics": [{"key": "t", "doctype": "ToDo", "aggregate": "count"}]}
		)
		chart.save()
		self.assertEqual([(s.source_type, s.source) for s in chart.reload().sources], [("DocType", "ToDo")])
		with self.set_user(NONE):
			self.assertIn(chart.name, self.ours()["get_list"])
		metric = frappe.get_doc("Chart", self.charts["metric"])
		self.assertEqual([(s.source_type, s.source) for s in metric.sources], [("Metric", self.metric.name)])

	def test_the_pages_list_sends_no_value_of_a_locked_row_however_asked(self):
		like = [["chart_name", "like", f"{PREFIX}%"]]
		with self.set_user(NONE):
			# without its name a row is still known locked, and stripped
			rows = page_api.get_list("Chart", fields=["spec", "options"], filters=like)
			self.assertEqual(len(rows), len(self.charts))
			self.assertNotIn(SECRET, json.dumps(rows, default=str))
			for asked in (
				{"fields": ["name", "spec as s"]},
				{"fields": ["name"], "filters": [*like, ["spec", "like", f"%{SECRET}%"]]},
				{"fields": ["name"], "filters": {"spec": ["like", "%x%"]}},
				{"fields": ["name"], "order_by": "`tabChart`.`spec` desc"},
			):
				with self.assertRaises(frappe.PermissionError, msg=asked):
					page_api.get_list("Chart", **asked)

	def test_a_metric_the_user_may_not_compute_opens_without_its_values(self):
		"""As a Chart (ticket 202): the lists leave it out, and its single read keeps no value that names
		a record of its sources; its save would write that back for everyone."""
		secret = frappe.get_doc(
			metric_doc(
				f"{PREFIX} Secret Errors",
				{"doctype": "Error Log", "aggregate": "count", "filters": [["method", "=", SECRET]]},
			)
		).insert()
		self.addCleanup(frappe.delete_doc, "Metric", secret.name, force=True)
		with self.set_user(NONE):
			self.assertNotIn(SECRET, frappe.as_json(frappe.read_doc("Metric", secret.name)))
			shown = frappe.client.get("Metric", secret.name)
			self.assertNotIn(SECRET, frappe.as_json(shown))
			self.assertEqual(json.loads(shown["spec"])["doctype"], "Error Log")
			with self.assertRaisesRegex(frappe.PermissionError, "^You cannot read Error Log$"):
				frappe.get_doc(shown).validate()
		with self.set_user(FULL):
			self.assertIn(SECRET, frappe.client.get("Metric", secret.name)["spec"])

	def test_a_denied_source_locks_whatever_else_is_wrong(self):
		"""A chart or a formula with a source gone and one the user may not read: left out of their
		lists, and locked on a single read and on the page, as each source is asked apart (ticket 202)."""
		gone = "LR202 Gone"
		chart = self.charts["both"]
		spec = json.loads(frappe.db.get_value("Chart", chart, "spec"))
		spec["metrics"][0]["doctype"] = gone  # a DocType since deleted, read before the denied one
		frappe.db.set_value("Chart", chart, "spec", json.dumps(spec))
		part = frappe.get_doc(
			metric_doc(f"{PREFIX} Gone Part", {"doctype": "ToDo", "aggregate": "count"})
		).insert()
		self.addCleanup(frappe.delete_doc, "Metric", part.name, force=True, ignore_missing=True)
		formula = frappe.get_doc(
			metric_doc(
				f"{PREFIX} Formula",
				{
					"formula": "{a} + {b}",
					"parts": [
						{"key": "a", "metric": part.name},
						{"key": "b", "metric": self.metric.name},
					],
				},
			)
		).insert()
		self.addCleanup(frappe.delete_doc, "Metric", formula.name, force=True)
		frappe.db.delete("Metric", part.name)  # gone, and still named by the formula
		frappe.clear_cache(doctype="Metric")
		with self.set_user(NONE):
			self.assertNotIn(chart, self.ours()["get_list"])
			self.assertNotIn(SECRET, frappe.as_json(frappe.client.get("Chart", chart)))
			rows = page_api.get_list("Chart", fields=["name"], filters=[["name", "=", chart]])
			self.assertTrue(rows[0].locked)
			self.assertNotIn(formula.name, self.ours("Metric")["get_list"])
			self.assertEqual(page_api.metric_access(formula.name), ["Error Log"])

	def test_a_chart_or_metric_is_shared_only_with_who_may_compute_it(self):
		"""The framework lists a shared document whatever the list condition says, with its values: a
		share with a person who may not compute it is refused (ticket 202)."""
		errors, todos = self.charts["errors"], self.charts["todos"]
		for doctype, name in (("Chart", errors), ("Metric", self.metric.name)):
			with self.assertRaisesRegex(
				frappe.ValidationError, "cannot be shared with .*: they cannot read Error Log"
			):
				frappe.share.add_docshare(doctype, name, NONE, read=1)
			with self.assertRaisesRegex(frappe.ValidationError, "cannot be shared with everyone"):
				frappe.share.add_docshare(doctype, name, everyone=1, read=1)
			frappe.share.add_docshare(doctype, name, FULL, read=1)
		frappe.share.add_docshare("Chart", todos, NONE, read=1)
		# one made before the guard, or before the user lost a read, still changes: write taken away
		old = frappe.get_doc(
			{
				"doctype": "DocShare",
				"share_doctype": "Chart",
				"share_name": errors,
				"user": UP,
				"read": 1,
				"write": 1,
			}
		)
		old.db_insert()
		frappe.share.set_docshare_permission("Chart", errors, UP, "write", 0)
		self.assertEqual(frappe.db.get_value("DocShare", old.name, ["read", "write"]), (1, 0))
		with self.set_user(NONE):
			self.assertEqual(self.ours()["get_list"], {todos})
			self.assertNotIn(SECRET, json.dumps(frappe.get_list("Chart", fields=["spec"])))
			self.assertEqual(self.ours("Metric")["get_list"], set())
