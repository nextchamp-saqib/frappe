# Copyright (c) 2022, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json

import frappe
from frappe import _
from frappe.analytics import check_enabled, standard
from frappe.analytics import is_enabled as analytics_enabled
from frappe.model.document import Document
from frappe.modules.export_file import export_to_files
from frappe.query_builder import DocType
from frappe.utils.modules import get_modules_from_all_apps_for_user


class Dashboard(Document):
	_DOCTYPE_NAME = "Dashboard"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.analytics.doctype.dashboard_item.dashboard_item import DashboardItem
		from frappe.desk.doctype.dashboard_chart_link.dashboard_chart_link import DashboardChartLink
		from frappe.desk.doctype.number_card_link.number_card_link import NumberCardLink
		from frappe.types import DF

		cards: DF.Table[NumberCardLink]
		chart_options: DF.Code | None
		charts: DF.Table[DashboardChartLink]
		dashboard_name: DF.Data
		filters_json: DF.Code | None
		is_default: DF.Check
		is_standard: DF.Check
		items: DF.Table[DashboardItem]
		module: DF.Link | None
		time_interval: DF.Literal["", "Hour", "Day", "Week", "Month", "Quarter", "Year"]
		time_range: DF.Code | None
	# end: auto-generated types

	def onload(self):
		# A dashboard of analytics items is a screen of the Insights page, and so is one with nothing
		# on it yet, which that screen says is empty; one with only the old `charts` and `cards`
		# keeps desk's widget renderer
		# (ui/island/decisions/0011-an-app-claims-a-desk-document-with-doc-events.md).
		if analytics_enabled() and (self.get("items") or not (self.get("charts") or self.get("cards"))):
			self.set_onload("route", ["insights", "dashboards", self.name])

	def apply_fieldlevel_read_permissions(self):
		"""The form and the REST API read each filter default as the page shows it: none the user's
		User Permissions forbid (`filters_json_for_user`)."""
		super().apply_fieldlevel_read_permissions()
		if self.get("filters_json"):
			from frappe.analytics.page.insights.api import filters_json_for_user

			self.filters_json = filters_json_for_user(self.filters_json)

	def clear_cache(self):
		from frappe.desk.doctype.sidebar.sidebar import clear_computed_base_for

		# a module with no `Sidebar` has its sidebar computed from dashboards like this one
		clear_computed_base_for(self)
		return super().clear_cache()

	def on_update(self):
		if self.is_default:
			# make all other dashboards non-default
			DashBoard = DocType("Dashboard")

			frappe.qb.update(DashBoard).set(DashBoard.is_default, 0).where(DashBoard.name != self.name).run()

		if frappe.conf.developer_mode and self.is_standard:
			export_to_files(
				record_list=[["Dashboard", self.name, f"{self.module} Dashboard"]], record_module=self.module
			)

	def on_trash(self):
		standard.check_change(self)
		# a site's layer over it goes with it
		for layer in frappe.get_all("Custom Dashboard", {"dashboard": self.name}, pluck="name"):
			frappe.delete_doc("Custom Dashboard", layer, ignore_permissions=True)

	def before_rename(self, old: str, new: str, merge: bool = False) -> None:
		standard.check_change(self)

	def validate(self):
		standard.check_change(self)
		if not frappe.conf.developer_mode and self.is_standard:
			frappe.throw(_("Cannot edit Standard Dashboards"))

		if self.is_standard:
			non_standard_docs_map = {
				"Dashboard Chart": get_non_standard_charts_in_dashboard(self),
				"Number Card": get_non_standard_cards_in_dashboard(self),
			}

			if non_standard_docs_map["Dashboard Chart"] or non_standard_docs_map["Number Card"]:
				message = get_non_standard_warning_message(non_standard_docs_map)
				frappe.throw(message, title=_("Standard Not Set"), is_minimizable=True)

			standard.validate(self, {"Chart": {i.chart for i in self.get("items") or [] if i.chart}})

		self.validate_custom_options()
		self.validate_charts_once()
		self.validate_analytics_fields()
		self.validate_desk_view()
		self.validate_filters()
		self.validate_period()

	def validate_charts_once(self):
		"""A Chart is one card of a dashboard: its name keys the card, in a filter's `applies_to` and in
		a site's layer over a shipped dashboard."""
		seen = set()
		for item in self.get("items") or []:
			if item.item_type != "Chart" or not item.chart:
				continue
			if item.chart in seen:
				frappe.throw(
					_("{0} is on this dashboard twice: a Chart is one card of a dashboard").format(
						frappe.bold(item.chart)
					),
					title=_("Chart Twice"),
				)
			seen.add(item.chart)

	def validate_analytics_fields(self):
		"""While Insights is off, the items and filters it draws stay as they are: a Desk dashboard
		has none, and one Insights made saves with its own."""
		if analytics_enabled():
			return
		if _analytics_fields(self) != _analytics_fields(self.get_doc_before_save()):
			check_enabled()

	def validate_desk_view(self):
		"""One of Desk's own dashboards (its charts and number cards, no items) is drawn by Desk's
		view; one item would have Insights draw it instead, for everyone, and Insights cannot draw
		Desk's charts yet. It gains items only with its Desk charts and cards taken off."""
		if not self.get("items") or not (self.get("charts") or self.get("cards")):
			return
		before = self.get_doc_before_save()
		if before and before.get("items"):
			# Insights draws it already
			return
		frappe.throw(
			_(
				"{0} is drawn by Desk, and Insights cannot draw its charts yet: add the chart to another dashboard"
			).format(self.dashboard_name or self.name),
			title=_("Not an Insights dashboard"),
		)

	def validate_filters(self):
		"""The filters are `{"version": 1, "filters": [...]}` (`spec.parse_dashboard_filters`). A
		filter's `applies_to`, when set, is a list of chart names; a chart no longer on the dashboard
		leaves it, so removing an item in the form keeps the dashboard saveable."""
		if not self.get("filters_json"):
			return
		from frappe.analytics.spec import (
			dump_dashboard_filters,
			parse_dashboard_compare,
			parse_dashboard_filters,
		)

		title = _("Invalid Filter")
		try:
			filters = parse_dashboard_filters(json.loads(self.filters_json))
			compare = parse_dashboard_compare(self.filters_json)
		except ValueError as error:
			frappe.throw(_("Invalid json added in the filters: {0}").format(str(error)), title=title)
		before = self.get_doc_before_save()
		if before and before.get("filters_json"):
			from frappe.analytics.page.insights.api import keep_shown_defaults

			filters = keep_shown_defaults(filters, parse_dashboard_filters(json.loads(before.filters_json)))
		charts = {item.chart for item in self.get("items") or [] if item.item_type == "Chart" and item.chart}
		for f in filters:
			if f.get("applies_to") is None:
				continue
			applies_to = f["applies_to"]
			label = f.get("label") or f.get("fieldname")
			if not isinstance(applies_to, list) or not all(isinstance(c, str) for c in applies_to):
				frappe.throw(
					_("The filter {0} must name the charts it applies to").format(label), title=title
				)
			if any(c not in charts for c in applies_to):
				f["applies_to"] = [c for c in applies_to if c in charts]
		if any(f.get("match") or f.get("fields") for f in filters):
			from frappe.analytics.api import resolve_record_filters

			resolve_record_filters(filters, list(charts))
		self.filters_json = json.dumps(dump_dashboard_filters(filters, compare), indent=1, ensure_ascii=False)

	def validate_period(self):
		"""The period is the spec's time range, or "any" (`spec.parse_period`), stored as JSON."""
		if not self.get("time_range"):
			return
		from frappe.analytics.spec import dump_period, parse_period

		self.time_range = json.dumps(dump_period(parse_period(self.time_range)))

	def validate_custom_options(self):
		if self.chart_options:
			try:
				json.loads(self.chart_options)
			except ValueError as error:
				frappe.throw(_("Invalid json added in the custom options: {0}").format(str(error)))

	@frappe.whitelist(methods=["POST"])
	def add_chart(self, chart: str, width: str = "Half") -> dict:
		"""Put an analytics Chart at the end of the dashboard, unless it is there already."""
		check_enabled()
		self.check_permission("write")
		frappe.read_doc("Chart", chart)
		if any(i.item_type == "Chart" and i.chart == chart for i in self.get("items") or []):
			return {"added": False}
		self.append("items", {"item_type": "Chart", "chart": chart, "width": width or "Half"})
		# it joins every filter, as a card added in Edit does: one that names its charts names it too
		if self.get("filters_json"):
			from frappe.analytics.spec import (
				dump_dashboard_filters,
				parse_dashboard_compare,
				parse_dashboard_filters,
			)

			filters = parse_dashboard_filters(self.filters_json)
			for f in filters:
				if isinstance(f.get("applies_to"), list):
					f["applies_to"].append(chart)
			compare = parse_dashboard_compare(self.filters_json)
			self.filters_json = json.dumps(
				dump_dashboard_filters(filters, compare), indent=1, ensure_ascii=False
			)
		self.save()
		return {"added": True}


def _analytics_fields(doc: Dashboard | None) -> tuple[list, str | None]:
	if not doc:
		return [], None
	fields = [df.fieldname for df in frappe.get_meta("Dashboard Item").fields]
	# an empty value reads the same however a form sends it back
	items = [[item.get(f) or None for f in fields] for item in doc.get("items") or []]
	try:
		filters = json.loads(doc.get("filters_json") or "null")
	except ValueError:
		filters = doc.get("filters_json")
	return items, filters or None


def get_permission_query_conditions(user):
	if not user:
		user = frappe.session.user

	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return

	module_not_set = " ifnull(`tabDashboard`.`module`, '') = '' "
	allowed_modules = [
		frappe.db.escape(module.get("module_name")) for module in get_modules_from_all_apps_for_user()
	]
	if not allowed_modules:
		return module_not_set

	return f" (`tabDashboard`.`module` in ({','.join(allowed_modules)}) or {module_not_set}) "


@frappe.whitelist()
def get_permitted_charts(dashboard_name: str):
	permitted_charts = []
	dashboard = frappe.get_doc("Dashboard", dashboard_name)
	for chart in dashboard.charts:
		try:
			if frappe.has_permission("Dashboard Chart", doc=chart.chart):
				chart_dict = frappe._dict()
				chart_dict.update(chart.as_dict())

				if dashboard.get("chart_options"):
					chart_dict.custom_options = dashboard.get("chart_options")
				permitted_charts.append(chart_dict)
		except frappe.DoesNotExistError:
			frappe.clear_last_message()
			frappe.log_error(f"Dashboard Chart '{chart.chart}' not found or its source DocType is missing")

	return permitted_charts


@frappe.whitelist()
def get_permitted_cards(dashboard_name: str):
	permitted_cards = []
	dashboard = frappe.get_doc("Dashboard", dashboard_name)
	for card in dashboard.cards:
		try:
			if frappe.has_permission("Number Card", doc=card.card):
				permitted_cards.append(card)
		except frappe.DoesNotExistError:
			frappe.clear_last_message()
			frappe.log_error(f"Number Card '{card.card}' not found or its source DocType is missing")

	return permitted_cards


def get_non_standard_charts_in_dashboard(dashboard):
	non_standard_charts = [doc.name for doc in frappe.get_list("Dashboard Chart", {"is_standard": 0})]
	return [chart_link.chart for chart_link in dashboard.charts if chart_link.chart in non_standard_charts]


def get_non_standard_cards_in_dashboard(dashboard):
	non_standard_cards = [doc.name for doc in frappe.get_list("Number Card", {"is_standard": 0})]
	return [card_link.card for card_link in dashboard.cards if card_link.card in non_standard_cards]


def get_non_standard_warning_message(non_standard_docs_map):
	message = _("""Please set the following documents in this Dashboard as standard first.""")

	def get_html(docs, doctype):
		html = f"<p>{frappe.bold(doctype)}</p>"
		for doc in docs:
			html += f'<div><a href="/desk/Form/{doctype}/{doc}">{doc}</a></div>'
		html += "<br>"
		return html

	html = message + "<br>"

	for doctype in non_standard_docs_map:
		if non_standard_docs_map[doctype]:
			html += get_html(non_standard_docs_map[doctype], doctype)

	return html
