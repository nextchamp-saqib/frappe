# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The public result: what `frappe.analytics.run`, `run_metric`, `run_chart` and the whitelisted
`frappe.analytics.api.query` and `get_chart_data` return, made from the engine's result by one
function (`public`). The Insights page reads the engine's fuller result through its own methods,
which may change with any release.

Promised in beta, version 1: the keys below keep their meaning; a key may be added, never changed
or dropped. A change of meaning is a new `version`, announced one Frappe major release before.

- `version`: 1.
- `columns`: one per value in a row, in order. Each has `name`, `label`, `kind` (`time`, `group`,
  `metric`, or `column`: a List's or a Dataset's own column, or the one that says each row's
  currency), `fieldtype` in DocField words (Date, Datetime, Data, Link, Select, Check, Int, Float,
  Currency, Percent) and, where they apply: `options` (a Link's DocType), `titles` (of a Link to a
  Dataset with a title column, each key's title), `interval` and, for an
  hour, `time_zone` (of a time column), `currency` (the one ISO code of every value) or
  `currency_column` (the column of the same row that holds each value's code), `precision`
  (decimals to show; values are not rounded), `aggregate` (of a metric: `sum`, `count`, `min`,
  `max`, or None when its values do not add up), `metric` (the saved Metric's name), `show_as`,
  `over_time` (`to_date`: a balance, each value every row up to its period's end, or to the range's
  end or today with no period; `snapshot`: a level, each value its period's last `grain` with
  rows, and `at`, that grain for each period, `{period: grain}`, or with no period the one grain),
  `offset` (`previous` or `year`: each value is of the period that far
  before, shown at its own), `compare` (`year`: a change against the same period a year before,
  not the period before), `against_days` (a change whose last period is still running: that
  period, and the days it is set against, `{period, interval, against, from, to}`: the same days of
  the period before, or a year or N periods before). A Currency column always has `currency` or `currency_column`; an amount
  whose currency is not known is a Float. A Percent is 0 to 100.
- `rows`: lists in column order, or dicts by column name with `as_dict`. Over REST a date is an ISO
  string; in Python a `date` or a `datetime`.
- When they apply: `totals` (when asked: `{column: value}`, or `{column: [{"currency", "value"}]}`
  for amounts kept apart by currency), `covers` (`{from, to, end, interval}`: the days the numbers
  read), `partial` (the periods the range cuts), `other` (the label of the row that holds the rest
  past a limit), `limited_by` (what the reader's permissions narrow: `{doctype, values, count}`,
  `{doctype, rule: True}`, or `{dataset, column, doctype, values, count}`), `left_out` (rows read
  and not counted, with why), `skipped_filters` (filters given that did not apply to a source, with
  why), `in_each_currency` (the filters and groups that compare each row's amount in its own
  currency), `total` (of a List: its rows in all, past the page), `compare` (a Number card's change
  against a year before: `{against, period, from, to, values}`, each value by its column's name,
  None where a year before had no rows), `dataset_reads` (each Dataset whose rows it read:
  `{dataset, stored, as_of}`; `stored` rows are as of the refresh that wrote them, live rows as of
  this read), `convert` (each value asked in one currency: `{metric, to, rates}`, and
  `not_converted`, why it is not, when a row has no rate or the reader may not read the rates).

A refused number raises, never returns empty rows: `frappe.PermissionError` when the reader may not
read a source or a filter names a record their User Permissions leave out, `Refused` when a number
would add amounts in several currencies. An empty `rows` means no rows under these filters.
"""

import frappe
from frappe import _
from frappe.model import numeric_fieldtypes
from frappe.utils import get_datetime, getdate, strip_html

VERSION = 1
FIELDTYPES = ("Date", "Datetime", "Data", "Link", "Select", "Check", "Int", "Float", "Currency", "Percent")
# what a column says beside its name, label, kind and fieldtype, when it applies
COLUMN_KEYS = (
	*("interval", "time_zone", "precision", "metric", "show_as", "over_time", "offset", "compare"),
	*("titles", "grain", "at"),
	# a change in a period still running: the days of the period it is set against (R491)
	"against_days",
)
# what a result says beside its columns and rows, when it applies
NOTE_KEYS = (
	"totals",
	"covers",
	"partial",
	"limited_by",
	"left_out",
	"skipped_filters",
	"in_each_currency",
	"total",
	"compare",
	"convert",
)


class Refused(frappe.ValidationError):
	"""A number refused for adding amounts in several currencies. `reason` says why; `ways` are the
	specs that read it apart, each `{"label", "spec"}`: run one with `frappe.analytics.run`."""

	def __init__(self, message: str = "", reason: str = "", ways: list | None = None):
		super().__init__(message)
		self.reason = reason
		self.ways = ways or []


def public(result: dict, as_dict: bool = False) -> dict:
	"""The engine's result (`engine.run`, or a List's page) in the public shape of version 1, the
	module's docstring says how. Raises for a refused number."""
	refuse(result)
	names = {c["name"] for c in result["columns"]}
	at = {c["name"]: i for i, c in enumerate(result["columns"])}

	def value(row, name):
		return row.get(name) if isinstance(row, dict) else row[at[name]]

	columns, getters, added, added_getters = [], [], [], []
	for c in result["columns"]:
		column, currency = public_column(c)
		columns.append(column)
		if column["fieldtype"] in ("Date", "Datetime"):
			# the engine keys a period, and a group, by its ISO text
			moment = get_datetime if column["fieldtype"] == "Datetime" else getdate
			getters.append(lambda row, name=c["name"], moment=moment: as_moment(value(row, name), moment))
		else:
			getters.append(lambda row, name=c["name"]: value(row, name))
		if not currency:
			continue
		field, codes = currency
		if codes is None and field in names:
			column["currency_column"] = field
			continue
		# a column that says each row's code: the one a List reads beside its columns, or one made
		# of the code of each row's record
		name = field if codes is None else unique(f"{c['name']}_currency", names)
		names.add(name)
		column["currency_column"] = name
		added.append(
			{
				"name": name,
				"label": _("Currency"),
				"kind": "column",
				"fieldtype": "Link",
				"options": "Currency",
			}
		)
		if codes is None:
			added_getters.append(lambda row, field=field: value(row, field))
		else:
			added_getters.append(lambda row, field=field, codes=codes: codes.get(value(row, field)))
	columns += added
	getters += added_getters
	keys = [c["name"] for c in columns]
	rows = []
	for row in result["rows"]:
		values = [g(row) for g in getters]
		rows.append(dict(zip(keys, values, strict=True)) if as_dict else values)
	out = {"version": VERSION, "columns": columns, "rows": rows}
	for key in NOTE_KEYS:
		# asked, `totals` is said even when empty; a List always says its `total`
		if result.get(key) or (key in ("totals", "total") and key in result):
			out[key] = result[key]
	if reads := result.get("dataset_reads"):
		out["dataset_reads"] = [
			{"dataset": r["name"], "stored": r["stored"], "as_of": r["as_of"]} for r in reads
		]
	if result.get("other"):
		out["other"] = next((c["other"] for c in result["columns"] if c.get("other")), _("Other"))
	return out


def public_column(c: dict) -> tuple[dict, tuple | None]:
	"""A result's column in the public words, and, for an amount whose rows are in several
	currencies, where each row's code is: `(field, None)`, the column that holds it, or `(field,
	{value: code})`, the column of the record whose currency it is."""
	fieldtype = c.get("fieldtype") or "Data"
	if fieldtype not in FIELDTYPES:
		fieldtype = (
			"Int" if fieldtype == "Long Int" else "Float" if fieldtype in numeric_fieldtypes else "Data"
		)
	column = {"name": c["name"], "label": c.get("label") or c["name"], "kind": c.get("kind") or "column"}
	column["fieldtype"] = fieldtype
	if fieldtype == "Link" and c.get("options"):
		column["options"] = c["options"]
	column |= {k: c[k] for k in COLUMN_KEYS if c.get(k) is not None}
	if column["kind"] == "metric":
		column["aggregate"] = c.get("aggregate")
	currency = None
	if fieldtype == "Currency":
		if c.get("currency"):
			column["currency"] = c["currency"]
		elif c.get("currency_field"):
			currency = (c["currency_field"], None)
		elif by := c.get("currency_by"):
			currency = (by["field"], by.get("currencies") or {})
		else:
			# an amount whose currency is not known is a plain number, never another's
			column["fieldtype"] = "Float"
	return column, currency


def as_moment(value, moment):
	return moment(value) if isinstance(value, str) and value else value


def unique(name: str, taken: set) -> str:
	out, n = name, 2
	while out in taken:
		out, n = f"{name}_{n}", n + 1
	return out


def refuse(result: dict):
	"""Raise for a result the engine refused: a filter on a record the user's User Permissions leave
	out (said first, as the engine says it), or a number that would add amounts in several
	currencies, with its ways."""
	if denied := result.get("not_permitted"):
		records = ", ".join(
			dict.fromkeys(_("{0} {1}").format(_(e["doctype"]), frappe.bold(e["value"])) for e in denied)
		)
		frappe.throw(
			_("You may not read {0}, which the filters name").format(records),
			frappe.PermissionError,
			title=_("Not Permitted"),
		)
	if refused := result.get("refused"):
		reason = strip_html(refused.get("says") or _("It adds amounts in more than one currency."))
		# a value asked in one currency and not converted says why first
		gaps = [c["not_converted"] for c in result.get("convert") or () if c.get("not_converted")]
		if gaps:
			reason = strip_html(" ".join(f"{g}." for g in dict.fromkeys(gaps))) + " " + reason
		ways = [{"label": w["label"], "spec": w["spec"]} for w in refused.get("ways") or ()]
		message = reason
		if ways:
			message += " " + _("Read it one of these ways: {0}.").format("; ".join(w["label"] for w in ways))
		frappe.throw(message, Refused(message, reason, ways), title=_("Several Currencies"))
