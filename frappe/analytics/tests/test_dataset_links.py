# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Link on a Dataset column that points at another Dataset (`mvp/central-site-design.md` part 1):
followed forward (`account.partner.tier`) and backward (a summary of the Bills that point at each
account), each value against the rows worked out here; the guards on the Datasets themselves; the
lock for a reader who may not read a Dataset a chart follows into. Bills and Accounts read live, and
Partners from its stored file, as a Dataset on another Data Source would. The rows are literal SQL:
no table."""

import json
from unittest.mock import patch

import frappe
import frappe.share
from frappe.analytics import api, datasets
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import dump, parse
from frappe.analytics.tests.test_dataset import READER, ROLE, delete_datasets, make_users
from frappe.tests import IntegrationTestCase

PREFIX = "DL "
BILLS, ACCOUNTS, PARTNERS = "DL Bills", "DL Accounts", "DL Partners"
OUTSIDE_ROLE = "DL Accounts Reader"
OUTSIDER = "dl-outsider@example.com"  # OUTSIDE_ROLE: reads Bills and Accounts, not Partners

PARTNER_ROWS = [("P1", "Gold"), ("P2", "Silver"), ("P3", "Gold")]
# name, region, partner, signed up
ACCOUNT_ROWS = [
	("A1", "North", "P1", "2026-01-05"),
	("A2", "South", "P2", "2026-01-10"),
	("A3", "North", "P2", "2026-02-01"),
	("A4", "East", None, "2026-02-15"),
	("A5", "South", "P3", "2026-03-01"),
]
# name, account, amount, status, bill date, taken by
BILL_ROWS = [
	("B01", "A1", 100, "Paid", "2026-01-10", "Administrator"),
	("B02", "A1", 50, "Unpaid", "2026-02-10", "Guest"),
	("B03", "A2", 70, "Paid", "2026-01-20", "Administrator"),
	("B04", "A2", 30, "Paid", "2026-03-01", "Guest"),
	("B05", "A2", 20, "Paid", "2026-03-01", "Administrator"),
	("B06", "A3", 40, "Paid", "2026-03-01", "Administrator"),
	("B07", "A3", 60, "Unpaid", "2026-03-05", "Administrator"),
	("B08", "A9", 15, "Paid", "2026-03-07", "Administrator"),  # no such account (R222)
	("B09", None, 5, "Paid", "2026-03-08", "Administrator"),
	("B10", "A2", 25, "Paid", "2026-01-20", "Guest"),  # B03's date: first is the smaller name
]


def literal(value) -> str:
	if value is None:
		return "null"
	if isinstance(value, int | float):
		return str(value)
	return "'" + value.replace("'", "''") + "'"


def rows_sql(names: list[str], rows: list[tuple]) -> str:
	"""`select ... union all select ...`: each row as literals, the first naming the columns."""
	parts = []
	for i, row in enumerate(rows):
		values = [f"{literal(v)} as {n}" if i == 0 else literal(v) for n, v in zip(names, row, strict=True)]
		parts.append("select " + ", ".join(values))
	return " union all ".join(parts)


def column(fieldname, fieldtype="Data", **extra):
	return {
		"fieldname": fieldname,
		"label": fieldname.replace("_", " ").title(),
		"fieldtype": fieldtype,
		**extra,
	}


def to_dataset(fieldname, target):
	return column(fieldname, "Link", link_to="Dataset", options=target)


def dataset(name, names, rows, columns, roles=(ROLE,), **fields):
	return frappe.get_doc(
		{
			"doctype": "Dataset",
			"dataset_name": name,
			"query": rows_sql(names, rows),
			"columns": columns,
			"roles": [{"role": r} for r in roles],
			**fields,
		}
	).insert()


def make_datasets(partner_rows=PARTNER_ROWS, account_rows=ACCOUNT_ROWS):
	dataset(
		PARTNERS,
		["name", "tier"],
		partner_rows,
		[column("name"), column("tier")],
		key_column="name",
		refresh="Stored",
	)
	dataset(
		ACCOUNTS,
		["name", "region", "partner", "signed_up"],
		account_rows,
		[column("name"), column("region"), to_dataset("partner", PARTNERS), column("signed_up", "Date")],
		roles=(ROLE, OUTSIDE_ROLE),
		key_column="name",
	)
	dataset(
		BILLS,
		["name", "account", "amount", "status", "bill_date", "taken_by"],
		BILL_ROWS,
		[
			column("name"),
			to_dataset("account", ACCOUNTS),
			column("amount", "Float"),
			column("status"),
			column("bill_date", "Date"),
			column("taken_by", "Link", options="User"),
		],
		roles=(ROLE, OUTSIDE_ROLE),
		key_column="name",
	)


def by(spec: dict) -> dict:
	"""A spec's one metric by its one group, as {group: value}."""
	result = frappe.analytics.run({"version": 2, **spec})
	return {row[0]: row[-1] for row in result["rows"]}


def billed_by(field: str, filters=None) -> dict:
	spec = {
		"metrics": [{"key": "billed", "dataset": BILLS, "aggregate": "sum", "field": "amount"}],
		"group_by": [field],
	}
	if filters:
		spec["filters"] = filters
	return by(spec)


def accounts_spec(related: dict, group_by=None) -> dict:
	return {
		"metrics": [{"key": "accounts", "dataset": ACCOUNTS, "aggregate": "count"}],
		"related": [{"dataset": BILLS, "link_field": "account", **related}],
		"group_by": group_by or ["name"],
	}


def worked(bills, field):
	"""Sum of amounts by `field(bill)`."""
	out = {}
	for b in bills:
		key = field(b)
		out[key] = out.get(key, 0) + b[2]
	return out


ACCOUNT = {a[0]: a for a in ACCOUNT_ROWS}
PARTNER = {p[0]: p for p in PARTNER_ROWS}


def region(b):
	return ACCOUNT[b[1]][1] if b[1] in ACCOUNT else None


def tier(b):
	a = ACCOUNT.get(b[1])
	return PARTNER[a[2]][1] if a and a[2] else None


class TestDatasetLinks(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_users()
		if not frappe.db.exists("Role", OUTSIDE_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": OUTSIDE_ROLE, "desk_access": 1}).insert()
		if not frappe.db.exists("User", OUTSIDER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": OUTSIDER,
					"first_name": "dl-outsider",
					"send_welcome_email": 0,
					"roles": [{"role": "Desk User"}, {"role": OUTSIDE_ROLE}],
				}
			).insert()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))

	def setUp(self):
		frappe.set_user("Administrator")
		self.enterContext(patch("frappe.enqueue"))
		self.clean()
		make_datasets()
		datasets.refresh(PARTNERS)
		frappe.db.commit()
		self.fresh()

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("User Permission", {"user": READER}, pluck="name"):
			frappe.delete_doc("User Permission", name, ignore_permissions=True)
		self.clean()
		frappe.db.commit()
		frappe.clear_last_message()

	def clean(self):
		for name in frappe.get_all("Chart", {"chart_name": ["like", f"{PREFIX}%"]}, pluck="name"):
			frappe.delete_doc("Chart", name, force=True)
		for name in frappe.get_all("Metric", {"metric_name": ["like", f"{PREFIX}%"]}, pluck="name"):
			frappe.delete_doc("Metric", name, force=True)
		# their links first: they link to each other
		frappe.db.delete("Dataset Column", {"parent": ("like", f"{PREFIX}%"), "link_to": "Dataset"})
		for name in (
			f"{PREFIX}Uses",
			f"{PREFIX}Codes",
			BILLS,
			ACCOUNTS,
			PARTNERS,
			f"{PREFIX}Renamed",
			f"{PREFIX}Keyless",
		):
			frappe.delete_doc("Dataset", name, force=True, ignore_missing=True)
			datasets.remove_stored(name)
		delete_datasets(PREFIX)

	def fresh(self):
		for key in ("analytics_dataset_read", "analytics_dataset_sources", "analytics_dataset_reads"):
			setattr(frappe.local, key, None)

	def as_user(self, user):
		frappe.set_user(user)
		self.fresh()

	def chart(self, spec: dict) -> str:
		doc = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": f"{PREFIX}{frappe.generate_hash(length=6)}",
				"chart_type": "Table",
				"spec": json.dumps({"version": 2, **spec}),
			}
		).insert()
		return doc.name

	# forward

	def test_a_link_to_a_dataset_gives_the_linked_rows_column(self):
		self.assertEqual(billed_by("account.region"), worked(BILL_ROWS, region))

	def test_two_links_deep_into_a_stored_dataset(self):
		self.assertTrue(datasets.stored_file(frappe.get_doc("Dataset", PARTNERS)))
		self.assertEqual(billed_by("account.partner.tier"), worked(BILL_ROWS, tier))

	def test_a_filter_on_a_linked_column(self):
		got = billed_by("status", [["account.partner.tier", "=", "Gold"]])
		self.assertEqual(got, worked([b for b in BILL_ROWS if tier(b) == "Gold"], lambda b: b[3]))

	def test_a_list_of_rows_names_a_linked_column(self):
		rows = page_api.get_rows(
			{
				"version": 2,
				"source": {"dataset": BILLS},
				"columns": ["name", "account.region"],
				"order_by": [{"by": "name"}],
			},
			limit=100,
		)["rows"]
		self.assertEqual({r["name"]: r["account.region"] for r in rows}, {b[0]: region(b) for b in BILL_ROWS})

	def test_a_key_with_two_rows_shows_no_number_and_says_which(self):
		"""R221, the owner's pick: no number, and the Dataset and one key named."""
		self.clean()
		make_datasets(account_rows=[*ACCOUNT_ROWS, ("A2", "West", None, "2026-03-02")])
		datasets.refresh(PARTNERS)
		self.fresh()
		with self.assertRaisesRegex(
			frappe.ValidationError, "has two rows for .*A2.*: a link needs one row per key"
		):
			billed_by("account.region")

	def test_a_stored_refresh_that_finds_two_rows_for_a_key_fails_and_keeps_its_file(self):
		doc = frappe.get_doc("Dataset", PARTNERS)
		kept = datasets.stored_file(doc)
		# the definition stays: a changed query would be a new file
		with patch.object(
			datasets, "dataset_rows", return_value=(["name", "tier"], [*PARTNER_ROWS, ("P1", "Bronze")])
		):
			datasets.refresh(PARTNERS)
		frappe.db.commit()
		doc.reload()
		self.assertIn("two rows for P1", doc.last_error)
		self.assertEqual(datasets.stored_file(doc), kept)
		self.fresh()
		self.assertEqual(billed_by("account.partner.tier"), worked(BILL_ROWS, tier))

	# backward

	def test_a_count_of_the_rows_that_point_here(self):
		got = by(
			accounts_spec(
				{"key": "paid", "aggregate": "count", "filters": [["status", "=", "Paid"]]}, ["paid"]
			)
		)
		counts = [sum(1 for b in BILL_ROWS if b[1] == a[0] and b[3] == "Paid") for a in ACCOUNT_ROWS]
		self.assertEqual(got, {n: counts.count(n) for n in set(counts)})

	def test_ranges_of_the_count(self):
		spec = accounts_spec(
			{"key": "paid", "aggregate": "count", "filters": [["status", "=", "Paid"]]},
			[
				{
					"field": "paid",
					"ranges": [
						{"label": "None", "from": 0, "to": 0},
						{"label": "One", "from": 1, "to": 1},
						{"label": "More", "from": 2},
					],
				}
			],
		)
		self.assertEqual(by(spec), {"None": 2, "One": 2, "More": 1})

	def test_the_first_and_last_bill_by_date_ties_to_the_smaller_and_larger_name(self):
		paid = [["status", "=", "Paid"]]
		for how, want in (
			("first", {"A1": "B01", "A2": "B03", "A3": "B06"}),
			("last", {"A1": "B01", "A2": "B05", "A3": "B06"}),
		):
			result = frappe.analytics.run(
				{
					"version": 2,
					"metrics": [{"key": "accounts", "dataset": ACCOUNTS, "aggregate": "count"}],
					"related": [
						{
							"key": "bill",
							"dataset": BILLS,
							"link_field": "account",
							"aggregate": how,
							"field": "name",
							"order_by": "bill_date",
							"filters": paid,
						}
					],
					"group_by": ["name", "bill"],
				}
			)
			got = {r[0]: r[1] for r in result["rows"]}
			self.assertEqual(got, {**want, "A4": None, "A5": None}, how)

	def test_the_first_bills_date_is_a_date(self):
		result = frappe.analytics.run(
			{
				"version": 2,
				**accounts_spec(
					{
						"key": "first_paid",
						"aggregate": "first",
						"field": "bill_date",
						"order_by": "bill_date",
						"filters": [["status", "=", "Paid"]],
					},
					["name", "first_paid"],
				),
			}
		)
		got = {r[0]: str(r[1]) if r[1] else None for r in result["rows"]}
		self.assertEqual(
			got, {"A1": "2026-01-10", "A2": "2026-01-20", "A3": "2026-03-01", "A4": None, "A5": None}
		)
		self.assertEqual(result["columns"][1]["fieldtype"], "Date")

	def test_a_sum_through_a_link_column_of_a_step(self):
		"""`via`: on Bills' rows, the paid total of each bill's account."""
		result = frappe.analytics.run(
			{
				"version": 2,
				"metrics": [{"key": "bills", "dataset": BILLS, "aggregate": "count"}],
				"related": [
					{
						"key": "account_paid",
						"dataset": BILLS,
						"link_field": "account",
						"via": "account",
						"aggregate": "sum",
						"field": "amount",
						"filters": [["status", "=", "Paid"]],
					}
				],
				"group_by": ["name", "account_paid"],
			}
		)
		got = {r[0]: r[1] for r in result["rows"]}
		paid = worked([b for b in BILL_ROWS if b[3] == "Paid"], lambda b: b[1])
		self.assertEqual(got["B02"], paid["A1"])
		self.assertEqual(got["B08"], paid["A9"])  # no account row: the key still matches
		self.assertEqual(got["B09"], 0)

	def test_a_path_through_a_steps_group_on_a_link_to_a_dataset(self):
		"""A step grouped by Bills' `account` keeps it a Link to Accounts: `account.partner` on the
		step's rows reads Accounts' rows, not a DocType named Accounts (ticket 221)."""
		got = by(
			{
				"metrics": [{"key": "paid", "step": "by account", "aggregate": "sum", "field": "total"}],
				"filters": [["account.partner", "in", ["P2"]]],
				"steps": {
					"by account": {
						"group_by": ["account"],
						"metrics": [
							{"key": "total", "dataset": BILLS, "aggregate": "sum", "field": "amount"}
						],
					}
				},
			}
		)
		self.assertEqual(list(got.values()), [145 + 100])  # A2 and A3, the accounts of P2

	def test_a_related_link_that_points_elsewhere_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "is not a Link to"):
			by(
				{
					"metrics": [{"key": "p", "dataset": PARTNERS, "aggregate": "count"}],
					"related": [
						{"key": "n", "dataset": BILLS, "link_field": "account", "aggregate": "count"}
					],
					"group_by": ["n"],
				}
			)

	def test_a_dataset_related_value_on_a_doctype_it_does_not_point_at_is_refused(self):
		# a DocType's records take a Dataset's value since ticket 212 (L4), when its Link points at them
		with self.assertRaisesRegex(frappe.ValidationError, "is not a Link to ToDo"):
			by(
				{
					"metrics": [{"key": "t", "doctype": "ToDo", "aggregate": "count"}],
					"related": [
						{"key": "n", "dataset": BILLS, "link_field": "account", "aggregate": "count"}
					],
					"group_by": ["n"],
				}
			)

	# permissions

	def test_a_reader_limited_by_user_permissions_counts_only_their_rows(self):
		"""A related summary counts only the related rows the reader reads: Bills taken by Guest are
		left out by their User Permission on User."""
		frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": "User", "for_value": "Administrator"}
		).insert(ignore_permissions=True)
		self.as_user(READER)
		result = frappe.analytics.run(
			{"version": 2, **accounts_spec({"key": "n", "aggregate": "count"}, ["name", "n"])}
		)
		mine = [b for b in BILL_ROWS if b[5] == "Administrator"]
		self.assertEqual(
			{r[0]: r[1] for r in result["rows"]},
			{a[0]: sum(1 for b in mine if b[1] == a[0]) for a in ACCOUNT_ROWS},
		)
		self.assertEqual(billed_by("account.region"), worked(mine, region))

	def test_a_chart_that_follows_into_a_dataset_the_reader_may_not_read_is_locked(self):
		"""The outsider reads Bills and Accounts, not Partners: a chart by the partner's tier is locked in
		the lists, on a single read, on the page, and for a share; one by the region is not."""
		spec = {
			"metrics": [{"key": "billed", "dataset": BILLS, "aggregate": "sum", "field": "amount"}],
			"group_by": ["account.partner.tier"],
		}
		tiers = self.chart(spec)
		regions = self.chart({**spec, "group_by": ["account.region"]})
		related = self.chart(
			{
				"metrics": [{"key": "p", "dataset": PARTNERS, "aggregate": "count"}],
				"related": [{"key": "n", "dataset": ACCOUNTS, "link_field": "partner", "aggregate": "count"}],
				"group_by": ["n"],
			}
		)
		self.assertEqual(
			[(s.source_type, s.source) for s in frappe.get_doc("Chart", tiers).sources],
			[("Dataset", BILLS), ("Dataset", ACCOUNTS), ("Dataset", PARTNERS)],
		)
		self.assertEqual(
			[(s.source_type, s.source) for s in frappe.get_doc("Chart", related).sources],
			[("Dataset", ACCOUNTS), ("Dataset", PARTNERS)],
		)
		frappe.db.commit()
		self.as_user(OUTSIDER)
		listed = set(frappe.get_list("Chart", filters={"chart_name": ["like", f"{PREFIX}%"]}, pluck="name"))
		self.assertEqual(listed, {regions})
		page = page_api.get_list("Chart", fields=["name"], filters=[["chart_name", "like", f"{PREFIX}%"]])
		self.assertEqual({r.name for r in page if r.locked}, {tiers, related})
		self.assertEqual(api._denied_sources(parse({"version": 2, **spec})), [f"Dataset {PARTNERS}"])
		with self.assertRaises(frappe.PermissionError):
			billed_by("account.partner.tier")
		self.assertEqual(billed_by("account.region"), worked(BILL_ROWS, region))
		frappe.set_user("Administrator")
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be shared with"):
			frappe.share.add("Chart", tiers, OUTSIDER, read=1)

	# the builder and a dashboard

	def test_describing_a_dataset_follows_its_links_and_lists_what_points_at_it(self):
		described = api.describe_dataset(ACCOUNTS)
		fields = {f["fieldname"]: f for f in described["fields"]}
		self.assertEqual(fields["partner"]["link_to"], "Dataset")
		self.assertIn("partner.tier", fields)
		self.assertEqual(
			[(r["dataset"], r["link_field"]) for r in described["related"]], [(BILLS, "account")]
		)
		# the outsider may not read Partners: its link is not followed
		self.as_user(OUTSIDER)
		fields = {f["fieldname"]: f for f in api.describe_dataset(ACCOUNTS)["fields"]}
		self.assertTrue(fields["partner"]["locked"])
		self.assertNotIn("partner.tier", fields)

	def test_a_filter_on_a_link_to_a_dataset_searches_its_keys(self):
		self.assertEqual(page_api.search_dataset_keys(ACCOUNTS, "a"), [{"value": a[0]} for a in ACCOUNT_ROWS])
		self.assertEqual(page_api.search_dataset_keys(PARTNERS, "2"), [{"value": "P2"}])
		self.as_user(OUTSIDER)
		with self.assertRaises(frappe.PermissionError):
			page_api.search_dataset_keys(PARTNERS, "")

	def test_a_dashboard_filter_reaches_every_dataset_card_with_the_column(self):
		"""Bills and Accounts cards: + Filter offers the account once, a Link to Accounts that each card
		names by its own column (the key column of Accounts), and the bill's date on Bills only."""
		bills = self.chart(
			{
				"metrics": [{"key": "billed", "dataset": BILLS, "aggregate": "sum", "field": "amount"}],
				"group_by": ["status"],
			}
		)
		accounts = self.chart(
			{"metrics": [{"key": "n", "dataset": ACCOUNTS, "aggregate": "count"}], "group_by": ["region"]}
		)
		offered = {f["fieldname"]: f for f in page_api.get_dashboard_filter_fields([bills, accounts])}
		[account] = [f for f in offered.values() if f["options"] == ACCOUNTS]
		self.assertEqual(
			(account["fieldname"], account["fieldtype"], account["link_to"], account["charts"]),
			("account", "Link", "Dataset", 2),
		)
		self.assertEqual(account["columns"], {ACCOUNTS: "name"})
		# a Date column reaches the cards that have one of its label; a text column of few values is a
		# filter on the values its rows hold (ticket 220, C3)
		self.assertEqual(offered["bill_date"]["charts"], 1)
		self.assertEqual(
			(offered["status"]["values_of"], offered["status"]["values_column"]), (BILLS, "status")
		)
		self.assertEqual(offered["partner"]["options"], PARTNERS)
		entry = {k: account[k] for k in api.FILTER_KEYS if k in account}
		dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": f"{PREFIX}{frappe.generate_hash(length=6)}",
				"filters_json": json.dumps({"version": 1, "filters": [entry]}),
				"items": [{"item_type": "Chart", "chart": c} for c in (bills, accounts)],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", dashboard.name, force=True)
		values = {entry["fieldname"]: "A2"}
		billed = api.chart_result(bills, filters=values, dashboard=dashboard.name)
		counted = api.chart_result(accounts, filters=values, dashboard=dashboard.name)
		a2 = [b for b in BILL_ROWS if b[1] == "A2"]
		self.assertEqual({r[0]: r[-1] for r in billed["result"]["rows"]}, worked(a2, lambda b: b[3]))
		self.assertEqual({r[0]: r[-1] for r in counted["result"]["rows"]}, {"South": 1})

	def test_a_dashboard_filter_one_link_away_reaches_every_card_with_the_column_or_path(self):
		"""Ticket 220, C3: Account > Region is one filter for a card on Bills (through its account)
		and a card on Accounts (its own region), and it filters each."""
		bills = self.chart(
			{
				"metrics": [{"key": "billed", "dataset": BILLS, "aggregate": "sum", "field": "amount"}],
				"group_by": ["status"],
			}
		)
		accounts = self.chart(
			{"metrics": [{"key": "n", "dataset": ACCOUNTS, "aggregate": "count"}], "group_by": ["region"]}
		)
		offered = {f["fieldname"]: f for f in page_api.get_dashboard_filter_fields([bills, accounts])}
		region = offered["region"]
		self.assertEqual(
			(region["charts"], region["columns"], region["values_of"], region["values_column"]),
			(2, {BILLS: "account.region"}, ACCOUNTS, "region"),
		)
		# a Link one link away; the key of the Dataset linked to is the Link itself, no path
		# named by the column a card has (Accounts' own partner), the path beside it
		self.assertEqual(offered["partner"]["columns"], {BILLS: "account.partner"})
		self.assertNotIn("account_account", offered)
		# two cards on one Dataset are two cards it reaches, by the path as by its own column
		billed_twice = page_api.get_dashboard_filter_fields([bills, bills, accounts])
		self.assertEqual({f["fieldname"]: f["charts"] for f in billed_twice}["region"], 3)
		entry = {k: region[k] for k in api.FILTER_KEYS if k in region}
		dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": f"{PREFIX}{frappe.generate_hash(length=6)}",
				"filters_json": json.dumps({"version": 1, "filters": [entry]}),
				"items": [{"item_type": "Chart", "chart": c} for c in (bills, accounts)],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", dashboard.name, force=True)
		values = {"region": ["North"]}
		north = {a[0] for a in ACCOUNT_ROWS if a[1] == "North"}
		billed = api.chart_result(bills, filters=values, dashboard=dashboard.name)
		counted = api.chart_result(accounts, filters=values, dashboard=dashboard.name)
		self.assertEqual(
			{r[0]: r[-1] for r in billed["result"]["rows"]},
			worked([b for b in BILL_ROWS if b[1] in north], lambda b: b[3]),
		)
		self.assertEqual({r[0]: r[-1] for r in counted["result"]["rows"]}, {"North": 2})
		# its list is the values Accounts' rows hold
		self.assertEqual(
			page_api.search_dataset_keys(ACCOUNTS, column="region"),
			[{"value": v} for v in ("East", "North", "South")],
		)

	def test_a_card_says_a_filter_on_its_own_column_by_its_label(self):
		"""Ticket 221: a filter on a related value says its label, not its key title-cased."""
		from frappe.analytics.api import filter_fields_of
		from frappe.analytics.spec import parse

		related = {
			"key": "first_bill",
			"label": "Bills: First Bill Date",
			"aggregate": "first",
			"field": "bill_date",
			"order_by": "bill_date",
		}
		spec = {"version": 2, **accounts_spec(related), "filters": [["first_bill", "is", "set"]]}
		said = filter_fields_of(parse(spec))
		self.assertEqual(said["first_bill"]["label"], "Bills: First Bill Date")

	def test_a_select_by_a_path_and_a_cards_own_select_of_that_column_are_one_filter(self):
		"""Ticket 221, item 6: Account > Kind on a card of Bills is the filter a card of Accounts has
		as its own Kind; a Kind of another Dataset is a filter of its own, of another name."""
		kinds, sold, other = f"{PREFIX}Kinds", f"{PREFIX}Sold", f"{PREFIX}Other Kinds"
		for name in (sold, kinds, other):
			frappe.delete_doc("Dataset", name, force=True, ignore_missing=True)
		select = {"options": "Gold\nSilver"}
		dataset(
			kinds,
			["name", "kind"],
			[("K1", "Gold"), ("K2", "Silver")],
			[column("name"), column("kind", "Select", **select)],
			key_column="name",
		)
		dataset(
			sold,
			["name", "account"],
			[("S1", "K1")],
			[column("name"), to_dataset("account", kinds)],
			key_column="name",
		)
		dataset(
			other,
			["name", "kind"],
			[("O1", "Gold")],
			[column("name"), column("kind", "Select", **select)],
			key_column="name",
		)
		self.addCleanup(
			lambda: [
				frappe.delete_doc("Dataset", n, force=True, ignore_missing=True) for n in (sold, kinds, other)
			]
		)
		cards = [
			self.chart({"metrics": [{"key": "n", "dataset": d, "aggregate": "count"}]}) for d in (kinds, sold)
		]
		offered = {f["label"]: f for f in page_api.get_dashboard_filter_fields(cards)}
		self.assertNotIn("Account \u203a Kind", offered)
		self.assertEqual((offered["Kind"]["charts"], offered["Kind"]["columns"]), (2, {sold: "account.kind"}))
		self.assertNotIn("_columns_of", offered["Kind"])
		# another Dataset's Kind is not that column: the path keeps a name of its own
		cards = [
			self.chart({"metrics": [{"key": "n", "dataset": d, "aggregate": "count"}]}) for d in (other, sold)
		]
		offered = {f["label"]: f for f in page_api.get_dashboard_filter_fields(cards)}
		self.assertEqual(offered["Kind"]["charts"], 1)
		self.assertEqual(offered["Account \u203a Kind"]["columns"], {sold: "account.kind"})

	def test_a_link_to_a_dataset_with_a_title_column_shows_its_title(self):
		"""Ticket 220, C3: Partners titled by their tier; a chart grouped by the partner says the
		title beside each key, and a filter's list finds a partner by it."""
		doc = frappe.get_doc("Dataset", PARTNERS)
		doc.title_column = "tier"
		doc.save()
		result = frappe.analytics.run(
			{
				"version": 2,
				"metrics": [{"key": "billed", "dataset": BILLS, "aggregate": "sum", "field": "amount"}],
				"group_by": ["account.partner"],
			}
		)
		[group] = [c for c in result["columns"] if c["kind"] == "group"]
		self.assertEqual(group["titles"], {"P1": "Gold", "P2": "Silver"})
		self.assertEqual(
			page_api.search_dataset_keys(PARTNERS, "silver"), [{"value": "P2", "label": "Silver"}]
		)
		# a dashboard filter's chip says the titles of the keys it holds (ticket 221, item 7)
		self.assertEqual(page_api.dataset_titles(PARTNERS, json.dumps(["P2", "P9"])), {"P2": "Silver"})
		# its key is no title: a Link shows the key then
		doc.title_column = doc.key_column
		doc.save()
		self.assertIsNone(doc.title_column)

	def test_a_key_column_offered_as_a_dashboard_filter_is_named_by_its_column(self):
		"""Ticket 211: the key column of Accounts is offered by its own label, its Dataset beside it."""
		accounts = self.chart(
			{"metrics": [{"key": "n", "dataset": ACCOUNTS, "aggregate": "count"}], "group_by": ["region"]}
		)
		[key] = [f for f in page_api.get_dashboard_filter_fields([accounts]) if f["options"] == ACCOUNTS]
		self.assertEqual((key["label"], key["of_dataset"]), ("Name", ACCOUNTS))

	def test_a_path_two_links_deep_is_named_by_its_labels(self):
		"""Ticket 211: a saved grouping two Dataset links deep reads as the picker wrote it, and a
		path that names no column is none."""
		got = page_api.get_field_labels(
			dataset=BILLS, fieldnames=["account.partner.tier", "account.nothing", "amount"]
		)
		self.assertEqual(
			[(f["fieldname"], f["label"], f["can_read"]) for f in got],
			[
				("account.partner.tier", "Account \u203a Partner \u203a Tier", True),
				("amount", "Amount", True),
			],
		)

	def test_a_saved_metrics_path_into_a_dataset_is_read_too(self):
		"""A chart of a saved Metric on Bills grouped by the partner's tier reads Partners: it is locked
		for one who may not read it, as a chart on Bills itself is."""
		metric = frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": f"{PREFIX}Billed",
				"spec": json.dumps({"version": 2, "dataset": BILLS, "aggregate": "sum", "field": "amount"}),
			}
		).insert()
		spec = parse(
			{
				"version": 2,
				"metrics": [{"key": "b", "metric": metric.name}],
				"group_by": ["account.partner.tier"],
			}
		)
		self.assertIn(("Dataset", PARTNERS, None), api.spec_sources(spec))

	def test_a_dataset_link_joins_a_doctype_cards_filter_only_to_the_same_doctype(self):
		field = {"fieldname": "customer", "fieldtype": "Link", "options": "Customer"}
		column = frappe._dict(fieldname="customer", fieldtype="Link", options="Customer", link_to="DocType")
		self.assertTrue(page_api.joins(field, column))
		self.assertFalse(page_api.joins(field, frappe._dict(column, link_to="Dataset", options="Clients")))
		self.assertFalse(page_api.joins(field, frappe._dict(column, options="Supplier")))

	# the Datasets themselves

	def test_a_link_to_a_dataset_without_a_key_column_is_refused(self):
		dataset(f"{PREFIX}Keyless", ["name"], [("K1",)], [column("name")])
		with self.assertRaisesRegex(frappe.ValidationError, "has no key column"):
			dataset(f"{PREFIX}Pointing", ["k"], [("K1",)], [to_dataset("k", f"{PREFIX}Keyless")])

	def test_a_key_column_must_be_a_column(self):
		doc = frappe.get_doc("Dataset", PARTNERS)
		doc.key_column = "nothing"
		with self.assertRaisesRegex(frappe.ValidationError, "is none of its columns"):
			doc.save()

	def test_a_key_column_stays_while_others_link_to_it(self):
		"""R225."""
		doc = frappe.get_doc("Dataset", ACCOUNTS)
		doc.key_column = "region"
		with self.assertRaisesRegex(frappe.ValidationError, f"{BILLS}.account"):
			doc.save()

	def test_a_dataset_others_link_to_is_not_deleted(self):
		"""R223."""
		with self.assertRaisesRegex(frappe.LinkExistsError, f"{ACCOUNTS}.partner"):
			frappe.delete_doc("Dataset", PARTNERS)

	def test_a_rename_follows_into_the_links_and_the_charts(self):
		"""R224: a Link to the Dataset and a chart's related value name it by its new name."""
		chart = self.chart(accounts_spec({"key": "n", "aggregate": "count"}, ["n"]))
		# a dashboard's filter on a Link to it, which reaches its cards by its key column (ticket 211)
		account = {"label": "Account", "fieldname": "account", "fieldtype": "Link", "link_to": "Dataset"}
		dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": f"{PREFIX}{frappe.generate_hash(length=6)}",
				"filters_json": json.dumps(
					{
						"version": 1,
						"filters": [
							{**account, "options": ACCOUNTS, "columns": {ACCOUNTS: "name"}},
							# on its key column, keyed by its name
							{**account, "fieldname": frappe.scrub(ACCOUNTS), "options": ACCOUNTS},
						],
					}
				),
				"items": [{"item_type": "Chart", "chart": chart}],
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Dashboard", dashboard.name, force=True)
		frappe.rename_doc("Dataset", ACCOUNTS, f"{PREFIX}Renamed")
		self.addCleanup(frappe.delete_doc, "Dataset", f"{PREFIX}Renamed", force=True, ignore_missing=True)
		kept, key = json.loads(frappe.db.get_value("Dashboard", dashboard.name, "filters_json"))["filters"]
		self.assertEqual(
			kept, {**account, "options": f"{PREFIX}Renamed", "columns": {f"{PREFIX}Renamed": "name"}}
		)
		self.assertEqual(
			key, {**account, "fieldname": frappe.scrub(f"{PREFIX}Renamed"), "options": f"{PREFIX}Renamed"}
		)
		column = next(c for c in frappe.get_doc("Dataset", BILLS).columns if c.fieldname == "account")
		self.assertEqual(column.options, f"{PREFIX}Renamed")
		spec = json.loads(frappe.db.get_value("Chart", chart, "spec"))
		self.assertEqual(spec["metrics"][0]["dataset"], f"{PREFIX}Renamed")
		self.fresh()
		self.assertEqual(billed_by("account.region"), worked(BILL_ROWS, region))

	def test_a_link_loop_is_followed_to_the_depth_limit(self):
		"""R228: Accounts → Partners → Accounts is allowed; a path stops at depth 6."""
		doc = frappe.get_doc("Dataset", PARTNERS)
		doc.append("columns", to_dataset("home", ACCOUNTS))
		doc.query = rows_sql(["name", "tier", "home"], [(*p, "A1") for p in PARTNER_ROWS])
		doc.save()
		datasets.refresh(PARTNERS)
		frappe.db.commit()
		self.fresh()
		got = billed_by("account.partner.home.region")
		self.assertEqual(got, worked(BILL_ROWS, lambda b: "North" if tier(b) else None))
		with self.assertRaisesRegex(frappe.ValidationError, "a path of Link fields"):
			billed_by("account.partner.home.partner.home.partner.home.region")

	def test_a_number_key_meets_a_text_link_as_text(self):
		"""R226: the key and the link compared as text: "2" meets 2, "02" does not."""
		dataset(
			f"{PREFIX}Codes",
			["code", "word"],
			[(1, "One"), (2, "Two")],
			[column("code", "Int"), column("word")],
			key_column="code",
		)
		dataset(
			f"{PREFIX}Uses",
			["name", "code"],
			[("u1", "1"), ("u2", "2"), ("u3", "02")],
			[column("name"), to_dataset("code", f"{PREFIX}Codes")],
			key_column="name",
		)
		got = by(
			{
				"metrics": [{"key": "n", "dataset": f"{PREFIX}Uses", "aggregate": "count"}],
				"group_by": ["code.word"],
			}
		)
		self.assertEqual(got, {"One": 1, "Two": 1, None: 1})

	# the spec

	def test_a_spec_with_a_dataset_related_value_reads_and_dumps_at_version_2(self):
		dumped = dump(parse({"version": 2, **accounts_spec({"key": "n", "aggregate": "count"})}))
		self.assertEqual(dumped["version"], 2)
		self.assertEqual(dumped["related"][0]["dataset"], BILLS)
		self.assertNotIn("doctype", dumped["related"][0])

	def test_an_old_related_value_dumps_as_before(self):
		old = {
			"version": 1,
			"metrics": [{"key": "c", "label": "C", "doctype": "Customer", "aggregate": "count"}],
			"related": [
				{"key": "n", "doctype": "Sales Invoice", "link_field": "customer", "aggregate": "count"}
			],
		}
		self.assertEqual(dump(parse(old)), old)

	def test_first_or_last_on_a_dataset_needs_its_date(self):
		with self.assertRaisesRegex(frappe.ValidationError, "say which date orders them"):
			parse(
				{
					"version": 2,
					**accounts_spec({"key": "f", "aggregate": "first", "field": "bill_date"}),
				}
			)
