# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

from __future__ import annotations

import frappe
from frappe.model.document import Document

ASK_EVENT = "flow:private_ask"


class FlowPrivateAsk(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		inputs: DF.JSON
		link: DF.SmallText | None
		link_label: DF.Data | None
		reason: DF.SmallText
		session: DF.Link
		status: DF.Literal["Open", "Given", "Declined", "Expired", "Stopped", "Restarted"]
		title: DF.Data
		token: DF.Data | None
		until: DF.Datetime
	# end: auto-generated types

	def on_update(self) -> None:
		frappe.publish_realtime(
			ASK_EVENT,
			{"session": self.session, "ask": self.name, "status": self.status},
			user=self.owner,
			after_commit=True,
		)
