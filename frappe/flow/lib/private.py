# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

"""What only the user has (a password, a key, a one-time code), asked for on a card and handed to the
agent's commands without passing through the chat.

The `ask_private` tool writes a Flow Private Ask and leaves its call waiting, so the turn goes on and with
it every command the agent started. The user's answer goes through this site to the flow server in memory
only. The call returns turn-scoped handles for a command helper. An app draws the card itself from the record (`doc_events`) and answers it with
`give` and `decline`."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import frappe
from frappe import _
from frappe.flow.daemon.client import DaemonClient, DaemonError
from frappe.flow.lib.tool import Pending
from frappe.utils import add_to_date, get_datetime, now_datetime

if TYPE_CHECKING:
	from frappe.flow.doctype.flow_private_ask.flow_private_ask import FlowPrivateAsk
	from frappe.flow.lib.tool import ToolContext

WAIT = 60 * 60  # seconds
MOST_INPUTS = 8
VALUE_LIMIT = 20000

GIVEN = "Private handles for this turn. Never print or save the values."
DESCRIPTION = """Gets private inputs on a card. Give title, reason and 1 to 8 inputs with label and secret (false means visible). The call waits up to an hour. Each handle H works throughout this turn.
python3 -I "$FLOW_PRIVATE_HELPER" --stdin H -- wc -c
python3 -I "$FLOW_PRIVATE_HELPER" --env PW=H -- sh -c 'curl -u "me:$PW" https://example.org/'
In the background: `python3 -I "$FLOW_PRIVATE_HELPER" --wait login -- sh -c 'echo Code?; read code'`. At each prompt: `python3 -I "$FLOW_PRIVATE_HELPER" --send login H`.
--send adds a newline. For a file use --file KEY=H (path in $KEY). Last resort: --arg CODE=H -- command @CODE@ exposes the argument to local processes.
The browser tool cannot type a value unseen. Give link and link_label for the user to open and ask for the whole final address as a secret, or run browser automation with --env."""
DECLINED = "The user declined to give it. Do not ask again for the same; go on without it, or say what cannot be done."
EXPIRED = (
	"The user did not answer within an hour, so the card is closed. End what waits for the value, and say in "
	"your answer what you still need; ask again when they are back."
)
WROTE = (
	"The user wrote a message instead of filling in the card, which is closed now. Read the message, which "
	"comes next, and ask again if you still need the value."
)


RESTARTED = (
	"The flow server has to restart, which ends every command that waits, so the card is closed unanswered. Stop "
	"what waits for the value and end your turn now, saying what you still need. Do not ask again in this turn: "
	"ask again when the user next writes."
)


def ask(
	title: str,
	reason: str,
	inputs: list[dict[str, Any]],
	link: str,
	link_label: str,
	ctx: ToolContext,
) -> Pending:
	if not ctx.result_token or ctx.user == "Guest":
		frappe.throw(_("Nobody can answer a private card here."))
	title, reason = " ".join(title.split()), " ".join(reason.split())
	if not 0 < len(title) <= 80 or not 0 < len(reason) <= 300:
		frappe.throw(_("Give a title of up to 80 characters and a reason of up to 300."))
	link, link_label = link.strip(), " ".join(link_label.split())
	if link and not (re.match(r"https?://[^\s/]", link) and _host(link)):
		frappe.throw(_("The link must be a web address, without a user name in it."))
	frappe.get_doc(
		{
			"doctype": "Flow Private Ask",
			"session": ctx.session_id,
			"title": title,
			"reason": reason,
			"inputs": json.dumps(_checked(inputs)),
			"link": link,
			"link_label": link_label[:40],
			"until": add_to_date(now_datetime(), seconds=WAIT),
			"token": ctx.result_token,
		}
	).insert(ignore_permissions=True)
	return Pending(timeout=WAIT, on_timeout=EXPIRED, on_message=WROTE, on_restart=RESTARTED)


def _host(link: str) -> str | None:
	"""The site a link opens; none for one that names a user before it, which reads as another site."""
	try:
		address = urlsplit(link)
	except ValueError:
		return None
	return None if "@" in address.netloc or "\\" in link else address.netloc


def _checked(inputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
	if not 0 < len(inputs) <= MOST_INPUTS:
		frappe.throw(_("Ask for 1 to {0} values.").format(MOST_INPUTS))
	out = []
	for one in inputs:
		if unknown := set(one) - {"label", "secret"}:
			frappe.throw(_("An input has a label and secret, not {0}.").format(", ".join(sorted(unknown))))
		label = " ".join(str(one.get("label") or "").split())
		if not 0 < len(label) <= 60 or label in [row["label"] for row in out]:
			frappe.throw(_("Give each input a label of its own, of up to 60 characters."))
		out.append({"label": label, "secret": one.get("secret") is not False})
	return out


def give(name: str, secrets: dict[str, str]) -> str:
	"""Hand the values, by their inputs' labels, to the call that waits. Returns the ask's status: `Given`, or
	`Stopped` when nothing waits any more."""
	doc = _open(name)
	inputs = json.loads(doc.inputs)
	labels = [one["label"] for one in inputs]
	shown = [one["label"] for one in inputs if not one["secret"]]
	secrets = {label: secrets.get(label) for label in labels}
	if not all(isinstance(value, str) and value.strip() for value in secrets.values()):
		frappe.throw(_("Fill in every box."), title=_("Not Sent"))
	if any(len(value) > VALUE_LIMIT for value in secrets.values()):
		frappe.throw(_("That is too long."), title=_("Not Sent"))
	return _answer(doc, "Given", {"content": GIVEN, "secrets": secrets, "shown": shown})


def decline(name: str) -> str:
	return _answer(_open(name), "Declined", {"content": DECLINED})


def _open(name: str) -> FlowPrivateAsk:
	doc = frappe.get_doc("Flow Private Ask", name, for_update=True)
	frappe.has_permission("Flow Session", "write", frappe.get_doc("Flow Session", doc.session), throw=True)
	if doc.status != "Open":
		frappe.throw(_("This card is closed already."), title=_("Not Sent"))
	return doc


def _answer(doc: FlowPrivateAsk, status: str, result: dict[str, Any]) -> str:
	unreached = False
	try:
		with DaemonClient.for_site() as daemon:
			delivered = daemon.tool_result(doc.session, doc.token, result).get("delivered")
	except DaemonError:
		unreached = True
	if unreached:  # out of the `except`, whose frames hold the values
		frappe.throw(_("The flow server cannot be reached. Try again in a moment."), title=_("Not Sent"))
	return close(doc, status if delivered else "Stopped")


def close(doc: FlowPrivateAsk, status: str) -> str:
	doc.status = status
	doc.save(ignore_permissions=True)
	return status


def over(session: str, token: str, why: str | None = None) -> None:
	"""The call waits no longer, and not because its card was answered."""
	for name in frappe.get_all(
		"Flow Private Ask", {"session": session, "token": token, "status": "Open"}, pluck="name"
	):
		doc = frappe.get_doc("Flow Private Ask", name, for_update=True)
		if doc.status == "Open":
			if why == "restart":
				close(doc, "Restarted")
				continue
			close(doc, "Expired" if get_datetime(doc.until) <= now_datetime() else "Stopped")


def run_over(session: str) -> None:
	"""The run ended, or broke off with the flow server: no call of it waits."""
	if frappe.db.exists("Flow Run", {"session": session, "status": "Running"}):
		return  # an end heard of late: what is asked now is the next run's
	for name in frappe.get_all("Flow Private Ask", {"session": session, "status": "Open"}, pluck="name"):
		close(frappe.get_doc("Flow Private Ask", name), "Stopped")


def of_session(session: str) -> list[dict[str, Any]]:
	"""The open cards of a chat, as a page draws them."""
	rows = frappe.get_all(
		"Flow Private Ask", {"session": session, "status": "Open"}, order_by="creation asc", pluck="name"
	)
	return [drawn(frappe.get_doc("Flow Private Ask", name)) for name in rows]


def drawn(doc: FlowPrivateAsk) -> dict[str, Any]:
	return {
		"name": doc.name,
		"title": doc.title,
		"reason": doc.reason,
		"inputs": json.loads(doc.inputs),
		"link": doc.link or None,
		"host": _host(doc.link) if doc.link else None,
		"link_label": doc.link_label or None,
		"until": get_datetime(doc.until).isoformat(),
		"status": doc.status,
	}
