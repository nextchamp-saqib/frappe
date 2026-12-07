# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""What an app ships and calls (`apps-design`): an app's Datasets, Metrics, Charts and Dashboards as
standard documents, loaded by the migrate pass; a site that cannot change one and duplicates it; the
public functions.

`shipped/` holds two test apps as frappe exports them, one module each: `shipped_a` ships a Dataset,
two Metrics, a Chart and a Dashboard; `shipped_b` ships a Metric of `shipped_a`'s name."""

import contextlib
import io
import json
import os
import shutil
import tempfile
from unittest.mock import patch

import frappe
import frappe.analytics
from frappe.analytics import access, api, standard
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.result import public
from frappe.analytics.spec import CURRENT_VERSION
from frappe.client import delete as client_delete
from frappe.client import save as client_save
from frappe.installer import _delete_linked_documents, _get_module_linked_doctype_field_map
from frappe.model import sync
from frappe.model.sync import remove_orphan_entities
from frappe.modules import export_file
from frappe.tests import IntegrationTestCase
from frappe.utils.dashboard import make_records

SHIPPED = os.path.join(os.path.dirname(__file__), "shipped")
APPS = [("shipped_a", "Shipped A"), ("shipped_b", "Shipped B")]
MANAGER = "ast-manager@example.com"
READER = "ast-reader@example.com"
METRIC, ROWS_METRIC, CHART, DATASET, BOARD = (
	"AST ToDos",
	"AST Open ToDo Rows",
	"AST ToDos by Status",
	"AST Open ToDos",
	"AST Board",
)
SHIPPED_DOCS = (("Dataset", DATASET), ("Metric", METRIC), ("Metric", ROWS_METRIC), ("Chart", CHART))


def developer_mode():
	return patch.dict(frappe.conf, {"developer_mode": 1})


def _clean() -> None:
	with developer_mode():
		for doctype, title in (
			("Dashboard", "dashboard_name"),
			("Chart", "chart_name"),
			("Metric", "metric_name"),
			("Dataset", "dataset_name"),
		):
			for name in frappe.get_all(doctype, {title: ["like", "AST %"]}, pluck="name"):
				frappe.delete_doc(doctype, name, force=True)


def _user(email: str, roles: list[str]) -> None:
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True)
	frappe.get_doc({"doctype": "User", "email": email, "first_name": "AST"}).insert().add_roles(*roles)


@contextlib.contextmanager
def installed(root: str = SHIPPED):
	"""The test apps as installed, their modules under `root`, and what each export writes there."""
	folder = lambda module, *joins: os.path.join(root, frappe.scrub(module), *joins)  # noqa: E731
	with (
		patch.object(standard, "app_modules", return_value=APPS),
		patch.object(standard, "module_root", folder),
		patch.object(export_file, "get_module_path", folder),
	):
		yield


def migrate(root: str = SHIPPED) -> str:
	"""What migrate does with the test apps: the pass, then Desk's dashboards. Returns what it printed."""
	out = io.StringIO()
	with installed(root), contextlib.redirect_stdout(out):
		standard.sync()
		for _app, module in APPS:
			make_records(os.path.join(root, frappe.scrub(module), f"{frappe.scrub(module)}_dashboard"))
	return out.getvalue()


def sweep(root: str, kinds: list[str] | None = None) -> str:
	"""The orphan sweep of migrate over the test apps' files under `root`. Returns what it printed."""
	kinds = kinds or ["Chart", "Metric", "Dataset"]
	# the files of the test apps, found as the sweep finds an installed app's
	with (
		patch("frappe.get_installed_apps", return_value=["shipped_a"]),
		patch("frappe.get_app_path", lambda app, *joins: os.path.join(root, *joins)),
	):
		files = sync.create_entity_file_map(kinds)
	out = io.StringIO()
	with (
		patch.object(sync, "create_entity_file_map", return_value=files),
		patch.object(frappe.db, "commit"),
		patch.dict(frappe.flags, {"in_migrate": True}),
		contextlib.redirect_stdout(out),
	):
		remove_orphan_entities(kinds)
	return out.getvalue()


def copy_of_shipped() -> str:
	"""A copy of `shipped/` a test may change, removed after the test."""
	root = tempfile.mkdtemp()
	shutil.copytree(SHIPPED, root, dirs_exist_ok=True)
	return root


def cell(result: dict, column: str, row: int = 0):
	"""One value of a result, by its column's name."""
	names = [c["name"] for c in result["columns"]]
	return result["rows"][row][names.index(column)]


def by(result: dict, group: str, column: str) -> dict:
	names = [c["name"] for c in result["columns"]]
	return {r[names.index(group)]: r[names.index(column)] for r in result["rows"]}


def write_file(root: str, module: str, doc: dict) -> None:
	name = frappe.scrub(doc["name"])
	folder = os.path.join(root, frappe.scrub(module), frappe.scrub(doc["doctype"]), name)
	os.makedirs(folder, exist_ok=True)
	with open(os.path.join(folder, f"{name}.json"), "w") as f:
		f.write(frappe.as_json(doc))


class StandardTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		_clean()
		for _app, module in APPS:
			if not frappe.db.exists("Module Def", module):
				frappe.get_doc(
					{"doctype": "Module Def", "module_name": module, "app_name": "frappe"}
				).insert()
		_user(MANAGER, ["System Manager", "Desk User"])
		_user(READER, ["Desk User"])
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		_clean()
		for email in (MANAGER, READER):
			frappe.delete_doc("User", email, force=True, ignore_missing=True)
		for _app, module in APPS:
			frappe.db.delete("Module Def", module)
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		migrate()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()


class TestTheMigratePass(StandardTestCase):
	def test_the_test_app_loads_as_standard_documents_of_its_module(self):
		for doctype, name in (*SHIPPED_DOCS, ("Dashboard", BOARD)):
			row = frappe.db.get_value(doctype, name, ["is_standard", "module"], as_dict=True)
			self.assertEqual((doctype, name, row.is_standard, row.module), (doctype, name, 1, "Shipped A"))
		# a standard chart is named by its title, and the dashboard holds it by that name
		self.assertEqual(frappe.get_doc("Dashboard", BOARD).items[0].chart, CHART)
		self.assertTrue(frappe.db.get_value("Metric", METRIC, "certified"))

	def test_each_kind_loads_before_the_kinds_that_name_it(self):
		_clean()
		loaded = []
		real = standard.import_file_by_path

		def record(path):
			loaded.append(json.load(open(path))["doctype"])
			return real(path)

		with patch.object(standard, "import_file_by_path", record):
			migrate()
		self.assertEqual(loaded, ["Dataset", "Metric", "Metric", "Chart"])
		# what each names was there when it loaded: the chart reads its metric, the metric its Dataset
		self.assertEqual(frappe.analytics.run_chart(CHART)["columns"][-1]["name"], "ast_todos")
		self.assertIn("rows", frappe.analytics.run_metric(ROWS_METRIC))

	def test_a_file_loads_again_only_when_it_changed(self):
		results = []
		real = standard.import_file_by_path
		with patch.object(standard, "import_file_by_path", lambda path: results.append(real(path))):
			migrate()
		# every file was read again, and none imported: none changed since the last migrate
		self.assertEqual(results, [False] * 4)

	def test_an_older_spec_version_loads_as_it_is_and_reads_upgraded(self):
		# the test app's ToDo count is stored at version 1, its Dataset count at 2 (this Frappe's)
		self.assertEqual(json.loads(frappe.db.get_value("Metric", METRIC, "spec"))["version"], 1)
		self.assertEqual(json.loads(frappe.db.get_value("Metric", ROWS_METRIC, "spec"))["version"], 2)
		total = frappe.db.count("ToDo")
		self.assertEqual(cell(frappe.analytics.run_metric(METRIC), "ast_todos"), total)

	def test_a_newer_spec_version_is_skipped_with_a_plain_line(self):
		root = copy_of_shipped()
		self.addCleanup(shutil.rmtree, root)
		newer = {
			"doctype": "Chart",
			"name": "AST From The Future",
			"chart_name": "AST From The Future",
			"chart_type": "Number",
			"is_standard": 1,
			"module": "Shipped A",
			"spec": json.dumps({"version": 99, "metrics": [{"metric": METRIC}]}),
		}
		write_file(root, "Shipped A", newer)
		printed = migrate(root)
		self.assertFalse(frappe.db.exists("Chart", "AST From The Future"))
		self.assertIn(f"its spec is of version 99, and this Frappe reads up to {CURRENT_VERSION}", printed)

	def test_a_file_an_app_dropped_is_removed_and_one_in_use_is_kept_as_the_sites(self):
		root = copy_of_shipped()
		self.addCleanup(shutil.rmtree, root)
		migrate(root)
		self.assertEqual(
			set(frappe.get_all("Metric", {"is_standard": 1}, pluck="name")), {METRIC, ROWS_METRIC}
		)
		# a folder of another use named like one: its JSON is no Metric, and the sweep reads none of it
		stray = os.path.join(root, "shipped_a", "ml", "metric")
		os.makedirs(stray)
		with open(os.path.join(stray, "scores.json"), "w") as f:
			f.write("[1, 2, 3]")
		# the app drops both its Metrics; a chart still reads one of them
		shutil.rmtree(os.path.join(root, "shipped_a", "metric"))
		shutil.rmtree(os.path.join(root, "shipped_b", "metric"))
		printed = sweep(root)
		self.assertFalse(frappe.db.exists("Metric", ROWS_METRIC))
		self.assertEqual(
			frappe.db.get_value("Metric", METRIC, ["is_standard", "module"]), (0, None), "the site's now"
		)
		self.assertIn(f"Kept Metric {METRIC}, which its app no longer ships: Chart {CHART} use it", printed)
		self.assertTrue(frappe.db.exists("Chart", CHART))
		self.assertTrue(frappe.db.exists("Dataset", DATASET))
		# said once: the next sweep passes over the site's own
		self.assertNotIn("Kept", sweep(root))

	def test_a_dropped_chart_on_a_sites_dashboard_is_kept_and_the_site_may_change_it(self):
		root = copy_of_shipped()
		self.addCleanup(shutil.rmtree, root)
		migrate(root)
		frappe.set_user(MANAGER)
		frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": "AST Site Board",
				"items": [{"item_type": "Chart", "chart": CHART, "width": "Half"}],
			}
		).insert()
		frappe.set_user("Administrator")
		# the app drops its Dashboard and its Chart. The sweep takes the Dashboard first (swept here
		# by hand: the sweep of Dashboards reads every installed app's); the Chart a site's holds stays
		with patch.dict(frappe.flags, {"in_migrate": True}):
			frappe.delete_doc("Dashboard", BOARD, force=True)
		shutil.rmtree(os.path.join(root, "shipped_a", "chart"))
		printed = sweep(root)
		self.assertIn(f"Kept Chart {CHART}, which its app no longer ships: Dashboard AST Site Board", printed)
		frappe.set_user(MANAGER)
		chart = frappe.get_doc("Chart", CHART)
		chart.description = "AST the site's own"
		chart.save()
		self.assertTrue(page_api.get_chart(CHART)["can_write"])
		# what it names stays as the app ships it
		self.assertEqual(frappe.db.get_value("Metric", METRIC, "is_standard"), 1)

	def test_a_second_app_does_not_take_a_name_one_app_ships(self):
		# shipped_b ships its own "AST ToDos" (open ones): shipped_a's, loaded first, keeps the name
		printed = migrate()
		doc = frappe.get_doc("Metric", METRIC)
		self.assertEqual((doc.module, json.loads(doc.spec).get("filters")), ("Shipped A", None))
		self.assertIn("Metric AST ToDos comes from shipped_a", printed)

	def test_a_sites_own_document_keeps_a_name_an_app_ships(self):
		_clean()
		frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": METRIC,
				"spec": json.dumps({"version": 1, "doctype": "User", "aggregate": "count"}),
			}
		).insert()
		printed = migrate()
		doc = frappe.get_doc("Metric", METRIC)
		self.assertEqual((doc.is_standard, doc.document_type), (0, "User"))
		self.assertIn("this site has its own Metric AST ToDos", printed)

	def test_a_file_is_written_by_a_save_in_developer_mode_and_reads_back_the_same(self):
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		stored = {}
		with installed(root), developer_mode():
			for doctype, name in (*SHIPPED_DOCS, ("Dashboard", BOARD)):
				doc = frappe.get_doc(doctype, name)
				doc.description = "Saved again" if doc.meta.has_field("description") else None
				doc.save()
				stored[doctype, name] = doc.as_dict(no_default_fields=True)
		written = sorted(
			os.path.relpath(os.path.join(d, f), root) for d, _, files in os.walk(root) for f in files
		)
		self.assertEqual(
			[w for w in written if w.endswith(".json")],
			[
				"shipped_a/chart/ast_todos_by_status/ast_todos_by_status.json",
				"shipped_a/dataset/ast_open_todos/ast_open_todos.json",
				"shipped_a/metric/ast_open_todo_rows/ast_open_todo_rows.json",
				"shipped_a/metric/ast_todos/ast_todos.json",
				"shipped_a/shipped_a_dashboard/ast_board/ast_board.json",
			],
		)
		_clean()
		migrate(root)
		for (doctype, name), values in stored.items():
			again = frappe.get_doc(doctype, name).as_dict(no_default_fields=True)
			self.assertEqual(again, values, f"{doctype} {name}")

	def test_an_apps_saved_column_reaches_the_site_on_migrate_and_is_not_changed_there(self):
		"""An Analytics Column an app ships: written by a save in developer mode, loaded by the
		migrate pass as a standard one of its module, and locked on the site as a Metric is."""
		root = copy_of_shipped()
		self.addCleanup(shutil.rmtree, root)
		name = "ToDo: ast_late"
		self.addCleanup(self.drop_column, name)
		with installed(root), developer_mode():
			frappe.get_doc(
				{
					"doctype": "Analytics Column",
					"source_type": "DocType",
					"source": "ToDo",
					"label": "AST Late",
					"fieldname": "ast_late",
					"is_standard": 1,
					"module": "Shipped A",
					"column": frappe.as_json(
						{"if": [{"when": [["date", "<", "2026-01-01"]], "then": "Late"}], "else": "On time"}
					),
				}
			).insert()
		[path] = [
			os.path.join(d, f)
			for d, _, files in os.walk(os.path.join(root, "shipped_a", "analytics_column"))
			for f in files
			if f.endswith(".json")
		]
		self.drop_column(name)
		printed = migrate(root)
		row = frappe.db.get_value("Analytics Column", name, ["is_standard", "module", "label"], as_dict=True)
		self.assertEqual((row.is_standard, row.module, row.label), (1, "Shipped A", "AST Late"), printed)
		self.assertTrue(os.path.isfile(path))
		# read as any saved column of its source
		self.assertIn(
			"ast_late",
			[
				c["name"]
				for c in frappe.analytics.run(
					{
						"version": 2,
						"metrics": [{"key": "n", "doctype": "ToDo", "aggregate": "count"}],
						"group_by": ["ast_late"],
					}
				)["columns"]
			],
		)
		for user in (MANAGER, "Administrator"):
			frappe.set_user(user)
			doc = frappe.get_doc("Analytics Column", name).as_dict()
			doc["label"] = "AST Changed"
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				client_save(doc)
			frappe.clear_last_message()
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				client_delete("Analytics Column", name)
			frappe.clear_last_message()
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Analytics Column", name, "label"), "AST Late")

	def drop_column(self, name: str) -> None:
		frappe.db.delete("Analytics Column", name)
		frappe.db.delete("Analytics Source", {"parenttype": "Analytics Column", "parent": name})
		from frappe.analytics import columns

		columns.forget()

	def test_a_data_source_is_never_exported(self):
		self.assertFalse(frappe.get_meta("Data Source").has_field("is_standard"))


class TestTheLock(StandardTestCase):
	def changed(self, doctype: str, name: str) -> dict:
		doc = frappe.get_doc(doctype, name).as_dict()
		doc[frappe.get_meta(doctype).title_field] = "AST Changed"
		return doc

	def test_a_standard_one_is_not_changed_or_deleted_through_frappe_client(self):
		for user in (MANAGER, "Administrator"):
			for doctype, name in (*SHIPPED_DOCS, ("Dashboard", BOARD)):
				frappe.set_user(user)
				with self.subTest(user=user, doctype=doctype), self.assertRaises(frappe.PermissionError):
					client_save(self.changed(doctype, name))
				frappe.clear_last_message()
				with self.subTest(user=user, doctype=doctype), self.assertRaises(frappe.PermissionError):
					client_delete(doctype, name)
				frappe.clear_last_message()
				self.assertTrue(frappe.db.exists(doctype, name))

	def test_a_standard_one_is_not_made_a_sites_own_by_clearing_the_flag(self):
		frappe.set_user(MANAGER)
		for doctype, name in SHIPPED_DOCS:
			doc = frappe.get_doc(doctype, name).as_dict()
			doc["is_standard"] = 0
			with self.subTest(doctype), self.assertRaises(frappe.PermissionError):
				client_save(doc)
			frappe.clear_last_message()

	def test_a_standard_one_is_not_renamed(self):
		for doctype, name in (("Metric", METRIC), ("Dataset", DATASET), ("Dashboard", BOARD)):
			with self.subTest(doctype), self.assertRaises(frappe.PermissionError):
				frappe.rename_doc(doctype, name, "AST Renamed")
			frappe.clear_last_message()
		# in developer mode too: its file is named by it
		with developer_mode():
			for doctype, name in (("Metric", METRIC), ("Dataset", DATASET), ("Chart", CHART)):
				with self.subTest(doctype), self.assertRaises(frappe.ValidationError) as caught:
					frappe.rename_doc(doctype, name, "AST Renamed")
				frappe.clear_last_message()
				self.assertIn("keeps its name", str(caught.exception))

	def test_the_pages_methods_refuse_a_change_and_say_whose_it_is(self):
		frappe.set_user(MANAGER)
		for doctype, name in (("Chart", CHART), ("Metric", METRIC), ("Dashboard", BOARD)):
			modified = str(frappe.db.get_value(doctype, name, "modified"))
			with self.subTest(doctype), self.assertRaises(frappe.PermissionError):
				page_api.save_as_read(doctype, name, {"description": "AST"}, modified)
			frappe.clear_last_message()
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc("Dashboard", BOARD).add_chart(CHART)
		frappe.clear_last_message()
		self.assertEqual(
			(page_api.get_chart(CHART)["can_write"], page_api.get_chart(CHART)["standard"]), (False, True)
		)
		board = page_api.get_dashboard(BOARD)
		self.assertEqual((board["can_write"], board["can_delete"]), (False, False))
		self.assertNotIn(BOARD, page_api.get_dashboards()["dashboards"])
		dataset = page_api.get_dataset(DATASET)
		self.assertEqual(
			(dataset["can_write"], dataset["standard"], dataset["can_duplicate"]), (False, "Shipped A", True)
		)
		# a reader knows the app by its title
		with patch.dict(frappe.local.module_app, {"shipped_a": "frappe"}):
			for doctype, name in (*SHIPPED_DOCS, ("Dashboard", BOARD)):
				who = access.who_can_change(doctype, name)
				self.assertEqual((who["standard"], who["can_duplicate"]), ("Frappe Framework", True))
		frappe.set_user("Administrator")
		self.assertFalse(page_api.get_chart(CHART)["can_write"])
		self.assertFalse(page_api.get_dashboard(BOARD)["can_write"])

	def test_its_menus_offer_no_change_and_offer_duplicate(self):
		for user in (MANAGER, "Administrator"):
			frappe.set_user(user)
			for doctype, name in (*SHIPPED_DOCS, ("Dashboard", BOARD)):
				may = page_api.get_permissions(doctype, name)
				self.assertEqual(
					(may["write"], may["delete"], may["create"]), (False, False, True), f"{user} {doctype}"
				)
		# the menus of the site's own are as before
		frappe.set_user(MANAGER)
		copy = page_api.duplicate("Chart", CHART)["name"]
		may = page_api.get_permissions("Chart", copy)
		self.assertEqual((may["write"], may["delete"]), (True, True))
		with developer_mode():
			may = page_api.get_permissions("Chart", CHART)
			self.assertEqual((may["write"], may["delete"]), (True, True))

	def test_a_dashboard_desk_draws_keeps_desks_own_rule(self):
		card = frappe.get_doc(
			{
				"doctype": "Number Card",
				"label": "AST Desk Card",
				"type": "Document Type",
				"document_type": "ToDo",
				"function": "Count",
			}
		).insert()
		# as an app ships one (ERPNext's Accounts): Desk's cards, no item
		board = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"name": "AST Desk Board",
				"dashboard_name": "AST Desk Board",
				"is_standard": 1,
				"module": "Shipped A",
				"cards": [{"card": card.name}],
			}
		)
		board.set_parent_in_children()
		board.db_insert()
		board.cards[0].db_insert()
		frappe.set_user(MANAGER)
		with self.assertRaises(frappe.ValidationError) as caught:
			client_save({**frappe.get_doc("Dashboard", board.name).as_dict(), "is_default": 1})
		frappe.clear_last_message()
		self.assertIn("Cannot edit Standard Dashboards", str(caught.exception))
		# its rename and delete are Desk's as before: the next migrate loads its file again
		frappe.rename_doc("Dashboard", board.name, "AST Desk Board Renamed")
		client_delete("Dashboard", "AST Desk Board Renamed")
		self.assertFalse(frappe.db.exists("Dashboard", "AST Desk Board Renamed"))

	def test_a_system_manager_reads_a_standard_datasets_sql_and_columns(self):
		frappe.set_user(MANAGER)
		out = page_api.get_dataset(DATASET)
		self.assertEqual((out["can_write"], out["standard"]), (False, "Shipped A"))
		self.assertIn("tabToDo", out["doc"]["query"])
		self.assertEqual(
			[c["fieldname"] for c in out["doc"]["columns"]], [c["fieldname"] for c in out["columns"]]
		)

	def test_in_developer_mode_a_standard_one_changes(self):
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		with installed(root), developer_mode():
			frappe.set_user(MANAGER)
			self.assertTrue(page_api.get_chart(CHART)["can_write"])
			modified = str(frappe.db.get_value("Metric", METRIC, "modified"))
			page_api.save_as_read("Metric", METRIC, {"description": "AST in developer mode"}, modified)
			frappe.set_user("Administrator")
			client_save(self.changed("Chart", CHART))
			client_delete("Dashboard", BOARD)
		self.assertEqual(frappe.db.get_value("Metric", METRIC, "description"), "AST in developer mode")
		self.assertEqual(frappe.db.get_value("Chart", CHART, "chart_name"), "AST Changed")
		self.assertFalse(frappe.db.exists("Dashboard", BOARD))

	def test_a_sites_document_does_not_become_standard_outside_developer_mode(self):
		frappe.set_user(MANAGER)
		with self.assertRaises(frappe.PermissionError) as caught:
			frappe.get_doc(
				{
					"doctype": "Metric",
					"metric_name": "AST Made Standard",
					"is_standard": 1,
					"module": "Shipped A",
					"spec": json.dumps({"version": 1, "doctype": "ToDo", "aggregate": "count"}),
				}
			).insert()
		frappe.clear_last_message()
		self.assertIn("Only developer mode makes a standard Metric", str(caught.exception))

	def test_a_delete_in_developer_mode_takes_its_file_once_committed(self):
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		with installed(root), developer_mode():
			doc = frappe.get_doc("Metric", ROWS_METRIC)
			doc.description = "AST written"
			doc.save()
			path = os.path.join(root, "shipped_a", "metric", "ast_open_todo_rows")
			self.assertTrue(os.path.isdir(path))
			with patch.object(frappe.db, "after_commit") as after_commit:
				frappe.delete_doc("Metric", ROWS_METRIC)
			self.assertTrue(os.path.isdir(path), "kept until the delete is committed")
			after_commit.call_args.args[0]()
		self.assertFalse(os.path.isdir(path))


class TestShipFromThePage(StandardTestCase):
	def site_chart(self, title: str = "AST Built On The Page") -> str:
		return (
			frappe.get_doc(
				{
					"doctype": "Chart",
					"chart_name": title,
					"chart_type": "Number",
					"spec": json.dumps({"version": 1, "metrics": [{"metric": METRIC}]}),
				}
			)
			.insert()
			.name
		)

	def test_a_chart_takes_its_title_as_its_name_its_dashboards_follow_and_its_file_is_written(self):
		frappe.set_user(MANAGER)
		chart = self.site_chart()
		filters = {
			"version": 1,
			"filters": [{"label": "Status", "fieldname": "status", "applies_to": [chart]}],
		}
		board = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": "AST Site Board",
				"items": [{"item_type": "Chart", "chart": chart, "width": "Half"}],
				"filters_json": json.dumps(filters),
			}
		).insert()
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		with installed(root), developer_mode():
			self.assertTrue(page_api.get_permissions("Chart", chart)["make_standard"])
			name = page_api.make_standard("Chart", chart, "Shipped A")["name"]
		self.assertEqual(name, "AST Built On The Page")
		self.assertFalse(frappe.db.exists("Chart", chart))
		doc = frappe.get_doc("Chart", name)
		self.assertEqual((doc.is_standard, doc.module), (1, "Shipped A"))
		board.reload()
		self.assertEqual(board.items[0].chart, name)
		self.assertEqual(json.loads(board.filters_json)["filters"][0]["applies_to"], [name])
		path = os.path.join(root, "shipped_a", "chart", "ast_built_on_the_page", "ast_built_on_the_page.json")
		with open(path) as f:
			self.assertEqual(json.load(f)["name"], name)
		# shipped, it is locked as any app's
		self.assertFalse(page_api.get_permissions("Chart", name)["write"])

	def test_a_title_another_chart_has_is_refused_and_nothing_changes(self):
		frappe.set_user(MANAGER)
		chart = self.site_chart(CHART)
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		with installed(root), developer_mode(), self.assertRaises(frappe.DuplicateEntryError) as caught:
			page_api.make_standard("Chart", chart, "Shipped A")
		frappe.clear_last_message()
		self.assertIn(f"Another Chart is named <strong>{CHART}</strong>", str(caught.exception))
		self.assertEqual(frappe.db.get_value("Chart", chart, "is_standard"), 0)
		self.assertEqual(os.listdir(root), [])

	def test_a_metric_a_dataset_and_a_dashboard_keep_their_name(self):
		frappe.set_user(MANAGER)
		metric = frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": "AST Site Count",
				"spec": json.dumps({"version": 1, "doctype": "ToDo", "aggregate": "count"}),
			}
		).insert()
		board = frappe.get_doc({"doctype": "Dashboard", "dashboard_name": "AST Empty Board"}).insert()
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		with installed(root), developer_mode():
			for doctype, name in (("Metric", metric.name), ("Dashboard", board.name)):
				self.assertEqual(page_api.make_standard(doctype, name, "Shipped A")["name"], name)
				self.assertEqual(frappe.db.get_value(doctype, name, "is_standard"), 1)
		self.assertTrue(
			os.path.isfile(os.path.join(root, "shipped_a", "metric", "ast_site_count", "ast_site_count.json"))
		)

	def test_it_is_offered_only_in_developer_mode_to_a_system_manager(self):
		frappe.set_user(MANAGER)
		chart = self.site_chart()
		self.assertFalse(page_api.get_permissions("Chart", chart)["make_standard"])
		with self.assertRaises(frappe.PermissionError):
			page_api.make_standard("Chart", chart, "Shipped A")
		frappe.clear_last_message()
		frappe.set_user("Administrator")
		frappe.share.add("Chart", chart, READER, write=1)
		frappe.set_user(READER)
		with developer_mode():
			self.assertFalse(page_api.get_permissions("Chart", chart)["make_standard"])
			with self.assertRaises(frappe.PermissionError):
				page_api.make_standard("Chart", chart, "Shipped A")
			frappe.clear_last_message()
			# one that ships already is not shipped again
			frappe.set_user(MANAGER)
			self.assertFalse(page_api.get_permissions("Chart", CHART)["make_standard"])
		self.assertEqual(frappe.db.get_value("Chart", chart, "is_standard"), 0)


class TestDuplicate(StandardTestCase):
	def test_a_copy_is_the_sites_own_and_changes(self):
		frappe.set_user(MANAGER)
		for doctype, name, title in (
			("Metric", METRIC, "metric_name"),
			("Dataset", DATASET, "dataset_name"),
			("Dashboard", BOARD, "dashboard_name"),
			("Chart", CHART, "chart_name"),
		):
			first = page_api.duplicate(doctype, name)["name"]
			second = page_api.duplicate(doctype, name)["name"]
			copy = frappe.get_doc(doctype, first)
			self.assertEqual(
				(copy.get(title), copy.is_standard, copy.module), (f"{name} (copy)", 0, None), doctype
			)
			# a Chart's name is not its title: two copies may share one
			again = f"{name} (copy)" if doctype == "Chart" else f"{name} (copy 2)"
			self.assertEqual(frappe.db.get_value(doctype, second, title), again)
			copy.description = "AST changed copy"
			copy.save()
		self.assertFalse(frappe.db.get_value("Metric", f"{METRIC} (copy)", "certified"))
		# the copy of a dashboard still holds the app's chart: a fix to the chart reaches it
		self.assertEqual(frappe.get_doc("Dashboard", f"{BOARD} (copy)").items[0].chart, CHART)

	def test_a_reader_copies_what_they_may_make(self):
		frappe.set_user(READER)
		self.assertTrue(access.who_can_change("Chart", CHART)["can_duplicate"])
		copy = page_api.duplicate("Chart", CHART)["name"]
		self.assertEqual(frappe.db.get_value("Chart", copy, "owner"), READER)
		self.assertFalse(access.who_can_change("Metric", METRIC)["can_duplicate"])
		with self.assertRaises(frappe.PermissionError):
			page_api.duplicate("Metric", METRIC)
		frappe.clear_last_message()

	def test_only_the_pages_documents_are_copied(self):
		todo = frappe.get_doc({"doctype": "ToDo", "description": "AST"}).insert()
		with self.assertRaises(frappe.PermissionError):
			page_api.duplicate("ToDo", todo.name)
		frappe.clear_last_message()


class TestWhatAShippedOneMayName(StandardTestCase):
	def test_a_standard_one_names_only_standard_ones(self):
		site_metric = frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": "AST Site Count",
				"spec": json.dumps({"version": 1, "doctype": "ToDo", "aggregate": "count"}),
			}
		).insert()
		site_chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "AST Site Chart",
				"chart_type": "Number",
				"spec": json.dumps({"version": 1, "metrics": [{"metric": site_metric.name}]}),
			}
		).insert()
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		with installed(root), developer_mode():
			for doc in (
				{
					"doctype": "Chart",
					"chart_name": "AST Shipped Chart",
					"chart_type": "Number",
					"spec": json.dumps({"version": 1, "metrics": [{"metric": site_metric.name}]}),
				},
				{
					"doctype": "Metric",
					"metric_name": "AST Shipped Formula",
					"spec": json.dumps(
						{"version": 1, "formula": "{a}", "parts": [{"metric": site_metric.name, "key": "a"}]}
					),
				},
				{
					"doctype": "Dashboard",
					"dashboard_name": "AST Shipped Board",
					"items": [{"item_type": "Chart", "chart": site_chart.name, "width": "Half"}],
				},
			):
				with self.subTest(doc["doctype"]), self.assertRaises(frappe.ValidationError) as caught:
					frappe.get_doc({**doc, "is_standard": 1, "module": "Shipped A"}).insert()
				frappe.clear_last_message()
				self.assertIn("is this site's own", str(caught.exception))

	def test_a_standard_ones_name_holds_no_slash(self):
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		with installed(root), developer_mode(), self.assertRaises(frappe.ValidationError) as caught:
			frappe.get_doc(
				{
					"doctype": "Chart",
					"chart_name": "AST Sales / Purchases",
					"chart_type": "Number",
					"is_standard": 1,
					"module": "Shipped A",
					"spec": json.dumps({"version": 1, "metrics": [{"metric": METRIC}]}),
				}
			).insert()
		frappe.clear_last_message()
		self.assertIn("without a slash", str(caught.exception))
		self.assertEqual(os.listdir(root), [])

	def test_a_standard_one_belongs_to_an_apps_module(self):
		frappe.get_doc({"doctype": "Module Def", "module_name": "AST Site Module", "custom": 1}).insert()
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		with installed(root), developer_mode(), self.assertRaises(frappe.ValidationError) as caught:
			frappe.get_doc(
				{
					"doctype": "Metric",
					"metric_name": "AST In A Site Module",
					"is_standard": 1,
					"module": "AST Site Module",
					"spec": json.dumps({"version": 1, "doctype": "ToDo", "aggregate": "count"}),
				}
			).insert()
		frappe.clear_last_message()
		self.assertIn("is this site's own", str(caught.exception))

	def test_a_standard_dataset_reads_the_sites_own_database_only(self):
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		doc = frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": "AST On A Source",
				"kind": "SQL",
				"data_source": "AST Warehouse",
				"query": "select 1 as one",
				"is_standard": 1,
				"module": "Shipped A",
			}
		)
		doc.flags.ignore_links = True
		with installed(root), developer_mode(), self.assertRaises(frappe.ValidationError) as caught:
			doc.insert()
		frappe.clear_last_message()
		self.assertIn("A standard Dataset reads the site's own database", str(caught.exception))

	def test_a_standard_chart_is_named_by_its_title_and_a_sites_keeps_its_own(self):
		site = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "AST Site Chart",
				"chart_type": "Number",
				"spec": json.dumps({"version": 1, "metrics": [{"metric": METRIC}]}),
			}
		).insert()
		self.assertNotEqual(site.name, "AST Site Chart")
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root)
		with installed(root), developer_mode():
			shipped = frappe.get_doc(
				{
					"doctype": "Chart",
					"chart_name": "AST Shipped Chart",
					"chart_type": "Number",
					"is_standard": 1,
					"module": "Shipped A",
					"spec": json.dumps({"version": 1, "metrics": [{"metric": METRIC}]}),
				}
			).insert()
			self.assertEqual(shipped.name, "AST Shipped Chart")
			# a site's chart made standard later would ship its hash name
			site.update({"is_standard": 1, "module": "Shipped A"})
			with self.assertRaises(frappe.ValidationError) as caught:
				site.save()
			frappe.clear_last_message()
		self.assertIn("A standard Chart is named by its title", str(caught.exception))

	def test_a_sites_chart_on_a_metric_of_an_app_removed_says_it_is_gone(self):
		frappe.set_user(MANAGER)
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": "AST Site Chart",
				"chart_type": "Number",
				"spec": json.dumps({"version": 1, "metrics": [{"metric": METRIC}]}),
			}
		).insert()
		frappe.set_user("Administrator")
		# what `remove_app` does with the app's modules: their documents go, links ignored
		with contextlib.redirect_stdout(io.StringIO()):
			_delete_linked_documents("Shipped A", _get_module_linked_doctype_field_map(), dry_run=False)
		self.assertFalse(frappe.db.exists("Metric", METRIC))
		self.assertTrue(frappe.db.exists("Chart", chart.name))
		frappe.set_user(MANAGER)
		with self.assertRaises(frappe.ValidationError) as caught:
			frappe.analytics.run_chart(chart.name)
		frappe.clear_last_message()
		self.assertIn(METRIC, str(caught.exception))


class TestThePublicFunctions(StandardTestCase):
	def test_run_is_the_query_the_page_runs(self):
		spec = {"version": 2, "metrics": [{"metric": METRIC}], "group_by": ["status"]}
		frappe.set_user(MANAGER)
		self.assertEqual(frappe.analytics.run(spec), public(page_api.query(spec)))
		self.assertEqual(frappe.analytics.run(json.dumps(spec)), public(page_api.query(spec)))

	def test_run_metric_reads_a_saved_metric_grouped_filtered_and_over_a_period(self):
		frappe.set_user(MANAGER)
		total = frappe.db.count("ToDo")
		self.assertEqual(cell(frappe.analytics.run_metric(METRIC), "ast_todos"), total)
		self.assertEqual(
			by(frappe.analytics.run_metric(METRIC, group_by="status"), "status", "ast_todos"),
			{
				s.status: s.n
				for s in frappe.get_all(
					"ToDo", fields=["status", {"COUNT": "*", "as": "n"}], group_by="status"
				)
			},
		)
		closed = cell(frappe.analytics.run_metric(METRIC, filters={"status": "Closed"}), "ast_todos")
		self.assertEqual(closed, frappe.db.count("ToDo", {"status": "Closed"}))
		# the Metric has no date field: a period does not apply to it, as on the page
		period = {"from": "2000-01-01", "to": "2000-01-02"}
		self.assertEqual(cell(frappe.analytics.run_metric(METRIC, time_range=period), "ast_todos"), total)

	def test_run_takes_a_period_in_place_of_the_specs(self):
		frappe.set_user(MANAGER)
		spec = {
			"version": 2,
			"metrics": [{"doctype": "ToDo", "aggregate": "count", "date_field": "creation", "key": "n"}],
		}
		self.assertEqual(cell(frappe.analytics.run(spec), "n"), frappe.db.count("ToDo"))
		self.assertEqual(
			cell(frappe.analytics.run(spec, time_range={"from": "2000-01-01", "to": "2000-01-02"}), "n"), 0
		)

	def test_each_reads_the_primary_database_where_a_callers_writes_are(self):
		frappe.set_user(MANAGER)
		spec = {"version": 2, "metrics": [{"metric": METRIC}]}
		with (
			patch.dict(frappe.conf, {"read_from_replica": 1}),
			patch("frappe.connect_replica") as replica,
		):
			before = cell(frappe.analytics.run(spec), "ast_todos")
			frappe.get_doc({"doctype": "ToDo", "description": "AST unsaved"}).insert()
			self.assertEqual(cell(frappe.analytics.run_metric(METRIC), "ast_todos"), before + 1)
			frappe.analytics.run_chart(CHART)
		replica.assert_not_called()

	def test_run_chart_is_the_chart_the_page_draws(self):
		frappe.set_user(MANAGER)
		self.assertEqual(frappe.analytics.run_chart(CHART), public(page_api.get_chart_data(CHART)["result"]))

	def test_each_runs_as_the_user_and_refuses_what_the_page_refuses(self):
		spec = {"version": 2, "metrics": [{"metric": METRIC}]}
		frappe.set_user(READER)
		# a Desk User reads their own ToDos: the count is theirs
		mine = frappe.get_list("ToDo", pluck="name")
		self.assertEqual(cell(frappe.analytics.run(spec), "ast_todos"), len(mine))
		with self.change_settings("System Settings", enable_analytics=0):
			for call in (
				lambda: frappe.analytics.run(spec),
				lambda: frappe.analytics.run_metric(METRIC),
				lambda: frappe.analytics.run_chart(CHART),
			):
				with self.assertRaises(frappe.PermissionError):
					call()
				frappe.clear_last_message()
