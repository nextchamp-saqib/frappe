# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json

import frappe
from frappe import _
from frappe.analytics import engine
from frappe.analytics.spec import dumps, parse, rename_metric, saved_metrics
from frappe.model.document import Document


class Chart(Document):
	def validate(self):
		self.chart_name = (self.chart_name or "").strip()
		if not self.spec:
			frappe.throw(_("A chart needs a spec"), title=_("Invalid Chart"))
		spec = parse(self.spec)
		# the Metric's own name, as typed: a name in another case finds it in MariaDB but not in
		# `where_used`, the delete guard or a rename
		for name in saved_metrics(spec):
			real = frappe.db.get_value("Metric", name, "name")
			if real and real != name:
				spec = rename_metric(spec, name, real)
		# a rename of a Metric rewrites charts the renamer may not read: their shape is checked, not their sources
		if not self.flags.renaming_metric:
			engine.check(spec)
		# stored in one canonical form, so a change shows as a change in the chart's history
		self.spec = dumps(spec)
		if self.options:
			try:
				options = json.loads(self.options)
			except ValueError as e:
				frappe.throw(_("Options must be valid JSON: {0}").format(str(e)), title=_("Invalid Chart"))
			if not isinstance(options, dict):
				frappe.throw(_("Options must be a JSON object"), title=_("Invalid Chart"))
			# Explore reopens a chart from the steps it saved with it; a spec changed without them
			# (in the form, through the API) would reopen as it was
			if (
				options.get("explore")
				and self.has_value_changed("spec")
				and not self.has_value_changed("options")
			):
				del options["explore"]
				self.options = json.dumps(options)
