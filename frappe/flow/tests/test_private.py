# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.flow.api import api
from frappe.flow.daemon.callback import callback
from frappe.flow.daemon.client import DaemonClient, DaemonError
from frappe.flow.lib import private
from frappe.flow.tests.test_fake_daemon import FakeDaemon
from frappe.flow.tools.builtins import sync_builtin_tools
from frappe.tests import IntegrationTestCase
from frappe.utils import set_request

SECRET = "callback-secret"
VALUE = "made-up-secret-4711"
INPUTS = [{"label": "User", "secret": False}, {"label": "Password"}]


class TestPrivateAsk(IntegrationTestCase):
	def setUp(self):
		sync_builtin_tools()
		self.daemon = FakeDaemon()
		self.daemon.waiting = True
		self.enterContext(patch.dict(frappe.local.conf, {"flow_server_secret": SECRET}))
		self.enterContext(patch.object(DaemonClient, "for_site", return_value=self.daemon))
		model = frappe.get_doc(
			{"doctype": "Flow Model", "title": "Private Model", "model_id": "openai/x", "enabled": 1}
		).insert()
		self.agent = frappe.get_doc(
			{
				"doctype": "Flow Agent",
				"title": "Private Agent",
				"model": model.name,
				"instructions": "Be terse.",
				"tools": [{"tool": "frappe/ask_private"}],
				"enabled": 1,
			}
		).insert()
		self.session = frappe.get_doc({"doctype": "Flow Session", "agent": self.agent.name}).insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def post(self, **payload):
		payload = {"session_id": self.session.name, **payload}
		set_request(method="POST", json=payload, headers={"X-Harness-Token": SECRET})
		try:
			return frappe.call(callback, **payload)
		finally:
			del frappe.local.request

	def call(self, token="t1", **args):
		args = {"title": "the sudo password", "reason": "To install a package.", "inputs": INPUTS, **args}
		return self.post(callback_type="tool", tool="ask_private", args=args, result_token=token)

	def ask(self, token="t1", **args):
		self.assertTrue(self.call(token, **args)["pending"])
		return frappe.get_last_doc("Flow Private Ask", {"token": token})

	def test_the_call_waits_and_the_chat_has_the_card(self):
		answer = self.call(link="https://example.com/in", link_label="Sign in")
		self.assertEqual(
			answer,
			{
				"pending": True,
				"timeout": private.WAIT,
				"on_timeout": private.EXPIRED,
				"on_message": private.WROTE,
				"on_restart": private.RESTARTED,
			},
		)
		(card,) = api.private_asks(self.session.name)
		self.assertEqual(
			card["inputs"], [{"label": "User", "secret": False}, {"label": "Password", "secret": True}]
		)
		self.assertEqual((card["link"], card["link_label"]), ("https://example.com/in", "Sign in"))
		self.assertEqual(card["host"], "example.com")
		self.assertNotIn("token", card)

	def test_what_is_wrong_with_a_card_goes_back_to_the_agent(self):
		for wrong in (
			{"inputs": []},
			{"inputs": [{"label": "A"}, {"label": "A"}]},
			{"inputs": [{"label": "A", "value": "x"}]},
			{"link": "javascript:alert(1)"},
			{"link": "https://frappe.io@evil.example/"},
			{"title": ""},
		):
			# a refusal undoes the call's transaction, and here the test's with it
			with self.subTest(wrong), patch.object(frappe.db, "rollback"):
				self.assertTrue(self.call(**wrong)["is_error"])
		self.assertEqual(api.private_asks(self.session.name), [])

	def test_the_values_go_to_the_flow_server_and_nowhere_else(self):
		doc = self.ask()
		frappe.local.form_dict = frappe._dict(
			ask=doc.name, secrets=json.dumps({"User": "sample", "Password": VALUE})
		)
		with patch.object(frappe, "publish_realtime") as told:
			said = api.give_private(**frappe.local.form_dict)
		self.assertEqual(said, {"status": "Given"})
		*_, (kind, sid, token, result) = self.daemon.calls
		self.assertEqual((kind, sid, token), ("tool_result", self.session.name, "t1"))
		self.assertEqual(result["secrets"], {"User": "sample", "Password": VALUE})
		self.assertEqual(result["shown"], ["User"])
		self.assertNotIn(VALUE, result["content"])
		self.assertNotIn(VALUE, str(frappe.local.form_dict))
		self.assertNotIn(VALUE, str(told.mock_calls))
		self.assert_nowhere()
		with self.assertRaises(frappe.ValidationError):  # once
			api.give_private(doc.name, {"User": "a", "Password": "b"})

	def test_an_error_on_the_way_logs_no_value(self):
		doc = self.ask()
		with (
			patch.object(FakeDaemon, "tool_result", side_effect=DaemonError(None, "gone")),
			patch.dict(
				frappe.local.conf, {"developer_mode": 1}
			),  # tracebacks then hold each frame's variables
		):
			try:
				api.give_private(doc.name, {"User": "sample", "Password": VALUE})
			except frappe.ValidationError as error:
				self.assertIsNone(error.__context__)
				frappe.log_error("Private card")
			else:
				self.fail("it was taken for given")
		self.assertEqual(doc.reload().status, "Open")
		logged = frappe.get_last_doc("Error Log", {"method": "Private card"})
		self.assertIn("give_private", logged.error)
		self.assert_nowhere()

	def assert_nowhere(self):
		for doctype in frappe.get_all("DocType", {"issingle": 0, "is_virtual": 0}, pluck="name"):
			if frappe.db.table_exists(doctype):
				columns = [f"ifnull(`{one}`, '')" for one in frappe.db.get_table_columns(doctype)]
				found = any(
					frappe.db.sql(
						f"select 1 from `tab{doctype}` where {column} like %s limit 1", f"%{VALUE}%"
					)
					for column in columns
				)
				self.assertFalse(found, doctype)
		for folder in (Path(frappe.get_site_path("logs")), Path(frappe.utils.get_bench_path()) / "logs"):
			for file in folder.glob("*.log"):
				self.assertNotIn(VALUE.encode(), file.read_bytes(), file)

	def test_every_box_is_needed(self):
		doc = self.ask()
		for given in (
			{},
			{"User": "sample"},
			{"User": "sample", "Password": " "},
			{"User": "a", "Password": 3},
		):
			with self.subTest(given), self.assertRaises(frappe.ValidationError):
				api.give_private(doc.name, json.dumps(given))
		self.assertEqual(doc.reload().status, "Open")

	def test_user_declines(self):
		doc = self.ask()
		self.assertEqual(api.decline_private(doc.name), {"status": "Declined"})
		self.assertEqual(
			self.daemon.calls[-1], ("tool_result", self.session.name, "t1", {"content": private.DECLINED})
		)

	def test_a_call_that_waits_no_longer_closes_its_card(self):
		late, stopped, broke, gone = (self.ask(token) for token in ("t1", "t2", "t3", "t4"))
		late.db_set("until", late.until - timedelta(hours=2))
		for token in ("t1", "t2"):
			self.post(callback_type="tool_over", result_token=token)
		self.assertEqual([late.reload().status, stopped.reload().status], ["Expired", "Stopped"])
		self.assertEqual(broke.reload().status, "Open")
		again = self.ask("t5")
		self.post(callback_type="tool_over", result_token="t5", why="restart")
		self.assertEqual(again.reload().status, "Restarted")

		self.daemon.waiting = (
			False  # the flow server started anew: nothing waits, and nothing was handed over
		)
		self.assertEqual(api.give_private(gone.name, {"User": "a", "Password": "b"}), {"status": "Stopped"})

		run = frappe.get_doc(
			{"doctype": "Flow Run", "session": self.session.name, "status": "Running"}
		).insert()
		run.mark_failed("the flow server stopped")
		self.assertEqual(broke.reload().status, "Stopped")

	def test_only_the_chats_owner_sees_and_answers(self):
		doc = self.ask()
		other = frappe.get_doc(
			{
				"doctype": "User",
				"email": "private-other@example.com",
				"first_name": "Other",
				"roles": [{"role": "Flow User"}],
			}
		).insert()
		frappe.set_user(other.name)
		for act in (
			lambda: api.private_asks(self.session.name),
			lambda: api.give_private(doc.name, {"User": "a", "Password": "b"}),
			lambda: api.decline_private(doc.name),
			lambda: frappe.get_doc("Flow Private Ask", doc.name).check_permission("read"),
		):
			self.assertRaises(frappe.PermissionError, act)

	def test_a_triggers_chat_has_nobody_to_ask(self):
		(tool,) = self.session.server_config()["client_tools"]
		self.assertTrue(tool["private"])
		self.session.source = "Trigger"
		self.assertEqual(self.session.server_config()["client_tools"], [])
