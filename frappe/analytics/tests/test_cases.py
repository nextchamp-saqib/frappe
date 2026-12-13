# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Every spec of `cases/*.json`, run as the case's user against this suite's own fixtures, and
compared with an answer computed here in Python from the rows the suite made.

The cases name ERPNext DocTypes. The fixtures are DocTypes of their own named `CS <DocType>`, with
the fieldnames and fieldtypes the specs use, so a spec changes only in the DocTypes it names.
Rows are generated from a seed with dates relative to today. Each case's oracle buckets those rows
by what the spec says, never through the engine, and every group and every number of the result is
compared with it.
"""

import datetime
import itertools
import json
import os
import random
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from unittest.mock import patch

from dateutil.relativedelta import relativedelta

import frappe
from frappe.analytics import api
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import dump, parse
from frappe.analytics.terms import DESCENDANTS
from frappe.permissions import add_user_permission, remove_user_permission
from frappe.tests import IntegrationTestCase
from frappe.utils import get_datetime, getdate, now_datetime
from frappe.utils.data import get_first_day_of_the_week

CASES_DIR = os.path.join(os.path.dirname(__file__), "cases")
PREFIX = "CS "
# the DocTypes the cases name, each a fixture DocType of this suite
DEMO_DOCTYPES = (
	"Sales Invoice",
	"Sales Invoice Item",
	"Sales Order",
	"Quotation",
	"Purchase Order",
	"Payment Entry",
	"Customer",
	"Bin",
	"Scheduled Job Log",
)
ROLE = "CS Reader"
USERS = {
	"kaveri": "cs-kaveri@example.com",
	"harbor": "cs-harbor@example.com",
	"admin": "cs-admin@example.com",
}
KAVERI, HARBOR = "Kaveri Traders", "Harbor Supply"
# the company whose records each user may read; None is every company
COMPANY_OF = {"kaveri": KAVERI, "harbor": HARBOR, "admin": None}
CURRENCY_OF = {KAVERI: "INR", HARBOR: "USD"}


def load_cases() -> list[dict]:
	cases = []
	for name in sorted(os.listdir(CASES_DIR)):
		if name.endswith(".json"):
			with open(os.path.join(CASES_DIR, name)) as f:
				cases.append(json.load(f))
	return cases


def fixture_spec(value):
	"""A case's spec on this suite's DocTypes: only the DocTypes it names change."""
	if isinstance(value, list):
		return [fixture_spec(v) for v in value]
	if not isinstance(value, dict):
		return value
	out = {}
	for k, v in value.items():
		if k in ("doctype", "parent_doctype") and v in DEMO_DOCTYPES:
			out[k] = PREFIX + v
		else:
			out[k] = fixture_spec(v)
	return out


def fixture_filters(filters: list) -> list:
	"""A case dashboard's filters on this suite's DocTypes: the record a filter is on, and the
	DocTypes of its map."""
	out = []
	for f in filters:
		f = dict(f)
		if f.get("options") in DEMO_DOCTYPES:
			f["options"] = PREFIX + f["options"]
		if f.get("fields"):
			f["fields"] = {PREFIX + d if d in DEMO_DOCTYPES else d: v for d, v in f["fields"].items()}
		out.append(f)
	return out


# periods, as the spec means them


def start_of(d, unit):
	d = getdate(d)
	if unit == "day":
		return d
	if unit == "week":
		first = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].index(
			get_first_day_of_the_week()
		)
		return d - datetime.timedelta(days=(d.weekday() - first) % 7)
	if unit == "month":
		return d.replace(day=1)
	if unit == "quarter":
		return d.replace(month=(d.month - 1) // 3 * 3 + 1, day=1)
	return d.replace(month=1, day=1)


STEP = {
	"day": relativedelta(days=1),
	"week": relativedelta(weeks=1),
	"month": relativedelta(months=1),
	"quarter": relativedelta(months=3),
	"year": relativedelta(years=1),
}


def end_of(d, unit):
	return start_of(d, unit) + STEP[unit] - datetime.timedelta(days=1)


def periods(lo, hi, unit):
	p, out = start_of(lo, unit), []
	while p <= hi:
		out.append(p)
		p = p + STEP[unit]
	return out


# what a time range covers, read from the spec's words


# the fewest days a period of each interval holds (`periods.SHORTEST_DAYS`)
SHORTEST = {"day": 1, "week": 7, "month": 28, "quarter": 89, "year": 365}


def rolling(today, last, unit, interval=None):
	"""The days `last` units up to today cover; read by an `interval`, from the start of its first
	period when the range is at least that period's shortest (ticket 221)."""
	span = {
		"day": relativedelta(days=last),
		"week": relativedelta(weeks=last),
		"month": relativedelta(months=last),
		"quarter": relativedelta(months=3 * last),
		"year": relativedelta(years=last),
	}[unit]
	start = today - span
	if interval and (today - start).days >= SHORTEST[interval]:
		start = start_of(start, interval)
	return start, today


def calendar(today, which, unit):
	day = today if which == "current" else start_of(today, unit) - datetime.timedelta(days=1)
	return start_of(day, unit), end_of(day, unit)


def fixed(start, end):
	return (getdate(start) if start else None), (getdate(end) if end else None)


def between(d, lo, hi):
	d = getdate(d)
	return (lo is None or d >= lo) and (hi is None or d <= hi)


# metrics over a bucket's rows


def count(rs):
	return len(rs)


def total(field):
	return lambda rs: sum(r[field] or 0 for r in rs)


def avg(field):
	return lambda rs: sum(r[field] or 0 for r in rs) / len(rs) if rs else None


def mn(field):
	return lambda rs: min(r[field] for r in rs) if rs else None


def mx(field):
	return lambda rs: max(r[field] for r in rs) if rs else None


def distinct(field):
	return lambda rs: len({r[field] for r in rs if r[field] is not None})


def where(cond, f):
	return lambda rs: f([r for r in rs if cond(r)])


def div(a, b):
	return None if a is None or b is None or not b else a / b


def share_paid(rs):
	return div(sum(r["status"] == "Paid" for r in rs) * 100, len(rs))


def grouped(rows, key, metrics, keys=()):
	"""{group tuple: [value per metric]}; `keys` are groups that exist without rows."""
	buckets = defaultdict(list)
	for r in rows:
		buckets[key(r)].append(r)
	for k in keys:
		buckets.setdefault(k, [])
	return {k: [m(rs) for m in metrics] for k, rs in buckets.items()}


def series(rows, date_of, unit, metrics, group=None, lo=None, hi=None, fill=True):
	"""A time series: one row per period (and group) with rows; with `fill`, every period from `lo`
	(else the first with rows) to `hi` (else the last), for each group the rows have."""

	def key(r):
		return (start_of(date_of(r), unit), *(group(r) if group else ()))

	buckets = defaultdict(list)
	for r in rows:
		buckets[key(r)].append(r)
	if fill and (buckets or (lo and hi)):
		seen = sorted(k[0] for k in buckets)
		groups = {k[1:] for k in buckets} if group else {()}
		for p in periods(lo or seen[0], hi or seen[-1], unit):
			for g in groups:
				buckets.setdefault((p, *g), [])
	return {k: [m(rs) for m in metrics] for k, rs in buckets.items()}


def first_and_other(expected, limit, index=0):
	"""The first `limit` groups by a metric, largest first, and the rest summed as one, "Other":
	the step's Show with the rest as Other, for a sum (whose rest is the sum of its groups)."""
	order = top(expected, index, limit)
	out = {k: expected[k] for k in order}
	rest = [v for k, v in expected.items() if k not in out]
	if rest:
		out[("Other",)] = [sum(v[i] or 0 for v in rest) for i in range(len(rest[0]))]
	return out, [*order, *([("Other",)] if rest else [])]


def top(expected, index=0, limit=None):
	"""The groups in the order of a metric, largest first."""
	order = sorted(expected, key=lambda k: -expected[k][index])
	return order[:limit] if limit else order


@dataclass
class Expect:
	rows: dict
	# the groups in the result's order, when the spec sorts
	order: list | None = None
	# more to check on the result: a function of the test case and the result
	check: object = None
	# refused for adding amounts of several currencies: each way, and the case's spec it gives
	refused: dict | None = None


# the fixtures

CUSTOMERS = [
	# name, territory, customer group, disabled
	("Jaipur Timber Works", "North India", "Commercial", 0),
	("Delhi Hardware Mart", "North India", "Retail", 0),
	("Lucknow Tools Trading", "North India", "Commercial", 0),
	("Amritsar Agro", "North India", "Government", 0),
	("Chennai Builders", "South India", "Commercial", 0),
	("Kochi Marine Trading", "South India", "Government", 0),
	("Bengaluru Fixtures", "South India", "Retail", 0),
	("Madurai Mills", "South India", "Commercial", 1),
	("Mumbai Steel Works", "West India", "Commercial", 0),
	("Pune Machine Shop", "West India", "Government", 0),
	("Surat Textiles Trading", "West India", "Retail", 0),
	("Goa Fisheries", "West India", "Retail", 0),
	("Nagpur Agro", "India", "Retail", 0),
	("Bhopal Traders", "India", "Commercial", 0),
	("Gulf Trading LLC", "Rest Of The World", "Commercial", 0),
	("Dubai Imports", "Rest Of The World", "Government", 0),
	("Colombo Spices", "Rest Of The World", "Retail", 1),
	("Kathmandu Crafts", "Rest Of The World", "Retail", 0),
]
TERRITORIES = [
	("All Territories", None),
	("India", "All Territories"),
	("Rest Of The World", "All Territories"),
	("North India", "India"),
	("South India", "India"),
	("West India", "India"),
]
ITEMS = [
	# code, item group, is a stock item
	("DRILL-01", "Power Tools", 1),
	("SAW-02", "Power Tools", 1),
	("HAMMER-03", "Hand Tools", 1),
	("INSTALL-04", "Services", 0),
	("WRENCH-05", "Hand Tools", 1),
]
WAREHOUSES = [("Stores - KT", KAVERI), ("Goods - KT", KAVERI), ("Main - HS", HARBOR)]
BINS = [
	("DRILL-01", "Stores - KT", 125000.5),
	("SAW-02", "Stores - KT", 80000),
	("HAMMER-03", "Goods - KT", 15500.25),
	("DRILL-01", "Main - HS", 9000),
	("WRENCH-05", "Main - HS", 1200),
]
SI_STATUSES = [
	"Draft",
	"Paid",
	"Unpaid",
	"Overdue",
	"Partly Paid",
	"Return",
	"Credit Note Issued",
	"Cancelled",
]
SO_STATUSES = [
	"Draft",
	"To Deliver and Bill",
	"To Bill",
	"To Deliver",
	"Completed",
	"Closed",
	"On Hold",
	"Cancelled",
]
JAIPUR, DELHI = "Jaipur Timber Works", "Delhi Hardware Mart"
# `_assign` and `_user_tags` of the invoices, in turn: none, one, two, Desk's empty list
ASSIGNED = [
	None,
	json.dumps([USERS["kaveri"]]),
	json.dumps([USERS["kaveri"], USERS["admin"]]),
	"[]",
	"",
	json.dumps(["Administrator", USERS["kaveri"], USERS["kaveri"]]),
]
# the invoices' sales partners, in turn: an empty text falls back as a missing one does
SI_PARTNERS = [None, "North Agents", "", "South Partners", None]
# Desk writes `a,b`; records tagged before it hold `,a,b`
# a `_` of a tag is itself, not any one letter: `on_hold` is not `onxhold`, on every database
TAGS = [
	None,
	"urgent",
	",urgent,export",
	"",
	"export,urgent",
	",",
	"urgent,export,urgent-2",
	"on_hold,export",
	"onxhold,export",
]


def _link(fieldname, doctype):
	return {"fieldname": fieldname, "fieldtype": "Link", "options": doctype, "label": fieldname}


def _field(fieldname, fieldtype, options=None):
	return {"fieldname": fieldname, "fieldtype": fieldtype, "options": options, "label": fieldname}


def _base(fieldname):
	# an amount in the company's currency, as ERPNext's base amounts are
	return _field(fieldname, "Currency", f"{PREFIX}Company:company:default_currency")


def doctypes() -> list[tuple[str, list, dict]]:
	cs = PREFIX
	master = {"autoname": "Prompt"}
	sub = {"is_submittable": 1}
	return [
		(cs + "Company", [_link("default_currency", "Currency")], master),
		(
			cs + "Territory",
			[
				_link("parent_territory", cs + "Territory"),
				_field("is_group", "Check"),
				_field("lft", "Int"),
				_field("rgt", "Int"),
				_link("old_parent", cs + "Territory"),
			],
			# a tree, as ERPNext's is
			{**master, "is_tree": 1, "nsm_parent_field": "parent_territory"},
		),
		(cs + "Customer Group", [_field("description", "Data")], master),
		(cs + "Sales Partner", [_field("description", "Data")], master),
		(cs + "Item Group", [_field("description", "Data")], master),
		(cs + "Item", [_link("item_group", cs + "Item Group"), _field("is_stock_item", "Check")], master),
		(cs + "Warehouse", [_link("company", cs + "Company")], master),
		(
			cs + "Customer",
			[
				_link("territory", cs + "Territory"),
				_link("customer_group", cs + "Customer Group"),
				_field("disabled", "Check"),
				# an amount whose currency the customer does not name
				_field("credit_limit", "Currency"),
			],
			master,
		),
		(
			cs + "Bin",
			[
				_link("item_code", cs + "Item"),
				_link("warehouse", cs + "Warehouse"),
				# a Float, as ERPNext's is: its currency is the warehouse's company's
				_field("stock_value", "Float"),
			],
			{},
		),
		(
			cs + "Sales Invoice Item",
			[
				_link("item_code", cs + "Item"),
				_link("item_group", cs + "Item Group"),
				_field("qty", "Float"),
				_field("rate", "Currency"),
				_field("amount", "Currency"),
				_field("net_amount", "Currency"),
				_field("base_net_amount", "Currency"),
			],
			{"istable": 1},
		),
		(
			cs + "Sales Invoice",
			[
				_link("company", cs + "Company"),
				_link("customer", cs + "Customer"),
				_link("territory", cs + "Territory"),
				_link("customer_group", cs + "Customer Group"),
				_link("sales_partner", cs + "Sales Partner"),
				_field("posting_date", "Date"),
				_field("due_date", "Date"),
				_field("status", "Select", "\n".join(SI_STATUSES)),
				_field("is_return", "Check"),
				_link("currency", "Currency"),
				_field("conversion_rate", "Float"),
				_field("grand_total", "Currency", "currency"),
				_base("base_net_total"),
				_base("base_grand_total"),
				_base("outstanding_amount"),
				_field("discount_amount", "Currency", "currency"),
				_base("base_discount_amount"),
				_field("items", "Table", cs + "Sales Invoice Item"),
			],
			sub,
		),
		(
			cs + "Sales Order",
			[
				_link("company", cs + "Company"),
				_link("customer", cs + "Customer"),
				_link("territory", cs + "Territory"),
				_field("transaction_date", "Date"),
				_field("delivery_date", "Date"),
				_field("status", "Select", "\n".join(SO_STATUSES)),
				_link("sales_partner", cs + "Sales Partner"),
				_base("base_grand_total"),
				_base("base_rounded_total"),
				_field("total_qty", "Float"),
			],
			sub,
		),
		(cs + "Quotation", [_link("company", cs + "Company"), _field("transaction_date", "Date")], sub),
		(
			cs + "Purchase Order",
			[
				_link("company", cs + "Company"),
				_field("transaction_date", "Date"),
				_base("base_rounded_total"),
			],
			sub,
		),
		(cs + "Scheduled Job Log", [_field("status", "Data")], {}),
		(
			cs + "Payment Entry",
			[
				_link("company", cs + "Company"),
				_field("posting_date", "Date"),
				_field("payment_type", "Select", "Receive\nPay\nInternal Transfer"),
				# a party of any type, as ERPNext's: a filter on a customer names the type too
				_link("party_type", "DocType"),
				_field("party", "Dynamic Link", "party_type"),
				_base("base_received_amount"),
			],
			sub,
		),
	]


class Data:
	"""The rows the suite inserts, generated from a seed with dates relative to `today`."""

	def __init__(self, today: datetime.date):
		self.today = today
		self.rng = random.Random(77)
		self.customers = {
			c[0]: {"territory": c[1], "customer_group": c[2], "disabled": c[3]} for c in CUSTOMERS
		}
		self.territories = dict(TERRITORIES)
		self.items = {c[0]: {"item_group": c[1], "is_stock_item": c[2]} for c in ITEMS}
		self.warehouses = dict(WAREHOUSES)
		self.bins = [{"item_code": i, "warehouse": w, "stock_value": v} for i, w, v in BINS]
		self.si, self.so, self.qtn, self.po, self.pe = [], [], [], [], []
		self.now = now_datetime()
		self.jobs = []
		self.month = start_of(today, "month")
		self.prev_month = start_of(self.month - datetime.timedelta(days=1), "month")
		# the last day of last month that a like-for-like comparison with this month reaches
		self.boundary = min(
			self.prev_month + datetime.timedelta(days=today.day - 1), self.month - datetime.timedelta(days=1)
		)
		after = self.boundary + datetime.timedelta(days=1)
		self.after_boundary = after if after < self.month else None
		self._customers_created()
		self._invoices()
		self._orders()
		self._others()
		self._jobs()

	def ago(self, days):
		return self.today - datetime.timedelta(days=days)

	def _customers_created(self):
		def at(day, hour=0, minute=0):
			return datetime.datetime.combine(day, datetime.time(hour, minute))

		created = {
			JAIPUR: at(self.today),
			"Chennai Builders": at(self.today),
			"Madurai Mills": at(self.today),
			# late on the last day the comparison reaches: a Datetime counts to the end of its day
			DELHI: at(self.boundary, 18, 30),
			"Bhopal Traders": at(self.after_boundary, 1) if self.after_boundary else at(self.ago(45)),
			"Kochi Marine Trading": at(self.prev_month),
		}
		for days, names in (
			(70, ("Lucknow Tools Trading", "Amritsar Agro", "Bengaluru Fixtures")),
			(160, ("Mumbai Steel Works", "Pune Machine Shop", "Colombo Spices")),
			(400, ("Surat Textiles Trading", "Goa Fisheries")),
			(430, ("Nagpur Agro", "Gulf Trading LLC", "Dubai Imports", "Kathmandu Crafts")),
		):
			for name in names:
				created[name] = at(self.ago(days), 11)
		for name, when in created.items():
			self.customers[name]["creation"] = when

	def _lines(self, n, usd=False, no_item=False):
		lines = []
		for j in range(n):
			code, group, _stock = ITEMS[(len(self.si) + j) % len(ITEMS)]
			qty = 1 + (len(self.si) + 2 * j) % 6
			rate = round(self.rng.uniform(150, 4000), 2)
			amount = round(qty * rate, 2)
			net = round(amount * 0.9, 2)
			lines.append(
				{
					"item_code": code,
					"item_group": group,
					"qty": qty,
					"rate": rate,
					"amount": amount,
					"net_amount": net,
					"base_net_amount": round(net * 83, 2) if usd else net,
				}
			)
		if no_item:
			lines.append(
				{
					"item_code": None,
					"item_group": None,
					"qty": 2,
					"rate": 500,
					"amount": 1000,
					"net_amount": 900,
					"base_net_amount": 900,
				}
			)
		return lines

	def invoice(self, company, day, customer, status, net, **kw):
		day = getdate(day)
		if day > self.today:
			return
		c = self.customers[customer]
		grand = round(net * 1.18, 2)
		currency = kw.get("currency", CURRENCY_OF[company])
		rate = 83 if currency != CURRENCY_OF[company] else 1
		outstanding = {"Paid": 0, "Return": 0, "Credit Note Issued": 0, "Partly Paid": round(grand * 0.4, 2)}
		self.si.append(
			{
				"company": company,
				"customer": customer,
				"territory": kw.get("territory", c["territory"]),
				"customer_group": kw.get("customer_group", c["customer_group"]),
				"sales_partner": kw.get("sales_partner"),
				"posting_date": day,
				"due_date": kw.get("due_date", day + datetime.timedelta(days=30)),
				"status": status,
				"is_return": kw.get("is_return", 0),
				"currency": currency,
				"conversion_rate": rate,
				"grand_total": round(grand / rate, 2),
				"base_net_total": net,
				"base_grand_total": grand,
				"outstanding_amount": outstanding.get(status, grand),
				# a discount on every third invoice, in the invoice's currency and the company's
				"discount_amount": round(net * 0.05 / rate, 2) if len(self.si) % 3 == 0 else 0,
				"base_discount_amount": round(net * 0.05 / rate, 2) * rate if len(self.si) % 3 == 0 else 0,
				"docstatus": kw.get("docstatus", 1),
				"owner": kw.get("owner", "Administrator"),
				# the framework's list columns, as Desk writes them
				"_assign": kw.get("assign"),
				"_user_tags": kw.get("tags"),
				"items": self._lines(1 + len(self.si) % 3, usd=rate != 1, no_item=kw.get("no_item", False)),
			}
		)

	def _invoices(self):
		inv, ago = self.invoice, self.ago
		others = itertools.cycle(
			[c for c, v in self.customers.items() if c not in (JAIPUR, DELHI) and not v["disabled"]]
		)
		statuses = ["Paid", "Unpaid", "Overdue", "Paid", "Partly Paid", "Paid", "Overdue"]
		owners = ["Administrator", USERS["kaveri"], USERS["admin"]]
		offsets = [0, 0, 1, 2, 3, 4, 6, 9, 13, 20, 27, 33, 35, 44, 46, 58, 64, 75, 88, 92, 100, 120, 125]
		offsets += [150, 165, 240, 250, 260, 320, 330, 345, 364, 366, 400, 430, 470, 520]
		for i, days in enumerate(offsets):
			customer = JAIPUR if i % 2 == 0 else DELHI if i % 6 == 1 else next(others)
			inv(
				KAVERI,
				ago(days),
				customer,
				statuses[i % len(statuses)],
				round(self.rng.uniform(20000, 950000), 2),
				owner=owners[i % 3],
				assign=ASSIGNED[i % len(ASSIGNED)],
				tags=TAGS[(i + 1) % len(TAGS)],
				sales_partner=SI_PARTNERS[i % len(SI_PARTNERS)],
				**({"due_date": None} if i % 9 == 4 else {}),
			)
		# one by one, the rows a filter or a range must take or leave
		inv(KAVERI, ago(0), "Chennai Builders", "Paid", 64000.5, no_item=True)
		inv(KAVERI, ago(0), "Gulf Trading LLC", "Unpaid", 410000, currency="USD")
		inv(KAVERI, ago(1), "Nagpur Agro", "Paid", 72000, territory=None)
		inv(KAVERI, ago(2), JAIPUR, "Return", -15000, is_return=1, owner=USERS["kaveri"])
		inv(KAVERI, ago(2), JAIPUR, "Paid", 33000, territory="West India")
		inv(KAVERI, ago(10), "Chennai Builders", "Return", -8000, is_return=1)
		# an invoice's own territory and group differ from its customer's: a linked field reads the customer's
		inv(
			KAVERI,
			ago(5),
			"Chennai Builders",
			"Paid",
			120000,
			territory="North India",
			customer_group="Government",
		)
		inv(
			KAVERI,
			ago(5),
			"Goa Fisheries",
			"Unpaid",
			95000,
			territory="South India",
			customer_group="Commercial",
		)
		inv(KAVERI, self.boundary, DELHI, "Paid", 51000)
		if self.after_boundary:
			inv(KAVERI, self.after_boundary, DELHI, "Unpaid", 27000)
		inv(KAVERI, self.prev_month + datetime.timedelta(days=3), "Goa Fisheries", "Unpaid", 18000)
		inv(KAVERI, "2026-10-15", JAIPUR, "Paid", 140000)
		inv(KAVERI, "2026-10-20", "Mumbai Steel Works", "Overdue", 260000)
		inv(KAVERI, "2026-06-30", "Pune Machine Shop", "Paid", 99000)
		inv(KAVERI, "2026-07-01", "Pune Machine Shop", "Unpaid", 88000)
		inv(KAVERI, "2026-04-10", "Bhopal Traders", "Paid", 1500000)
		inv(KAVERI, "2026-07-20", "Mumbai Steel Works", "Credit Note Issued", 210000)
		inv(KAVERI, "2026-08-10", "Mumbai Steel Works", "Return", -40000, is_return=1)
		inv(KAVERI, "2025-10-24", JAIPUR, "Paid", 45000)
		inv(KAVERI, "2025-10-25", "Kochi Marine Trading", "Paid", 56000)
		inv(KAVERI, "2025-11-12", JAIPUR, "Overdue", 47000)
		inv(KAVERI, "2025-03-15", "Amritsar Agro", "Paid", 61000)
		inv(KAVERI, "2025-04-01", "Amritsar Agro", "Overdue", 62000)
		# six months back from today, and the day before: a range of the last six months takes one
		six_months = self.today - relativedelta(months=6)
		inv(KAVERI, six_months, "Bengaluru Fixtures", "Paid", 43000)
		inv(KAVERI, six_months - datetime.timedelta(days=1), "Bengaluru Fixtures", "Overdue", 41000)
		inv(KAVERI, ago(15), "Lucknow Tools Trading", "Unpaid", 300000, due_date=None)
		inv(KAVERI, ago(25), "Lucknow Tools Trading", "Paid", 400000)
		inv(KAVERI, ago(18), "Surat Textiles Trading", "Paid", 50000)
		inv(KAVERI, ago(22), "Kochi Marine Trading", "Overdue", 250000)
		# drafts and cancelled invoices, which every spec's docstatus filter leaves out
		inv(KAVERI, ago(1), JAIPUR, "Draft", 700000, docstatus=0)
		inv(KAVERI, "2026-10-15", JAIPUR, "Draft", 650000, docstatus=0)
		inv(KAVERI, ago(3), "Chennai Builders", "Cancelled", 500000, docstatus=2)
		inv(KAVERI, "2026-04-10", "Bhopal Traders", "Cancelled", 2000000, docstatus=2)
		# the other company's, in its own currency
		harbor_customers = itertools.cycle([JAIPUR, "Gulf Trading LLC", "Chennai Builders", "Dubai Imports"])
		for i, days in enumerate([0, 1, 2, 5, 10, 30, 60, 200]):
			inv(
				HARBOR,
				ago(days),
				next(harbor_customers),
				statuses[i % len(statuses)],
				round(self.rng.uniform(500, 20000), 2),
				owner=USERS["harbor"],
			)
		inv(HARBOR, "2026-10-15", JAIPUR, "Paid", 9100, owner=USERS["harbor"])
		inv(HARBOR, ago(1), JAIPUR, "Draft", 4400, docstatus=0, owner=USERS["harbor"])

	def order(self, company, day, customer, status, i, **kw):
		day = getdate(day)
		if day > self.today:
			return
		grand = round(self.rng.uniform(10000, 600000), 2)
		self.so.append(
			{
				"company": company,
				"customer": customer,
				"territory": self.customers[customer]["territory"],
				"transaction_date": day,
				"delivery_date": kw.get(
					"delivery_date", self.today + datetime.timedelta(days=2 * len(self.so) + 1)
				),
				"status": status,
				"sales_partner": kw.get("sales_partner"),
				"base_grand_total": grand,
				"base_rounded_total": round(grand),
				"total_qty": 1 + (i * 7) % 40,
				"docstatus": kw.get("docstatus", 1),
				"creation": kw.get("creation"),
			}
		)

	def _orders(self):
		active = [c for c, v in self.customers.items() if not v["disabled"]]
		statuses = [
			"To Deliver and Bill",
			"To Bill",
			"To Deliver",
			"Completed",
			"To Deliver and Bill",
			"Closed",
			"On Hold",
			"To Deliver and Bill",
			"To Deliver",
		]
		partners = ["North Agents", None, "South Partners", "North Agents", None]
		offsets = [0, 1, 3, 5, 8, 12, 15, 20, 26, 33, 40, 47, 55, 62, 70, 85, 95, 110, 140]
		for i, days in enumerate(offsets):
			self.order(
				KAVERI,
				self.ago(days),
				active[(i * 5) % len(active)],
				statuses[i % len(statuses)],
				i,
				sales_partner=partners[i % len(partners)],
				# made before February: a filter on when a record was made leaves it out
				creation=datetime.datetime(2026, 1, 15, 10) if i % 4 == 0 else None,
			)
		self.order(KAVERI, "2026-08-21", JAIPUR, "Completed", 3)
		self.order(KAVERI, "2026-08-22", "Mumbai Steel Works", "To Bill", 4, sales_partner="South Partners")
		self.order(KAVERI, self.ago(2), JAIPUR, "Draft", 5, docstatus=0)
		self.order(KAVERI, self.ago(4), "Chennai Builders", "Cancelled", 6, docstatus=2)
		for i, days in enumerate([0, 4, 30, 60]):
			self.order(HARBOR, self.ago(days), active[i], "To Deliver and Bill", i)
		# delivered the day it was ordered: 0 days, which is set; and one with no delivery date
		self.order(KAVERI, self.ago(6), "Pune Machine Shop", "Completed", 7, delivery_date=self.ago(6))
		self.order(KAVERI, self.ago(9), "Goa Fisheries", "Completed", 8, delivery_date=None, sales_partner="")

	def _others(self):
		ago = self.ago
		for company, day, docstatus in (
			*((KAVERI, d, 1) for d in ("2025-12-20", "2026-01-12", "2026-02-03", "2026-04-20", "2026-07-07")),
			*((KAVERI, d, 1) for d in ("2026-09-15", "2026-11-02", ago(0), ago(1))),
			(HARBOR, ago(0), 1),
			(HARBOR, "2026-05-05", 1),
			(KAVERI, ago(0), 0),
		):
			if getdate(day) <= self.today:
				self.qtn.append(
					{"company": company, "transaction_date": getdate(day), "docstatus": docstatus}
				)
		for company, days, amount, docstatus in (
			(KAVERI, 0, 120000, 1),
			(KAVERI, 10, 45000, 1),
			(KAVERI, 30, 78000, 1),
			(KAVERI, 50, 230000, 1),
			(KAVERI, 120, 99000, 1),
			(HARBOR, 5, 3000, 1),
			(HARBOR, 15, 4500, 1),
			(KAVERI, 2, 999999, 0),
		):
			self.po.append(
				{
					"company": company,
					"transaction_date": ago(days),
					"base_rounded_total": amount,
					"docstatus": docstatus,
				}
			)
		customer, partner = PREFIX + "Customer", PREFIX + "Sales Partner"
		for company, day, kind, party_type, party, amount, docstatus in (
			(KAVERI, "2026-10-05", "Receive", customer, JAIPUR, 120000, 1),
			(KAVERI, "2026-10-18", "Receive", customer, "Mumbai Steel Works", 80000, 1),
			(KAVERI, "2026-10-25", "Pay", None, None, 50000, 1),
			(KAVERI, "2026-09-30", "Receive", customer, JAIPUR, 10000, 1),
			(KAVERI, ago(0), "Receive", customer, "Chennai Builders", 45000, 1),
			(KAVERI, "2026-10-12", "Receive", customer, JAIPUR, 7777, 0),
			(HARBOR, "2026-10-10", "Receive", customer, JAIPUR, 9999, 1),
			(KAVERI, "2026-10-20", "Receive", partner, JAIPUR, 5555, 1),
		):
			if getdate(day) <= self.today:
				self.pe.append(
					{
						"company": company,
						"posting_date": getdate(day),
						"payment_type": kind,
						"party_type": party_type,
						"party": party,
						"base_received_amount": amount,
						"docstatus": docstatus,
					}
				)

	def _jobs(self):
		"""Runs of scheduled jobs over the last day and before it, by when they were made."""
		hour = self.now.replace(minute=0, second=0, microsecond=0)
		at = [self.now - datetime.timedelta(minutes=m) for m in (0, 1, 70, 75, 200, 330, 331, 332, 1300)]
		# the first hour of the last day, and before it
		at += [hour - datetime.timedelta(hours=24) + datetime.timedelta(minutes=1)]
		at += [hour - datetime.timedelta(hours=24, minutes=1), self.now - datetime.timedelta(hours=30)]
		self.jobs = [{"status": "Complete", "creation": c} for c in at]

	# what a user reads

	def mine(self, rows, user, submitted=True):
		company = COMPANY_OF[user]
		return [
			r
			for r in rows
			if (company is None or r["company"] == company) and (not submitted or r["docstatus"] == 1)
		]

	def lines(self, user):
		"""Each submitted invoice line the user reads, with its invoice's date and name."""
		out = []
		for r in self.mine(self.si, user):
			for line in r["items"]:
				out.append({**line, "parent": r["name"], "parent_posting_date": r["posting_date"]})
		return out


# the oracles: case id -> function of (data, user) -> {spec name: Expect}

ORACLES = {}


def oracle(*ids):
	def wrap(f):
		for i in ids:
			ORACLES[i] = f
		return f

	return wrap


def main(rows, **kw):
	return {"main": Expect(rows, **kw)}


def pd(r):
	return r["posting_date"]


def td(r):
	return r["transaction_date"]


def by(*fields):
	return lambda r: tuple(r[f] for f in fields)


def last_year_monthly(d, user, metric):
	lo, hi = rolling(d.today, 1, "year", "month")
	rows = [r for r in d.mine(d.si, user) if between(pd(r), lo, hi)]
	return series(rows, pd, "month", [metric], lo=lo, hi=hi)


@oracle("DK01")
def _(d, user):
	return main(last_year_monthly(d, user, count))


@oracle("DK02", "DK19", "UR36")
def _(d, user):
	return main(last_year_monthly(d, user, total("base_net_total")))


@oracle("DK03")
def _(d, user):
	lo, hi = rolling(d.today, 3, "month", "week")
	rows = [r for r in d.mine(d.so, user) if between(td(r), lo, hi)]
	return main(series(rows, td, "week", [avg("base_grand_total")], fill=False))


@oracle("DK04")
def _(d, user):
	lo, hi = rolling(d.today, 1, "quarter", "week")
	rows = [r for r in d.mine(d.so, user) if between(td(r), lo, hi)]
	return main(series(rows, td, "week", [count], lo=lo, hi=hi))


@oracle("DK05")
def _(d, user):
	lo, hi = rolling(d.today, 7, "day")
	rows = [r for r in d.mine(d.si, user) if between(pd(r), lo, hi)]
	return main(series(rows, pd, "day", [count], lo=lo, hi=hi))


@oracle("DK06")
def _(d, user):
	rows = d.mine(d.si, user)
	return {
		"quarter": Expect(series(rows, pd, "quarter", [total("base_net_total")])),
		"year": Expect(series(rows, pd, "year", [total("base_net_total")])),
	}


@oracle("DK07")
def _(d, user):
	lo, hi = fixed("2026-04-01", "2026-09-30")
	rows = [r for r in d.mine(d.si, user) if between(pd(r), lo, hi)]
	return main(series(rows, pd, "month", [total("base_net_total")], lo=lo, hi=min(hi, d.today)))


@oracle("DK08")
def _(d, user):
	lo, hi = rolling(d.today, 1, "year", "month")
	rows = [r for r in d.mine(d.si, user) if r["is_return"] == 1 and between(pd(r), lo, hi)]
	return main(series(rows, pd, "month", [count], lo=lo, hi=hi))


@oracle("DK09")
def _(d, user):
	return main(series(d.lines(user), lambda r: r["parent_posting_date"], "month", [total("qty")]))


@oracle("DK10")
def _(d, user):
	rows = [r for r in d.mine(d.so, user) if r["status"] not in ("Closed", "Completed")]
	return main(grouped(rows, by("status"), [count]))


def this_year(d, user, rows=None):
	lo, hi = calendar(d.today, "current", "year")
	return [r for r in (rows if rows is not None else d.mine(d.si, user)) if between(pd(r), lo, hi)]


def in_2026(d, user):
	return [r for r in d.mine(d.si, user) if between(pd(r), *fixed("2026-01-01", "2026-12-31"))]


@oracle("DK11")
def _(d, user):
	return main(grouped(this_year(d, user), by("territory"), [total("base_net_total")]))


@oracle("DK12")
def _(d, user):
	return main(grouped(d.mine(d.si, user), by("customer_group"), [avg("base_grand_total")]))


@oracle("DK13")
def _(d, user):
	rows, order = first_and_other(grouped(this_year(d, user), by("customer"), [total("base_net_total")]), 5)
	return main(rows, order=order)


@oracle("DK14")
def _(d, user):
	return main(grouped(d.mine(d.si, user), by("owner"), [count]))


@oracle("DK15")
def _(d, user):
	return main(grouped(d.mine(d.so, user), by("sales_partner"), [count]))


def is_set(value) -> bool:
	"""As the framework's `is set` reads a text field."""
	return value not in (None, "")


@oracle("UR18")
def _(d, user):
	return main(grouped(d.mine(d.so, user), lambda r: (r["sales_partner"] or "Direct",), [count]))


@oracle("UR16")
def _(d, user):
	rows = [r for r in d.mine(d.so, user) if between(td(r), *fixed("2026-01-01", "2026-12-31"))]
	days = [(r["delivery_date"] - td(r)).days for r in rows if r["delivery_date"]]
	return main({(): [sum(days) / len(days)]})


@oracle("UR19")
def _(d, user):
	expected = grouped(d.mine(d.si, user), lambda r: (r["customer"].split()[0].lower(),), [count])
	return main(expected, order=sorted(expected, key=lambda k: (-expected[k][0], k)))


@oracle("DK16")
def _(d, user):
	return main(grouped(d.mine(d.si, user), by("status"), [count]))


@oracle("DK17")
def _(d, user):
	lo, hi = calendar(d.today, "current", "quarter")
	return main({(): [len([r for r in d.mine(d.so, user) if between(td(r), lo, hi)])]})


@oracle("DK18")
def _(d, user):
	# the reader's "Show by" week, in place of the chart's month
	lo, hi = rolling(d.today, 1, "quarter", "week")
	rows = [r for r in d.mine(d.si, user) if r["territory"] == "North India" and between(pd(r), lo, hi)]
	return main(series(rows, pd, "week", [total("base_net_total")], lo=lo, hi=hi))


def assigned(r):
	return sorted(set(json.loads(r["_assign"]) if r["_assign"] else [])) or [None]


def tagged(r):
	return sorted({t for t in (r["_user_tags"] or "").split(",") if t}) or [None]


def by_each(rows, members):
	"""A count for each member: a record with two counts in both; one with none in the None group."""
	out = defaultdict(int)
	for r in rows:
		for m in members(r):
			out[(m,)] += 1
	return {k: [v] for k, v in out.items()}


@oracle("LS01")
def _(d, user):
	rows = in_2026(d, user)

	def no_total(test, result):
		# the groups add up to more than the records: a table adds no total
		test.assertIsNone(result["columns"][-1]["aggregate"])
		test.assertTrue(result["columns"][0]["multiplies"])

	return {
		"status": Expect(grouped(rows, by("status"), [count])),
		"owner": Expect(grouped(rows, by("owner"), [count])),
		"assigned_to": Expect(by_each(rows, assigned), check=no_total),
		"tags": Expect(by_each(rows, tagged), check=no_total),
	}


@oracle("NC01")
def _(d, user):
	rows = [r for r in d.mine(d.so, user) if r["status"] in ("To Deliver and Bill", "To Deliver")]
	return main({(): [len(rows)]})


@oracle("NC02")
def _(d, user):
	lo, hi = calendar(d.today, "current", "quarter")
	rows = [r for r in d.mine(d.so, user) if between(td(r), lo, hi)]
	return main({(): [total("base_rounded_total")(rows)]})


@oracle("NC03")
def _(d, user):
	lo, hi = calendar(d.today, "current", "quarter")
	rows = [r for r in d.mine(d.po, user) if r["company"] == KAVERI and between(td(r), lo, hi)]
	return main({(): [avg("base_rounded_total")(rows)]})


@oracle("NC04")
def _(d, user):
	rows = [r for r in this_year(d, user) if r["is_return"] == 0]
	return main({(): [mx("base_grand_total")(rows), mn("base_grand_total")(rows)]})


def like_for_like(d, metric_key, rows, date_of, value):
	"""A check of the Number card's comparison: the last period, this month up to today, against
	the same days of last month."""

	def check(test, result):
		last = (result.get("partial") or {}).get("last")
		if d.today == end_of(d.today, "month"):
			test.assertIsNone(last, "today ends the month: the last period is whole")
			return
		test.assertEqual(last["period"], d.month.isoformat())
		test.assertEqual(last["to"], d.today.isoformat())
		previous = last["previous"]
		test.assertEqual(
			(previous["from"], previous["to"]), (d.prev_month.isoformat(), d.boundary.isoformat())
		)
		window = [r for r in rows if between(date_of(r), d.prev_month, d.boundary)]
		test.assertAlmostEqual(previous["values"][metric_key], value(window), places=2)

	return check


@oracle("NC05")
def _(d, user):
	rows = [{"name": n, **c} for n, c in d.customers.items() if not c["disabled"]]

	def created(r):
		return r["creation"].date()

	return main(
		series(rows, created, "month", [count]), check=like_for_like(d, "customers", rows, created, count)
	)


@oracle("NC06")
def _(d, user):
	return main({(): [sum(b["stock_value"] for b in d.bins if d.warehouses[b["warehouse"]] == KAVERI)]})


@oracle("NC09")
def _(d, user):
	of = defaultdict(float)
	for b in d.bins:
		of[d.warehouses[b["warehouse"]]] += b["stock_value"]
	return {
		"main": Expect({}, refused=WAYS),
		"per_currency": Expect({(CURRENCY_OF[c],): [v] for c, v in of.items()}),
		"per_company": Expect({(c,): [v] for c, v in of.items()}),
	}


@oracle("NC07")
def _(d, user):
	lo, hi = calendar(d.today, "current", "month")
	return main({(): [total("qty")([r for r in d.lines(user) if between(r["parent_posting_date"], lo, hi)])]})


@oracle("NC08")
def _(d, user):
	rows = [r for r in d.mine(d.pe, user) if r["payment_type"] == "Receive"]
	return main({(): [total("base_received_amount")(rows)]})


@oracle("RP-A1")
def _(d, user):
	rows = grouped(
		[r for r in d.mine(d.si, user) if pd(r) <= getdate("2026-06-30")],
		by("territory"),
		[avg("grand_total"), count],
	)
	return main(rows, order=top(rows))


@oracle("RP-A3")
def _(d, user):
	cut = datetime.datetime(2026, 2, 1)
	rows = [
		r
		for r in d.mine(d.so, user)
		if r["territory"] in ("North India", "West India")
		and r["status"] != "Cancelled"
		and r["created"] > cut
	]
	return {"rows": Expect({r["name"]: {**r, "order_month": start_of(td(r), "month")} for r in rows})}


@oracle("RP-A4")
def _(d, user):
	rows = [r for r in d.mine(d.so, user) if td(r) >= getdate("2026-08-22")]
	return main(grouped(rows, by("customer"), [total("total_qty")]))


def new_and_returning(d, user, unit):
	everything = d.mine(d.si, user, submitted=False)
	submitted = d.mine(d.si, user)
	first = {}
	for r in submitted:
		first[r["customer"]] = min(first.get(r["customer"], pd(r)), pd(r))
	new = defaultdict(int)
	for day in first.values():
		new[start_of(day, unit)] += 1
	keys = {start_of(pd(r), unit) for r in everything} | set(new)
	out = {}
	for p in periods(min(keys), max(keys), unit):
		billed = len({r["customer"] for r in submitted if start_of(pd(r), unit) == p})
		out[(p,)] = [new.get(p, 0), billed, billed - new.get(p, 0)]
	return main(out)


@oracle("UR34")
def _(d, user):
	return new_and_returning(d, user, "month")


@oracle("RP-B1")
def _(d, user):
	return new_and_returning(d, user, "week")


@oracle("RP-B3")
def _(d, user):
	lo, hi = rolling(d.today, 3, "day")
	rows = [r for r in d.mine(d.si, user) if r["territory"] and between(pd(r), lo, hi)]
	return main(grouped(rows, lambda r: ("credit note" if r["is_return"] else "invoice",), [count]))


@oracle("RP-B5")
def _(d, user):
	statuses = ["Paid", "Overdue", "Unpaid", "Return", "Credit Note Issued"]
	metrics = [where(lambda r, s=s: r["status"] == s, count) for s in statuses]
	return main(series(d.mine(d.si, user), pd, "week", metrics))


@oracle("RP-C3")
def _(d, user):
	rows = [r for r in d.mine(d.si, user) if d.customers[r["customer"]]["territory"] == "South India"]
	return main(
		series(rows, pd, "month", [total("grand_total")]),
		check=like_for_like(d, "billed", rows, pd, total("grand_total")),
	)


@oracle("RP-C4")
def _(d, user):
	lo, hi = rolling(d.today, 45, "day")
	rows = [
		r
		for r in d.mine(d.si, user)
		if d.customers[r["customer"]]["customer_group"] == "Commercial" and between(pd(r), lo, hi)
	]
	metrics = [where(lambda r: r["is_return"] == 0, count), share_paid]
	return main(series(rows, pd, "day", metrics, lo=lo, hi=hi))


@oracle("RP-C5")
def _(d, user):
	# since April 2025 is a period: its months before the first invoice are 0 (ticket 117)
	lo = getdate("2025-04-01")
	rows = [r for r in d.mine(d.si, user) if pd(r) >= lo]
	metrics = [
		where(lambda r: r["outstanding_amount"] == 0, count),
		where(lambda r: r["outstanding_amount"] != 0, count),
	]
	return main(series(rows, pd, "month", metrics, lo=lo, hi=d.today))


@oracle("RP-D1")
def _(d, user):
	lo, hi = rolling(d.today, 4, "week", "week")
	weeks = defaultdict(set)
	for r in d.mine(d.si, user):
		if between(pd(r), lo, hi):
			weeks[r["customer"]].add(start_of(pd(r), "week"))
	out = defaultdict(int)
	for customer, w in weeks.items():
		out[(len(w), d.customers[customer]["customer_group"])] += 1
	return main({k: [v] for k, v in out.items()})


@oracle("RP-D3", "RP-D5")
def _(d, user):
	rows = [
		r
		for r in d.mine(d.si, user)
		if r["status"] in ("Paid", "Overdue") and r["customer_group"] not in ("Government",)
	]

	def check(test, result):
		# this week, in progress, is marked as such
		week = start_of(d.today, "week").isoformat()
		last = max(str(r[0]) for r in result["rows"])
		if last == week and d.today != end_of(d.today, "week"):
			test.assertEqual(result["partial"]["last"]["period"], week)
		else:
			test.assertNotIn("partial", result)

	def days_to_due(rs):
		days = [(r["due_date"] - pd(r)).days for r in rs if r["due_date"]]
		return sum(days) / len(days) if days else None

	metrics = [count, where(lambda r: r["status"] == "Paid", count), share_paid, days_to_due]
	return main(series(rows, pd, "week", metrics), check=check)


@oracle("RP-E2")
def _(d, user):
	end = getdate("2026-10-31")
	invoices = series([r for r in d.mine(d.si, user) if pd(r) <= end], pd, "month", [count], fill=False)
	orders = series([r for r in d.mine(d.so, user) if td(r) <= end], td, "month", [count], fill=False)
	out, before = {}, None
	for p in periods(min(k[0] for k in (*invoices, *orders)), end, "month"):
		now = (invoices.get((p,), [0])[0], orders.get((p,), [0])[0])
		change = (
			[None, None]
			if before is None
			else [div((n - b) * 100, abs(b)) for n, b in zip(now, before, strict=True)]
		)
		out[(p,)] = [now[0], change[0], now[1], change[1]]
		before = now
	return main(out)


@oracle("RP-E3")
def _(d, user):
	rows = [r for r in d.mine(d.si, user) if r["status"] in ("Paid", "Overdue", "Unpaid", "Return")]
	return main(series(rows, pd, "week", [share_paid]))


@oracle("RP-F1")
def _(d, user):
	lo, hi = rolling(d.today, 6, "month", "week")
	rows = [r for r in d.mine(d.si, user) if r["owner"] != "Administrator" and between(pd(r), lo, hi)]
	return main(series(rows, pd, "week", [count], group=by("status"), lo=lo, hi=hi))


@oracle("RP-F3")
def _(d, user):
	lo, hi = calendar(d.today, "previous", "month")
	rows = grouped(
		[r for r in d.mine(d.si, user) if between(pd(r), lo, hi)],
		by("customer"),
		[where(lambda r: r["status"] != "Unpaid", count), mn("posting_date")],
	)
	return main({k: v for k, v in rows.items() if v[0] == 0})


@oracle("RP-F4")
def _(d, user):
	lo, hi = fixed("2025-10-25", "2025-11-30")
	rows = [r for r in d.lines(user) if between(r["parent_posting_date"], lo, hi)]
	metrics = [mx("qty"), mx("rate"), mx("amount"), mx("net_amount")]
	return main(series(rows, lambda r: r["parent_posting_date"], "day", metrics, fill=False))


@oracle("RV01", "RV05")
def _(d, user):
	return main(grouped(this_year(d, user), by("status"), [count, total("base_grand_total")]))


@oracle("RV02")
def _(d, user):
	metrics = [count, total("base_grand_total"), avg("base_grand_total")]
	return main(grouped(d.mine(d.si, user), by("territory", "customer_group"), metrics))


@oracle("RV03")
def _(d, user):
	lo, hi = fixed("2026-10-01", "2026-10-31")
	rows = [r for r in d.lines(user) if between(r["parent_posting_date"], lo, hi)]
	return main(grouped(rows, by("item_group"), [total("qty"), total("base_net_amount")]))


@oracle("RV04")
def _(d, user):
	rows = [r for r in d.mine(d.si, user) if r["is_return"] == 0]
	return main(grouped(rows, by("customer"), [mn("posting_date"), mx("posting_date")]))


@oracle("RV06")
def _(d, user):
	return main(grouped(d.mine(d.si, user), by("territory"), [count, total("base_grand_total")]))


@oracle("RV07")
def _(d, user):
	lo, hi = fixed("2026-11-01", "2026-11-30")
	rows = [r for r in d.mine(d.si, user) if between(pd(r), lo, hi)]
	return main(series(rows, pd, "day", [count], group=by("is_return"), lo=lo, hi=min(hi, d.today)))


@oracle("RV08")
def _(d, user):
	rows = [r for r in d.mine(d.so, user) if r["status"] == "To Deliver and Bill"]
	rows.sort(key=lambda r: (r["delivery_date"], r["name"]))
	return {"rows": Expect({r["name"]: r for r in rows}, order=[r["name"] for r in rows])}


@oracle("SQ01")
def _(d, user):
	rows = grouped(d.mine(d.so, user), by("status"), [count])
	given = ["To Deliver and Bill", "To Bill", "On Hold", "Completed", "Closed"]
	# the values given, in their order, then the others A to Z
	order = [(s,) for s in given if (s,) in rows] + sorted(k for k in rows if k[0] not in given)
	return main(rows, order=order)


@oracle("SQ02")
def _(d, user):
	lo, hi = fixed("2026-01-01", "2026-12-31")
	out = defaultdict(lambda: [0, 0, 0])
	for p in periods(lo, min(hi, d.today), "month"):
		out[(p,)]
	for i, (rows, date_of) in enumerate(((d.qtn, td), (d.so, td), (d.si, pd))):
		for r in d.mine(rows, user):
			if between(date_of(r), lo, hi):
				out[(start_of(date_of(r), "month"),)][i] += 1
	return main(dict(out))


@oracle("SQ03")
def _(d, user):
	lo, hi = fixed("2026-11-01", "2026-11-30")
	return main({(): [total("base_grand_total")([r for r in d.mine(d.si, user) if between(pd(r), lo, hi)])]})


# a sum over two currencies is refused, with its two ways; each way's spec is one of the case's
WAYS = {"per_currency": "per_currency", "per_company": "per_company"}


@oracle("SQ03b")
def _(d, user):
	lo, hi = fixed("2026-11-01", "2026-11-30")
	rows = [r for r in d.mine(d.si, user) if between(pd(r), lo, hi)]
	currencies = {r["currency"] for r in rows}
	return {
		# the dollar invoice is today's: from the 1st of December the fixed November holds only rupees
		"main": Expect({}, refused=WAYS)
		if len(currencies) > 1
		else Expect({(): [total("grand_total")(rows)]}),
		"per_currency": Expect(
			{(c,): [total("grand_total")([r for r in rows if r["currency"] == c])] for c in currencies}
		),
		"per_company": Expect({(COMPANY_OF[user],): [total("base_grand_total")(rows)]}),
	}


@oracle("SQ04")
def _(d, user):
	rows = d.mine(d.si, user)
	of = {c: [r for r in rows if r["company"] == c] for c in (KAVERI, HARBOR)}

	def says_currency(test, result):
		test.assertTrue(result["columns"][0]["currency_group"])

	return {
		"main": Expect({}, refused=WAYS),
		"per_currency": Expect(
			{(CURRENCY_OF[c],): [total("base_grand_total")(of[c])] for c in of}, check=says_currency
		),
		"per_company": Expect({(c,): [total("base_grand_total")(of[c])] for c in of}, check=says_currency),
	}


@oracle("UR01")
def _(d, user):
	return main({(): [len(d.customers)]})


@oracle("UR02")
def _(d, user):
	lo, hi = rolling(d.today, 8, "week", "week")
	rows = [r for r in d.mine(d.si, user) if between(pd(r), lo, hi)]
	return main(series(rows, pd, "week", [count], group=by("territory"), lo=lo, hi=hi))


@oracle("UR03")
def _(d, user):
	lo, hi = fixed("2026-01-01", "2026-12-31")
	metrics = [total("base_grand_total"), total("outstanding_amount")]
	return main(series(in_2026(d, user), pd, "month", metrics, lo=lo, hi=min(hi, d.today)))


@oracle("UR04")
def _(d, user):
	lo, hi = rolling(d.today, 1, "year", "month")
	rows = [r for r in d.mine(d.si, user) if between(pd(r), lo, hi)]
	return main(series(rows, pd, "month", [count], group=by("status"), lo=lo, hi=hi))


@oracle("UR05")
def _(d, user):
	rows = grouped(in_2026(d, user), by("customer"), [total("base_net_total")])
	order = top(rows, limit=15)
	return main({k: rows[k] for k in order}, order=order)


@oracle("UR06")
def _(d, user):
	return main(grouped(in_2026(d, user), by("territory", "customer_group"), [total("base_net_total")]))


@oracle("UR07")
def _(d, user):
	metrics = [count, total("base_net_total"), avg("base_net_total")]
	return main(grouped(in_2026(d, user), by("territory"), metrics))


@oracle("UR08")
def _(d, user):
	lo, hi = fixed("2026-01-01", "2026-12-31")
	rows = [r for r in d.lines(user) if between(r["parent_posting_date"], lo, hi)]
	rows, order = first_and_other(grouped(rows, by("item_code"), [total("base_net_amount")]), 6)
	return main(rows, order=order)


@oracle("UR09")
def _(d, user):
	rows = d.mine(d.si, user)
	return main(
		series(rows, pd, "month", [total("base_net_total")]),
		check=like_for_like(d, "net_sales", rows, pd, total("base_net_total")),
	)


@oracle("UR10")
def _(d, user):
	rows = this_year(d, user)
	metrics = [count, total("base_grand_total"), avg("base_grand_total"), total("outstanding_amount")]
	return main({(): [m(rows) for m in metrics]})


@oracle("UR11")
def _(d, user):
	rows = in_2026(d, user)
	metrics = [count, total("base_net_total"), avg("base_net_total")]
	return {
		"table": Expect(grouped(rows, by("territory"), metrics)),
		"total": Expect({(): [m(rows) for m in metrics]}),
	}


@oracle("UR14")
def _(d, user):
	rows = [r for r in d.mine(d.si, user) if r["status"] == "Overdue" or r["outstanding_amount"] > 100000]
	return {"main": Expect({(): [len(rows)]}), "any": Expect({(): [len(rows)]})}


@oracle("RP-C1")
def _(d, user):
	lo, hi = fixed("2026-07-01", "2026-12-31")
	rows = [
		r
		for r in d.mine(d.si, user)
		if r["status"] == "Paid"
		and r["is_return"] == 0
		and d.customers[r["customer"]]["territory"] == "South India"
		and r["due_date"]
		and between(r["due_date"], lo, hi)
	]

	def net(rs):
		return sum((r["grand_total"] - r["discount_amount"]) * r["conversion_rate"] for r in rs)

	return main(series(rows, lambda r: r["due_date"], "month", [net], lo=lo, hi=hi))


@oracle("UR12")
def _(d, user):
	rows = [
		r
		for r in d.mine(d.si, user)
		if "Trading" in r["customer"]
		and r["territory"] not in ("Rest Of The World",)
		and r["due_date"]
		and r["base_grand_total"] >= 100000
	]
	return main({(): [len(rows), total("base_grand_total")(rows)]})


@oracle("UR13")
def _(d, user):
	def since(start):
		return Expect({(): [len([r for r in d.mine(d.si, user) if between(pd(r), start, d.today)])]})

	# today less the span
	return {
		"30_days": since(d.today - relativedelta(days=30)),
		"90_days": since(d.today - relativedelta(days=90)),
		# with this month to date: from the 1st of the month five before this one
		"6_months": since(start_of(d.today - relativedelta(months=5), "month")),
	}


@oracle("UR15")
def _(d, user):
	def size(r):
		v = r["base_grand_total"]
		return ("Small",) if v <= 99999.99 else ("Medium",) if v <= 499999.99 else ("Large",)

	return main(grouped(in_2026(d, user), size, [count]))


@oracle("UR17")
def _(d, user):
	metrics = [
		total("base_grand_total"),
		total("base_net_total"),
		lambda rs: total("base_grand_total")(rs) - total("base_net_total")(rs),
	]
	tax = [lambda rs: sum(r["base_grand_total"] - r["base_net_total"] for r in rs)]
	return {
		"main": Expect(series(d.mine(d.si, user), pd, "month", metrics)),
		"arithmetic": Expect(series(d.mine(d.si, user), pd, "month", tax)),
	}


@oracle("UR20")
def _(d, user):
	rows = [r for r in d.mine(d.si, user) if r["is_return"] == 0]
	return main(series(rows, pd, "month", [share_paid]))


@oracle("UR21")
def _(d, user):
	return main(series(d.mine(d.si, user), pd, "month", [distinct("customer")]))


@oracle("UR22")
def _(d, user):
	def rate(rs):
		billed = total("base_grand_total")(rs)
		return div((billed - total("outstanding_amount")(rs)), billed) * 100 if billed else None

	return main(series(d.mine(d.si, user), pd, "month", [rate]))


@oracle("UR23")
def _(d, user):
	lo, hi = fixed("2026-01-01", "2026-12-31")
	rows = [r for r in d.lines(user) if between(r["parent_posting_date"], lo, hi)]

	def stock(r):
		return (d.items[r["item_code"]]["is_stock_item"] if r["item_code"] else None,)

	return main(grouped(rows, stock, [total("base_net_amount")]))


def parent_territory(d):
	return lambda r: (d.territories[d.customers[r["customer"]]["territory"]],)


@oracle("UR24")
def _(d, user):
	return main(grouped(in_2026(d, user), parent_territory(d), [total("base_net_total")]))


def market(d):
	return lambda r: ("Domestic" if parent_territory(d)(r) == ("India",) else "Export",)


@oracle("UR25")
def _(d, user):
	return main(grouped(in_2026(d, user), market(d), [count]))


@oracle("RP-C2")
def _(d, user):
	lo, hi = rolling(d.today, 12, "month", "month")
	rows = [
		r
		for r in d.mine(d.si, user)
		if r["status"] == "Paid"
		and d.customers[r["customer"]]["customer_group"] == "Commercial"
		and r["due_date"]
		and between(r["due_date"], max(lo, getdate("2025-04-01")), hi)
	]

	def region(r):
		near = d.customers[r["customer"]]["territory"] in ("North India", "South India")
		return ("North and South" if near else "West and the rest",)

	def net(rs):
		return sum((r["grand_total"] - r["discount_amount"]) * r["conversion_rate"] for r in rs)

	def check(test, result):
		# in the company's currency, as `currency` says, not in the invoice's
		column = next(c for c in result["columns"] if c["name"] == "net")
		test.assertEqual(column.get("currency"), CURRENCY_OF[COMPANY_OF[user]])

	return main(
		series(rows, lambda r: r["due_date"], "month", [net], group=region, lo=lo, hi=d.today), check=check
	)


@oracle("RP-B4")
def _(d, user):
	lo, hi = rolling(d.today, 100, "week", "week")

	def active_on(r):
		return r["due_date"] or pd(r)

	rows = [
		r
		for r in d.mine(d.si, user)
		if pd(r) >= getdate("2025-04-01")
		and (r["customer_group"] == "Commercial" or r["territory"] == "North India")
		and between(active_on(r), lo, hi)
	]

	def app(r):
		first = next((v for v in (r["sales_partner"], r["territory"]) if is_set(v)), None)
		return (first,)

	return main(series(rows, active_on, "week", [count], group=app, lo=lo, hi=hi))


@oracle("RP-B2")
def _(d, user):
	lo, hi = rolling(d.today, 4, "month")
	rows = [
		r
		for r in d.mine(d.si, user)
		if r["status"] in ("Paid", "Overdue")
		and r["customer_group"] != "Government"
		and r["grand_total"] <= 100000
		and between(pd(r), lo, hi)
	]
	out = {}
	for r in rows:
		out[r["name"]] = {
			**r,
			"overall_group": "L1" if r["territory"] in ("North India", "South India") else "L2",
			"posting_week": start_of(pd(r), "week"),
			"days_to_due": (r["due_date"] - pd(r)).days if r["due_date"] else None,
		}
	return {"rows": Expect(out)}


@oracle("UR26")
def _(d, user):
	lo, hi = fixed("2026-01-01", "2026-12-31")
	rows = [r for r in d.lines(user) if between(r["parent_posting_date"], lo, hi)]
	metric = where(lambda r: r["item_group"] == "Power Tools", distinct("parent"))
	return main(
		series(rows, lambda r: r["parent_posting_date"], "month", [metric], lo=lo, hi=min(hi, d.today))
	)


@oracle("UR27")
def _(d, user):
	orders, invoices = d.mine(d.so, user), d.mine(d.si, user)
	return main(
		{
			(name,): [
				len([r for r in orders if r["customer"] == name]),
				total("base_net_total")([r for r in invoices if r["customer"] == name]),
			]
			for name in d.customers
		}
	)


def invoices_per_customer(d, user):
	n = defaultdict(int)
	for r in d.mine(d.si, user):
		n[r["customer"]] += 1
	return n


@oracle("UR28")
def _(d, user):
	return main({(): [sum(1 for n in invoices_per_customer(d, user).values() if n > 20)]})


@oracle("UR29")
def _(d, user):
	n = list(invoices_per_customer(d, user).values())
	ranges = defaultdict(int)
	for v in n:
		ranges["1-5" if v <= 5 else "6-20" if v <= 20 else "More than 20"] += 1
	return {
		"average": Expect({(): [sum(n) / len(n)]}),
		"ranges": Expect(
			{(k,): [v] for k, v in ranges.items()},
			order=[(k,) for k in ("1-5", "6-20", "More than 20") if k in ranges],
		),
	}


@oracle("UR30")
def _(d, user):
	months = grouped(
		in_2026(d, user), lambda r: (r["customer"], start_of(pd(r), "month")), [total("base_net_total")]
	)
	out = defaultdict(int)
	for (customer, _month), (billed,) in months.items():
		out[(customer,)] += billed > 1000000
	return main({k: [v] for k, v in out.items()})


@oracle("UR31")
def _(d, user):
	lo, hi = fixed("2026-01-01", "2026-12-31")
	mine = in_2026(d, user)
	rows = series(mine, pd, "month", [total("base_net_total")], lo=lo, hi=min(hi, d.today))
	# January against December, which the range leaves out (R511): a sum of nothing is 0 once
	# there were rows, and no value before the first
	earlier = [r for r in d.mine(d.si, user) if getdate(pd(r)) < lo]
	december = [r for r in earlier if getdate(pd(r)) >= lo - relativedelta(months=1)]
	before = sum(r["base_net_total"] or 0 for r in december) if earlier else None
	out = {}
	for k in sorted(rows):
		v = rows[k][0]
		month = getdate(k[0])
		day = datetime.timedelta(days=1)
		if before is not None and month <= d.today < month + relativedelta(months=1) - day:
			# the running month against the same days of the one before (R491)
			first = month - relativedelta(months=1)
			last = min(first + (d.today - month), month - day)
			before = sum(r["base_net_total"] or 0 for r in mine if first <= getdate(pd(r)) <= last)
		out[k] = [
			v,
			None if before is None else v - before,
			None if before is None else div((v - before) * 100, abs(before)),
		]
		before = v
	return main(out)


def fiscal_year_of(day, filters):
	"""The suite's `analytics_fiscal_year`: Kaveri Traders' year starts on 1 April, when a filter
	names it; the others are answered by no app, so they read the calendar year."""
	if {f[2] for f in filters if f[0] == "company" and f[1] == "="} != {KAVERI}:
		return None
	day = getdate(day)
	start = datetime.date(day.year if day.month >= 4 else day.year - 1, 4, 1)
	return start, start + relativedelta(years=1) - datetime.timedelta(days=1)


@oracle("UR32")
def _(d, user):
	def running(lo, hi):
		rows = [r for r in d.mine(d.si, user) if between(pd(r), lo, hi)]
		rows = series(rows, pd, "month", [total("base_net_total")], lo=lo, hi=min(hi, d.today))
		out, so_far = {}, 0
		for k in sorted(rows):
			so_far += rows[k][0]
			out[k] = [so_far]
		return out

	return {
		"main": Expect(running(*calendar(d.today, "current", "year"))),
		"kaveri": Expect(running(*fiscal_year_of(d.today, [["company", "=", KAVERI]]))),
	}


@oracle("UR35")
def _(d, user):
	now = now_datetime()
	hour = now.replace(minute=0, second=0, microsecond=0)
	start = hour - datetime.timedelta(hours=24)
	counts = {start + datetime.timedelta(hours=h): 0 for h in range(25)}
	for job in d.jobs:
		if start <= job["creation"] <= now:
			counts[job["creation"].replace(minute=0, second=0, microsecond=0)] += 1

	def hours(test, result):
		period = result["columns"][0]
		test.assertEqual(
			(period["fieldtype"], period["time_zone"]), ("Datetime", frappe.utils.get_system_timezone())
		)
		test.assertEqual(result["partial"]["last"]["period"], hour.strftime("%Y-%m-%d %H:00:00"))

	return main({(k.strftime("%Y-%m-%d %H:00:00"),): [v] for k, v in counts.items()}, check=hours)


@oracle("UR33")
def _(d, user):
	rows = grouped(this_year(d, user), by("territory"), [total("base_net_total")])
	whole = sum(v[0] for v in rows.values())
	return main({k: [v[0] * 100 / whole] for k, v in rows.items()})


@oracle("UR37")
def _(d, user):
	lo, hi = rolling(d.today, 12, "week", "week")
	rows = [r for r in d.mine(d.si, user) if between(pd(r), lo, hi)]
	# the five customers of most invoices over the 12 weeks, a tie A to Z; the rest as one, "Other"
	whole = grouped(rows, by("customer"), [count])
	first = set(sorted(whole, key=lambda k: (-whole[k][0], k))[:5])

	def customer(r):
		return (r["customer"],) if (r["customer"],) in first else ("Other",)

	return main(series(rows, pd, "week", [count], group=customer, lo=lo, hi=hi))


@oracle("UR38")
def _(d, user):
	return {
		"area": ORACLES["DK02"](d, user)["main"],
		"table": ORACLES["RV02"](d, user)["main"],
	}


@oracle("UR39")
def _(d, user):
	rows = [r for r in this_year(d, user) if r["territory"] in ("North India", "South India")]
	return main(grouped(rows, by("territory"), [total("base_net_total")]))


@oracle("UR40")
def _(d, user):
	lo, hi = fixed("2026-10-01", "2026-10-31")
	invoices = [r for r in d.mine(d.si, user) if r["customer"] == JAIPUR and between(pd(r), lo, hi)]
	# the dashboard's customer reaches Payment Entry through its party, of the type Customer: not the
	# partner of the same name
	payments = [
		r
		for r in d.mine(d.pe, user)
		if r["payment_type"] == "Receive"
		and r["party"] == JAIPUR
		and r["party_type"] == PREFIX + "Customer"
		and between(pd(r), lo, hi)
	]

	def reached(test, result):
		test.assertEqual(result["skipped_filters"], [])

	return {
		"invoices": Expect({(): [total("base_net_total")(invoices)]}, check=reached),
		"payments": Expect({(): [total("base_received_amount")(payments)]}, check=reached),
	}


# comparing


def _norm(v):
	if isinstance(v, datetime.datetime):
		return v.isoformat()
	if isinstance(v, datetime.date):
		return v.isoformat()
	if isinstance(v, Decimal):
		return float(v)
	return v


def _same(a, b) -> bool:
	if a is None or b is None:
		return a is None and b is None
	if isinstance(a, str) or isinstance(b, str):
		return a == b
	return abs(float(a) - float(b)) <= max(0.005, abs(float(b)) * 1e-9)


def _future(entry, today) -> datetime.date | None:
	"""The end of a fixed range that runs on past today's period, on a time series the engine fills."""
	spec = entry["spec"]
	interval = (spec.get("time") or {}).get("interval")
	r = (entry.get("options") or {}).get("time_range") or (spec.get("time") or {}).get("range") or {}
	if not interval or not r.get("to"):
		return None
	# a due date runs past today: its later periods hold rows of their own
	if any(p.get("date_field") == "due_date" for m in spec["metrics"] for p in [m, *m.get("parts", [])]):
		return None
	end = getdate(r["to"])
	return end if start_of(today, interval) + STEP[interval] <= end else None


class TestCases(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		# the suite's own fiscal years, whatever app the site has
		cls.enterClassContext(
			cls.patch_hooks({"analytics_fiscal_year": ["frappe.analytics.tests.test_cases.fiscal_year_of"]})
		)
		cls.cases = {c["id"]: c for c in load_cases()}
		cls.data = Data(getdate())
		cls.drop()
		if not frappe.db.exists("Role", ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": ROLE}).insert()
		for name, fields, kw in doctypes():
			make_doctype(name, fields, **kw)
		cls.insert(cls.data)
		for key, email in USERS.items():
			user = frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": f"CS {key}", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
			# reads the case's Charts and Dashboards, as a dashboard's reader does
			user.add_roles(ROLE, "Desk User")
			if COMPANY_OF[key]:
				add_user_permission(PREFIX + "Company", COMPANY_OF[key], email, ignore_permissions=True)
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		cls.drop()
		frappe.db.commit()
		super().tearDownClass()

	@classmethod
	def drop(cls):
		for email in USERS.values():
			frappe.db.delete("User Permission", {"user": email})
			frappe.delete_doc("User", email, force=True, ignore_missing=True)
		for name, _fields, _kw in reversed(doctypes()):
			drop_doctype(name)
		frappe.delete_doc("Role", ROLE, force=True, ignore_missing=True)

	@staticmethod
	def insert(d: Data):
		cs = PREFIX

		def new(doctype, name=None, **values):
			doc = frappe.get_doc({"doctype": cs + doctype, **({"__newname": name} if name else {}), **values})
			return doc.insert()

		for company, currency in CURRENCY_OF.items():
			new("Company", company, default_currency=currency)
		parents = {parent for _name, parent in TERRITORIES}
		for name, parent in TERRITORIES:
			new("Territory", name, parent_territory=parent, is_group=int(name in parents))
		for name in ("Commercial", "Retail", "Government"):
			new("Customer Group", name)
		# a partner of the same name as a customer: a payment from it is not the customer's
		for name in ("North Agents", "South Partners", JAIPUR):
			new("Sales Partner", name)
		for name in ("Power Tools", "Hand Tools", "Services"):
			new("Item Group", name)
		for code, group, stock in ITEMS:
			new("Item", code, item_group=group, is_stock_item=stock)
		for name, company in WAREHOUSES:
			new("Warehouse", name, company=company)
		for name, c in d.customers.items():
			new(
				"Customer",
				name,
				territory=c["territory"],
				customer_group=c["customer_group"],
				disabled=c["disabled"],
			)
			frappe.db.set_value(cs + "Customer", name, "creation", c["creation"], update_modified=False)
		for b in d.bins:
			new("Bin", **b)

		def submitted(doctype, row, skip=()):
			values = {k: v for k, v in row.items() if k not in ("docstatus", "owner", "creation", *skip)}
			doc = new(doctype, docstatus=min(row["docstatus"], 1), **values)
			if row["docstatus"] == 2:
				doc.cancel()
			row["name"] = doc.name
			return doc

		for row in d.si:
			doc = submitted("Sales Invoice", row, skip=("_assign", "_user_tags"))
			frappe.db.set_value(
				doc.doctype,
				doc.name,
				{
					"owner": row["owner"],
					"_assign": row["_assign"],
					"_user_tags": row["_user_tags"],
					# an empty text as it is, not as the form would store it
					"sales_partner": row["sales_partner"],
				},
				update_modified=False,
			)
		for row in d.so:
			doc = submitted("Sales Order", row)
			if row["sales_partner"] == "":
				frappe.db.set_value(doc.doctype, doc.name, "sales_partner", "", update_modified=False)
			if row["creation"]:
				frappe.db.set_value(doc.doctype, doc.name, "creation", row["creation"], update_modified=False)
			row["created"] = row["creation"] or frappe.db.get_value(doc.doctype, doc.name, "creation")
		for doctype, rows in (("Quotation", d.qtn), ("Purchase Order", d.po), ("Payment Entry", d.pe)):
			for row in rows:
				submitted(doctype, row)
		for row in d.jobs:
			doc = new("Scheduled Job Log", status=row["status"])
			frappe.db.set_value(doc.doctype, doc.name, "creation", row["creation"], update_modified=False)

	def tearDown(self):
		frappe.set_user("Administrator")

	def query(self, entry, user, case_id=None):
		dashboard = self.cases[case_id].get("dashboard") if case_id else None
		if dashboard:
			return self.on_dashboard(case_id, entry, user)
		frappe.set_user(USERS[user])
		options = entry.get("options") or {}
		try:
			return page_api.query(
				fixture_spec(entry["spec"]),
				filters=options.get("filters"),
				time_range=options.get("time_range"),
				compare_to_date=options.get("compare_to_date", False),
			)
		finally:
			frappe.set_user("Administrator")

	def saved_chart(self, title, chart_type, spec) -> str:
		"""A Chart of the case's spec, saved as Administrator, deleted after the test."""
		doc = frappe.get_doc(
			{"doctype": "Chart", "chart_name": title, "chart_type": chart_type, "spec": json.dumps(spec)}
		).insert()
		self.addCleanup(frappe.delete_doc, "Chart", doc.name, force=True)
		return doc.name

	def case_dashboard(self, case_id) -> tuple[str, dict]:
		"""The case's dashboard with each of its specs as a card, saved as Administrator, and its
		charts by spec name. Made once per test."""
		made = getattr(self, "_dashboards", {})
		self._dashboards = made
		if case_id not in made:
			case = self.cases[case_id]
			charts = {
				e["name"]: self.saved_chart(
					f"{case_id} {e['name']}", e["chart_type"], fixture_spec(e["spec"])
				)
				for e in case["specs"]
			}
			d = case["dashboard"]
			doc = frappe.get_doc(
				{
					"doctype": "Dashboard",
					"dashboard_name": f"{case_id} {frappe.generate_hash(length=6)}",
					"time_interval": d.get("time_interval"),
					"filters_json": json.dumps(
						{"version": 1, "filters": fixture_filters(d.get("filters_json") or [])}
					),
					"items": [{"item_type": "Chart", "chart": c} for c in charts.values()],
				}
			).insert()
			self.addCleanup(frappe.delete_doc, "Dashboard", doc.name, force=True)
			made[case_id] = doc.name, charts
		return made[case_id]

	def on_dashboard(self, case_id, entry, user):
		"""A card of the case's dashboard as its reader reads it, with the case's request."""
		dashboard, charts = self.case_dashboard(case_id)
		options = entry.get("options") or {}
		frappe.set_user(USERS[user])
		try:
			out = page_api.get_chart_data(
				charts[entry["name"]],
				filters=options.get("filters"),
				time_range=options.get("time_range"),
				dashboard=dashboard,
				interval=options.get("interval"),
			)
		finally:
			frappe.set_user("Administrator")
		self.assertNotIn("locked", out)
		return out["result"]

	def entry(self, case_id, name):
		return next(e for e in self.cases[case_id]["specs"] if e["name"] == name)

	def expected(self, case_id, name, user) -> Expect:
		expect = ORACLES[case_id](self.data, user)[name]
		if expect.refused is not None:
			return expect
		# a fixture that answers nothing but zeros would not tell a right engine from a wrong one
		values = [v for vs in expect.rows.values() for v in (vs if isinstance(vs, list) else [vs])]
		self.assertTrue(
			any(v not in (0, None) for v in values), f"{case_id} {name}: the fixtures give no answer to check"
		)
		return expect

	def check_spec(self, case_id, name, user):
		entry = self.entry(case_id, name)
		expect = self.expected(case_id, name, user)
		result = self.query(entry, user, case_id)
		label = f"{case_id} {name} as {user}"
		if expect.refused is not None:
			self.assertEqual(result["rows"], [], label)
			ways = {w["way"]: w["spec"] for w in result["refused"]["ways"]}
			want = {
				way: dump(parse(fixture_spec(self.entry(case_id, spec)["spec"])))
				for way, spec in expect.refused.items()
			}
			self.assertEqual(ways, want, label)
			return
		dims = sum(1 for c in result["columns"] if c["kind"] != "metric")
		rows = result["rows"]
		got = {}
		for row in rows:
			key = tuple(_norm(v) for v in row[:dims])
			self.assertNotIn(key, got, f"{label}: the group {key} comes twice")
			got[key] = [_norm(v) for v in row[dims:]]
		want = {tuple(_norm(v) for v in k): [_norm(v) for v in vs] for k, vs in expect.rows.items()}
		missing = sorted(set(want) - set(got), key=repr)
		extra = sorted(set(got) - set(want), key=repr)
		self.assertFalse(missing or extra, f"{label}: groups missing {missing}, groups not expected {extra}")
		wrong = {
			k: (got[k], want[k])
			for k in want
			if len(got[k]) != len(want[k]) or not all(map(_same, got[k], want[k]))
		}
		self.assertFalse(wrong, f"{label}: (engine, expected) {wrong}")
		if expect.order is not None:
			order = [tuple(_norm(v) for v in row[:dims]) for row in rows]
			self.assertEqual(order, [tuple(_norm(v) for v in k) for k in expect.order], f"{label}: order")
		if expect.check:
			expect.check(self, result)

	def check_no_period_after_today(self, case_id, name, user):
		entry = self.entry(case_id, name)
		if not _future(entry, self.data.today):
			self.skipTest("the range ends in today's period or before: no period after today to leave out")
		result = self.query(entry, user, case_id)
		after = [r[0] for r in result["rows"] if r[0] and getdate(r[0]) > self.data.today]
		self.assertEqual(after, [], f"{case_id} {name}: periods after today")

	def test_a_range_past_today_fills_no_period_after_today(self):
		"""A range that ends after today is filled up to today's period, which is marked as in
		progress, on a range made from today: it does not age with the calendar as the cases' fixed
		2026 ranges do."""
		today = self.data.today
		start = start_of(today, "month")
		end = start + relativedelta(months=2) - datetime.timedelta(days=1)
		entry = {
			"spec": {
				"version": 1,
				"metrics": [
					{
						"key": "count",
						"label": "Count",
						"doctype": "Sales Invoice",
						"aggregate": "count",
						"date_field": "posting_date",
					}
				],
				"time": {"interval": "month", "range": {"from": str(start), "to": str(end)}},
				"filters": [["docstatus", "=", 1]],
			}
		}
		result = self.query(entry, "kaveri")
		periods = [getdate(r[0]) for r in result["rows"]]
		self.assertEqual(periods, [start])
		if today != end_of(today, "month"):
			self.assertEqual(result["partial"]["last"]["period"], str(start))
			self.assertEqual(result["partial"]["last"]["to"], str(today))

	def by_each_spec(self, metrics, **spec):
		return fixture_spec(
			{
				"version": 1,
				"metrics": metrics,
				"group_by": [{"field": "_assign", "each": True, "key": "assigned_to"}],
				"time": {"range": {"from": "2026-01-01", "to": "2026-12-31"}},
				"filters": [["docstatus", "=", 1]],
				**spec,
			}
		)

	def test_each_member_adds_up_counts_sums_and_extremes(self):
		count_ = {
			"key": "n",
			"label": "N",
			"doctype": "Sales Invoice",
			"aggregate": "count",
			"date_field": "posting_date",
		}
		net = {**count_, "key": "net", "label": "Net", "aggregate": "sum", "field": "base_net_total"}
		low = {**net, "key": "low", "label": "Low", "aggregate": "min"}
		high = {**net, "key": "high", "label": "High", "aggregate": "max"}
		frappe.set_user(USERS["kaveri"])
		result = page_api.query(self.by_each_spec([count_, net, low, high]))
		rows = in_2026(self.data, "kaveri")
		want = defaultdict(list)
		for r in rows:
			for m in assigned(r):
				want[m].append(r["base_net_total"])
		got = {row[0]: row[1:] for row in result["rows"]}
		self.assertEqual(set(got), set(want))
		for member, values in want.items():
			self.assertEqual(got[member][0], len(values), member)
			for value, expected in zip(got[member][1:], (sum(values), min(values), max(values)), strict=True):
				self.assertTrue(_same(value, expected), (member, value, expected))
		# Administrator's list names a member twice: the invoice counts once for them
		self.assertIn("Administrator", got)

		# the database cannot cut the groups before they are split: the top two members by count
		top_two = page_api.query(
			self.by_each_spec([count_], order_by=[{"by": "n", "order": "desc"}], limit=2)
		)
		counts = sorted(((len(v), m) for m, v in want.items()), key=lambda x: -x[0])[:2]
		self.assertEqual([r[1] for r in top_two["rows"]], [c for c, _m in counts])

	def test_each_member_refuses_what_does_not_add_up(self):
		frappe.set_user(USERS["kaveri"])
		base = {
			"key": "v",
			"label": "Average net",
			"doctype": "Sales Invoice",
			"field": "base_net_total",
			"date_field": "posting_date",
		}
		for aggregate in ("avg", "count_distinct"):
			with self.assertRaises(frappe.ValidationError) as caught:
				page_api.query(self.by_each_spec([{**base, "aggregate": aggregate}]))
			self.assertIn("cannot be read by each of Assigned To", str(caught.exception))
		with self.assertRaises(frappe.ValidationError) as caught:
			page_api.query(self.by_each_spec([{**base, "aggregate": "sum", "show_as": "share_of_total"}]))
		self.assertIn("share of the total", str(caught.exception))
		# a child table is neither assigned nor tagged
		line = {"key": "n", "label": "N", "doctype": "Sales Invoice Item", "aggregate": "count"}
		with self.assertRaises(frappe.ValidationError) as caught:
			page_api.query(self.by_each_spec([{**line, "parent_doctype": "Sales Invoice"}], time=None))
		self.assertIn("has no Assigned To", str(caught.exception))
		frappe.clear_last_message()

	def test_the_rows_behind_a_member_and_behind_none(self):
		count_ = {"key": "n", "label": "N", "doctype": "Sales Invoice", "aggregate": "count"}
		spec = self.by_each_spec([{**count_, "date_field": "posting_date"}])
		frappe.set_user(USERS["kaveri"])
		result = page_api.query(spec)
		self.assertIn(None, [r[0] for r in result["rows"]])
		for member, n in result["rows"]:
			point = {"metric": "n", "group": {"assigned_to": member}}
			behind = page_api.get_point_rows(spec, "n", point, 0, 500)
			self.assertEqual(behind["total"], n, member)
		# tags: a tag alone, first, between two commas, or last, and not a longer tag it starts
		tags = fixture_spec({**spec, "group_by": [{"field": "_user_tags", "each": True, "key": "tags"}]})
		for tag, n in page_api.query(tags)["rows"]:
			behind = page_api.get_point_rows(tags, "n", {"metric": "n", "group": {"tags": tag}}, 0, 500)
			self.assertEqual(behind["total"], n, tag)

	def test_an_hour_is_read_from_a_datetime(self):
		entry = self.entry("UR35", "main")
		frappe.set_user(USERS["admin"])
		dated = json.loads(json.dumps(fixture_spec(self.entry("UR13", "30_days")["spec"])))
		dated["time"] = {"interval": "hour", "range": {"last": 24, "unit": "hour"}}
		with self.assertRaises(frappe.ValidationError) as caught:
			page_api.query(dated)
		self.assertIn("holds days", str(caught.exception))
		frappe.clear_last_message()
		# each hour against the hour before, and the rows behind an hour
		changes = fixture_spec(entry["spec"])
		changes["metrics"] = [{**changes["metrics"][0], "show_as": "change"}]
		plain = {r[0]: r[1] for r in page_api.query(fixture_spec(entry["spec"]))["rows"]}
		hours = sorted(plain)
		for row in page_api.query(changes)["rows"]:
			i = hours.index(row[0])
			self.assertEqual(row[1], plain[row[0]] - plain[hours[i - 1]] if i else None, row[0])
		busiest = max(hours, key=lambda h: plain[h])
		behind = page_api.get_point_rows(
			fixture_spec(entry["spec"]), "runs", {"metric": "runs", "time": busiest}
		)
		self.assertEqual(behind["total"], plain[busiest])

	def test_a_dashboards_company_filter_reads_that_companys_fiscal_year(self):
		entry = self.entry("UR32", "main")
		frappe.set_user(USERS["kaveri"])
		calendar_year = page_api.query(fixture_spec(entry["spec"]))
		self.assertEqual(calendar_year["covers"]["from"], str(start_of(self.data.today, "year")))
		filtered = page_api.query(fixture_spec(entry["spec"]), filters=[["company", "=", KAVERI]])
		start, _end = fiscal_year_of(self.data.today, [["company", "=", KAVERI]])
		self.assertEqual(filtered["covers"]["from"], str(start))
		# a Company filter every number holds names the year too
		held = fixture_spec(entry["spec"])
		held["metrics"] = [{**m, "filters": [["company", "=", KAVERI]]} for m in held["metrics"]]
		self.assertEqual(page_api.query(held)["covers"]["from"], str(start))

	# new columns and any of these

	def count_of(self, filters, calculated=(), user="kaveri", doctype="Sales Invoice"):
		spec = fixture_spec(
			{
				"version": 1,
				"calculated": list(calculated),
				"metrics": [{"key": "n", "label": "N", "doctype": doctype, "aggregate": "count"}],
				# one company: one currency
				"filters": [["docstatus", "=", 1], ["company", "=", KAVERI], *filters],
			}
		)
		frappe.set_user(USERS[user])
		try:
			return page_api.query(spec)["rows"][0][0]
		finally:
			frappe.set_user("Administrator")

	def test_a_computed_zero_is_set(self):
		"""Days between of 0 is a real 0: only a missing date leaves it empty, at the top, in a group
		and behind its point."""
		days = {"key": "days", "label": "Days", "days_between": ["transaction_date", "delivery_date"]}
		orders = [r for r in self.data.mine(self.data.so, "kaveri")]
		same_day = sum(1 for r in orders if r["delivery_date"] == r["transaction_date"])
		undated = sum(1 for r in orders if not r["delivery_date"])
		self.assertEqual((same_day, undated), (1, 1))
		self.assertEqual(self.count_of([["days", "=", 0]], [days], doctype="Sales Order"), same_day)
		self.assertEqual(self.count_of([["days", "is", "not set"]], [days], doctype="Sales Order"), undated)
		spec = fixture_spec(
			{
				"version": 1,
				"calculated": [days],
				"metrics": [{"key": "n", "label": "N", "doctype": "Sales Order", "aggregate": "count"}],
				"group_by": ["days"],
				"filters": [["docstatus", "=", 1]],
			}
		)
		frappe.set_user(USERS["kaveri"])
		groups = {r[0]: r[1] for r in page_api.query(spec)["rows"]}
		self.assertEqual((groups[0], groups[None]), (same_day, undated))
		for value in (0, None):
			behind = page_api.get_point_rows(spec, "n", {"metric": "n", "group": {"days": value}}, 0, 500)
			self.assertEqual(behind["total"], groups[value], value)

	def test_a_filter_counts_the_same_inside_any(self):
		"""One filter, one meaning: each counts the rows at the top that it counts as a side of an any
		whose other side holds for none, and as the when of an if."""
		app = {"key": "app", "label": "App", "first_set": ["sales_partner", "territory"]}
		nothing = ["customer", "=", "No such customer"]
		for f in (
			["sales_partner", "is", "not set"],
			["sales_partner", "is", "set"],
			["discount_amount", "is", "not set"],
			["due_date", "is", "not set"],
			["status", "in", ["Paid", "Overdue"]],
			["status", "not in", ["Paid"]],
			["customer", "like", "%Timber%"],
			["posting_date", "between", ["2026-01-01", "2026-06-30"]],
			["posting_date", "timespan", "last 30 days"],
			["grand_total", ">", 100000],
			["customer.territory", "=", "North India"],
			["customer.customer_group", "is", "set"],
			["territory", "!=", "North India"],
			["app", "=", "North Agents"],
			["app", "is", "not set"],
		):
			with self.subTest(f):
				top = self.count_of([f], [app])
				self.assertEqual(self.count_of([{"any": [f, nothing]}], [app]), top)
				self.assertEqual(self.count_of([{"any": [nothing, {"all": [f, f]}]}], [app]), top)
				when = {"key": "hit", "label": "Hit", "if": [{"when": [f], "then": "yes"}]}
				self.assertEqual(self.count_of([["hit", "=", "yes"]], [app, when]), top)
		self.assertGreater(self.count_of([["app", "is", "not set"]], [app]), 0)

	def test_any_of_names_the_record_a_user_may_not_see(self):
		spec = fixture_spec(
			{
				"version": 1,
				"metrics": [{"key": "n", "label": "N", "doctype": "Sales Invoice", "aggregate": "count"}],
				"filters": [{"any": [["company", "=", HARBOR], ["status", "=", "Paid"]]}],
			}
		)
		frappe.set_user(USERS["kaveri"])
		result = page_api.query(spec)
		self.assertEqual([(e["field"], e["value"]) for e in result["not_permitted"]], [("company", HARBOR)])

	def test_first_set_passes_over_a_number_that_is_not_set(self):
		"""Frappe stores an unfilled number as 0, and `is set` reads it so: a first set falls past it.
		A first set of an amount is in its currency: summed per currency, never ₹ and $ in one."""
		column = {"key": "off", "label": "Off", "first_set": ["discount_amount"], "else": 7}
		spec = fixture_spec(
			{
				"version": 1,
				"calculated": [column],
				"metrics": [
					{"key": "s", "label": "S", "doctype": "Sales Invoice", "aggregate": "sum", "field": "off"}
				],
				"filters": [["docstatus", "=", 1]],
			}
		)
		frappe.set_user(USERS["kaveri"])
		self.assertEqual(page_api.query(spec)["refused"]["reason"], "several_currencies")
		got = dict(page_api.query({**spec, "group_by": ["currency"]})["rows"])
		rows = self.data.mine(self.data.si, "kaveri")
		self.assertTrue(
			any(not r["discount_amount"] for r in rows) and any(r["discount_amount"] for r in rows)
		)
		want = {}
		for r in rows:
			want[r["currency"]] = want.get(r["currency"], 0) + (r["discount_amount"] or 7)
		self.assertEqual(got.keys(), want.keys())
		for currency, total in want.items():
			self.assertTrue(_same(got[currency], total), (currency, got[currency], total))

	def test_a_text_column_trims_and_is_never_empty_text(self):
		"""A word of a text is read after its leading spaces; an empty text is not set. Lowered, the
		groups are the same on every database."""
		group = PREFIX + "Customer Group"
		for name, text in (("Commercial", " Acme Ltd"), ("Retail", "ACME corp"), ("Government", "")):
			frappe.db.set_value(group, name, "description", text, update_modified=False)
		count_ = {"key": "n", "label": "N", "doctype": group, "aggregate": "count"}
		for case, word in (("lower", "acme"), ("upper", "ACME")):
			column = {"key": "w", "label": "W", "text": "description", "take": "first_word", "case": case}
			spec = {"version": 1, "calculated": [column], "metrics": [count_], "group_by": ["w"]}
			self.assertEqual(
				sorted(page_api.query(spec)["rows"], key=str), sorted([[word, 2], [None, 1]], key=str)
			)
		whole = {"version": 1, "calculated": [{"key": "w", "text": "description"}], "metrics": [count_]}
		self.assertEqual(page_api.query({**whole, "filters": [["w", "=", "Acme Ltd"]]})["rows"], [[1]])
		self.assertEqual(page_api.query({**whole, "filters": [["w", "is", "not set"]]})["rows"], [[1]])

	def test_arithmetic_is_exact_and_empty_when_divided_by_zero(self):
		frappe.set_user(USERS["kaveri"])
		rows = self.data.mine(self.data.si, "kaveri")

		def value(formula, aggregate):
			column = {"key": "v", "label": "V", "arithmetic": formula}
			metric = {
				"key": "m",
				"label": "M",
				"doctype": "Sales Invoice",
				"aggregate": aggregate,
				"field": "v",
			}
			spec = {
				"version": 1,
				"calculated": [column],
				"metrics": [metric],
				"filters": [["docstatus", "=", 1]],
			}
			return page_api.query(fixture_spec(spec))["rows"][0][0]

		# a whole number divided by another is not cut to a whole number on any database
		self.assertTrue(_same(value("{docstatus} / 2", "sum"), len(rows) / 2))
		discounted = [r["base_net_total"] / r["discount_amount"] for r in rows if r["discount_amount"]]
		self.assertTrue(
			_same(value("{base_net_total} / {discount_amount}", "avg"), sum(discounted) / len(discounted))
		)
		# an amount less in the company's currency, one currency for the reader (an amount in each
		# invoice's own is an amount in several: ticket 221, C1)
		self.assertTrue(
			_same(
				value("-{base_discount_amount} + 1", "sum"),
				sum(1 - r["base_discount_amount"] for r in rows),
			)
		)

	def test_a_new_column_is_refused_in_words(self):
		frappe.set_user(USERS["kaveri"])
		count_ = {"key": "n", "label": "N", "doctype": "Sales Invoice", "aggregate": "count"}
		for column, words in (
			(
				{"key": "x", "label": "Days", "days_between": ["posting_date", "customer"]},
				"Days: customer is not a date",
			),
			({"key": "x", "label": "Word", "text": "posting_date"}, "Word: posting_date is not text"),
			({"key": "x", "label": "Sum", "arithmetic": "{customer} + 1"}, "Sum: customer is not a number"),
			(
				{"key": "x", "label": "App", "first_set": ["territory", "due_date"]},
				"App: territory holds text and due_date a date",
			),
			(
				{"key": "x", "label": "App", "first_set": ["due_date"], "else": "soon"},
				"App: else is text and the fields are dates",
			),
			({"key": "status", "label": "S", "text": "customer"}, "is a field of"),
		):
			with self.subTest(words):
				spec = fixture_spec(
					{"version": 1, "calculated": [column], "metrics": [count_], "group_by": [column["key"]]}
				)
				with self.assertRaises(frappe.ValidationError) as caught:
					page_api.query(spec)
				self.assertIn(words, frappe.utils.strip_html(str(caught.exception)).replace("CS ", ""))
				frappe.clear_last_message()
		# on a step's rows a new column is made too (ticket 216, D1): one row per customer, counted
		# by its first word
		step = {"metrics": [count_], "group_by": ["customer"]}
		on_step = {
			"version": 1,
			"calculated": [{"key": "w", "label": "Word", "text": "customer", "take": "first_word"}],
			"metrics": [{"key": "c", "label": "C", "step": "s", "aggregate": "count"}],
			"group_by": ["w"],
			"steps": {"s": step},
		}
		result = page_api.query(fixture_spec(on_step))
		customers = len(page_api.query(fixture_spec({"version": 1, **step}))["rows"])
		self.assertEqual(sum(r[-1] for r in result["rows"]), customers)

	def test_the_rows_behind_a_new_columns_group_and_an_any(self):
		for case_id in ("UR18", "UR19", "UR25", "RP-B4"):
			entry = self.entry(case_id, "main")
			spec = fixture_spec(entry["spec"])
			frappe.set_user(USERS["kaveri"])
			result = page_api.query(spec)
			names = [c["name"] for c in result["columns"]]
			metric = next(c["name"] for c in result["columns"] if c["kind"] == "metric")
			for row in result["rows"][:12]:
				point = {"metric": metric, "group": {}}
				for i, c in enumerate(result["columns"]):
					if c["kind"] == "time":
						point["time"] = row[i]
					elif c["kind"] == "group":
						point["group"][c["name"]] = row[i]
				n = row[names.index(metric)]
				behind = page_api.get_point_rows(spec, metric, point, 0, 500)
				self.assertEqual(behind["total"], n, (case_id, point))
				# a condition on a new column, or an any, is not one Report View can show
				self.assertIsNone(behind["list_view"], case_id)
			self.assertTrue(result["rows"], case_id)
		frappe.set_user(USERS["kaveri"])
		drill = page_api.query(fixture_spec(self.entry("RP-B4", "main")["spec"]))["drill"]["count"]
		any_of = next(f for f in drill["derived_filters"] if isinstance(f, dict))
		self.assertEqual([side[0] for side in any_of["any"]], ["customer_group", "territory"])

	def test_describe_source_lists_the_fields_each_kind_reads(self):
		frappe.set_user(USERS["kaveri"])
		made = page_api.describe_source({"doctype": PREFIX + "Sales Invoice"})["calculated"]
		self.assertIn("posting_date", made["days_between"])
		self.assertIn("customer.territory", made["text"])
		self.assertIn("base_grand_total", made["arithmetic"])
		self.assertNotIn("posting_date", made["arithmetic"])
		self.assertNotIn("customer", made["days_between"])
		self.assertEqual(made["period"], made["days_between"])
		self.assertIn("discount_amount", made["first_set"]["number"])
		self.assertIn("sales_partner", made["first_set"]["text"])
		self.assertIn("status", made["if"])

	def test_preview_column_shows_a_column_on_a_few_rows_unsaved(self):
		frappe.set_user(USERS["kaveri"])
		source = {"doctype": PREFIX + "Sales Invoice"}
		days = {"key": "late", "label": "Late", "days_between": ["posting_date", "due_date"]}
		out = page_api.preview_column(source, days, filters=[["docstatus", "=", 1]], limit=3)
		self.assertEqual([c["name"] for c in out["columns"]], ["name", "posting_date", "due_date", "late"])
		self.assertEqual(len(out["rows"]), 3)
		for r in out["rows"]:
			want = (getdate(r["due_date"]) - getdate(r["posting_date"])).days if r["due_date"] else None
			self.assertEqual(r["late"], want)
		# over a column before it, and as JSON text, as a screen sends it
		double = {"key": "twice", "label": "Twice", "arithmetic": "{late} * 2"}
		out = page_api.preview_column(json.dumps(source), json.dumps(double), json.dumps([days]), limit=2)
		self.assertEqual([c["name"] for c in out["columns"]], ["name", "late", "twice"])
		self.assertTrue(
			all(r["twice"] == (None if r["late"] is None else r["late"] * 2) for r in out["rows"])
		)
		# the user's own rows only
		names = {r["name"] for r in page_api.preview_column(source, days, limit=20)["rows"]}
		self.assertTrue(names <= {r["name"] for r in self.data.mine(self.data.si, "kaveri", submitted=False)})
		self.assertFalse(frappe.db.exists("Chart", {"spec": ["like", "%late%"]}))
		# a refusal is words, not an error
		out = page_api.preview_column(source, {"key": "x", "label": "Word", "text": "posting_date"})
		self.assertEqual(out, {"reason": "Word: posting_date is not text"})  # the fixture field has no label
		out = page_api.preview_column(source, {"key": "x", "if": []})
		self.assertIn("reason", out)

	def test_an_amount_of_a_linked_record_is_not_added_through_another_column(self):
		frappe.set_user(USERS["kaveri"])
		source = {"doctype": PREFIX + "Sales Invoice"}
		linked = {"key": "a", "label": "A", "arithmetic": "{customer.credit_limit} * 1"}
		for column, before in (
			({"key": "b", "label": "B", "arithmetic": "{customer.credit_limit} + {grand_total}"}, []),
			({"key": "b", "label": "B", "arithmetic": "{a} + {grand_total}"}, [linked]),
		):
			out = page_api.preview_column(source, column, before)
			self.assertIn("B adds amounts of two currencies", out.get("reason", ""), out)
		# alone, it is a number with no currency to name
		self.assertIn("rows", page_api.preview_column(source, linked))

	def test_the_rows_behind_a_point_name_the_column_the_number_reads(self):
		frappe.set_user(USERS["kaveri"])
		total = {
			"key": "t",
			"label": "T",
			"doctype": "Sales Invoice",
			"aggregate": "sum",
			"field": "base_net_total",
		}
		late = {"key": "late", "label": "Late", "days_between": ["posting_date", "due_date"]}
		count_ = {"key": "n", "label": "N", "doctype": "Sales Invoice", "aggregate": "count"}
		for metric, calculated, want in (
			(total, [], "base_net_total"),
			({**total, "aggregate": "avg", "field": "late"}, [late], "late"),
			(count_, [], None),
		):
			spec = fixture_spec(
				{
					"version": 1,
					"calculated": calculated,
					"metrics": [metric],
					"filters": [["docstatus", "=", 1]],
				}
			)
			behind = page_api.get_point_rows(spec, metric["key"], {"metric": metric["key"]}, 0, 5)
			self.assertEqual(behind["value_field"], want)
			if want:
				self.assertIn(want, behind["rows"][0])

	def test_a_period_filter_with_an_empty_end_counts_as_its_date_does(self):
		rows = self.rows_of_every_date("RP-B2")
		frappe.set_user(USERS["kaveri"])
		day = str(self.data.ago(20))
		for week, date in (
			(["posting_week", "between", [day, None]], ["posting_date", "between", [day, None]]),
			# `= ''` on a date raises on Postgres in the framework's own filter too (get_list)
			(["posting_week", "=", None], ["posting_date", "=", None]),
		):
			with self.subTest(week):
				got = page_api.get_rows({**rows, "filters": [["docstatus", "=", 1], week]}, 0, 500)["total"]
				want = page_api.get_rows({**rows, "filters": [["docstatus", "=", 1], date]}, 0, 500)["total"]
				self.assertEqual(got, want)

	def test_a_metric_filter_inside_any_names_the_record_a_user_may_not_see(self):
		metric = {
			"key": "n",
			"label": "N",
			"doctype": "Sales Invoice",
			"aggregate": "count",
			"filters": [{"any": [["company", "=", HARBOR], ["status", "=", "Paid"]]}],
		}
		frappe.set_user(USERS["kaveri"])
		result = page_api.query(fixture_spec({"version": 1, "metrics": [metric]}))
		self.assertEqual([(e["field"], e["value"]) for e in result["not_permitted"]], [("company", HARBOR)])

	def test_a_period_filter_checks_its_column(self):
		rows = {
			"version": 1,
			"source": {"doctype": PREFIX + "Sales Invoice"},
			"columns": ["name"],
			"calculated": [{"key": "p", "label": "P", "period": "customer", "interval": "month"}],
			"filters": [["p", "=", "2026-01-01"]],
		}
		frappe.set_user(USERS["kaveri"])
		with self.assertRaises(frappe.ValidationError) as caught:
			page_api.get_rows(rows)
		frappe.clear_last_message()
		self.assertIn("P: customer is not a date", frappe.utils.strip_html(str(caught.exception)))

	def test_get_sources_says_whether_an_app_answers_the_fiscal_year(self):
		self.assertEqual(
			page_api.get_sources()["fiscal_year"], bool(frappe.get_hooks("analytics_fiscal_year"))
		)
		hooks = frappe.get_hooks

		def answered(name=None, *args, **kwargs):
			return ["app.fiscal_year"] if name == "analytics_fiscal_year" else hooks(name, *args, **kwargs)

		with patch("frappe.get_hooks", side_effect=answered):
			self.assertTrue(page_api.get_sources()["fiscal_year"])

	def test_a_period_filter_is_a_range_of_its_date(self):
		rows = self.rows_of_every_date("RP-B2")
		week = start_of(self.data.ago(20), "week")
		frappe.set_user(USERS["kaveri"])
		base = {**rows, "filters": [["docstatus", "=", 1]]}
		for f, lo, hi in (
			(["posting_week", "=", str(week)], week, week + datetime.timedelta(days=6)),
			(
				["posting_week", "between", [str(week - datetime.timedelta(days=7)), str(week)]],
				week - datetime.timedelta(days=7),
				week + datetime.timedelta(days=6),
			),
		):
			got = page_api.get_rows({**base, "filters": [*base["filters"], f]}, 0, 500)
			want = [r for r in self.data.mine(self.data.si, "kaveri") if between(pd(r), lo, hi)]
			self.assertEqual(got["total"], len(want), f)
			self.assertTrue(want, f)
		# another operator compares the period itself
		later = page_api.get_rows(
			{**base, "filters": [["docstatus", "=", 1], ["posting_week", ">", str(week)]]}, 0, 500
		)
		self.assertEqual(
			later["total"],
			sum(1 for r in self.data.mine(self.data.si, "kaveri") if start_of(pd(r), "week") > week),
		)
		column = next(c for c in later["columns"] if c["name"] == "posting_week")
		self.assertEqual((column["fieldtype"], column["interval"]), ("Date", "week"))

	# an order of the person's choosing

	def test_an_own_order_comes_before_the_limit_and_in_a_step(self):
		spec = fixture_spec(self.entry("SQ01", "main")["spec"])
		given = spec["order_by"][0]["values"]
		frappe.set_user(USERS["kaveri"])
		top = page_api.query({**spec, "limit": 2})
		self.assertEqual([r[0] for r in top["rows"]], given[:2])
		# the others after the values given, largest first when the order says so
		desc = {**spec, "order_by": [{**spec["order_by"][0], "values": given[:1], "order": "desc"}]}
		rows = page_api.query(desc)["rows"]
		self.assertEqual(rows[0][0], given[0])
		self.assertEqual([r[0] for r in rows[1:]], sorted((r[0] for r in rows[1:]), reverse=True))
		# a step sorts and cuts its own groups the same way
		step = {k: v for k, v in spec.items() if k != "version"}
		stepped = {
			"version": 1,
			"metrics": [{"key": "groups", "label": "Groups", "step": "by status", "aggregate": "count"}],
			"group_by": ["status"],
			"steps": {"by status": {**step, "limit": 3}},
		}
		self.assertEqual(sorted(r[0] for r in page_api.query(stepped)["rows"]), sorted(given[:3]))

	# a dashboard's interval

	def test_the_dashboards_interval_reaches_only_a_chart_with_one(self):
		trend = fixture_spec(self.entry("DK18", "main")["spec"])
		breakdown = {**{k: v for k, v in trend.items() if k != "time"}, "group_by": ["territory"]}
		frappe.set_user(USERS["kaveri"])

		def query(spec, **options):
			return api.engine.run(api.parse(spec), api.run_options(**options))

		weekly = query(trend, interval="week")
		self.assertEqual(weekly["columns"][0]["interval"], "week")
		self.assertEqual(weekly["skipped_filters"], [])
		for spec, interval, options, reason in (
			# a breakdown is not turned into a trend
			(breakdown, "week", {}, "no_interval"),
			# a Number card reads its own period
			(trend, "week", {"compare_to_date": True}, "number"),
			# an hour is not read from a Date
			(trend, "hour", {}, "days"),
		):
			with self.subTest(reason):
				result = query(spec, interval=interval, **options)
				self.assertIn({"interval": interval, "reason": reason}, result["skipped_filters"])
				self.assertEqual(
					result["columns"][0].get("interval"), (spec.get("time") or {}).get("interval")
				)
		# the rows behind a week are that week's
		week = next(r for r in weekly["rows"] if r[1])
		behind = page_api.get_point_rows(
			trend, point={"metric": "billed", "time": week[0]}, interval="week", limit=500
		)
		lo = getdate(week[0])
		want = [
			r
			for r in self.data.mine(self.data.si, "kaveri")
			if between(pd(r), lo, lo + datetime.timedelta(days=6))
			and between(pd(r), *rolling(self.data.today, 1, "year", "week"))
		]
		self.assertEqual(behind["total"], len(want))
		self.assertTrue(want)

	# a list of records as a chart

	def test_a_list_chart_pages_within_its_limit_and_says_1000_plus(self):
		rows = fixture_spec(self.cases["RV08"]["rows"])
		want = [r["name"] for r in ORACLES["RV08"](self.data, "kaveri")["rows"].rows.values()]
		self.assertGreater(len(want), 4)
		chart = self.saved_chart("RV08 top 4", "List", {**rows, "limit": 4})
		frappe.set_user(USERS["kaveri"])
		first = page_api.get_chart_data(chart, page_length=3)["result"]
		self.assertEqual((first["total"], first["total_capped"]), (4, False))
		self.assertEqual(len(first["rows"]), 3)
		self.assertEqual(len(page_api.get_chart_data(chart, start=3, page_length=3)["result"]["rows"]), 1)
		self.assertEqual(page_api.get_chart_data(chart, start=4, page_length=3)["result"]["rows"], [])
		# a row opens its document, a column or not
		no_name = self.saved_chart("RV08 no name", "List", {**rows, "columns": ["customer"]})
		page = page_api.get_chart_data(no_name, page_length=500)["result"]
		self.assertEqual(page["doctype"], PREFIX + "Sales Order")
		self.assertEqual(sorted(r["name"] for r in page["rows"]), sorted(want))
		with patch.object(api, "COUNT_UPPER_BOUND", 3):
			capped = page_api.get_chart_data(no_name, page_length=2)["result"]
		self.assertEqual((capped["total"], capped["total_capped"]), (3, True))

	def test_a_list_chart_shows_only_the_rows_its_reader_may_read(self):
		rows = fixture_spec(self.cases["RV08"]["rows"])
		chart = self.saved_chart("RV08 as harbor", "List", rows)
		frappe.set_user(USERS["harbor"])
		got = page_api.get_chart_data(chart, page_length=500)["result"]
		want = [r for r in self.data.mine(self.data.so, "harbor") if r["status"] == "To Deliver and Bill"]
		self.assertEqual(sorted(r["name"] for r in got["rows"]), sorted(r["name"] for r in want))
		self.assertTrue(want)
		frappe.set_user("Administrator")
		# a reader who may not read the source gets the lock, not the rows
		email = "cs-no-orders@example.com"
		self.addCleanup(frappe.delete_doc, "User", email, force=True, ignore_missing=True)
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "CS none", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles("Desk User")
		frappe.set_user(email)
		out = page_api.get_chart_data(chart)
		self.assertIn(PREFIX + "Sales Order", out["locked"])
		self.assertNotIn("result", out)

	def test_a_list_chart_takes_a_dashboards_filters_period_and_says_what_it_skips(self):
		rows = fixture_spec(self.cases["RP-B2"]["rows"])
		chart = self.saved_chart("RP-B2 on a dashboard", "List", rows)
		undated = self.saved_chart("RP-B2 undated", "List", self.rows_of_every_date("RP-B2"))
		dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": f"List {frappe.generate_hash(length=6)}",
				"items": [{"item_type": "Chart", "chart": c} for c in (chart, undated)],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", dashboard.name, force=True)
		lo, hi = self.data.ago(40), self.data.today
		filters = {"customer": JAIPUR, "payment_type": "Receive"}
		frappe.set_user(USERS["kaveri"])
		out = page_api.get_chart_data(
			chart,
			filters=filters,
			time_range={"from": str(lo), "to": str(hi)},
			dashboard=dashboard.name,
			interval="week",
			page_length=500,
		)["result"]
		want = ORACLES["RP-B2"](self.data, "kaveri")["rows"].rows
		names = {n for n, r in want.items() if r["customer"] == JAIPUR and between(pd(r), lo, hi)}
		self.assertEqual({r["name"] for r in out["rows"]}, names)
		self.assertEqual(
			out["skipped_filters"],
			[{"filter": ["payment_type", "=", "Receive"]}, {"interval": "week", "reason": "list"}],
		)
		out = page_api.get_chart_data(
			undated, time_range={"last": 1, "unit": "week"}, dashboard=dashboard.name
		)["result"]
		self.assertIn({"filter": ["(date)", "range"]}, out["skipped_filters"])

	def test_a_list_on_a_step_takes_a_dashboards_filters_in_the_step(self):
		# a filter on a field of the step's source, not a column of its result, is read in the step
		step = {
			"metrics": [
				{
					"key": "invoices",
					"label": "Invoices",
					"doctype": PREFIX + "Sales Invoice",
					"aggregate": "count",
					"filters": [["docstatus", "=", 1]],
				}
			],
			"group_by": ["customer"],
		}
		rows = {
			"version": 1,
			"source": {"step": "by customer"},
			"columns": ["customer", "invoices"],
			"steps": {"by customer": step},
		}
		chart = self.saved_chart("List on a step", "List", rows)
		dashboard = self.record_dashboard([chart])

		def counts(user, company=None, customer=None):
			out = defaultdict(int)
			for r in self.data.mine(self.data.si, user):
				if (company is None or r["company"] == company) and (
					customer is None or r["customer"] == customer
				):
					out[r["customer"]] += 1
			return dict(out)

		frappe.set_user(USERS["admin"])
		out = page_api.get_chart_data(
			chart, filters={"company": KAVERI}, dashboard=dashboard.name, page_length=500
		)
		got = out["result"]
		self.assertEqual({r["customer"]: r["invoices"] for r in got["rows"]}, counts("admin", KAVERI))
		self.assertEqual(got["skipped_filters"], [])
		self.assertNotEqual(counts("admin", KAVERI), counts("admin"))
		# a filter on a record reaches the step's DocType through the dashboard's map
		got = page_api.get_chart_data(chart, filters={"customer": JAIPUR}, dashboard=dashboard.name)["result"]
		self.assertEqual(
			{r["customer"]: r["invoices"] for r in got["rows"]}, counts("admin", customer=JAIPUR)
		)
		self.assertEqual(got["skipped_filters"], [])
		# a field neither the result nor the step's source has is skipped, and said
		got = page_api.get_chart_data(chart, filters={"no_such_field": 1}, dashboard=dashboard.name)["result"]
		self.assertEqual(got["skipped_filters"], [{"filter": ["no_such_field", "=", 1]}])

	# a dashboard filter on a record

	def record_dashboard(self, charts, fields=None):
		entry = {
			"label": "Customer",
			"fieldname": "customer",
			"fieldtype": "Link",
			"options": PREFIX + "Customer",
			"match": "record",
		}
		if fields is not None:
			entry["fields"] = fields
		doc = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": f"Record {frappe.generate_hash(length=6)}",
				"filters_json": json.dumps({"version": 1, "filters": [entry]}),
				"items": [{"item_type": "Chart", "chart": c} for c in charts],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", doc.name, force=True)
		return doc

	def test_a_record_filter_is_resolved_when_the_dashboard_is_saved(self):
		invoices = self.saved_chart(
			"UR40 invoices", "Number", fixture_spec(self.entry("UR40", "invoices")["spec"])
		)
		payments = self.saved_chart(
			"UR40 payments", "Number", fixture_spec(self.entry("UR40", "payments")["spec"])
		)
		orders = self.saved_chart("RV08 list", "List", fixture_spec(self.cases["RV08"]["rows"]))
		doc = self.record_dashboard([invoices, payments, orders])
		# one Link each: resolved; a Dynamic Link waits for a person's pick
		self.assertEqual(
			json.loads(doc.filters_json)["filters"][0]["fields"],
			{PREFIX + "Sales Invoice": "customer", PREFIX + "Sales Order": "customer"},
		)
		frappe.set_user(USERS["kaveri"])
		out = page_api.get_chart_data(payments, filters={"customer": JAIPUR}, dashboard=doc.name)["result"]
		self.assertEqual(
			out["skipped_filters"],
			[
				{
					"metric": "received",
					"filter": ["customer", "=", JAIPUR],
					"doctype": PREFIX + "Payment Entry",
					"reason": "record",
				}
			],
		)
		listed = page_api.get_chart_data(orders, filters={"customer": JAIPUR}, dashboard=doc.name)["result"]
		self.assertEqual({r["customer"] for r in listed["rows"]}, {JAIPUR})
		frappe.set_user("Administrator")
		# a pick is kept; a field that does not link the record is refused
		dynamic = {"field": "party", "type_field": "party_type"}
		doc = self.record_dashboard([payments], {PREFIX + "Payment Entry": dynamic})
		self.assertEqual(
			json.loads(doc.filters_json)["filters"][0]["fields"], {PREFIX + "Payment Entry": dynamic}
		)
		# the rows behind the card's number are the record's too
		frappe.set_user(USERS["kaveri"])
		card = page_api.get_chart_data(payments, filters={"customer": JAIPUR}, dashboard=doc.name)
		self.assertEqual(card["run"]["record_filters"], [["customer", "=", JAIPUR]])
		behind = page_api.get_point_rows(
			card["chart"]["spec"],
			point={"metric": "received"},
			filters=card["run"]["filters"],
			dashboard=doc.name,
			chart=payments,
			record_filters=card["run"]["record_filters"],
			limit=500,
		)
		mine = frappe.get_list(
			PREFIX + "Payment Entry",
			filters={
				"docstatus": 1,
				"payment_type": "Receive",
				"party": JAIPUR,
				"party_type": PREFIX + "Customer",
			},
			pluck="name",
		)
		self.assertTrue(mine)
		self.assertEqual(behind["total"], len(mine))
		frappe.set_user("Administrator")
		# a chart on a DocType deleted since, or a map imported unchecked, skips the filter
		gone = self.saved_chart("UR40 gone", "Number", fixture_spec(self.entry("UR40", "invoices")["spec"]))
		spec = json.loads(frappe.db.get_value("Chart", gone, "spec"))
		spec["metrics"][0]["doctype"] = PREFIX + "Gone"
		frappe.db.set_value("Chart", gone, "spec", json.dumps(spec))
		doc = self.record_dashboard([payments, gone], {PREFIX + "Payment Entry": dynamic})
		self.assertEqual(
			json.loads(doc.filters_json)["filters"][0]["fields"], {PREFIX + "Payment Entry": dynamic}
		)
		broken = [
			{
				"label": "Customer",
				"fieldname": "customer",
				"fieldtype": "Link",
				"match": "record",
				"fields": {PREFIX + "Payment Entry": {"field": "party"}},
			}
		]
		frappe.db.set_value(
			"Dashboard", doc.name, "filters_json", json.dumps({"version": 1, "filters": broken})
		)
		out = page_api.get_chart_data(payments, filters={"customer": JAIPUR}, dashboard=doc.name)["result"]
		self.assertEqual([e.get("reason") for e in out["skipped_filters"]], ["record"])
		for wrong, words in (
			({PREFIX + "Payment Entry": "company"}, "is not a Link to"),
			(
				{PREFIX + "Payment Entry": {"field": "party", "type_field": "company"}},
				"is not a Dynamic Link",
			),
			({PREFIX + "Payment Entry": ["party"]}, "is a fieldname or"),
		):
			with self.subTest(wrong), self.assertRaises(frappe.ValidationError) as caught:
				self.record_dashboard([payments], wrong)
			frappe.clear_last_message()
			self.assertIn(words, str(caught.exception))
		# two Links to one DocType are a person's pick too
		self.assertIsNone(api._linking_field("ToDo", "User"))

	def test_a_record_filter_opens_in_explore_as_the_filters_the_card_ran(self):
		"""Open in Explore carries a card's filter on a record under Filters: the spec filters it ran
		on the card's source, which give the card's number. A spec that cannot hold it says so."""
		payments = self.saved_chart(
			"UR40 payments", "Number", fixture_spec(self.entry("UR40", "payments")["spec"])
		)
		dynamic = {"field": "party", "type_field": "party_type"}
		doc = self.record_dashboard([payments], {PREFIX + "Payment Entry": dynamic})
		frappe.set_user(USERS["kaveri"])
		card = page_api.get_chart_data(payments, filters={"customer": JAIPUR}, dashboard=doc.name)
		held = card["run"]["record_as_filters"]
		self.assertEqual(
			held, {"customer": [["party", "=", JAIPUR], ["party_type", "=", PREFIX + "Customer"]]}
		)
		spec = card["chart"]["spec"]
		spec["filters"] = [*spec.get("filters", []), *held["customer"]]
		self.assertEqual(page_api.query(spec, compare_to_date=1)["rows"], card["result"]["rows"])
		frappe.set_user("Administrator")
		# invoices by `customer` and payments by `party` in one chart: one spec filter cannot say both
		both = fixture_spec(self.entry("UR40", "invoices")["spec"])
		both["metrics"].append(fixture_spec(self.entry("UR40", "payments")["spec"])["metrics"][0])
		chart = self.saved_chart("UR40 both", "Bar", both)
		doc = self.record_dashboard([chart], {PREFIX + "Payment Entry": dynamic})
		frappe.set_user(USERS["kaveri"])
		card = page_api.get_chart_data(chart, filters={"customer": JAIPUR}, dashboard=doc.name)
		self.assertEqual(card["run"]["record_as_filters"], {"customer": None})

	def test_a_list_cards_record_filter_opens_in_explore_as_the_filters_the_card_ran(self):
		"""A List card on a DocType filters its rows by a record as a number does: Open in Explore
		carries it under Filters, and Explore's rows are the card's (critic 4 #1: 24 on the card, 42
		in Explore)."""
		orders = self.saved_chart("RV08 list", "List", fixture_spec(self.cases["RV08"]["rows"]))
		doc = self.record_dashboard([orders])
		frappe.set_user(USERS["kaveri"])
		card = page_api.get_chart_data(orders, filters={"customer": JAIPUR}, dashboard=doc.name)
		held = card["run"]["record_as_filters"]
		self.assertEqual(held, {"customer": [["customer", "=", JAIPUR]]})
		rows = card["chart"]["spec"]
		rows["filters"] = [*rows.get("filters", []), *held["customer"]]
		self.assertEqual(page_api.get_rows(rows)["total"], card["result"]["total"])
		frappe.set_user("Administrator")
		# a grouped card, drawn as a bar or a table, carries it the same way
		grouped = fixture_spec(self.entry("UR40", "invoices")["spec"])
		grouped["group_by"] = ["customer"]
		for kind in ("Bar", "Table"):
			chart = self.saved_chart(f"UR40 by customer {kind}", kind, grouped)
			doc = self.record_dashboard([chart])
			frappe.set_user(USERS["kaveri"])
			card = page_api.get_chart_data(chart, filters={"customer": JAIPUR}, dashboard=doc.name)
			held = card["run"]["record_as_filters"]["customer"]
			self.assertEqual(held, [["customer", "=", JAIPUR]], kind)
			spec = card["chart"]["spec"]
			spec["filters"] = [*spec.get("filters", []), *held]
			self.assertEqual(page_api.query(spec)["rows"], card["result"]["rows"], kind)
			frappe.set_user("Administrator")

	def test_a_cards_own_filter_that_keeps_only_the_records_filter_carries_it_once(self):
		"""A card filtered to Jaipur under the bar's Jaipur opens in Explore with its own filter alone,
		not the company twice (critic 4 #11). One filtered to another customer keeps both."""
		grouped = fixture_spec(self.entry("UR40", "invoices")["spec"])
		grouped["group_by"] = ["customer"]
		for own, carried in ((JAIPUR, []), ("Someone Else", [["customer", "=", JAIPUR]])):
			spec = {**grouped, "filters": [*grouped.get("filters", []), ["customer", "in", [own]]]}
			chart = self.saved_chart(f"UR40 own {own}", "Bar", spec)
			doc = self.record_dashboard([chart])
			card = page_api.get_chart_data(chart, filters={"customer": JAIPUR}, dashboard=doc.name)
			self.assertEqual(card["run"]["record_as_filters"]["customer"], carried, own)

	def test_a_result_names_what_user_permissions_limited(self):
		"""Kaveri reads her company's rows alone: a number, and a list, say so for the chart to say
		"Shows what you can read". One they do not limit says nothing."""
		spec = fixture_spec(self.entry("UR40", "invoices")["spec"])
		rows = self.saved_chart("RV08 limited", "List", fixture_spec(self.cases["RV08"]["rows"]))
		self.assertNotIn("limited_by", page_api.query(spec))
		frappe.set_user(USERS["kaveri"])
		limited = [{"doctype": PREFIX + "Company", "values": [KAVERI], "count": 1}]
		self.assertEqual(page_api.query(spec)["limited_by"], limited)
		self.assertEqual(page_api.get_chart_data(rows)["result"]["limited_by"], limited)
		# Explore's list reads its rows through get_rows: it says so too (critic 5 C-8)
		self.assertEqual(page_api.get_rows(fixture_spec(self.cases["RV08"]["rows"]))["limited_by"], limited)

	def test_a_result_names_the_first_ten_records_it_is_limited_to_and_counts_them(self):
		"""A reader allowed hundreds of customers is not sent every name with each result."""
		from frappe.analytics.user_permissions import limited_by

		mine = {"Company": [{"doc": f"Company {i:02}", "applicable_for": None} for i in range(12)]}
		with patch("frappe.analytics.user_permissions.get_user_permissions", return_value=mine):
			(company,) = limited_by(["Company"])
		self.assertEqual(company["values"], [f"Company {i:02}" for i in range(10)])
		self.assertEqual(company["count"], 12)

	def test_edit_previews_a_record_filter_by_each_sources_own_field(self):
		invoices = self.saved_chart(
			"UR40 invoices", "Number", fixture_spec(self.entry("UR40", "invoices")["spec"])
		)
		payments = self.saved_chart(
			"UR40 payments", "Number", fixture_spec(self.entry("UR40", "payments")["spec"])
		)
		dynamic = {"field": "party", "type_field": "party_type"}
		doc = self.record_dashboard([invoices, payments], {PREFIX + "Payment Entry": dynamic})
		draft = json.loads(doc.filters_json)["filters"]
		# the draft as Edit holds it: the person's pick, not what Save resolves alone
		draft[0]["fields"] = {PREFIX + "Payment Entry": dynamic}
		frappe.set_user(USERS["kaveri"])
		for chart in (invoices, payments):
			saved = page_api.get_chart_data(chart, filters={"customer": JAIPUR}, dashboard=doc.name)
			preview = page_api.get_chart_data(chart, filters={"customer": JAIPUR}, draft_filters=draft)
			self.assertEqual(preview["result"], saved["result"])
			self.assertEqual(preview["result"]["skipped_filters"], [])
		# a card not saved yet: its spec, by the same map
		spec = frappe.db.get_value("Chart", payments, "spec")
		saved = page_api.get_chart_data(payments, filters={"customer": JAIPUR}, dashboard=doc.name)
		live = page_api.query(spec, filters={"customer": JAIPUR}, compare_to_date=1, draft_filters=draft)
		self.assertEqual(live["rows"], saved["result"]["rows"])
		# not picked yet: the card says it is not reached
		draft[0]["fields"] = {}
		out = page_api.get_chart_data(payments, filters={"customer": JAIPUR}, draft_filters=draft)["result"]
		self.assertEqual([e.get("reason") for e in out["skipped_filters"]], ["record"])
		frappe.set_user("Administrator")

	def test_a_card_not_saved_yet_offers_its_fields_to_filter_by(self):
		spec = fixture_spec(self.entry("UR40", "payments")["spec"])
		saved = self.saved_chart("UR40 payments", "Number", spec)
		self.assertEqual(
			page_api.get_dashboard_filter_fields([], specs=[spec]),
			page_api.get_dashboard_filter_fields([saved]),
		)
		self.assertIn(
			"company", {f["fieldname"] for f in page_api.get_dashboard_filter_fields([], specs=[spec])}
		)
		# a spec this version does not read offers nothing
		self.assertEqual(page_api.get_dashboard_filter_fields([], specs=[{"metrics": "x"}]), [])

	def test_a_group_of_a_tree_holds_the_records_under_it(self):
		entries = [{"fieldname": "territory", "fieldtype": "Link", "options": PREFIX + "Territory"}]
		# the group's own name, matched in the query by the tree: no list of the names under it
		for name in ("India", "North India"):
			plain, _ = api.split_filters(entries, None, {"territory": name})
			self.assertEqual(plain, [["territory", "descendants of (inclusive)", name]])
		# several groups: the records under any of them, as from the bar or from a card's filters
		several = ["North India", "West India"]
		for filters in ({"territory": several}, [["territory", "in", several]]):
			plain, _ = api.split_filters(entries, None, filters)
			self.assertEqual(plain, [["territory", "descendants of (inclusive)", several]])
		# a filter on a record takes the group the same way
		entries[0]["match"] = "record"
		_, (record,) = api.split_filters(entries, None, {"territory": "India"})
		self.assertEqual((record.operator, record.value), ("descendants of (inclusive)", "India"))
		_, (record,) = api.split_filters(entries, None, {"territory": several})
		self.assertEqual((record.operator, record.value), ("descendants of (inclusive)", several))
		# a Link to a DocType that is no tree stays an equal
		group = [{"fieldname": "customer_group", "fieldtype": "Link", "options": PREFIX + "Customer Group"}]
		plain, _ = api.split_filters(group, None, {"customer_group": "Retail"})
		self.assertEqual(plain, [["customer_group", "=", "Retail"]])
		# several values of a plain Link are one of them; an empty list is no filter
		plain, _ = api.split_filters(group, None, {"customer_group": ["Retail", "Commercial"]})
		self.assertEqual(plain, [["customer_group", "in", ["Retail", "Commercial"]]])
		self.assertEqual(api.split_filters(group, None, {"customer_group": []})[0], [])

	def test_a_field_that_links_to_a_tree_of_groups_says_so(self):
		# Explore offers a group "or under it" on such a field only
		fields = {
			f["fieldname"]: f
			for f in page_api.describe_source({"doctype": PREFIX + "Sales Invoice"})["fields"]
		}
		self.assertIs(fields["territory"].get("tree"), True)
		self.assertNotIn("tree", fields["customer"])

	def test_a_tree_filter_reads_the_tree_in_the_query(self):
		under_india = {"India", "North India", "South India", "West India"}

		def net(filters, user="admin"):
			spec = {
				"version": 1,
				"metrics": [
					{
						"key": "net",
						"label": "Net",
						"doctype": PREFIX + "Sales Invoice",
						"aggregate": "sum",
						"field": "base_net_total",
					}
				],
				# one company: one currency
				"filters": [["docstatus", "=", 1], ["company", "=", KAVERI], *filters],
			}
			frappe.set_user(USERS[user])
			try:
				return page_api.query(spec)["rows"][0][0] or 0
			finally:
				frappe.set_user("Administrator")

		def want(keep):
			return sum(r["base_net_total"] for r in self.data.mine(self.data.si, "kaveri") if keep(r))

		tree = "descendants of (inclusive)"
		self.assertTrue(
			_same(net([["territory", tree, "India"]]), want(lambda r: r["territory"] in under_india))
		)
		self.assertTrue(
			_same(net([["territory", tree, "West India"]]), want(lambda r: r["territory"] == "West India"))
		)
		# through a Link: the customer's territory
		by_customer = want(lambda r: self.data.customers[r["customer"]]["territory"] in under_india)
		self.assertTrue(_same(net([["customer.territory", tree, "India"]]), by_customer))
		# inside an any, and a name that is no record matches nothing
		self.assertTrue(
			_same(
				net([{"any": [["territory", tree, "South India"], ["territory", tree, "North India"]]}]),
				want(lambda r: r["territory"] in ("South India", "North India")),
			)
		)
		self.assertEqual(net([["territory", tree, "Atlantis"]]), 0)
		# several groups in one filter: the records under any of them (a dashboard's several values)
		self.assertTrue(
			_same(
				net([["territory", tree, ["South India", "North India"]]]),
				want(lambda r: r["territory"] in ("South India", "North India")),
			)
		)
		self.assertTrue(
			_same(
				net([["territory", tree, ["India", "North India"]]]),
				want(lambda r: r["territory"] in under_india),
			)
		)
		# on the rows of a step, by the step's Link column
		on_step = {
			"version": 1,
			"metrics": [
				{
					"key": "n",
					"label": "N",
					"step": "by territory",
					"aggregate": "sum",
					"field": "net",
					"filters": [["territory", tree, "India"]],
				}
			],
			"steps": {
				"by territory": {
					"metrics": [
						{
							"key": "net",
							"label": "Net",
							"doctype": PREFIX + "Sales Invoice",
							"aggregate": "sum",
							"field": "base_net_total",
						}
					],
					"group_by": ["territory"],
					"filters": [["docstatus", "=", 1], ["company", "=", KAVERI]],
				}
			},
		}
		self.assertTrue(
			_same(page_api.query(on_step)["rows"][0][0], want(lambda r: r["territory"] in under_india))
		)
		# Desk's list of the same rows takes the group by the same operator
		frappe.set_user(USERS["admin"])
		try:
			spec = {
				"version": 1,
				"metrics": [
					{"key": "n", "label": "N", "doctype": PREFIX + "Sales Invoice", "aggregate": "count"}
				],
				"filters": [["territory", tree, "India"]],
			}
			listed = page_api.get_point_rows(spec)["list_view"]
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(listed["filters"], [[PREFIX + "Sales Invoice", "territory", tree, "India"]])
		# a field that is no Link to a tree is refused, not read as an equal
		for field in ("customer_group", "status"):
			with self.assertRaises(frappe.ValidationError) as caught:
				net([[field, tree, "Retail"]])
			self.assertIn("is not a tree", str(caught.exception))

	def test_a_tree_filter_names_no_record_its_reader_may_not_read(self):
		"""A reader limited to North India filters by India: the numbers are North India's, and no
		answer names a territory they may not read."""
		spec = {
			"version": 1,
			"metrics": [
				{
					"key": "net",
					"label": "Net",
					"doctype": PREFIX + "Sales Invoice",
					"aggregate": "sum",
					"field": "base_net_total",
					"date_field": "posting_date",
				}
			],
			"group_by": ["territory"],
			"filters": [["docstatus", "=", 1], ["company", "=", KAVERI]],
		}
		chart = self.saved_chart("Net by territory", "Bar", spec)
		unseen = ("South India", "West India", "Rest Of The World", "All Territories")
		email = USERS["kaveri"]
		add_user_permission(PREFIX + "Territory", "North India", email, ignore_permissions=True)
		self.addCleanup(remove_user_permission, PREFIX + "Territory", "North India", email, True)
		for match in ("fieldname", "record"):
			entry = {
				"label": "Territory",
				"fieldname": "territory",
				"fieldtype": "Link",
				"options": PREFIX + "Territory",
				"match": match,
			}
			doc = frappe.get_doc(
				{
					"doctype": "Dashboard",
					"dashboard_name": f"Territory {match} {frappe.generate_hash(length=6)}",
					"filters_json": json.dumps({"version": 1, "filters": [entry]}),
					"items": [{"item_type": "Chart", "chart": chart}],
				}
			).insert()
			self.addCleanup(frappe.delete_doc, "Dashboard", doc.name, force=True)
			for user, territories in (
				("admin", {"India", "North India", "South India", "West India"}),
				("kaveri", {"North India"}),
			):
				want = defaultdict(float)
				for r in self.data.mine(self.data.si, "kaveri"):
					if r["territory"] in territories:
						want[r["territory"]] += r["base_net_total"]
				frappe.set_user(USERS[user])
				try:
					out = page_api.get_chart_data(chart, filters={"territory": "India"}, dashboard=doc.name)
					point = page_api.get_point_rows(
						dump(parse(spec)),
						"net",
						{"group": {"territory": "North India"}},
						filters=out["run"]["filters"],
						dashboard=doc.name,
						chart=chart,
						record_filters=out["run"]["record_filters"],
					)
				finally:
					frappe.set_user("Administrator")
				got = {row[0]: row[1] for row in out["result"]["rows"]}
				self.assertEqual(set(got), set(want), (match, user))
				for name, value in want.items():
					self.assertTrue(_same(got[name], value), (match, user, name))
				self.assertEqual(out["result"].get("not_permitted") or [], [], (match, user))
				north = [r for r in self.data.mine(self.data.si, "kaveri") if r["territory"] == "North India"]
				self.assertEqual(point["total"], len(north), (match, user))
				if user == "kaveri":
					said = json.dumps([out, point], default=str)
					self.assertEqual([n for n in unseen if n in said], [], match)
			# a dashboard's filter whose field links to no tree on a source is not filtered there, and
			# the card says so
			if match == "fieldname":
				out = page_api.get_chart_data(
					chart, filters=[["customer_group", DESCENDANTS, "India"]], dashboard=doc.name
				)["result"]
				self.assertEqual(
					[s["filter"] for s in out["skipped_filters"]], [["customer_group", DESCENDANTS, "India"]]
				)
			# a group with nothing of theirs under it is said, not answered as zero
			frappe.set_user(USERS["kaveri"])
			try:
				out = page_api.get_chart_data(chart, filters={"territory": "West India"}, dashboard=doc.name)
			finally:
				frappe.set_user("Administrator")
			said = [(e["field"], e["value"]) for e in out["result"]["not_permitted"]]
			self.assertEqual(said, [("territory", "West India")], match)

	def test_a_record_filter_on_a_record_the_reader_may_not_see_is_said(self):
		invoices = self.saved_chart(
			"UR40 invoices", "Number", fixture_spec(self.entry("UR40", "invoices")["spec"])
		)
		orders = self.saved_chart("RV08 list", "List", fixture_spec(self.cases["RV08"]["rows"]))
		entry = {
			"label": "Company",
			"fieldname": "company",
			"fieldtype": "Link",
			"options": PREFIX + "Company",
			"match": "record",
		}
		doc = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": f"Company {frappe.generate_hash(length=6)}",
				"filters_json": json.dumps({"version": 1, "filters": [entry]}),
				"items": [{"item_type": "Chart", "chart": c} for c in (invoices, orders)],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", doc.name, force=True)
		frappe.set_user(USERS["kaveri"])
		for chart in (invoices, orders):
			out = page_api.get_chart_data(chart, filters={"company": HARBOR}, dashboard=doc.name)["result"]
			self.assertEqual(out["rows"], [])
			if chart == orders:
				self.assertEqual(out["total"], 0)
			self.assertEqual([(e["field"], e["value"]) for e in out["not_permitted"]], [("company", HARBOR)])

	def rows_of_every_date(self, case_id) -> dict:
		"""A case's rows query without its own period."""
		rows = fixture_spec(self.cases[case_id]["rows"])
		return {k: v for k, v in rows.items() if k not in ("date_field", "time")}

	def check_rows(self, case_id, user):
		expect = self.expected(case_id, "rows", user)
		options = self.cases[case_id].get("rows_options") or {}
		frappe.set_user(USERS[user])
		try:
			result = page_api.get_rows(fixture_spec(self.cases[case_id]["rows"]), 0, 500, **options)
		finally:
			frappe.set_user("Administrator")
		columns = [c["name"] for c in result["columns"]]
		self.assertEqual(columns, self.cases[case_id]["rows"]["columns"])
		self.assertEqual(result["total"], len(expect.rows))
		got = {r["name"]: r for r in result["rows"]}
		self.assertEqual(set(got), set(expect.rows), f"{case_id}: rows")
		for name, row in got.items():
			want = {c: _norm(expect.rows[name][c]) for c in columns}
			have = {c: _norm(row[c]) for c in columns}
			self.assertTrue(
				all(_same(have[c], want[c]) for c in columns), f"{case_id} {name}: {have} != {want}"
			)
		if expect.order is not None:
			self.assertEqual([r["name"] for r in result["rows"]], expect.order, f"{case_id}: order")
		if self.cases[case_id].get("chart_type") == "List":
			self.check_list_chart(case_id, user, result)

	def check_list_chart(self, case_id, user, rows_result):
		"""The case's rows saved as a List chart answer the same rows through `get_chart_data`, a page
		at a time."""
		rows = fixture_spec(self.cases[case_id]["rows"])
		chart = self.saved_chart(case_id, "List", rows)
		frappe.set_user(USERS[user])
		try:
			first = page_api.get_chart_data(chart, page_length=500)
			second = page_api.get_chart_data(chart, start=2, page_length=3)
		finally:
			frappe.set_user("Administrator")
		self.assertNotIn("locked", first)
		names = [r["name"] for r in rows_result["rows"]]
		self.assertEqual([r["name"] for r in first["result"]["rows"]], names)
		self.assertEqual(first["result"]["total"], rows_result["total"])
		self.assertEqual([r["name"] for r in second["result"]["rows"]], names[2:5])

	def test_every_case_is_here(self):
		cases = list(self.cases.values())
		self.assertEqual(len(cases), 103)
		self.assertEqual(sum(len(c["specs"]) for c in cases), 119)
		self.assertEqual(sum(1 for c in cases if c.get("rows")), 3)
		# every spec and rows query has an oracle, and so a test
		for c in cases:
			if c["specs"] or c.get("rows"):
				self.assertIn(c["id"], ORACLES)
				self.assertEqual(
					set(ORACLES[c["id"]](self.data, (c.get("users") or [c["user"]])[0])),
					{e["name"] for e in c["specs"]} | ({"rows"} if c.get("rows") else set()),
					c["id"],
				)


def make_doctype(name, fields, **kw):
	drop_doctype(name)
	permissions = (
		[]
		if kw.get("istable")
		else [
			{"role": "System Manager", "read": 1, "write": 1, "create": 1, "submit": 1, "cancel": 1}
			if kw.get("is_submittable")
			else {"role": "System Manager", "read": 1, "write": 1, "create": 1},
			{"role": ROLE, "read": 1},
		]
	)
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "hash",
			"fields": fields,
			"permissions": permissions,
			**kw,
		}
	).insert()


def drop_doctype(name):
	frappe.delete_doc("DocType", name, force=True, ignore_missing=True)
	# deleting a DocType keeps its table and rows
	frappe.db.sql_ddl(f"drop table if exists `tab{name}`")


def _test_name(*parts):
	return "test_" + "_".join(frappe.scrub(str(p).replace("-", "_")) for p in parts)


def _add_tests():
	machine_today = datetime.date.today()
	for case in load_cases():
		users = case.get("users") or [case["user"]]
		for user in users:
			suffix = (f"as_{user}",) if len(users) > 1 else ()
			for entry in case["specs"]:

				def test(self, case_id=case["id"], name=entry["name"], user=user):
					self.check_spec(case_id, name, user)

				test.__doc__ = f"{case['id']} {entry['name']}: {case['title']}"
				setattr(TestCases, _test_name(case["id"], entry["name"], *suffix), test)
				# a day early: the site's today can be ahead of the machine's; the test skips when not
				if _future(entry, machine_today - datetime.timedelta(days=1)):

					def future(self, case_id=case["id"], name=entry["name"], user=user):
						self.check_no_period_after_today(case_id, name, user)

					future.__doc__ = f"{case['id']} {entry['name']}: no period after today."
					setattr(
						TestCases,
						_test_name(case["id"], entry["name"], *suffix, "no_period_after_today"),
						future,
					)
			if case.get("rows"):

				def rows(self, case_id=case["id"], user=user):
					self.check_rows(case_id, user)

				rows.__doc__ = f"{case['id']} rows: {case['title']}"
				setattr(TestCases, _test_name(case["id"], "rows", *suffix), rows)


_add_tests()
