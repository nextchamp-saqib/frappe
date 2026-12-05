# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The Insights page saves a Chart, a Dashboard or a Metric over the document as its screen read it:
one changed since is not overwritten, as a Desk form's save is not."""

import json

import frappe
from frappe.analytics import api
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests import metric_doc
from frappe.tests import IntegrationTestCase

PREFIX = "ASR"
WRITER = "asr-writer@example.com"
MANAGER = "asr-manager@example.com"
SPEC = {"version": 1, "metrics": [{"label": "To Dos", "doctype": "ToDo", "aggregate": "count"}]}


def _clean() -> None:
	for name in frappe.get_all("Dashboard", {"dashboard_name": ["like", f"{PREFIX} %"]}, pluck="name"):
		frappe.delete_doc("Dashboard", name, force=True)
	for doctype, title in (("Chart", "chart_name"), ("Metric", "metric_name")):
		for name in frappe.get_all(doctype, {title: ["like", f"{PREFIX} %"]}, pluck="name"):
			frappe.delete_doc(doctype, name, force=True)


def _user(email: str, roles: list[str]) -> None:
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True)
	user = frappe.get_doc({"doctype": "User", "email": email, "first_name": PREFIX}).insert()
	user.add_roles(*roles)


def _changed_elsewhere(doctype: str, name: str, **values) -> None:
	"""Another session saves the document after this one read it."""
	doc = frappe.get_doc(doctype, name)
	doc.update(values)
	doc.save()


class TestSaveAsRead(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		_clean()
		_user(WRITER, ["Desk User"])
		_user(MANAGER, ["Desk User", "Dashboard Manager"])
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		_clean()
		for email in (WRITER, MANAGER):
			frappe.delete_doc("User", email, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def chart(self, title="ASR Chart") -> str:
		return (
			frappe.get_doc(
				{"doctype": "Chart", "chart_name": title, "chart_type": "Number", "spec": json.dumps(SPEC)}
			)
			.insert()
			.name
		)

	# a chart, as Explore saves it

	def test_a_chart_saves_as_it_was_read_and_again_with_what_the_save_returned(self):
		frappe.set_user(WRITER)
		name = self.chart()
		read = page_api.get_chart(name)
		first = page_api.save_as_read("Chart", name, {"chart_name": "ASR Renamed"}, read["modified"])
		second = page_api.save_as_read("Chart", name, {"chart_type": "Bar"}, str(first["modified"]))
		stored = page_api.get_chart(name)
		self.assertEqual((stored["title"], stored["chart_type"]), ("ASR Renamed", "Bar"))
		self.assertEqual(stored["modified"], str(second["modified"]))

	def test_a_chart_changed_since_it_was_read_is_not_overwritten(self):
		frappe.set_user(WRITER)
		name = self.chart()
		read = page_api.get_chart(name)
		_changed_elsewhere("Chart", name, chart_name="ASR Theirs")
		with self.assertRaises(frappe.TimestampMismatchError):
			page_api.save_as_read("Chart", name, {"chart_name": "ASR Mine"}, read["modified"])
		frappe.clear_last_message()
		self.assertEqual(page_api.get_chart(name)["title"], "ASR Theirs")

	def test_a_save_needs_write_and_changes_no_field_of_the_framework(self):
		name = self.chart()
		frappe.set_user(WRITER)
		read = page_api.get_chart(name)
		with self.assertRaises(frappe.PermissionError):
			page_api.save_as_read("Chart", name, {"chart_name": "ASR Not Mine"}, read["modified"])
		frappe.clear_last_message()
		frappe.set_user("Administrator")
		saved = page_api.save_as_read(
			"Chart", name, {"owner": WRITER, "chart_name": "ASR Kept"}, read["modified"]
		)
		self.assertEqual((saved["owner"], saved["chart_name"]), ("Administrator", "ASR Kept"))

	def test_a_charts_owner_cannot_make_it_standard(self):
		frappe.set_user(WRITER)
		name = self.chart()
		read = page_api.get_chart(name)
		page_api.save_as_read("Chart", name, {"is_standard": 1, "module": "Core"}, read["modified"])
		frappe.set_user("Administrator")
		# a site made before the fields left keeps their columns: read the document, not the column
		self.assertFalse(frappe.get_meta("Chart").has_field("is_standard"))
		self.assertFalse(frappe.get_doc("Chart", name).get("is_standard"))

	def test_only_the_pages_own_documents_are_saved(self):
		todo = frappe.get_doc({"doctype": "ToDo", "description": "ASR"}).insert()
		with self.assertRaises(frappe.ValidationError):
			page_api.save_as_read("ToDo", todo.name, {"description": "changed"}, str(todo.modified))
		frappe.clear_last_message()

	# a dashboard, as its Edit saves it

	def dashboard(self, charts: list[str], title: str = "ASR Board") -> str:
		return (
			frappe.get_doc(
				{
					"doctype": "Dashboard",
					"dashboard_name": title,
					"items": [{"item_type": "Chart", "chart": c, "width": "Half"} for c in charts],
				}
			)
			.insert()
			.name
		)

	def test_a_dashboard_saves_its_items_as_read_and_keeps_the_rows_that_stay(self):
		one, two = self.chart("ASR One"), self.chart("ASR Two")
		name = self.dashboard([one])
		frappe.set_user(MANAGER)
		read = page_api.get_dashboard(name)
		row = read["items"][0]["name"]
		items = [
			{"name": row, "item_type": "Chart", "chart": one, "width": "Full"},
			{"item_type": "Chart", "chart": two, "width": "Half"},
		]
		first = page_api.save_as_read("Dashboard", name, {"items": items}, read["modified"])
		self.assertEqual(
			[(i["name"] == row, i["width"]) for i in first["items"]], [(True, "Full"), (False, "Half")]
		)
		again = page_api.save_as_read("Dashboard", name, {"time_range": '"any"'}, str(first["modified"]))
		self.assertEqual(len(again["items"]), 2)

	def test_a_dashboard_changed_since_it_was_read_is_not_overwritten(self):
		one, two = self.chart("ASR One"), self.chart("ASR Two")
		name = self.dashboard([one])
		frappe.set_user(MANAGER)
		read = page_api.get_dashboard(name)
		_changed_elsewhere("Dashboard", name, time_range='{"last": 1, "unit": "month"}')
		items = [{"item_type": "Chart", "chart": two, "width": "Half"}]
		with self.assertRaises(frappe.TimestampMismatchError):
			page_api.save_as_read("Dashboard", name, {"items": items}, read["modified"])
		frappe.clear_last_message()
		stored = frappe.get_doc("Dashboard", name)
		self.assertEqual(
			([i.chart for i in stored.items], json.loads(stored.time_range)),
			([one], {"last": 1, "unit": "month"}),
		)

	def test_a_save_without_the_modified_it_read_is_refused(self):
		one = self.chart("ASR One")
		name = self.dashboard([one])
		frappe.set_user(MANAGER)
		with self.assertRaises(frappe.TimestampMismatchError):
			page_api.save_as_read("Dashboard", name, {"time_range": '"any"'})
		frappe.clear_last_message()

	def test_a_dashboard_takes_no_row_of_another_document(self):
		one, two = self.chart("ASR One"), self.chart("ASR Two")
		name = self.dashboard([one])
		other = self.dashboard([two], title="ASR Other Board")
		theirs = frappe.get_doc("Dashboard", other).items[0].name
		frappe.set_user(MANAGER)
		read = page_api.get_dashboard(name)
		items = [{"name": theirs, "item_type": "Chart", "chart": two, "width": "Half", "parent": other}]
		saved = page_api.save_as_read("Dashboard", name, {"items": items}, read["modified"])
		self.assertNotEqual(saved["items"][0]["name"], theirs)
		self.assertEqual(frappe.db.get_value("Dashboard Item", theirs, "parent"), other)

	# a metric, as its page saves it (only a System Manager may write a Metric)

	def metric(self) -> frappe._dict:
		return frappe.get_doc(metric_doc("ASR Count", {"doctype": "ToDo", "aggregate": "count"})).insert()

	def test_a_metric_saves_as_read_and_again_with_what_the_save_returned(self):
		read = self.metric()
		first = page_api.save_as_read("Metric", read.name, {"description": "mine"}, str(read.modified))
		places = {"version": 1, "doctype": "ToDo", "aggregate": "count", "precision": 2}
		second = page_api.save_as_read(
			"Metric", read.name, {"spec": json.dumps(places)}, str(first["modified"])
		)
		stored = frappe.get_doc("Metric", read.name)
		self.assertEqual((stored.description, json.loads(stored.spec)), ("mine", places))
		self.assertEqual(str(stored.modified), str(second["modified"]))

	def test_a_metrics_precision_is_its_numbers_places(self):
		# a DocType is saved in developer mode only when no field takes a name of its controller
		frappe.get_doc("DocType", "Metric").validate_field_name_conflicts()
		# no field hides `Document.precision`, which the form calls on every Float field
		self.assertTrue(callable(frappe.get_doc({"doctype": "Metric"}).precision))
		metric = self.metric()
		metric.spec = json.dumps({"version": 1, "doctype": "ToDo", "aggregate": "count", "precision": 1})
		metric.save()
		[column] = api.query({"version": 1, "metrics": [{"metric": metric.name}]})["columns"]
		self.assertEqual(column["precision"], 1)

	def test_a_metric_changed_since_it_was_read_is_not_overwritten(self):
		read = self.metric()
		_changed_elsewhere("Metric", read.name, description="theirs")
		with self.assertRaises(frappe.TimestampMismatchError):
			page_api.save_as_read("Metric", read.name, {"description": "mine"}, str(read.modified))
		frappe.clear_last_message()
		self.assertEqual(frappe.db.get_value("Metric", read.name, "description"), "theirs")
