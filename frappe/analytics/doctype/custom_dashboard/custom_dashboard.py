# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A site's cards on a Dashboard an app ships: the layer, the merge and the save.

The shipped Dashboard is never written outside developer mode. Its site's `Custom Dashboard` holds
only what the site changed, each card keyed by its Chart's name, as a dashboard filter's
`applies_to` names it: a card added, a shipped card hidden, moved (`insert_after`, Customize Form's
word, or `at_start`) or resized; a filter's default; the default period. `merged` draws the app's
Dashboard with the layer on top, on every read, so the Insights page, `get_chart_data` and the public
functions see one dashboard, and the app's later changes reach every card the site did not touch.
"""

import json

import frappe
from frappe import _
from frappe.analytics import standard
from frappe.model.document import Document

# the layer's word for "each card's own" over a period, an interval or a comparison the app set
OWN = "own"
WIDTHS = ("Full", "Half", "Third", "Quarter")


class CustomDashboard(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.analytics.doctype.custom_dashboard_item.custom_dashboard_item import (
			CustomDashboardItem,
		)
		from frappe.types import DF

		compare: DF.Literal["", "year", "previous", "own"]
		dashboard: DF.Link
		filter_defaults: DF.JSON | None
		items: DF.Table[CustomDashboardItem]
		time_interval: DF.Literal["", "Hour", "Day", "Week", "Month", "Quarter", "Year", "Own"]
		time_range: DF.Code | None
	# end: auto-generated types

	def validate(self):
		if not frappe.db.exists("Dashboard", self.dashboard) or not is_shipped(
			frappe.get_doc("Dashboard", self.dashboard)
		):
			frappe.throw(
				_("Only a Dashboard an app ships is customized: change {0} itself").format(
					frappe.bold(self.dashboard)
				),
				title=_("Not Customized"),
			)
		self.validate_items()
		self.validate_defaults()

	def validate_items(self):
		seen = set()
		for row in self.items:
			if row.item_type == "Chart":
				row.text = None
				if row.chart in seen:
					frappe.throw(
						_("{0} is on this dashboard twice: a Chart is one card of a dashboard").format(
							frappe.bold(row.chart)
						),
						title=_("Not Customized"),
					)
				seen.add(row.chart)
				if row.added and not frappe.has_permission("Chart", "read", row.chart):
					frappe.throw(
						_("You cannot read the Chart {0}").format(frappe.bold(row.chart)),
						frappe.PermissionError,
					)
			else:
				row.chart = None
			if row.added:
				row.hidden = 0
			if row.at_start:
				row.insert_after = None

	def validate_defaults(self):
		from frappe.analytics.spec import dump_period, parse_period

		defaults = _loads(self.filter_defaults)
		if defaults is not None and not isinstance(defaults, dict):
			frappe.throw(_("A filter's default is kept by its fieldname"), title=_("Not Customized"))
		before = self.get_doc_before_save()
		if defaults and before and (stored := _loads(before.filter_defaults)):
			# one left as the person read it keeps the stored one (`apply_fieldlevel_read_permissions`)
			shown = self.defaults_for_user(stored)
			for k in defaults:
				if k in stored and _plain(defaults[k]) == _plain(shown.get(k)):
					defaults[k] = stored[k]
		self.filter_defaults = json.dumps(defaults, ensure_ascii=False) if defaults else None
		if self.time_range and self.time_range != OWN:
			self.time_range = json.dumps(dump_period(parse_period(self.time_range)))

	def apply_fieldlevel_read_permissions(self):
		"""The form and the REST API read each default as the page shows it: none the user's User
		Permissions forbid (`filter_defaults_for_user`)."""
		super().apply_fieldlevel_read_permissions()
		defaults = _loads(self.filter_defaults)
		if isinstance(defaults, dict) and defaults:
			self.filter_defaults = json.dumps(self.defaults_for_user(defaults), ensure_ascii=False)

	def defaults_for_user(self, defaults: dict) -> dict:
		from frappe.analytics.page.insights.api import filter_defaults_for_user
		from frappe.analytics.spec import parse_dashboard_filters

		filters_json = frappe.db.get_value("Dashboard", self.dashboard, "filters_json")
		try:
			filters = parse_dashboard_filters(filters_json)
		except frappe.ValidationError:
			frappe.clear_last_message()
			return defaults
		return filter_defaults_for_user(defaults, filters)


def is_shipped(doc) -> bool:
	"""Whether `doc` is a Dashboard an app ships and the Insights page draws: the one a site layers.
	One Desk draws (its own charts and cards) keeps Desk's rule, and has no layer."""
	return bool(doc.get("is_standard")) and not standard.desk_draws(doc)


def layer_of(dashboard: str) -> CustomDashboard | None:
	"""The site's layer over the shipped `dashboard`, or None."""
	name = frappe.db.get_value("Custom Dashboard", {"dashboard": dashboard})
	return frappe.get_doc("Custom Dashboard", name) if name else None


def may_customize(doc) -> bool:
	"""Whether the user may change the site's layer over `doc`: a Dashboard Manager or System Manager,
	on a Dashboard an app ships. In developer mode the app's own Dashboard is edited, its file
	written, until the site has a layer, which would otherwise be written into the app's file."""
	if not is_shipped(doc) or not frappe.has_permission("Custom Dashboard", "create"):
		return False
	return not frappe.conf.developer_mode or bool(doc.flags.layer or layer_of(doc.name))


def compare_of(dashboard: str, filters_json: str | None) -> str | None:
	"""What `dashboard`'s Number cards compare with, as `merged` reads it, from its `filters_json` and
	one query: the site's comparison over the app's. A layer is only ever over a shipped Dashboard."""
	from frappe.analytics.spec import parse_dashboard_compare

	site = frappe.db.get_value("Custom Dashboard", {"dashboard": dashboard}, "compare")
	if site:
		return None if site == OWN else site
	return parse_dashboard_compare(filters_json)


def merged(doc):
	"""`doc`, a Dashboard as read, with its site's layer on top; `doc` itself when it has none. The
	result is a new document, never saved: the app's cards in the app's order, the hidden ones out,
	each moved or added one after its `insert_after`, the site's widths; the app's filters with the
	site's defaults, an added card in every filter that names its cards; the site's period.
	`flags.layer` is the layer, `flags.shipped` the app's own cards."""
	if not is_shipped(doc):
		return doc
	layer = layer_of(doc.name)
	if not layer:
		return doc
	shipped = [_card(item) for item in doc.get("items") or []]
	out = frappe.get_doc(doc.as_dict())
	cards = merge_cards(shipped, layer.items)
	out.set("items", [{k: v for k, v in c.items() if k not in ("added", "customized")} for c in cards])
	for row, card in zip(out.items, cards, strict=True):
		row.flags.added = card.get("added", False)
		row.flags.customized = card.get("customized", False)
	added = [c["chart"] for c in cards if c.get("added") and c.get("chart")]
	out.filters_json = merge_filters(doc.get("filters_json"), layer, added)
	if layer.time_range:
		out.time_range = None if layer.time_range == OWN else layer.time_range
	if layer.time_interval:
		out.time_interval = None if layer.time_interval == "Own" else layer.time_interval
	out.flags.layer = layer
	out.flags.shipped = shipped
	return out


def read(name: str):
	"""The Dashboard `name` as the user reads it, with its site's layer (`merged`); its filters as
	stored, as the page applies the user's defaults to them itself (`_filters_for_user`), once."""
	doc = frappe.get_doc("Dashboard", name)
	doc.check_permission("read")
	stored = doc.get("filters_json")
	doc.apply_fieldlevel_read_permissions()
	doc.filters_json = stored
	return merged(doc)


def _card(item) -> dict:
	return {
		"name": item.get("name"),
		"item_type": item.get("item_type") or "Chart",
		"chart": item.get("chart") if (item.get("item_type") or "Chart") == "Chart" else None,
		"text": item.get("text") if item.get("item_type") == "Text" else None,
		"width": item.get("width") or "Half",
	}


def _keys(cards) -> list[tuple]:
	"""Each card's key: a Chart card by its Chart, a Text card by its text and which of that text it
	is, so two cards of one text are two keys."""
	seen = {}
	keys = []
	for c in cards:
		if (c.get("item_type") or "Chart") == "Chart":
			keys.append(("Chart", c.get("chart")))
			continue
		n = seen.get(c.get("text") or "", 0)
		seen[c.get("text") or ""] = n + 1
		keys.append(("Text", c.get("text") or "", n))
	return keys


def merge_cards(shipped: list[dict], rows) -> list[dict]:
	"""The app's cards (`shipped`, in its order) with the layer's `rows` on top. A moved card whose
	`insert_after` the app removed stays where the app puts it; an added one goes at the end. Cards
	put after one card follow each other in the order the rows are stored, so a run of cards keeps
	its order."""
	rows = list(rows)
	shipped_rows = [r for r in rows if not r.get("added")]
	by_key = dict(zip(_keys(shipped_rows), shipped_rows, strict=True))
	cards = []
	for key, card in zip(_keys(shipped), shipped, strict=True):
		row = by_key.get(key)
		if row and row.get("hidden"):
			continue
		card = {**card, "_key": key}
		if row:
			card["customized"] = True
			if row.get("width") in WIDTHS:
				card["width"] = row.get("width")
		cards.append(card)

	# a Text card the site added is the site's even when the app ships one of the same text
	added_keys = [("Added", *k) if k[0] == "Text" else k for k in _keys(r for r in rows if r.get("added"))]
	added_rows = iter(zip(added_keys, (r for r in rows if r.get("added")), strict=True))
	shipped_iter = iter(zip(_keys(shipped_rows), shipped_rows, strict=True))
	last_after = {}
	for row in rows:
		key, row = next(added_rows) if row.get("added") else next(shipped_iter)
		if row.get("hidden") or not (row.get("added") or row.get("at_start") or row.get("insert_after")):
			continue
		at = [c["_key"] for c in cards]
		if row.get("added"):
			if key in at:
				# a Chart the app now ships too: the app's card
				continue
			card = {
				"name": row.get("name"),
				"item_type": row.get("item_type") or "Chart",
				"chart": row.get("chart") if (row.get("item_type") or "Chart") == "Chart" else None,
				"text": row.get("text") if row.get("item_type") == "Text" else None,
				"width": row.get("width") if row.get("width") in WIDTHS else "Half",
				"added": True,
				"customized": True,
				"_key": key,
			}
		elif key in at:
			card = cards[at.index(key)]
		else:
			# the app removed it
			continue
		anchor = START if row.get("at_start") else ("Chart", row.get("insert_after"))
		if anchor is not START and anchor not in at:
			if row.get("added"):
				cards.append(card)
			continue
		if card in cards:
			cards.remove(card)
		at = [c["_key"] for c in cards]
		follows = last_after.get(anchor, anchor)
		pos = at.index(follows) + 1 if follows in at else (0 if anchor is START else at.index(anchor) + 1)
		cards.insert(pos, card)
		last_after[anchor] = key
	for c in cards:
		c.pop("_key", None)
	return cards


START = ("start",)


def rows_for(shipped: list[dict], cards: list[dict]) -> list[dict]:
	"""The layer rows that draw `cards` over the app's `shipped`: the fewest moves (the cards outside
	the longest run kept in the app's order), each anchored after the Chart card before it. When
	those rows would not draw `cards` exactly (a Text card in between), every card is anchored."""
	keys = _keys(cards)
	shipped_keys = _keys(shipped)
	charts = [k for k in keys if k[0] == "Chart"]
	if len(charts) != len(set(charts)):
		twice = next(k[1] for k in charts if charts.count(k) > 1)
		frappe.throw(
			_("{0} is on this dashboard twice: a Chart is one card of a dashboard").format(
				frappe.bold(twice)
			),
			title=_("Not Customized"),
		)
	app = dict(zip(shipped_keys, shipped, strict=True))
	present = [k for k in keys if k in app]
	kept = set(_longest_run([k for k in shipped_keys if k in set(present)], present))
	rows = _rows(shipped_keys, app, keys, cards, moved=set(present) - kept)
	if [_view(c) for c in merge_cards(shipped, rows)] != [_view(c) for c in cards]:
		rows = _rows(shipped_keys, app, keys, cards, moved=set(present))
	return rows


def _view(card: dict) -> tuple:
	return (card.get("item_type") or "Chart", card.get("chart"), card.get("text"), card.get("width"))


def _rows(shipped_keys, app, keys, cards, moved) -> list[dict]:
	rows = [_row(key, app[key], hidden=1) for key in shipped_keys if key not in set(keys)]
	anchor = None
	for key, card in zip(keys, cards, strict=True):
		width = card.get("width") if card.get("width") in WIDTHS else "Half"
		place = {"at_start": 1} if anchor is None else {"insert_after": anchor}
		if key not in app:
			rows.append({**_row(key, card, added=1, width=width), **place})
		elif key in moved:
			rows.append({**_row(key, card, width=width if width != app[key]["width"] else None), **place})
		elif width != app[key]["width"]:
			rows.append(_row(key, card, width=width))
		if key[0] == "Chart":
			anchor = key[1]
	return rows


def _row(key, card, **values) -> dict:
	return {
		"item_type": key[0],
		"chart": key[1] if key[0] == "Chart" else None,
		"text": card.get("text") if key[0] == "Text" else None,
		**{k: v for k, v in values.items() if v is not None},
	}


def _longest_run(a: list, b: list) -> list:
	"""The longest list of keys in both `a` and `b` in the same order."""
	n, m = len(a), len(b)
	best = [[0] * (m + 1) for _ in range(n + 1)]
	for i in range(n - 1, -1, -1):
		for j in range(m - 1, -1, -1):
			best[i][j] = best[i + 1][j + 1] + 1 if a[i] == b[j] else max(best[i + 1][j], best[i][j + 1])
	out, i, j = [], 0, 0
	while i < n and j < m:
		if a[i] == b[j]:
			out.append(a[i])
			i, j = i + 1, j + 1
		elif best[i + 1][j] >= best[i][j + 1]:
			i += 1
		else:
			j += 1
	return out


def merge_filters(filters_json, layer, added: list[str]) -> str | None:
	"""The app's filters with the site's defaults and comparison; each card the site added joins
	every filter that names its cards, as `Dashboard.add_chart` does. A default for a filter the app
	removed is dropped."""
	from frappe.analytics.spec import dump_dashboard_filters, parse_dashboard_compare, parse_dashboard_filters

	defaults = _loads(layer.filter_defaults) or {}
	if not filters_json and not layer.compare:
		return filters_json
	filters = parse_dashboard_filters(filters_json)
	compare = parse_dashboard_compare(filters_json)
	for f in filters:
		if f.get("fieldname") in defaults:
			value = defaults[f["fieldname"]]
			if value in (None, "", []):
				f.pop("default", None)
			else:
				f["default"] = value
		if isinstance(f.get("applies_to"), list):
			f["applies_to"] += [c for c in added if c not in f["applies_to"]]
	if layer.compare:
		compare = None if layer.compare == OWN else layer.compare
	return json.dumps(dump_dashboard_filters(filters, compare), indent=1, ensure_ascii=False)


def defaults_kept_and_shown(doc, layer) -> tuple[dict, dict]:
	"""Each filter's default as kept now (the app's, or the site's over it), and as the person was
	shown it (`get_dashboard`: one their User Permissions forbid becomes one they may use)."""
	from frappe.analytics.api import clean_filters
	from frappe.analytics.page.insights.api import _defaults_for_user
	from frappe.analytics.spec import parse_dashboard_filters

	filters = parse_dashboard_filters(
		merge_filters(doc.get("filters_json"), layer, []) if layer else doc.get("filters_json")
	)
	kept = {f.get("fieldname"): f.get("default") for f in filters}
	shown = {f.get("fieldname"): f.get("default") for f in _defaults_for_user(clean_filters(filters))}
	return kept, shown


def save(dashboard: str, values: dict, modified: str | None = None) -> CustomDashboard | None:
	"""Keep the editor's dashboard (`values`: `items`, `filters_json`, and `time_range` and
	`time_interval` when the person changed them) as the site's layer over the shipped `dashboard`:
	only what differs from the app's. A layer changed since `modified` (None: there was none) is not
	overwritten. A layer that holds nothing is deleted: the dashboard is the app's again. Returns the
	layer, or None."""
	from frappe.analytics.spec import (
		dump_period,
		parse_dashboard_compare,
		parse_dashboard_filters,
		parse_period,
	)

	frappe.has_permission("Custom Dashboard", "write", throw=True)
	doc = frappe.get_doc("Dashboard", dashboard)
	doc.check_permission("read")
	layer = layer_of(dashboard)
	if (str(layer.modified) if layer else None) != (modified or None):
		frappe.throw(
			_("This dashboard has been customized after you opened it"),
			frappe.TimestampMismatchError,
			title=_("Not Saved"),
		)
	if not is_shipped(doc):
		frappe.throw(
			_("Only a Dashboard an app ships is customized: change {0} itself").format(
				frappe.bold(dashboard)
			),
			title=_("Not Customized"),
		)
	layer = layer or frappe.new_doc("Custom Dashboard", dashboard=dashboard)

	shipped = [_card(i) for i in doc.get("items") or []]
	cards = [_card(i) for i in values.get("items") or [] if isinstance(i, dict)]
	layer.set("items", rows_for(shipped, cards))

	app_filters = parse_dashboard_filters(doc.get("filters_json"))
	sent_json = values.get("filters_json") if "filters_json" in values else doc.get("filters_json")
	sent = {f.get("fieldname"): f for f in parse_dashboard_filters(sent_json)}
	if sorted(sent) != sorted(f.get("fieldname") for f in app_filters):
		frappe.throw(
			_("A customization keeps the app's filters: duplicate the dashboard to add or remove one"),
			title=_("Not Customized"),
		)
	kept, shown = defaults_kept_and_shown(doc, layer)
	defaults = {}
	for f in app_filters:
		value = sent[f["fieldname"]].get("default")
		# a default the person left as they were shown it keeps the stored one: one their User
		# Permissions forbid was shown as one they may use, and is not theirs to drop (ticket 199)
		if _plain(value) == _plain(shown.get(f["fieldname"])):
			value = kept.get(f["fieldname"])
		if _plain(value) != _plain(f.get("default")):
			defaults[f["fieldname"]] = None if value in (None, "", []) else value
	layer.filter_defaults = json.dumps(defaults, ensure_ascii=False) if defaults else None

	app_compare, sent_compare = (
		parse_dashboard_compare(doc.get("filters_json")),
		parse_dashboard_compare(sent_json),
	)
	layer.compare = "" if sent_compare == app_compare else (sent_compare or OWN)

	if "time_range" in values:
		app_period = dump_period(parse_period(doc.get("time_range")))
		period = dump_period(parse_period(values.get("time_range") or None))
		layer.time_range = None if period == app_period else (json.dumps(period) if period else OWN)
	if "time_interval" in values:
		interval = values.get("time_interval") or ""
		layer.time_interval = "" if interval == (doc.get("time_interval") or "") else (interval or "Own")

	if not (layer.items or layer.filter_defaults or layer.compare or layer.time_range or layer.time_interval):
		if not layer.is_new():
			layer.delete()
		return None
	layer.save()
	return layer


def reset(dashboard: str) -> None:
	"""Delete the site's layer over `dashboard`: it is the app's again."""
	if layer := layer_of(dashboard):
		layer.delete()


def _plain(value):
	return json.dumps(None if value in (None, "", []) else value, sort_keys=True)


def _loads(value):
	if not value:
		return None
	if isinstance(value, str):
		try:
			return json.loads(value)
		except ValueError:
			frappe.throw(_("Invalid JSON in the filter defaults"), title=_("Not Customized"))
	return value


def merged_rows(rows: list, dashboards=None, charts=None) -> list:
	"""Dashboard Item rows (`parent`, `item_type`, `chart`) as the merge draws them, for what counts
	cards: a shipped dashboard's hidden cards out, its site's added cards in. The rows are those of
	`dashboards`, or of every dashboard holding one of `charts`."""
	filters = {"parenttype": "Custom Dashboard", "item_type": "Chart"}
	if charts is not None:
		filters["chart"] = ["in", list(charts) or [""]]
	layers = dict(
		frappe.get_all(
			"Custom Dashboard",
			filters={"dashboard": ["in", list(dashboards) or [""]]} if dashboards is not None else None,
			fields=["name", "dashboard"],
			as_list=True,
		)
	)
	if not layers:
		return rows
	filters["parent"] = ["in", list(layers)]
	shipped = set(
		frappe.get_all("Dashboard", {"name": ["in", list(layers.values())], "is_standard": 1}, pluck="name")
	)
	hidden, added = set(), []
	for r in frappe.get_all(
		filters=filters, doctype="Custom Dashboard Item", fields=["parent", "chart", "added", "hidden"]
	):
		dashboard = layers[r.parent]
		if dashboard not in shipped:
			continue
		if r.hidden:
			hidden.add((dashboard, r.chart))
		elif r.added:
			added.append(frappe._dict(parent=dashboard, item_type="Chart", chart=r.chart))
	out = [r for r in rows if (r.get("parent"), r.get("chart")) not in hidden]
	there = {(r.get("parent"), r.get("chart")) for r in out}
	return out + [r for r in added if (r.parent, r.chart) not in there]
