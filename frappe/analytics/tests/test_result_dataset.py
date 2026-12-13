# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A result saved as a Dataset (`mvp/remaining-gaps-design.md` part 4): a Query Dataset defined in a
chart's steps. Live, its steps run as each reader, and whoever may save a Chart saves one; Stored,
they run as the system for its role list, and only a Dataset maker stores one. The permission table
of the note is the test list, each row as a second user. Its columns keep their meanings, a key only
for one grouped field, it refreshes after its inputs, and what its steps read stays while it does.
No job runs: `frappe.enqueue` is patched and the tests refresh."""

import json
from unittest.mock import patch

import frappe
from frappe.analytics import datasets
from frappe.analytics.api import source_denied
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.tests.test_dataset import OTHER, READER, ROLE, delete_datasets, make_users
from frappe.analytics.tests.test_dataset_links import column, dataset
from frappe.tests import IntegrationTestCase

PREFIX = "DR "
BILLS, BY_REGION = "DR Bills", "DR Billed by Region"
VIEWER_ROLE = "DR Result Viewer"
VIEWER = "dr-viewer@example.com"  # Desk User and VIEWER_ROLE: may not read DR Bills
LEVEL = "DR Open Bills Level"

# name, region, amount, taken by, month
BILL_ROWS = [
	("B1", "North", 100.0, "Administrator", "2026-01-10"),
	("B2", "North", 50.0, "Guest", "2026-02-10"),
	("B3", "South", 70.0, "Administrator", "2026-02-11"),
	("B4", "North", 40.0, "Administrator", "2026-03-12"),
	("B5", "South", 60.0, "Guest", "2026-03-13"),
]
# Billed by region and by who took it: two groups, so no key
SPEC = {
	"version": 2,
	"metrics": [
		{"key": "billed", "dataset": BILLS, "aggregate": "sum", "field": "amount"},
		{"key": "bills", "dataset": BILLS, "aggregate": "count"},
	],
	"group_by": ["region", "taken_by"],
}


# billed by month and region, Jan to Mar: South has no bill in January
BY_MONTH = {
	"version": 2,
	"metrics": [
		{
			"key": "billed",
			"dataset": BILLS,
			"aggregate": "sum",
			"field": "amount",
			"date_field": "billed_on",
		}
	],
	"group_by": ["region"],
	"time": {"interval": "month", "range": {"from": "2026-01-01", "to": "2026-03-31"}},
}


def worked(rows=BILL_ROWS, taken_by=None) -> dict:
	"""(region, taken by) -> (billed, bills), as plain Python adds them."""
	out = {}
	for _name, region, amount, user, _day in rows:
		if taken_by and user != taken_by:
			continue
		billed, n = out.get((region, user), (0, 0))
		out[(region, user)] = (billed + amount, n + 1)
	return out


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


class TestResultDataset(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_users()
		if not frappe.db.exists("Role", VIEWER_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": VIEWER_ROLE, "desk_access": 1}).insert()
		if not frappe.db.exists("User", VIEWER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": VIEWER,
					"first_name": "dr-viewer",
					"send_welcome_email": 0,
					"roles": [{"role": "Desk User"}, {"role": VIEWER_ROLE}],
				}
			).insert()
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1))

	def setUp(self):
		frappe.set_user("Administrator")
		self.enqueue = self.enterContext(patch("frappe.enqueue"))
		self.clean()
		dataset(
			BILLS,
			["name", "region", "amount", "taken_by", "billed_on"],
			BILL_ROWS,
			[
				column("name"),
				column("region"),
				column("amount", "Float"),
				column("taken_by", "Link", options="User"),
				column("billed_on", "Date"),
			],
		)
		frappe.db.commit()

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("User Permission", {"user": READER}, pluck="name"):
			frappe.delete_doc("User Permission", name, ignore_permissions=True)
		self.clean()
		frappe.clear_last_message()

	def clean(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Dataset Input", {"parent": ("like", f"{PREFIX}%")})
		frappe.db.delete("Analytics Source", {"parenttype": "Dataset", "parent": ("like", f"{PREFIX}%")})
		frappe.db.delete("Dataset Column", {"parent": ("like", f"{PREFIX}%")})
		frappe.db.delete("Metric", {"name": ("like", f"{LEVEL}%")})
		for name in frappe.get_all("Dataset", {"name": ["like", f"{PREFIX}%"]}, pluck="name"):
			datasets.remove_stored(name)
		delete_datasets(PREFIX)
		frappe.db.commit()
		self.fresh()

	def fresh(self):
		for key in (
			"analytics_dataset_read",
			"analytics_dataset_sources",
			"analytics_dataset_reads",
			"analytics_dataset_steps_denied",
			"analytics_step_sources",
			"analytics_level_grains",
		):
			setattr(frappe.local, key, None)

	def as_user(self, user):
		frappe.set_user(user)
		self.fresh()

	def save(self, name=BY_REGION, spec=SPEC, **fields) -> dict:
		saved = page_api.save_as_dataset(name, json.dumps(spec), **fields)
		frappe.db.commit()
		self.fresh()
		return saved

	def refresh(self, name=BY_REGION):
		datasets.refresh(name)
		frappe.db.commit()
		self.fresh()

	# the note's table, row 1: a desk user who may save Charts

	def test_a_desk_user_saves_a_live_result_read_as_each_reader(self):
		self.as_user(READER)
		self.save()
		doc = frappe.get_doc("Dataset", BY_REGION)
		self.assertEqual((doc.kind, doc.refresh, doc.owner), ("Query", "Live", READER))
		self.assertFalse(doc.query)
		self.assertEqual([r.role for r in doc.roles], [])
		self.assertEqual([i.dataset for i in doc.inputs], [BILLS])
		self.assertEqual(rows_of(), worked())

	def test_each_reader_sees_the_rows_they_may_read(self):
		self.as_user(READER)
		self.save()
		frappe.set_user("Administrator")
		frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": "User", "for_value": "Administrator"}
		).insert(ignore_permissions=True)
		frappe.db.commit()
		self.as_user(READER)
		self.assertEqual(rows_of(), worked(taken_by="Administrator"))
		self.as_user("Administrator")
		self.assertEqual(rows_of(), worked())

	def test_a_reader_who_may_not_read_its_source_finds_it_locked_as_a_chart_on_it(self):
		self.as_user(READER)
		self.save()
		self.as_user(OTHER)
		self.assertFalse(datasets.can_read(BY_REGION))
		self.assertEqual(source_denied("Dataset", BY_REGION), [f"Dataset {BILLS}"])
		with self.assertRaisesRegex(frappe.PermissionError, BILLS):
			rows_of()
		self.assertNotIn(BY_REGION, [d.name for d in datasets.readable()])

	def test_a_desk_user_may_not_store_a_result(self):
		self.as_user(READER)
		with self.assertRaisesRegex(frappe.PermissionError, "Only a Dataset maker can store a result"):
			self.save(refresh="Stored", roles=[ROLE])
		self.assertFalse(frappe.db.exists("Dataset", BY_REGION))

	def test_a_desk_user_may_not_turn_their_result_stored(self):
		self.as_user(READER)
		self.save()
		doc = frappe.get_doc("Dataset", BY_REGION)
		doc.refresh = "Stored"
		with self.assertRaisesRegex(frappe.PermissionError, "Only a Dataset maker can store a result"):
			doc.save()

	def test_a_desk_user_changes_only_their_own(self):
		self.as_user(READER)
		self.save()
		self.as_user(OTHER)
		doc = frappe.get_doc("Dataset", BY_REGION)
		doc.description = "changed"
		with self.assertRaises(frappe.PermissionError):
			doc.save()
		with self.assertRaises(frappe.PermissionError):
			page_api.dataset_used_in(BY_REGION)
		# its owner is asked before a delete what reads it
		self.as_user(READER)
		self.assertEqual(page_api.dataset_used_in(BY_REGION)["unread"], 0)

	def test_a_desk_user_may_not_save_steps_over_what_they_may_not_read(self):
		self.as_user(OTHER)
		with self.assertRaisesRegex(frappe.PermissionError, BILLS):
			self.save()

	def test_a_desk_user_may_not_turn_a_result_into_sql(self):
		self.as_user(READER)
		self.save()
		doc = frappe.get_doc("Dataset", BY_REGION)
		doc.spec = None
		doc.query = "select 1 as x"
		with self.assertRaises(frappe.PermissionError):
			doc.save()

	# row 2: a System Manager

	def test_a_system_manager_saves_a_live_result(self):
		self.save()
		self.assertEqual(frappe.db.get_value("Dataset", BY_REGION, "refresh"), "Live")
		self.as_user(READER)
		self.assertEqual(rows_of(), worked())

	def test_a_stored_result_is_read_as_the_system_by_its_role_list(self):
		self.save(refresh="Stored", roles=[VIEWER_ROLE])
		doc = frappe.get_doc("Dataset", BY_REGION)
		# R232: its role cannot read its source, and the form says so
		self.assertEqual(datasets.wider_readers(doc), [{"dataset": BILLS, "roles": [VIEWER_ROLE]}])
		self.refresh()
		self.assertTrue(datasets.stored_file(frappe.get_doc("Dataset", BY_REGION)))
		# the viewer may not read Bills, and reads every row of the result
		self.as_user(VIEWER)
		self.assertFalse(datasets.can_read(BILLS))
		self.assertEqual(rows_of(), worked())
		# a reader with the source's role but not the result's does not
		self.as_user(READER)
		self.assertFalse(datasets.can_read(BY_REGION))

	def test_a_stored_result_limits_rows_only_by_its_own_link_columns(self):
		self.save(refresh="Stored", roles=[ROLE])
		self.refresh()
		frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": "User", "for_value": "Administrator"}
		).insert(ignore_permissions=True)
		frappe.db.commit()
		self.as_user(READER)
		# `taken_by` links to User, so the reader's User Permission on User holds
		self.assertEqual(rows_of(), worked(taken_by="Administrator"))

	def test_a_stored_result_runs_as_the_system_before_its_first_refresh(self):
		self.save(refresh="Stored", roles=[VIEWER_ROLE])
		self.as_user(VIEWER)
		self.assertEqual(rows_of(), worked())
		self.assertEqual(frappe.session.user, VIEWER)

	def test_a_refresh_of_its_input_refreshes_a_stored_result(self):
		self.save(refresh="Stored", roles=[ROLE])
		self.assertEqual(datasets.dependents(BILLS), [BY_REGION])

	# its columns, its key, its definition

	def test_its_columns_keep_their_meanings(self):
		self.save()
		columns = {c.fieldname: c for c in frappe.get_doc("Dataset", BY_REGION).columns}
		self.assertEqual(list(columns), ["region", "taken_by", "billed", "bills"])
		self.assertEqual((columns["taken_by"].fieldtype, columns["taken_by"].options), ("Link", "User"))
		self.assertEqual(columns["bills"].fieldtype, "Int")

	def test_its_columns_are_described_without_its_values(self):
		"""R526: the dialog's columns are those a run of its values gives, and no value is read."""
		from unittest.mock import patch

		from frappe.analytics import datasets, steps

		over_time = SPEC
		full = datasets.spec_columns(page_api.result_dataset(over_time))
		real, ran = steps.StepSource.run, []

		def run(source, q):
			rows = real(source, q)
			if "_value" in str(q):
				ran.append(len(rows))
			return rows

		with patch.object(steps.StepSource, "run", run):
			described = page_api.describe_result(json.dumps(over_time))
		self.assertEqual(described["columns"], full)
		self.assertTrue(ran)
		self.assertEqual(set(ran), {0})

	def test_a_key_only_when_grouped_by_one_field(self):
		with self.assertRaisesRegex(frappe.ValidationError, "one row for each Region and Taken By"):
			self.save(key_column="region")
		one = {**SPEC, "group_by": ["region"]}
		self.save(spec=one, key_column="region")
		self.assertEqual(frappe.db.get_value("Dataset", BY_REGION, "key_column"), "region")
		described = page_api.describe_result(json.dumps(one))
		self.assertEqual(described["key"], "region")
		self.assertIsNone(page_api.describe_result(json.dumps(SPEC))["key"])

	def test_a_result_that_reads_itself_through_another_is_refused(self):
		self.save()
		over = {
			"version": 2,
			"metrics": [{"key": "billed", "dataset": BY_REGION, "aggregate": "sum", "field": "billed"}],
			"group_by": ["region"],
		}
		self.save(PREFIX + "By Region Again", over)
		doc = frappe.get_doc("Dataset", BY_REGION)
		doc.spec = json.dumps(
			{**over, "metrics": [{**over["metrics"][0], "dataset": PREFIX + "By Region Again"}]}
		)
		doc.columns = []
		with self.assertRaisesRegex(frappe.ValidationError, "in a circle"):
			doc.save()

	def test_its_source_and_its_metric_stay_while_it_reads_them(self):
		self.save()
		with self.assertRaisesRegex(frappe.LinkExistsError, BY_REGION):
			frappe.delete_doc("Dataset", BILLS)
		frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": LEVEL,
				"spec": json.dumps({"version": 2, "dataset": BILLS, "aggregate": "sum", "field": "amount"}),
			}
		).insert()
		other = PREFIX + "By Metric"
		self.save(
			other, {"version": 2, "metrics": [{"key": "billed", "metric": LEVEL}], "group_by": ["region"]}
		)
		self.assertEqual(
			frappe.get_all("Dataset Column", {"parent": other, "metric": LEVEL}, pluck="fieldname"),
			["billed"],
		)
		with self.assertRaisesRegex(frappe.LinkExistsError, other):
			frappe.delete_doc("Metric", LEVEL)
		frappe.rename_doc("Metric", LEVEL, LEVEL + " 2")
		self.assertIn(LEVEL + " 2", frappe.db.get_value("Dataset", other, "spec"))
		frappe.delete_doc("Dataset", other)
		frappe.delete_doc("Metric", LEVEL + " 2")

	def test_a_level_stays_a_level(self):
		frappe.get_doc(
			{
				"doctype": "Metric",
				"metric_name": LEVEL,
				"spec": json.dumps(
					{
						"version": 4,
						"dataset": BILLS,
						"aggregate": "sum",
						"field": "amount",
						"date_field": "billed_on",
						"over_time": "snapshot",
						"grain": "month",
					}
				),
			}
		).insert()
		self.save(
			spec={
				"version": 2,
				"metrics": [{"key": "level", "metric": LEVEL}],
				"time": {"interval": "month", "range": {"from": "2026-01-01", "to": "2026-03-31"}},
			}
		)
		level = frappe.get_doc("Dataset", BY_REGION).columns[1]
		self.assertEqual((level.fieldname, level.metric, level.level_date), ("level", LEVEL, "period"))
		result = frappe.analytics.run(
			{
				"version": 2,
				"metrics": [
					{
						"key": "level",
						"dataset": BY_REGION,
						"aggregate": "sum",
						"field": "level",
						"date_field": "period",
					}
				],
				"time": {"interval": "quarter", "range": {"from": "2026-01-01", "to": "2026-03-31"}},
			}
		)
		# March's 100, not January's 100 + February's 120 + March's 100
		self.assertEqual([r[-1] for r in result["rows"]], [100.0])

	# its period (ticket 227)

	def on_month_result(self, **time) -> list:
		"""The result's billed by month and region, as a chart on it reads it."""
		spec = {
			"version": 2,
			"metrics": [
				{
					"key": "billed",
					"dataset": BY_REGION,
					"aggregate": "sum",
					"field": "billed",
					"date_field": "period",
				}
			],
			"group_by": ["region"],
		}
		if time:
			spec["time"] = time
		return [
			[str(r[0]), *r[1:]] if time.get("interval") else list(r)
			for r in frappe.analytics.run(spec)["rows"]
		]

	def test_its_period_keeps_its_grain(self):
		self.save(spec=BY_MONTH)
		period = frappe.get_doc("Dataset", BY_REGION).columns[0]
		self.assertEqual((period.fieldname, period.fieldtype, period.grain), ("period", "Date", "month"))
		# a list of its rows says each date by its month
		listed = page_api.get_rows(
			json.dumps({"version": 1, "source": {"dataset": BY_REGION}, "columns": ["period"]})
		)
		self.assertEqual(listed["columns"][0].get("interval"), "month")
		# its page says so: "Date, by month"
		self.assertEqual(page_api.get_dataset(BY_REGION)["columns"][0].grain, "month")

	def test_a_rolling_range_on_its_period_reads_whole_months(self):
		self.save(spec=BY_MONTH)
		with self.freeze_time("2026-03-20"):
			# "last 2 months" from 20 Jan: January's row is dated 1 Jan and holds the whole month
			self.fresh()
			got = self.on_month_result(range={"last": 2, "unit": "month"})
			listed = page_api.get_rows(
				json.dumps(
					{
						"version": 1,
						"source": {"dataset": BY_REGION},
						"columns": ["period", "region", "billed"],
					}
				),
				time_range=json.dumps({"last": 2, "unit": "month"}),
				date_field="period",
			)
		self.assertEqual(sorted(got), [["North", 190.0], ["South", 130.0]])
		self.assertEqual(len(listed["rows"]), 5)

	def test_a_period_the_chart_fills_is_no_row_and_a_chart_on_it_fills_it_the_same(self):
		"""South has no bill in January: the chart reads it 0, filled for display. The saved
		result's rows are the steps' (no January South), and a chart on it fills it the same way."""
		chart = frappe.analytics.run(BY_MONTH)["rows"]
		self.assertIn(["2026-01-01", "South", 0], [[str(r[0]), r[1], r[2]] for r in chart])
		self.save(spec=BY_MONTH)
		_names, rows = datasets.spec_rows(frappe.get_doc("Dataset", BY_REGION), 100, "x")
		self.assertEqual(len(rows), len(chart) - 1)
		self.assertNotIn(("2026-01-01", "South"), {(str(r[0]), r[1]) for r in rows})
		on = self.on_month_result(interval="month", range={"from": "2026-01-01", "to": "2026-03-31"})
		self.assertEqual(on, [[str(r[0]), *r[1:]] for r in chart])
