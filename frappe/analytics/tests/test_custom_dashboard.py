# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A site's cards on a Dashboard an app ships (`growth-design.md` topic 2): the layer, `Custom
Dashboard`, keyed by each card's Chart; the merge every read sees; an app's update over the layer,
row by row of the design's case table; who may write it; Reset."""

import json
import random
from unittest.mock import patch

import frappe
from frappe.analytics import api, standard
from frappe.analytics.doctype.custom_dashboard import custom_dashboard
from frappe.analytics.doctype.custom_dashboard.custom_dashboard import merge_cards, merged, rows_for
from frappe.analytics.page.insights import api as page_api
from frappe.tests import IntegrationTestCase

BOARD = "ACD Board"
MANAGER = "acd-manager@example.com"
SYSTEM = "acd-system@example.com"
READER = "acd-reader@example.com"
ONE, TWO, THREE, FOUR, FIVE = (f"ACD {n}" for n in ("One", "Two", "Three", "Four", "Five"))
STATUS = {"label": "Status", "fieldname": "status", "fieldtype": "Data", "default": "Open"}


def _spec(group_by: str = "status") -> str:
	return json.dumps(
		{
			"version": 1,
			"metrics": [{"key": "count", "doctype": "ToDo", "aggregate": "count"}],
			"group_by": [group_by],
		}
	)


def _user(email: str, roles: list[str]) -> None:
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True)
	frappe.get_doc({"doctype": "User", "email": email, "first_name": "ACD"}).insert().add_roles(*roles)


def _clean() -> None:
	frappe.db.delete("Custom Dashboard", {"dashboard": ["like", "ACD %"]})
	frappe.db.delete("Custom Dashboard Item", {"parent": ["like", "ACD %"]})
	for name in frappe.get_all("Dashboard", {"name": ["like", "ACD %"]}, pluck="name"):
		frappe.db.delete("Dashboard Item", {"parent": name})
		frappe.db.delete("Dashboard", name)
	for name in frappe.get_all("Chart", {"chart_name": ["like", "ACD %"]}, pluck="name"):
		frappe.db.delete("Chart", name)


def ship(
	items: list[str | tuple],
	filters: list[dict] | None = None,
	time_range=None,
	time_interval: str = "",
	name: str = BOARD,
	compare: str | None = None,
) -> None:
	"""The app's Dashboard as migrate leaves it, written as an import writes it: `items` are Chart
	names, or (Chart, width), or ("Text", text)."""
	rows = []
	for i in items:
		if isinstance(i, tuple) and i[0] == "Text":
			rows.append({"item_type": "Text", "text": i[1], "width": "Full"})
		elif isinstance(i, tuple):
			rows.append({"item_type": "Chart", "chart": i[0], "width": i[1]})
		else:
			rows.append({"item_type": "Chart", "chart": i, "width": "Half"})
	frappe.db.delete("Dashboard Item", {"parent": name})
	frappe.db.delete("Dashboard", name)
	body = {
		"version": 2 if compare else 1,
		"filters": filters or [],
		**({"compare": compare} if compare else {}),
	}
	doc = frappe.get_doc(
		{
			"doctype": "Dashboard",
			"name": name,
			"dashboard_name": name,
			"is_standard": 1,
			"module": "Desk",
			"items": rows,
			"filters_json": json.dumps(body) if filters or compare else None,
			"time_range": json.dumps(time_range) if time_range else None,
			"time_interval": time_interval,
		}
	)
	doc.set_parent_in_children()
	doc.db_insert()
	for row in doc.items:
		row.db_insert()
	frappe.clear_document_cache("Dashboard", name)


def drawn(name: str = BOARD) -> list:
	"""The dashboard's cards as a reader gets them: Chart, or (Chart, width) where not Half."""
	return [
		i["text"]
		if i["item_type"] == "Text"
		else (i["chart"] if i["width"] == "Half" else (i["chart"], i["width"]))
		for i in page_api.get_dashboard(name)["items"]
	]


def customize(cards: list, name: str = BOARD, **values) -> None:
	"""Save Customize's dashboard as the editor sends it: the cards as drawn, in order."""
	now = page_api.get_dashboard(name)
	items = []
	for c in cards:
		if isinstance(c, tuple) and c[0] == "Text":
			items.append({"item_type": "Text", "text": c[1], "width": "Full"})
		elif isinstance(c, tuple):
			items.append({"item_type": "Chart", "chart": c[0], "width": c[1]})
		else:
			items.append({"item_type": "Chart", "chart": c, "width": "Half"})
	page_api.save_customization(
		name, {"items": items, **values}, (now.get("customize") or {}).get("modified")
	)


def layer_rows(name: str = BOARD) -> list[dict]:
	layer = custom_dashboard.layer_of(name)
	fields = ("item_type", "chart", "text", "added", "hidden", "insert_after", "at_start", "width")
	return [{k: r.get(k) for k in fields if r.get(k)} for r in layer.items] if layer else []


class TestCustomDashboard(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		frappe.set_user("Administrator")
		_clean()
		with patch.dict(frappe.flags, {"in_migrate": True}):
			for title in (ONE, TWO, THREE, FOUR, FIVE):
				frappe.get_doc(
					{
						"doctype": "Chart",
						"chart_name": title,
						"chart_type": "Bar",
						"spec": _spec(),
						"is_standard": 1,
						"module": "Desk",
					}
				).insert()
		cls.site_chart = (
			frappe.get_doc(
				{"doctype": "Chart", "chart_name": "ACD Site", "chart_type": "Bar", "spec": _spec()}
			)
			.insert()
			.name
		)
		_user(MANAGER, ["Dashboard Manager", "Desk User"])
		_user(SYSTEM, ["System Manager", "Desk User"])
		_user(READER, ["Desk User"])
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		_clean()
		for email in (MANAGER, SYSTEM, READER):
			frappe.delete_doc("User", email, force=True, ignore_missing=True)
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		ship(
			[ONE, TWO, THREE, FOUR],
			filters=[{**STATUS, "applies_to": [ONE, TWO]}],
			time_range={"last": 30, "unit": "day"},
			time_interval="Month",
		)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()


class TestTheMerge(TestCustomDashboard):
	def test_a_dashboard_without_a_layer_is_read_as_it_is(self):
		doc = frappe.read_doc("Dashboard", BOARD)
		self.assertIs(merged(doc), doc)
		self.assertEqual(drawn(), [ONE, TWO, THREE, FOUR])
		answer = page_api.get_dashboard(BOARD)
		self.assertEqual(answer["filters"][0]["default"], "Open")
		self.assertEqual(answer["time_interval"], "month")
		# Customize is a manager's; the reader is told nothing of it
		self.assertFalse(answer["customize"]["customized"])
		frappe.set_user(READER)
		self.assertNotIn("customize", page_api.get_dashboard(BOARD))

	def test_a_sites_own_dashboard_is_not_layered(self):
		own = frappe.get_doc(
			{"doctype": "Dashboard", "dashboard_name": "ACD Own", "items": [{"chart": self.site_chart}]}
		).insert()
		self.assertIs(merged(own), own)
		self.assertNotIn("customize", page_api.get_dashboard(own.name))
		with self.assertRaises(frappe.ValidationError) as caught:
			customize([self.site_chart], name=own.name)
		frappe.clear_last_message()
		self.assertIn("Only a Dashboard an app ships is customized", str(caught.exception))

	def test_cards_added_hidden_moved_and_resized(self):
		customize([(FOUR, "Full"), ONE, TWO, self.site_chart])
		# one row each: the move, the hide, the added card; nothing for the cards in the app's place
		self.assertEqual(
			layer_rows(),
			[
				{"item_type": "Chart", "chart": THREE, "hidden": 1},
				{"item_type": "Chart", "chart": FOUR, "at_start": 1, "width": "Full"},
				{
					"item_type": "Chart",
					"chart": self.site_chart,
					"added": 1,
					"insert_after": TWO,
					"width": "Half",
				},
			],
		)
		self.assertEqual(drawn(), [(FOUR, "Full"), ONE, TWO, self.site_chart])
		# the shipped Dashboard is never written
		self.assertEqual(
			frappe.get_all("Dashboard Item", {"parent": BOARD}, pluck="chart", order_by="idx"),
			[ONE, TWO, THREE, FOUR],
		)
		answer = page_api.get_dashboard(BOARD)
		self.assertTrue(answer["customize"]["customized"])
		marks = {i["chart"]: (i["added"], i["customized"]) for i in answer["items"]}
		self.assertEqual(marks[self.site_chart], (True, True))
		self.assertEqual(marks[FOUR], (False, True))
		self.assertEqual(marks[ONE], (False, False))
		self.assertEqual([c["chart"] for c in answer["customize"]["shipped"]], [ONE, TWO, THREE, FOUR])

	def test_reset_this_card_leaves_no_row_for_it(self):
		customize([(FOUR, "Full"), ONE, TWO, THREE, self.site_chart])
		# the editor's Reset this card: the card back at the app's place and width, then Save
		customize([ONE, TWO, THREE, FOUR, self.site_chart])
		self.assertEqual(
			layer_rows(),
			[
				{
					"item_type": "Chart",
					"chart": self.site_chart,
					"added": 1,
					"insert_after": FOUR,
					"width": "Half",
				}
			],
		)
		self.assertFalse(page_api.get_dashboard(BOARD)["items"][3]["customized"])

	def test_a_text_card_of_the_apps_text_added_by_the_site_is_kept(self):
		ship([ONE, ("Text", "Notes"), TWO])
		customize([ONE, ("Text", "Notes"), TWO, ("Text", "Notes")])
		self.assertEqual(drawn(), [ONE, "Notes", TWO, "Notes"])

	def test_an_added_card_joins_every_filter_that_names_its_cards(self):
		customize([ONE, TWO, THREE, FOUR, self.site_chart])
		answer = page_api.get_dashboard(BOARD)
		self.assertEqual(answer["filters"][0]["applies_to"], [ONE, TWO, self.site_chart])
		# so its data is filtered with the rest: get_chart_data reads the merged dashboard
		values, _records = api.filters_for_chart(BOARD, self.site_chart, {"status": "Closed"})
		self.assertEqual(values, [["status", "=", "Closed"]])
		values, _records = api.filters_for_chart(BOARD, THREE, {"status": "Closed"})
		self.assertEqual(values, [])

	def test_the_editors_cards_come_back_as_they_were_saved(self):
		shipped = [ONE, TWO, ("Text", "Notes"), THREE, FOUR, ("Text", "Notes")]
		ship(shipped)
		app = [custom_dashboard._card(i) for i in frappe.get_doc("Dashboard", BOARD).items]
		pool = [*app, {"item_type": "Chart", "chart": FIVE, "width": "Third"}]
		pool.append({"item_type": "Text", "text": "Ours", "width": "Full"})
		# the site's own card of the app's text
		pool.append({"item_type": "Text", "text": "Notes", "width": "Full"})
		rng = random.Random(197)
		for _ in range(200):
			cards = rng.sample(pool, rng.randint(0, len(pool)))
			cards = [{**c, "width": rng.choice(["Half", c["width"], "Quarter"])} for c in cards]
			rows = rows_for(app, cards)
			view = lambda cs: [(c["item_type"], c.get("chart"), c.get("text"), c["width"]) for c in cs]  # noqa: E731
			self.assertEqual(view(merge_cards(app, rows)), view(cards))

	def test_the_default_period_interval_and_comparison_are_the_sites(self):
		customize(
			[ONE, TWO, THREE, FOUR],
			time_range=json.dumps({"last": 7, "unit": "day"}),
			time_interval="Week",
			filters_json=json.dumps(
				{"version": 2, "compare": "year", "filters": [{**STATUS, "applies_to": [ONE, TWO]}]}
			),
		)
		answer = page_api.get_dashboard(BOARD)
		self.assertEqual(answer["time_range"], {"last": 7, "unit": "day"})
		self.assertEqual(answer["time_interval"], "week")
		self.assertEqual(answer["compare"], "year")
		self.assertEqual(api.dashboard_compare(BOARD), "year")
		# each card's own, over the app's period and interval
		customize([ONE, TWO, THREE, FOUR], time_range="", time_interval="")
		answer = page_api.get_dashboard(BOARD)
		self.assertIsNone(answer["time_range"])
		self.assertIsNone(answer["time_interval"])
		layer = custom_dashboard.layer_of(BOARD)
		self.assertEqual((layer.time_range, layer.time_interval), ("own", "Own"))
		# the app's again, and its comparison: the layer holds nothing, and goes
		customize(
			[ONE, TWO, THREE, FOUR], time_range=json.dumps({"last": 30, "unit": "day"}), time_interval="Month"
		)
		self.assertIsNone(custom_dashboard.layer_of(BOARD))

	def test_a_filters_default_is_the_sites(self):
		filters = lambda default: json.dumps(  # noqa: E731
			{"version": 1, "filters": [{**STATUS, "default": default, "applies_to": [ONE, TWO]}]}
		)
		customize([ONE, TWO, THREE, FOUR], filters_json=filters("Closed"))
		self.assertEqual(json.loads(custom_dashboard.layer_of(BOARD).filter_defaults), {"status": "Closed"})
		self.assertEqual(page_api.get_dashboard(BOARD)["filters"][0]["default"], "Closed")
		# no default over the app's
		customize([ONE, TWO, THREE, FOUR], filters_json=filters(""))
		self.assertNotIn("default", page_api.get_dashboard(BOARD)["filters"][0])
		# the app's again: the layer holds nothing, and goes
		customize([ONE, TWO, THREE, FOUR], filters_json=filters("Open"))
		self.assertIsNone(custom_dashboard.layer_of(BOARD))

	def test_a_filter_is_not_added_or_removed_through_the_layer(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			customize([ONE, TWO, THREE, FOUR], filters_json=json.dumps({"version": 1, "filters": []}))
		frappe.clear_last_message()
		self.assertIn("duplicate the dashboard", str(caught.exception))

	def test_a_chart_is_one_card_of_a_dashboard(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			customize([ONE, TWO, THREE, FOUR, ONE])
		frappe.clear_last_message()
		self.assertIn("is on this dashboard twice", str(caught.exception))
		own = frappe.get_doc(
			{"doctype": "Dashboard", "dashboard_name": "ACD Own", "items": [{"chart": self.site_chart}]}
		)
		own.append("items", {"chart": self.site_chart})
		self.assertRaises(frappe.ValidationError, own.insert)
		frappe.clear_last_message()

	def test_a_layer_changed_since_it_was_read_is_not_overwritten(self):
		customize([TWO, ONE, THREE, FOUR])
		stale = page_api.get_dashboard(BOARD)["customize"]["modified"]
		customize([THREE, ONE, TWO, FOUR])
		with self.assertRaises(frappe.TimestampMismatchError):
			page_api.save_customization(BOARD, {"items": [{"chart": ONE}]}, stale)
		frappe.clear_last_message()
		# nor one made while the person had none
		with self.assertRaises(frappe.TimestampMismatchError):
			page_api.save_customization(BOARD, {"items": [{"chart": ONE}]}, None)
		frappe.clear_last_message()

	def test_the_lists_count_the_cards_drawn(self):
		customize([ONE, TWO, FOUR, self.site_chart])
		counts = page_api._chart_counts([BOARD], lambda spec: True)
		self.assertEqual(counts[BOARD]["charts"], 4)
		self.assertEqual(page_api._dashboard_doctypes(BOARD), {"ToDo"})
		# a site Chart the site added is in use on the dashboard; a dropped shipped one would be kept
		self.assertEqual(standard.users_of("Chart", self.site_chart), [f"Dashboard {BOARD}"])


class TestAnAppUpdateOverALayer(TestCustomDashboard):
	"""The design's case table: each row is an app's new file migrated under a site's layer."""

	def test_the_app_adds_a_card_where_it_puts_it(self):
		customize([ONE, TWO, THREE, (FOUR, "Full")])
		ship([ONE, FIVE, TWO, THREE, FOUR])
		self.assertEqual(drawn(), [ONE, FIVE, TWO, THREE, (FOUR, "Full")])

	def test_the_app_moves_a_card_the_site_did_not_move(self):
		customize([TWO, ONE, THREE, FOUR])
		ship([ONE, TWO, FOUR, THREE])
		self.assertEqual(drawn(), [TWO, ONE, FOUR, THREE])

	def test_the_sites_place_holds_over_the_apps_move(self):
		customize([FOUR, ONE, TWO, THREE])
		ship([ONE, FOUR, TWO, THREE])
		self.assertEqual(drawn(), [FOUR, ONE, TWO, THREE])

	def test_the_app_removes_a_card_the_site_hid_moved_or_resized(self):
		customize([(FOUR, "Full"), (ONE, "Third"), TWO])
		ship([TWO])
		self.assertEqual(drawn(), [TWO])
		# the rows stay unused, and Reset clears them
		self.assertEqual(len(layer_rows()), 3)
		page_api.reset_customization(BOARD)
		self.assertIsNone(custom_dashboard.layer_of(BOARD))

	def test_a_card_after_one_the_app_removed_goes_where_the_app_puts_it(self):
		customize([ONE, TWO, FOUR, self.site_chart, THREE])
		self.assertIn({"item_type": "Chart", "chart": THREE, "insert_after": self.site_chart}, layer_rows())
		customize([ONE, FOUR, TWO, self.site_chart, THREE])
		ship([ONE, TWO, THREE])
		# FOUR was the anchor of the added card: that goes at the end; THREE keeps the app's place
		self.assertEqual(drawn(), [ONE, TWO, self.site_chart, THREE])
		ship([ONE, THREE])
		self.assertEqual(drawn(), [ONE, THREE, self.site_chart])

	def test_the_app_replaces_a_cards_chart(self):
		customize([ONE, (TWO, "Full"), THREE, FOUR])
		ship([ONE, FIVE, THREE, FOUR])
		self.assertEqual(drawn(), [ONE, FIVE, THREE, FOUR])

	def test_an_added_shipped_chart_the_app_drops_is_kept_as_the_sites(self):
		ship([ONE, TWO])
		customize([ONE, TWO, FIVE])
		self.assertEqual(standard.users_of("Chart", FIVE), [f"Dashboard {BOARD}"])
		with patch.dict(frappe.flags, {"in_migrate": True}):
			self.assertTrue(standard.keep_if_used("Chart", FIVE))
		self.assertEqual(drawn(), [ONE, TWO, FIVE])

	def test_the_app_removes_a_filter_the_site_set_a_default_for(self):
		customize(
			[ONE, TWO, THREE, FOUR],
			filters_json=json.dumps({"version": 1, "filters": [{**STATUS, "default": "Closed"}]}),
		)
		ship([ONE, TWO, THREE, FOUR], filters=[{"label": "Owner", "fieldname": "owner", "fieldtype": "Data"}])
		self.assertEqual(
			page_api.get_dashboard(BOARD)["filters"],
			[{"label": "Owner", "fieldname": "owner", "fieldtype": "Data"}],
		)

	def test_the_layer_follows_the_dashboards_rename(self):
		customize([TWO, ONE, THREE, FOUR])
		with patch.dict(frappe.flags, {"in_patch": True}):
			frappe.rename_doc("Dashboard", BOARD, "ACD Board Renamed")
		self.assertEqual(drawn("ACD Board Renamed"), [TWO, ONE, THREE, FOUR])

	def test_the_layer_follows_a_charts_rename(self):
		customize([ONE, TWO, self.site_chart, THREE, FOUR])
		customize([ONE, TWO, self.site_chart, FOUR, THREE])
		with patch.dict(frappe.flags, {"in_patch": True}):
			frappe.rename_doc("Chart", self.site_chart, "ACD Site Renamed", force=True)
		self.assertEqual(drawn(), [ONE, TWO, "ACD Site Renamed", FOUR, THREE])

	def test_the_dashboard_deleted_takes_its_layer(self):
		customize([TWO, ONE, THREE, FOUR])
		with patch.dict(frappe.flags, {"in_migrate": True}):
			frappe.delete_doc("Dashboard", BOARD)
		self.assertFalse(frappe.db.exists("Custom Dashboard", {"dashboard": BOARD}))

	def test_in_developer_mode_the_apps_dashboard_is_edited_until_a_site_has_a_layer(self):
		with patch.dict(frappe.conf, {"developer_mode": 1}):
			answer = page_api.get_dashboard(BOARD)
			# Edit writes the app's file, as before
			self.assertTrue(answer["can_write"])
			self.assertNotIn("customize", answer)
		customize([TWO, ONE, THREE, FOUR])
		with patch.dict(frappe.conf, {"developer_mode": 1}):
			# the page draws the layer: Edit would write it into the app's file, so it is Customize
			self.assertTrue(page_api.get_dashboard(BOARD)["customize"]["customized"])


class TestWhoMayCustomize(TestCustomDashboard):
	def test_a_dashboard_manager_and_a_system_manager_customize(self):
		for user in (MANAGER, SYSTEM):
			frappe.set_user(user)
			answer = page_api.get_dashboard(BOARD)
			# the app's Dashboard stays locked: Customize, not Edit
			self.assertFalse(answer["can_write"])
			self.assertIn("customize", answer)
			customize([TWO, ONE, THREE, FOUR])
			self.assertEqual(drawn(), [TWO, ONE, THREE, FOUR])
			page_api.reset_customization(BOARD)
			self.assertEqual(drawn(), [ONE, TWO, THREE, FOUR])

	def test_a_default_a_manager_may_not_use_is_kept_when_they_save(self):
		# the app opens on MANAGER, the site on SYSTEM; MANAGER may use only MANAGER, so is shown it
		owner = {"label": "Owner", "fieldname": "owner", "fieldtype": "Link", "options": "User"}
		app = {**owner, "default": MANAGER, "applies_to": [ONE, TWO]}
		ship([ONE, TWO, THREE, FOUR], filters=[app])
		customize(
			[ONE, TWO, THREE, FOUR],
			filters_json=json.dumps({"version": 1, "filters": [{**app, "default": SYSTEM}]}),
		)
		frappe.get_doc(
			{"doctype": "User Permission", "user": MANAGER, "allow": "User", "for_value": MANAGER}
		).insert(ignore_permissions=True)
		frappe.set_user(MANAGER)
		shown = page_api.get_dashboard(BOARD)["filters"]
		self.assertEqual(shown[0]["default"], MANAGER)
		# Save of a card moved, the filter left as shown (ticket 199: the site's SYSTEM was dropped)
		customize([TWO, ONE, THREE, FOUR], filters_json=json.dumps({"version": 1, "filters": shown}))
		frappe.set_user("Administrator")
		self.assertEqual(json.loads(custom_dashboard.layer_of(BOARD).filter_defaults), {"owner": SYSTEM})

	def test_a_single_read_names_no_default_the_user_may_not_read(self):
		"""The form and the REST API read a dashboard's defaults as the page shows them (ticket 202):
		one the user's User Permissions forbid is not named; a save of what was read keeps the stored
		one. A list gives the default as stored."""
		owner = {"label": "Owner", "fieldname": "owner", "fieldtype": "Link", "options": "User"}
		app = {**owner, "default": READER, "applies_to": [ONE, TWO]}
		ship([ONE, TWO, THREE, FOUR], filters=[app])
		customize(
			[ONE, TWO, THREE, FOUR],
			filters_json=json.dumps({"version": 1, "filters": [{**app, "default": SYSTEM}]}),
		)
		own = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": "ACD Own Read",
				"filters_json": json.dumps({"version": 1, "filters": [{**owner, "default": SYSTEM}]}),
			}
		).insert()
		layer = custom_dashboard.layer_of(BOARD).name
		frappe.get_doc(
			{"doctype": "User Permission", "user": MANAGER, "allow": "User", "for_value": MANAGER}
		).insert(ignore_permissions=True)
		frappe.set_user(MANAGER)
		for read in (frappe.read_doc("Dashboard", BOARD), frappe.client.get("Dashboard", BOARD)):
			self.assertNotIn(READER, frappe.as_json(read))
			self.assertEqual(json.loads(read.get("filters_json"))["filters"][0]["default"], MANAGER)
		read = frappe.client.get("Custom Dashboard", layer)
		self.assertEqual(json.loads(read["filter_defaults"]), {"owner": MANAGER})
		frappe.client.save({**read, "time_interval": "Week"})
		read = frappe.client.get("Dashboard", own.name)
		self.assertEqual(json.loads(read.get("filters_json"))["filters"][0]["default"], MANAGER)
		frappe.client.save({**read, "time_interval": "Week"})
		self.assertIn(
			SYSTEM,
			frappe.get_list("Dashboard", fields=["filters_json"], filters={"name": own.name})[0].filters_json,
		)
		frappe.set_user("Administrator")
		self.assertEqual(json.loads(custom_dashboard.layer_of(BOARD).filter_defaults), {"owner": SYSTEM})
		self.assertIn(SYSTEM, frappe.db.get_value("Dashboard", own.name, "filters_json"))

	def test_a_default_a_manager_may_not_use_is_kept_when_they_save_a_sites_own_dashboard(self):
		# the same as on a shipped one, through Edit's save of a site's own dashboard (ticket 200)
		owner = {"label": "Owner", "fieldname": "owner", "fieldtype": "Link", "options": "User"}
		filters = {"version": 1, "filters": [{**owner, "default": SYSTEM}]}
		own = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": "ACD Own",
				"items": [{"item_type": "Chart", "chart": ONE, "width": "Half"}],
				"filters_json": json.dumps(filters),
			}
		).insert()
		frappe.get_doc(
			{"doctype": "User Permission", "user": MANAGER, "allow": "User", "for_value": MANAGER}
		).insert(ignore_permissions=True)
		frappe.set_user(MANAGER)
		opened = page_api.get_dashboard(own.name)
		self.assertEqual(opened["filters"][0]["default"], MANAGER)
		page_api.save_as_read(
			"Dashboard",
			own.name,
			{
				"time_interval": "Month",
				"filters_json": json.dumps({"version": 1, "filters": opened["filters"]}),
			},
			opened["modified"],
		)
		frappe.set_user("Administrator")
		stored = json.loads(frappe.db.get_value("Dashboard", own.name, "filters_json"))
		self.assertEqual(stored["filters"][0]["default"], SYSTEM)

	def test_a_reader_reads_the_merged_dashboard_and_writes_no_layer(self):
		customize([FOUR, ONE, TWO, self.site_chart])
		frappe.set_user(READER)
		answer = page_api.get_dashboard(BOARD)
		self.assertEqual([i["chart"] for i in answer["items"]], [FOUR, ONE, TWO, self.site_chart])
		self.assertNotIn("customize", answer)
		self.assertTrue(all("added" not in i and "customized" not in i for i in answer["items"]))
		self.assertRaises(frappe.PermissionError, customize, [ONE])
		frappe.clear_last_message()
		self.assertRaises(frappe.PermissionError, page_api.reset_customization, BOARD)
		frappe.clear_last_message()
		self.assertIsNotNone(custom_dashboard.layer_of(BOARD))
		# nor learns from Reset whether there is one
		frappe.set_user("Administrator")
		page_api.reset_customization(BOARD)
		frappe.set_user(READER)
		self.assertRaises(frappe.PermissionError, page_api.reset_customization, BOARD)
		frappe.clear_last_message()

	def test_an_added_card_is_a_chart_that_exists(self):
		frappe.set_user(MANAGER)
		self.assertRaises(frappe.LinkValidationError, customize, [ONE, TWO, THREE, FOUR, "ACD Missing"])
		frappe.clear_last_message()

	def test_a_dashboard_desk_draws_has_no_layer(self):
		card = frappe.get_doc(
			{
				"doctype": "Number Card",
				"label": "ACD Desk Card",
				"type": "Document Type",
				"document_type": "ToDo",
				"function": "Count",
			}
		).insert()
		board = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"name": "ACD Desk Board",
				"dashboard_name": "ACD Desk Board",
				"is_standard": 1,
				"module": "Desk",
				"cards": [{"card": card.name}],
			}
		)
		board.set_parent_in_children()
		board.db_insert()
		board.cards[0].db_insert()
		self.assertNotIn("customize", page_api.get_dashboard(board.name))
		self.assertRaises(
			frappe.ValidationError,
			frappe.get_doc({"doctype": "Custom Dashboard", "dashboard": board.name}).insert,
		)
		frappe.clear_last_message()
