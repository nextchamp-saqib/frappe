# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Query Dataset (`mvp/central-site-design.md` part 2): SQL in DuckDB's dialect over other
Datasets, its inputs, each read whole as the system reads it. Always Stored, refreshed after its
inputs, its rows as of its oldest input's; the same check, timeout and row cap as a SQL Dataset's
SQL; it reads only its inputs; a cycle is refused and an input in use is not deleted. Its own role
list decides who reads it, and User Permissions apply through its own Link columns. The inputs'
rows are literal SQL: no table. No job runs: `frappe.enqueue` is patched and the tests refresh."""

import datetime
import os
from unittest.mock import patch

import frappe
from frappe.analytics import datasets
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests.test_dataset import OTHER, READER, ROLE, delete_datasets, make_users
from frappe.analytics.tests.test_dataset_links import column, dataset
from frappe.tests import IntegrationTestCase

PREFIX = "DQ "
ACCOUNTS, BILLS, BY_REGION = "DQ Accounts", "DQ Bills", "DQ Billed by Region"
INPUT_ROLE = "DQ Input Reader"

# name, region
ACCOUNT_ROWS = [("A1", "North"), ("A2", "South"), ("A3", "North"), ("A4", "East")]
# name, account, amount, taken by
BILL_ROWS = [
	("B1", "A1", 100.0, "Administrator"),
	("B2", "A1", 50.0, "Guest"),
	("B3", "A2", 70.0, "Administrator"),
	("B4", "A3", 40.0, "Administrator"),
	("B5", "A3", 60.0, "Guest"),
	("B6", "A9", 15.0, "Administrator"),  # no such account: the join leaves it out
]
QUERY = """select a.region, b.taken_by, sum(b.amount) as billed, count(*) as bills
from b join a on a.name = b.account
group by a.region, b.taken_by"""
QUERY_COLUMNS = [
	column("region"),
	column("taken_by", "Link", options="User"),
	column("billed", "Float"),
	column("bills", "Int"),
]


def worked(bills=BILL_ROWS) -> dict:
	"""(region, taken by) -> (billed, bills), as the SQL would give them."""
	region = dict(ACCOUNT_ROWS)
	out = {}
	for _name, account, amount, user in bills:
		if account not in region:
			continue
		billed, n = out.get((region[account], user), (0, 0))
		out[(region[account], user)] = (billed + amount, n + 1)
	return out


def make_inputs():
	"""Accounts read live; Bills stored, as a Dataset on a slow source would be."""
	dataset(
		ACCOUNTS,
		["name", "region"],
		ACCOUNT_ROWS,
		[column("name"), column("region")],
		roles=(INPUT_ROLE,),
		key_column="name",
	)
	dataset(
		BILLS,
		["name", "account", "amount", "taken_by"],
		BILL_ROWS,
		[column("name"), column("account"), column("amount", "Float"), column("taken_by")],
		roles=(INPUT_ROLE,),
		refresh="Stored",
	)


def query_dataset(name=BY_REGION, query=QUERY, inputs=(("b", BILLS), ("a", ACCOUNTS)), **fields):
	return frappe.get_doc(
		{
			"doctype": "Dataset",
			"dataset_name": name,
			"kind": "Query",
			"query": query,
			"inputs": [{"alias": alias, "dataset": d} for alias, d in inputs],
			"columns": QUERY_COLUMNS if query == QUERY else [],
			"roles": [{"role": ROLE}],
			**fields,
		}
	).insert()


def rows_of(name=BY_REGION) -> dict:
	result = frappe.analytics.run(
		{
			"version": 2,
			"metrics": [
				{"key": "billed", "dataset": name, "aggregate": "sum", "field": "billed"},
				{"key": "bills", "dataset": name, "aggregate": "sum", "field": "bills"},
			],
			"group_by": ["region", "taken_by"],
		}
	)
	return {(r[0], r[1]): (r[2], r[3]) for r in result["rows"]}


class TestQueryDataset(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_users()
		if not frappe.db.exists("Role", INPUT_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": INPUT_ROLE, "desk_access": 1}).insert()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))

	def setUp(self):
		frappe.set_user("Administrator")
		self.enqueue = self.enterContext(patch("frappe.enqueue"))
		self.clean()
		make_inputs()
		self.refresh(BILLS)

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("User Permission", {"user": READER}, pluck="name"):
			frappe.delete_doc("User Permission", name, ignore_permissions=True)
		self.clean()
		frappe.clear_last_message()

	def clean(self):
		# the Query Datasets first: they read the others
		frappe.db.delete("Dataset Input", {"parent": ("like", f"{PREFIX}%")})
		for name in frappe.get_all("Dataset", {"name": ["like", f"{PREFIX}%"]}, pluck="name"):
			datasets.remove_stored(name)
		delete_datasets(PREFIX)
		frappe.db.commit()
		self.fresh()

	def fresh(self):
		for key in ("analytics_dataset_read", "analytics_dataset_sources", "analytics_dataset_reads"):
			setattr(frappe.local, key, None)

	def as_user(self, user):
		frappe.set_user(user)
		self.fresh()

	def refresh(self, name=BY_REGION):
		datasets.refresh(name)
		frappe.db.commit()
		self.fresh()

	def asked_refresh(self) -> list[str]:
		return [c.kwargs["name"] for c in self.enqueue.call_args_list]

	# its rows

	def test_its_rows_are_its_sql_over_its_inputs_kept_in_a_file(self):
		doc = query_dataset()
		frappe.db.commit()
		self.assertEqual(doc.refresh, "Stored")
		self.refresh()
		doc.reload()
		self.assertFalse(doc.last_error)
		self.assertTrue(datasets.stored_file(doc))
		self.assertEqual(doc.refreshed_rows, len(worked()))
		self.assertEqual(rows_of(), worked())
		self.assertTrue(frappe.local.analytics_dataset_reads[BY_REGION]["stored"])

	def test_it_is_always_stored_and_reads_no_data_source(self):
		doc = query_dataset(refresh="Live")
		self.assertEqual(doc.refresh, "Stored")
		self.assertIsNone(doc.data_source)

	def test_its_columns_are_filled_from_its_query(self):
		doc = query_dataset(query="select a.name, a.region from a", inputs=(("a", ACCOUNTS),))
		self.assertEqual(
			[(c.fieldname, c.fieldtype) for c in doc.columns], [("name", "Data"), ("region", "Data")]
		)

	def test_with_no_file_yet_it_reads_its_inputs_now_and_asks_for_a_refresh(self):
		query_dataset()
		frappe.db.commit()
		self.enqueue.reset_mock()
		self.fresh()
		self.assertEqual(rows_of(), worked())
		self.assertIn(BY_REGION, self.asked_refresh())

	def test_its_rows_are_as_of_its_oldest_input(self):
		"""Bills' file is a day old and Accounts is read live: the Query Dataset's rows are a day old,
		whenever it was refreshed."""
		path = datasets.stored_file(frappe.get_doc("Dataset", BILLS))
		day_ago = datetime.datetime.now() - datetime.timedelta(days=1)
		os.utime(path, (day_ago.timestamp(), day_ago.timestamp()))
		bills_as_of = datasets.file_time(path)
		query_dataset()
		frappe.db.commit()
		self.refresh()
		doc = frappe.get_doc("Dataset", BY_REGION)
		self.assertEqual(datasets.stored_as_of(datasets.stored_file(doc)), bills_as_of)
		self.assertGreater(doc.last_refreshed, bills_as_of)
		rows_of()
		self.assertEqual(frappe.local.analytics_dataset_reads[BY_REGION]["as_of"], bills_as_of)
		self.assertEqual(page_api.stored_state(BY_REGION)["as_of"], bills_as_of)

	def test_a_refresh_of_an_input_asks_for_the_query_datasets_that_read_it(self):
		query_dataset()
		frappe.db.commit()
		self.refresh()
		self.enqueue.reset_mock()
		self.refresh(BILLS)
		self.assertEqual(self.asked_refresh(), [BY_REGION])
		# a failed refresh of the input writes nothing new: nothing to read again
		self.enqueue.reset_mock()
		with patch.object(datasets, "dataset_rows", side_effect=frappe.ValidationError("down")):
			self.refresh(BILLS)
		self.assertEqual(self.asked_refresh(), [])

	def test_an_input_whose_refresh_failed_is_read_from_its_last_good_file(self):
		with patch.object(datasets, "dataset_rows", side_effect=frappe.ValidationError("down")):
			self.refresh(BILLS)
		self.assertIn("down", frappe.db.get_value("Dataset", BILLS, "last_error"))
		query_dataset()
		frappe.db.commit()
		self.refresh()
		self.assertEqual(rows_of(), worked())

	# its SQL: only a read of its inputs

	def test_a_name_outside_its_inputs_is_refused_by_name(self):
		with self.assertRaisesRegex(
			frappe.ValidationError, "reads <strong>payments</strong>, which is none of its inputs: b, a"
		):
			query_dataset(query="select * from b join payments p on p.bill = b.name")

	def test_a_write_or_two_statements_are_refused(self):
		for query in (
			"delete from b",
			"insert into b values ('B9', 'A1', 1, 'Guest')",
			"select * from a; drop table b",
			"with x as (select 1) delete from b",
			"attach 'x.db' as x",
			"copy b to 'x.csv'",
		):
			# the framework's check refuses what does not start with a select, as for a SQL Dataset
			with (
				self.subTest(query=query),
				self.assertRaises((frappe.ValidationError, frappe.PermissionError)),
			):
				query_dataset(query=query)
			frappe.clear_last_message()
		# and b is still whole: each run is a DuckDB of its own
		query_dataset()
		frappe.db.commit()
		self.refresh()
		self.assertEqual(rows_of(), worked())

	def test_a_query_that_closes_its_wrapper_to_run_more_is_refused(self):
		"""DuckDB runs every statement of a string: one that closes the cap's bracket would run its
		own after it, past the cap."""
		inputs = '[{"dataset": "DQ Bills", "alias": "b"}]'
		for query in (
			"select 1 as a) x; create table z as select 42 as q; select * from (select q as a from z",
			"select 1 as a) x; set threads=64; select * from (select 1 as a",
		):
			# refused as it is typed (not one statement that parses), else as the wrapper holds it
			with (
				self.subTest(query=query),
				self.assertRaisesRegex(frappe.ValidationError, "one SELECT|Parser Error"),
			):
				page_api.run_dataset_query(query, kind="Query", inputs=inputs)
			frappe.clear_last_message()

	def test_a_typo_is_duckdbs_syntax_error_not_a_write(self):
		inputs = '[{"dataset": "DQ Bills", "alias": "b"}]'
		with self.assertRaisesRegex(frappe.ValidationError, "DuckDB refused its query: Parser Error"):
			page_api.run_dataset_query("selec bill from b", kind="Query", inputs=inputs)
		frappe.clear_last_message()

	def test_it_reads_no_file(self):
		"""DuckDB runs with no file access: a file named in its SQL is not read."""
		path = datasets.stored_file(frappe.get_doc("Dataset", BILLS))
		for query, said in (
			("select * from read_csv('/etc/passwd')", "DuckDB refused"),
			(f"select * from read_parquet('{path}')", "DuckDB refused"),
			(f"select * from '{path}'", "file system operations are disabled"),
		):
			with self.subTest(query=query), self.assertRaisesRegex(frappe.ValidationError, said):
				query_dataset(query=query, inputs=(("a", ACCOUNTS),))
			frappe.clear_last_message()

	def test_it_stops_at_the_timeout(self):
		doc = frappe._dict(
			query="select count(*) as n from range(100000000000) t(i) where i % 7 = 3",
			inputs=[frappe._dict(dataset=ACCOUNTS, alias="a")],
		)
		with self.assertRaises(datasets.DatasetTooSlow):
			datasets.query_read(doc, 10, "Q", timeout=1)

	def test_its_rows_stop_at_the_cap(self):
		query_dataset(query="select a.name from a", inputs=(("a", ACCOUNTS),))
		frappe.db.commit()
		with patch.object(datasets, "STORED_MAX_ROWS", 3):
			self.refresh()
		self.assertIn("more than", frappe.db.get_value("Dataset", BY_REGION, "last_error"))
		with (
			patch.object(datasets, "STORED_MAX_ROWS", 3),
			self.assertRaisesRegex(frappe.ValidationError, "more than"),
		):
			datasets.preview(
				"select a.name from a", kind="Query", inputs=[{"dataset": ACCOUNTS, "alias": "a"}]
			)

	def test_the_page_runs_an_unsaved_query_over_its_inputs(self):
		out = page_api.run_dataset_query(
			QUERY,
			kind="Query",
			inputs='[{"dataset": "DQ Bills", "alias": "b"}, {"dataset": "DQ Accounts", "alias": "a"}]',
		)
		self.assertEqual([c["fieldname"] for c in out["columns"]], ["region", "taken_by", "billed", "bills"])
		self.assertEqual(out["total"], len(worked()))
		self.assertEqual(out["reads"], [])

	# its inputs

	def test_inputs_are_named_once_by_a_sql_name(self):
		with self.assertRaisesRegex(frappe.ValidationError, "name at least one"):
			query_dataset(query="select 1 as n", inputs=())
		with self.assertRaisesRegex(frappe.ValidationError, "not a name a query"):
			query_dataset(inputs=(("b-1", BILLS),))
		with self.assertRaisesRegex(frappe.ValidationError, "Two inputs are named"):
			query_dataset(inputs=(("b", BILLS), ("b", ACCOUNTS)))

	def test_a_cycle_is_refused(self):
		query_dataset(query="select a.name, a.region from a", inputs=(("a", ACCOUNTS),))
		second = query_dataset(
			name=f"{PREFIX}Second", query="select q.name from q", inputs=(("q", BY_REGION),)
		)
		first = frappe.get_doc("Dataset", BY_REGION)
		first.append("inputs", {"alias": "s", "dataset": second.name})
		with self.assertRaisesRegex(frappe.ValidationError, "in a circle"):
			first.save()
		frappe.clear_last_message()
		second.reload()
		second.append("inputs", {"alias": "own", "dataset": second.name})
		with self.assertRaisesRegex(frappe.ValidationError, "cannot read itself"):
			second.save()

	def test_at_most_three_query_datasets_stand_on_each_other(self):
		below = ACCOUNTS
		for n in range(1, 4):
			name = f"{PREFIX}Level {n}"
			query_dataset(name=name, query="select x.name from x", inputs=(("x", below),))
			below = name
		with self.assertRaisesRegex(frappe.ValidationError, "stands on 4 Query Datasets"):
			query_dataset(name=f"{PREFIX}Level 4", query="select x.name from x", inputs=(("x", below),))

	def test_a_column_selected_unchanged_keeps_its_inputs_type(self):
		priced = f"{PREFIX}Priced"
		dataset(
			priced,
			["name", "account", "amount", "currency"],
			[("P1", "A1", 10.0, "USD"), ("P2", "A2", 20.0, "INR")],
			[
				column("name"),
				column("account", "Link", link_to="Dataset", options=ACCOUNTS),
				column("amount", "Currency", options="currency"),
				column("currency"),
			],
			roles=(INPUT_ROLE,),
		)
		doc = query_dataset(
			name=f"{PREFIX}Carried",
			query="select p.name, p.account, p.amount, p.currency, p.amount * 2 as doubled from p",
			inputs=(("p", priced),),
		)
		got = {c.fieldname: (c.fieldtype, c.options, c.link_to or None) for c in doc.columns}
		self.assertEqual(got["account"], ("Link", ACCOUNTS, "Dataset"))
		self.assertEqual(got["amount"][:2], ("Currency", "currency"))
		self.assertEqual(got["doubled"][0], "Float")
		# without the column that says its currency, an amount is a number
		alone = query_dataset(name=f"{PREFIX}Alone", query="select p.amount from p", inputs=(("p", priced),))
		self.assertEqual(alone.columns[0].fieldtype, "Float")
		shown = datasets.preview(doc.query, kind="Query", inputs=[{"alias": "p", "dataset": priced}])
		self.assertEqual({c["fieldname"]: c["fieldtype"] for c in shown["columns"]}["amount"], "Currency")

	def test_a_lower_one_edited_later_keeps_the_limit(self):
		below = ACCOUNTS
		for n in range(1, 4):
			name = f"{PREFIX}Level {n}"
			query_dataset(name=name, query="select x.name from x", inputs=(("x", below),))
			below = name
		side = query_dataset(name=f"{PREFIX}Side", query="select a.name from a", inputs=(("a", ACCOUNTS),))
		lowest = frappe.get_doc("Dataset", f"{PREFIX}Level 1")
		lowest.inputs = []
		lowest.append("inputs", {"alias": "x", "dataset": side.name})
		with self.assertRaisesRegex(
			frappe.ValidationError, f"{PREFIX}Level 3.*would stand on 4 Query Datasets"
		):
			lowest.save()

	def test_an_input_in_use_is_not_deleted(self):
		"""R229."""
		query_dataset()
		with self.assertRaisesRegex(frappe.LinkExistsError, f"Query Dataset {BY_REGION}"):
			frappe.delete_doc("Dataset", BILLS)

	def test_a_renamed_input_is_read_by_its_new_name(self):
		query_dataset()
		frappe.rename_doc("Dataset", ACCOUNTS, f"{PREFIX}Clients")
		frappe.db.commit()
		self.assertEqual(datasets.query_inputs(BY_REGION), [BILLS, f"{PREFIX}Clients"])
		self.refresh()
		self.assertEqual(rows_of(), worked())

	def test_an_input_whose_columns_change_fails_the_refresh_and_keeps_the_last_file(self):
		"""R230: the refresh says which column, and the rows before it stay."""
		query_dataset()
		frappe.db.commit()
		self.refresh()
		accounts = frappe.get_doc("Dataset", ACCOUNTS)
		accounts.query = accounts.query.replace(" as region", " as area")
		accounts.columns[1].fieldname = "area"
		accounts.save()
		frappe.db.commit()
		self.refresh()
		error = frappe.db.get_value("Dataset", BY_REGION, "last_error")
		self.assertIn("region", error)
		self.assertEqual(rows_of(), worked())

	def test_an_input_past_its_cap_fails_the_refresh(self):
		"""R231: the input's own refusal."""
		query_dataset()
		frappe.db.commit()
		with patch.object(datasets, "MAX_ROWS", 2):
			self.refresh()
		self.assertIn("more than", frappe.db.get_value("Dataset", BY_REGION, "last_error"))

	# who reads it

	def test_its_own_roles_decide_who_reads_it_and_the_form_says_who_cannot_read_an_input(self):
		"""Decision 2: the reader has the Query Dataset's role, not its inputs'. R232."""
		query_dataset()
		frappe.db.commit()
		self.refresh()
		self.assertEqual(
			page_api.get_dataset(BY_REGION)["wider_readers"],
			[{"dataset": BILLS, "roles": [ROLE]}, {"dataset": ACCOUNTS, "roles": [ROLE]}],
		)
		self.as_user(READER)
		self.assertEqual(rows_of(), worked())
		with self.assertRaises(frappe.PermissionError):
			datasets.need_read(BILLS)
		self.as_user(OTHER)
		with self.assertRaises(frappe.PermissionError):
			rows_of()

	def test_user_permissions_apply_through_its_own_link_columns(self):
		query_dataset()
		frappe.db.commit()
		self.refresh()
		frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": "User", "for_value": "Administrator"}
		).insert(ignore_permissions=True)
		self.as_user(READER)
		self.assertEqual(rows_of(), {k: v for k, v in worked().items() if k[1] == "Administrator"})

	def test_a_reader_without_its_role_reads_it_live_neither(self):
		"""With no file yet, a read computes its rows from the inputs as the system: still only for its
		own readers."""
		query_dataset()
		frappe.db.commit()
		self.as_user(READER)
		self.assertEqual(rows_of(), worked())
		self.as_user(OTHER)
		with self.assertRaises(frappe.PermissionError):
			rows_of()

	def test_old_datasets_keep_their_file_names(self):
		"""A Dataset of another kind hashes its definition as before: its stored file stays in use."""
		bills = frappe.get_doc("Dataset", BILLS)
		self.assertEqual(bills.inputs, [])
		self.assertTrue(datasets.stored_file(bills))
		definition = {
			"data_source": None,
			"kind": "SQL",
			"query": bills.query.strip(),
			"table": None,
			"columns": [[c.fieldname, c.fieldtype] for c in bills.columns],
		}
		import hashlib
		import json

		self.assertEqual(
			datasets.definition_hash(bills),
			hashlib.sha256(json.dumps(definition, sort_keys=True).encode()).hexdigest()[:16],
		)
