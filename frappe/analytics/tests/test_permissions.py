# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""No value leaves analytics that `frappe.get_list` would not give the same user, and a chart, a
metric, a card, a list or Explore on a DocType needs read on it, as Desk's list, report and
dashboard do (`links.can_read`). Select gives what it gives in Desk: a record to pick, and a linked
record's field as `get_list` gives `link.field`. Where `get_list` is looser (it counts a DocType's
rows with select alone), the read rule holds: the source is refused, never a count of 0. Of a linked
DocType the user only selects, every permlevel-0 field filters, but only its search fields are read.
Each test compares with `frappe.get_list` as that user."""

import frappe
from frappe.analytics import api, links
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.rows import rows
from frappe.analytics.spec import parse_rows
from frappe.tests import IntegrationTestCase

SOURCE, TARGET = "AP Source", "AP Target"
SELECTOR_ROLE, READER_ROLE, LEVELED_ROLE = "AP Selector", "AP Reader", "AP Leveled"
TARGET_ROLE = "AP Target Reader"  # read on Target without level 1
LEVEL_ONLY_ROLE = "AP Level Only"  # select on Target, and read on its level 1, as Desk User has on Project
SELECTOR = "ap-selector@example.com"  # select on both DocTypes
READER = "ap-reader@example.com"  # read on Source without level 1, select on Target
LEVELED = "ap-leveled@example.com"  # read on both, with level 1
RELATER = "ap-relater@example.com"  # read on both, without level 1
ANCHOR = "ap-anchor@example.com"  # read on Target without level 1, select on Source
LEVEL_ONLY = "ap-level-only@example.com"  # READER, and read on Target's level 1 alone
USERS = {
	SELECTOR: [SELECTOR_ROLE],
	READER: [READER_ROLE],
	LEVELED: [LEVELED_ROLE],
	RELATER: [READER_ROLE, TARGET_ROLE],
	ANCHOR: [SELECTOR_ROLE, TARGET_ROLE],
	LEVEL_ONLY: [READER_ROLE, LEVEL_ONLY_ROLE],
}
ROLES = [SELECTOR_ROLE, READER_ROLE, LEVELED_ROLE, TARGET_ROLE, LEVEL_ONLY_ROLE]

# name, label (a search field), secret and grade (permlevel 0, not search fields), salary (permlevel 1)
TARGETS = [
	("t1", "One", "alpha-secret", 300, 5),
	("t2", "Two", "beta-secret", 100, 9),
	("t3", "Three", "gamma", 200, 7),
]
# name, target (a search field, and `backup` holds the same but is not one), code (a search
# field), secret, salary, amount, posted (permlevel 0, not a search field)
SOURCES = [
	("s1", "t1", "A", "s-alpha", 30, 10, "2026-03-01"),
	("s2", "t1", "B", "s-beta", 10, 20, "2026-01-05"),
	("s3", "t2", "C", "s-gamma", 20, 40, "2026-02-01"),
]


def _doctype(name, fields, permissions, search_fields):
	if frappe.db.exists("DocType", name):
		frappe.delete_doc("DocType", name, force=True)
	frappe.db.sql_ddl(f"drop table if exists `tab{name}`")
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "Prompt",
			"search_fields": search_fields,
			"fields": fields,
			"permissions": permissions,
		}
	).insert()


def _permissions(
	select: list[str], read: list[str], leveled: list[str], level_only: tuple[str, ...] = ()
) -> list[dict]:
	# a DocPerm row grants read, write, create and more by default: name every right
	none = dict.fromkeys(
		("select", "read", "write", "create", "delete", "report", "export", "print", "email", "share"), 0
	)
	out = [{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1}]
	out += [{**none, "role": r, "select": 1} for r in select]
	out += [{**none, "role": r, "read": 1} for r in read + leveled]
	out += [{**none, "role": r, "read": 1, "permlevel": 1} for r in [*leveled, *level_only]]
	return out


def _drop():
	for doctype in (SOURCE, TARGET):
		if frappe.db.exists("DocType", doctype):
			frappe.delete_doc("DocType", doctype, force=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{doctype}`")
	for user in USERS:
		if frappe.db.exists("User", user):
			frappe.delete_doc("User", user, force=True)
	for role in ROLES:
		if frappe.db.exists("Role", role):
			frappe.delete_doc("Role", role, force=True)


class TestValuesAsGetList(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.enterClassContext(cls.change_settings("System Settings", enable_analytics=1, commit=True))
		_drop()
		for role in ROLES:
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert()
		for user, roles in USERS.items():
			frappe.get_doc({"doctype": "User", "email": user, "first_name": roles[0]}).insert().add_roles(
				*roles
			)
		_doctype(
			TARGET,
			[
				{"fieldname": "label", "fieldtype": "Data", "label": "Label"},
				{"fieldname": "secret", "fieldtype": "Data", "label": "Secret"},
				{"fieldname": "salary", "fieldtype": "Int", "label": "Salary", "permlevel": 1},
				{"fieldname": "grade", "fieldtype": "Int", "label": "Grade"},
				# a Link that is not a search field: a user who only selects Target cannot follow it
				{"fieldname": "lead", "fieldtype": "Link", "options": TARGET, "label": "Lead"},
			],
			_permissions(
				select=[SELECTOR_ROLE, READER_ROLE, LEVEL_ONLY_ROLE],
				read=[TARGET_ROLE],
				leveled=[LEVELED_ROLE],
				level_only=(LEVEL_ONLY_ROLE,),
			),
			search_fields="label",
		)
		_doctype(
			SOURCE,
			[
				{"fieldname": "target", "fieldtype": "Link", "options": TARGET, "label": "Target"},
				{"fieldname": "backup", "fieldtype": "Link", "options": TARGET, "label": "Backup"},
				{"fieldname": "code", "fieldtype": "Data", "label": "Code"},
				{"fieldname": "secret", "fieldtype": "Data", "label": "Secret"},
				{"fieldname": "salary", "fieldtype": "Int", "label": "Salary", "permlevel": 1},
				{"fieldname": "amount", "fieldtype": "Int", "label": "Amount"},
				{"fieldname": "posted", "fieldtype": "Date", "label": "Posted"},
				# a field Desk keeps out of reports: no picker lists it, a saved filter may name it
				{"fieldname": "note", "fieldtype": "Data", "label": "Note", "report_hide": 1},
			],
			_permissions(select=[SELECTOR_ROLE], read=[READER_ROLE], leveled=[LEVELED_ROLE]),
			search_fields="code,target",
		)
		for name, label, secret, salary, grade in TARGETS:
			frappe.get_doc(
				{
					"doctype": TARGET,
					"__newname": name,
					"label": label,
					"secret": secret,
					"salary": salary,
					"grade": grade,
				}
			).insert()
		for name, target, code, secret, salary, amount, posted in SOURCES:
			frappe.get_doc(
				{
					"doctype": SOURCE,
					"__newname": name,
					"target": target,
					"backup": target,
					"code": code,
					"secret": secret,
					"salary": salary,
					"amount": amount,
					"posted": posted,
				}
			).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		_drop()
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")

	# helpers

	def query(self, group_by, metric=None, related=None, filters=None):
		metric = metric or {"label": "N", "doctype": SOURCE, "aggregate": "count"}
		spec = {"version": 1, "metrics": [metric], "group_by": group_by}
		if related:
			spec["related"] = related
		if filters:
			spec["filters"] = filters
		return spec

	def rows_of(self, doctype, columns, **kwargs):
		return {"version": 1, "source": {"doctype": doctype}, "columns": columns, **kwargs}

	def related(self, key, field, aggregate="max", via=None):
		"""A value of each row from the Source records that point at it (through `via`, at the
		record `via` reaches)."""
		out = {"key": key, "doctype": SOURCE, "link_field": "target", "aggregate": aggregate, "field": field}
		if via:
			out["via"] = via
		return out

	def ranges(self, key, field):
		return {
			"key": key,
			"field": field,
			"ranges": [{"label": "low", "to": 150}, {"label": "high", "from": 151}],
		}

	def refused(self, call, *args, **kwargs):
		with self.assertRaises(frappe.PermissionError):
			call(*args, **kwargs)
		frappe.clear_last_message()

	def no_secret_in_get_list(self, doctype, fields, secret_values):
		"""The control: what get_list gives the session user for the same fields."""
		try:
			got = frappe.get_list(doctype, fields=fields)
		except frappe.PermissionError:
			frappe.clear_last_message()
			return
		values = {v for row in got for v in row.values()}
		self.assertFalse(values & set(secret_values), got)

	# P0-1: a value the spec derives names a field the user may filter by, not read

	def test_a_derived_value_reads_only_readable_fields(self):
		# READER may filter by `target.grade` (select on Target), not read it, nor Source's salary
		frappe.set_user(READER)
		self.no_secret_in_get_list(SOURCE, ["name", "target.grade"], [t[4] for t in TARGETS])
		# a group in ranges returns a value computed from the field
		grade = self.ranges("x", "target.grade")
		self.refused(page_api.query, self.query([grade]))
		self.refused(rows, self.query([grade]), {"group": {"x": "low"}})
		x = self.related("x", "salary", via="target")
		self.refused(page_api.get_rows, self.rows_of(SOURCE, ["name", "x"], related=[x]))
		self.refused(page_api.query, self.query(["x"], related=[x]))
		self.refused(rows, self.query(["x"], related=[x]), {"group": {"x": 30}})
		# a Sum over a related value returns a value computed from the field
		self.refused(
			page_api.query,
			self.query(
				[],
				metric={"label": "S", "doctype": SOURCE, "aggregate": "sum", "field": "y"},
				related=[self.related("y", "salary", aggregate="sum", via="target")],
			),
		)
		# SELECTOR only selects Source: refused for the source itself (`links.can_read`)
		frappe.set_user(SELECTOR)
		self.refused(page_api.query, self.query(["x"], related=[self.related("x", "secret", via="target")]))

	def test_a_source_the_user_only_selects_is_refused_where_get_list_counts_it(self):
		"""Critic 6 #7: `get_list` gives a user with select alone a DocType's rows and counts them;
		Desk's list, report and dashboard refuse them. Every door of analytics refuses the source, as
		Desk does, never a count of 0, and `chart_access` names it, which search and home follow.
		A record to pick stays Desk's: its link picker lists the records."""
		filters = [["secret", "=", "s-alpha"]]
		frappe.set_user(SELECTOR)
		self.assertEqual(frappe.get_list(SOURCE, filters={"secret": "s-alpha"}, pluck="name"), ["s1"])
		count = self.query([], filters=filters)
		self.refused(page_api.query, count)
		self.refused(rows, count)
		self.refused(page_api.get_rows, self.rows_of(SOURCE, ["name"], filters=filters))
		self.refused(page_api.describe_source, {"doctype": SOURCE})
		self.assertEqual(api.chart_access(api.parse(count)), [SOURCE])
		self.assertEqual(api.chart_access(parse_rows(self.rows_of(SOURCE, ["name"]))), [SOURCE])
		from frappe.desk.search import search_link

		self.assertEqual({r["value"] for r in search_link(SOURCE, "")}, {"s1", "s2", "s3"})
		# the control: a reader filters as get_list filters
		frappe.set_user(READER)
		expected = frappe.get_list(SOURCE, filters={"secret": "s-alpha"}, pluck="name")
		out = page_api.get_rows(self.rows_of(SOURCE, ["name"], filters=filters))
		self.assertEqual([r["name"] for r in out["rows"]], expected)
		self.assertEqual(page_api.query(count)["rows"], [[1]])
		self.assertEqual(api.chart_access(api.parse(count)), [])

	def test_a_related_value_of_a_reader_without_the_level(self):
		frappe.set_user(READER)
		self.refused(
			page_api.get_rows,
			self.rows_of(TARGET, ["name", "x"], related=[self.related("x", "salary", aggregate="sum")]),
		)
		frappe.set_user(LEVELED)
		out = page_api.get_rows(
			self.rows_of(TARGET, ["name", "x"], related=[self.related("x", "salary", aggregate="sum")])
		)
		expected = {t[0]: sum(s[4] for s in SOURCES if s[1] == t[0]) for t in TARGETS}
		self.assertEqual({r["name"]: r["x"] for r in out["rows"]}, expected)

	# a new column reads its fields as its value is used, and an any reads each of its sides

	def kinds_over(self, text, number, date):
		"""A new column of each kind, each reading one of the fields given."""
		return [
			{
				"key": "c_if",
				"label": "If",
				"if": [{"when": [[text, "=", "s-alpha"]], "then": "hit"}],
				"else": "miss",
			},
			{
				"key": "c_if_any",
				"label": "If any",
				"if": [{"when": [{"any": [["code", "=", "Z"], [text, "is", "set"]]}], "then": 1}],
			},
			*([{"key": "c_days", "label": "Days", "days_between": [date, {"today": True}]}] if date else []),
			{"key": "c_first", "label": "First", "first_set": [text]},
			{"key": "c_sum", "label": "Sum", "arithmetic": f"{{{number}}} + 1"},
			{"key": "c_text", "label": "Text", "text": text, "take": "first_word"},
		]

	def test_a_saved_column_reads_its_fields_as_the_reader(self):
		"""Ticket 216: a column saved on Source checks each field it reads as the one who reads it,
		as a chart's own column does."""
		from frappe.analytics import columns

		frappe.get_doc(
			{
				"doctype": "Analytics Column",
				"source_type": "DocType",
				"source": SOURCE,
				"label": "Double Salary",
				"fieldname": "double_salary",
				"column": frappe.as_json({"arithmetic": "{salary} * 2"}),
			}
		).insert()
		try:
			frappe.set_user(READER)
			self.refused(page_api.query, self.query(["double_salary"]))
			self.refused(page_api.get_rows, self.rows_of(SOURCE, ["name", "double_salary"]))
			frappe.set_user(LEVELED)
			got = page_api.query(self.query(["double_salary"]))["rows"]
			self.assertEqual(sorted(r[0] for r in got), sorted(s[4] * 2 for s in SOURCES))
		finally:
			frappe.set_user("Administrator")
			frappe.db.delete("Analytics Column", {"source": SOURCE})
			columns.forget()

	def test_no_new_column_returns_a_field_the_user_may_not_read(self):
		cases = (
			# may filter by these, not read them
			(SELECTOR, "secret", "amount", "posted"),
			(SELECTOR, "target.secret", "target.grade", "posted"),
			# may filter by the first and not read it, and may neither read nor filter by the second;
			# READER reads every date of Source
			(READER, "target.secret", "salary", None),
		)
		for user, text, number, date in cases:
			frappe.set_user(user)
			for c in self.kinds_over(text, number, date):
				with self.subTest(user=user, column=c["key"]):
					spec = {**self.query([c["key"]]), "calculated": [c]}
					self.refused(page_api.query, spec)
					self.refused(rows, spec, {"group": {c["key"]: None}})
					summed = {"label": "S", "doctype": SOURCE, "aggregate": "max", "field": c["key"]}
					self.refused(page_api.query, {**self.query([], metric=summed), "calculated": [c]})
					self.refused(
						page_api.get_rows, {**self.rows_of(SOURCE, ["name", c["key"]]), "calculated": [c]}
					)
					out = page_api.preview_column({"doctype": SOURCE}, c)
					self.assertIn("reason", out, out)
					self.assertNotIn("rows", out)
		# a sort, like a filter, needs only what the user may filter by (as get_list's order_by)
		frappe.set_user(READER)
		late = {"key": "s", "label": "S", "arithmetic": "{salary} * 2"}
		self.refused(
			page_api.get_rows,
			{**self.rows_of(SOURCE, ["name"], order_by=[{"by": "s"}]), "calculated": [late]},
		)
		# READER may filter by `target.secret` (select on Target), not read it
		word = {"key": "w", "label": "W", "text": "target.secret", "case": "upper"}
		order_by = [{"by": "w", "order": "desc"}, {"by": "code", "order": "asc"}]
		out = page_api.get_rows({**self.rows_of(SOURCE, ["name"], order_by=order_by), "calculated": [word]})
		self.assertEqual([r["name"] for r in out["rows"]], ["s3", "s1", "s2"])
		# a period of a date the user may filter by but not read
		period = {"key": "p", "label": "P", "period": "posted", "interval": "month"}
		frappe.set_user(SELECTOR)
		self.refused(page_api.get_rows, {**self.rows_of(SOURCE, ["name", "p"]), "calculated": [period]})

	def test_a_new_column_filters_by_what_the_user_may_filter_by(self):
		"""Used only in a filter, a new column checks its fields as filters: one of a field the user
		may filter by filters as get_list would; one of a field they may not is refused. READER may
		filter by `target.secret` (select on Target), not read it."""
		frappe.set_user(READER)
		self.no_secret_in_get_list(SOURCE, ["name", "target.secret"], [t[2] for t in TARGETS])
		hit = {
			"key": "hit",
			"label": "Hit",
			"if": [{"when": [["target.secret", "=", "alpha-secret"]], "then": "yes"}],
		}
		word = {"key": "w", "label": "W", "text": "target.secret", "case": "upper"}
		for c, f, expected in (
			(hit, ["hit", "=", "yes"], {"target.secret": "alpha-secret"}),
			(word, ["w", "=", "BETA-SECRET"], {"target.secret": "beta-secret"}),
		):
			want = frappe.get_list(SOURCE, filters=expected, pluck="name")
			out = page_api.get_rows({**self.rows_of(SOURCE, ["name"], filters=[f]), "calculated": [c]})
			self.assertEqual([r["name"] for r in out["rows"]], want)
			self.assertEqual(
				page_api.query({**self.query([], filters=[f]), "calculated": [c]})["rows"], [[len(want)]]
			)
		late = {"key": "s", "label": "S", "arithmetic": "{salary} * 2"}
		self.refused(
			page_api.get_rows,
			{**self.rows_of(SOURCE, ["name"], filters=[["s", ">", 1]]), "calculated": [late]},
		)
		self.refused(page_api.query, {**self.query([], filters=[["s", ">", 1]]), "calculated": [late]})

	def test_each_side_of_an_any_is_checked(self):
		any_of = lambda *fs: [{"any": list(fs)}]  # noqa: E731
		frappe.set_user(READER)
		# a side on a field the user may filter by filters as get_list's or_filters do
		want = frappe.get_list(
			SOURCE, or_filters=[["target.secret", "=", "beta-secret"], ["code", "=", "A"]], pluck="name"
		)
		for filters in (
			any_of(["target.secret", "=", "beta-secret"], ["code", "=", "A"]),
			any_of(
				["code", "=", "A"], {"all": [["target.secret", "=", "beta-secret"], ["code", "is", "set"]]}
			),
		):
			out = page_api.get_rows(self.rows_of(SOURCE, ["name"], filters=filters))
			self.assertEqual(sorted(r["name"] for r in out["rows"]), sorted(want))
			self.assertEqual(page_api.query(self.query([], filters=filters))["rows"], [[len(want)]])
		self.assertEqual(len(want), 2)
		# a side the user may not filter by is refused, whichever side it is
		for filters in (
			any_of(["salary", ">", 1], ["code", "=", "A"]),
			any_of(["code", "=", "A"], ["salary", ">", 1]),
			any_of(["code", "=", "A"], {"all": [["code", "is", "set"], ["target.salary", ">", 1]]}),
		):
			with self.subTest(filters=filters):
				self.refused(page_api.get_rows, self.rows_of(SOURCE, ["name"], filters=filters))
				self.refused(page_api.query, self.query([], filters=filters))
				metric = {"label": "N", "doctype": SOURCE, "aggregate": "count", "filters": filters}
				self.refused(page_api.query, self.query([], metric=metric))
		# READER may filter by a field of Target, through the link, not read it
		filters = any_of(["code", "=", "C"], ["target.secret", "=", "alpha-secret"])
		want = frappe.get_list(
			SOURCE, or_filters=[["code", "=", "C"], ["target.secret", "=", "alpha-secret"]], pluck="name"
		)
		out = page_api.get_rows(self.rows_of(SOURCE, ["name"], filters=filters))
		self.assertEqual(sorted(r["name"] for r in out["rows"]), sorted(want))
		self.assertEqual(len(want), 3)

	# P0-2: a Link path returns the linked DocType's field

	def test_a_linked_group_reads_only_readable_fields(self):
		secrets = [t[2] for t in TARGETS]
		for user in (SELECTOR, READER):
			frappe.set_user(user)
			self.no_secret_in_get_list(SOURCE, ["name", "target.secret"], secrets)
			self.refused(page_api.query, self.query(["target", "target.secret"]))
			self.refused(rows, self.query(["target.secret"]), {"group": {"target.secret": "alpha-secret"}})
			self.refused(page_api.query, self.query([self.ranges("x", "target.salary")]))
		frappe.set_user(READER)
		# an aggregate of a linked field the user may not read
		self.refused(
			page_api.query,
			self.query(
				["target"],
				metric={"label": "S", "doctype": SOURCE, "aggregate": "max", "field": "target.salary"},
			),
		)
		# the search field of the linked DocType is one they read, as get_list gives it
		expected = {r["label"] for r in frappe.get_list(TARGET, fields=["label"])}
		out = page_api.query(self.query(["target.label"]))
		self.assertEqual({r[0] for r in out["rows"]}, expected - {"Three"})
		# the control: the group in ranges refused above reads for a user with the level
		frappe.set_user(LEVELED)
		out = page_api.query(self.query([self.ranges("x", "target.salary")]))
		self.assertEqual({tuple(r) for r in out["rows"]}, {("high", 2), ("low", 1)})

	def test_a_linked_field_the_user_may_filter_by_is_not_read_inside_a_value(self):
		# READER and SELECTOR may filter by `target.grade` (select on Target), not read it
		grades = [t[4] for t in TARGETS]
		grade_range = self.ranges("x", "target.grade")
		for user in (SELECTOR, READER):
			frappe.set_user(user)
			self.no_secret_in_get_list(SOURCE, ["name", "target.grade"], grades)
			self.refused(page_api.query, self.query([grade_range]))
			self.refused(
				page_api.query,
				self.query(
					[], metric={"label": "S", "doctype": SOURCE, "aggregate": "sum", "field": "target.grade"}
				),
			)
			step = {
				"metrics": [{"label": "N", "doctype": SOURCE, "aggregate": "count"}],
				"group_by": [grade_range],
			}
			on_step = {"label": "G", "step": "by_grade", "aggregate": "count"}
			self.refused(
				page_api.query,
				{"version": 1, "steps": {"by_grade": step}, "metrics": [on_step], "group_by": ["x"]},
			)
		# the control: a user who reads the level-0 fields of Target gets the same values
		frappe.set_user(LEVELED)
		self.assertEqual(page_api.query(self.query([grade_range]))["rows"], [["low", 3]])

	def test_a_derived_value_of_a_linked_field_the_user_may_filter_by_does_not_filter_rows(self):
		grade_range = self.ranges("x", "target.grade")
		# READER may filter by `target.grade` (select on Target), not read it
		frappe.set_user(READER)
		# the field itself filters, as get_list filters by it
		expected = sorted(frappe.get_list(SOURCE, filters={"target.grade": 5}, pluck="name"))
		self.assertEqual(expected, ["s1", "s2"])
		out = rows(self.query([], filters=[["target.grade", "=", 5]]))
		self.assertEqual(sorted(r["name"] for r in out["rows"]), expected)
		# a range of it is a value the rows carry: refused, with the rows behind its point
		self.refused(page_api.query, self.query([grade_range], filters=[["x", "=", "low"]]))
		self.refused(rows, self.query([grade_range]), {"group": {"x": "low"}})
		frappe.set_user(LEVELED)
		out = rows(self.query([grade_range]), {"group": {"x": "low"}})
		self.assertEqual(
			{(r["name"], r["x"]) for r in out["rows"]}, {("s1", "low"), ("s2", "low"), ("s3", "low")}
		)

	def test_a_linked_field_filters_as_get_list_filters(self):
		frappe.set_user(READER)
		expected = frappe.get_list(SOURCE, filters={"target.secret": "alpha-secret"}, pluck="name")
		self.assertEqual(sorted(expected), ["s1", "s2"])
		out = page_api.query(self.query([], filters=[["target.secret", "=", "alpha-secret"]]))
		self.assertEqual(out["rows"], [[2]])

	def test_the_link_field_itself_must_be_readable(self):
		# SELECTOR may select Source, whose search fields are `code` and `target`: `backup` is not
		# one `get_list` gives them, so neither is the name it holds, `backup.name`; and analytics
		# refuses the source itself
		frappe.set_user(SELECTOR)
		self.no_secret_in_get_list(SOURCE, ["name", "backup"], ["t1", "t2"])
		self.refused(page_api.query, self.query(["backup.name"]))
		self.refused(page_api.get_rows, self.rows_of(SOURCE, ["name", "backup.label"]))
		# READER selects Target, whose search field is `label`: its Link `lead` is not one they read,
		# so neither is a field of the record it holds; LEVELED reads Target and follows it
		frappe.set_user(READER)
		self.refused(page_api.query, self.query(["target.lead.label"]))
		self.refused(page_api.get_rows, self.rows_of(SOURCE, ["name", "target.lead.label"]))
		frappe.set_user(LEVELED)
		self.assertEqual(page_api.query(self.query(["target.lead.label"]))["rows"], [[None, 3]])
		# through `target`, the search field of Target reads as get_list gives it
		frappe.set_user(READER)
		expected = {r.tl for r in frappe.get_list(SOURCE, fields=["target.label as tl"])}
		self.assertEqual(expected, {"One", "Two"})
		self.assertEqual({r[0] for r in page_api.query(self.query(["target.label"]))["rows"]}, expected)

	# P1-1: a sort is a filter, as get_list checks it

	def test_a_sort_by_a_field_the_user_may_not_filter_by(self):
		frappe.set_user(READER)
		self.refused(frappe.get_list, SOURCE, fields=["name"], order_by="salary asc")
		self.refused(
			page_api.get_rows, self.rows_of(SOURCE, ["name"], order_by=[{"by": "salary", "order": "asc"}])
		)
		self.refused(
			page_api.get_rows,
			self.rows_of(SOURCE, ["name"], order_by=[{"by": "target.salary", "order": "asc"}]),
		)

	def test_a_sort_by_a_field_the_user_may_filter_by(self):
		# READER may filter by `target.grade` (select on Target), not read it
		frappe.set_user(READER)
		order_by = [{"by": "target.grade", "order": "desc"}, {"by": "code", "order": "asc"}]
		out = page_api.get_rows(self.rows_of(SOURCE, ["name"], order_by=order_by))
		self.assertEqual([r["name"] for r in out["rows"]], ["s3", "s1", "s2"])

	def test_a_sort_by_a_linked_field_the_user_may_filter_by_and_by_a_related_value(self):
		# READER may filter by `target.secret` (select on Target), not read it
		frappe.set_user(READER)
		self.no_secret_in_get_list(SOURCE, ["name", "target.secret"], [t[2] for t in TARGETS])
		order_by = [{"by": "target.secret", "order": "desc"}, {"by": "code", "order": "asc"}]
		out = page_api.get_rows(self.rows_of(SOURCE, ["name"], order_by=order_by))
		self.assertEqual([r["name"] for r in out["rows"]], ["s3", "s1", "s2"])
		# a related value, not a column: the latest of the Source rows of each Target, for a user
		# who reads Target
		frappe.set_user(RELATER)
		latest = self.related("latest", "posted")
		out = page_api.get_rows(
			self.rows_of(
				TARGET,
				["name"],
				related=[latest],
				# t3 has no Source rows, and no value to sort the same on every database
				filters=[["name", "in", ["t1", "t2"]]],
				order_by=[{"by": "latest", "order": "desc"}],
			)
		)
		self.assertEqual([r["name"] for r in out["rows"]], ["t1", "t2"])

	# a filter on a field the user may filter by, not read, through each reader of rows

	def test_a_linked_field_filters_the_rows_and_the_rows_behind_a_point(self):
		frappe.set_user(READER)
		expected = sorted(frappe.get_list(SOURCE, filters={"target.secret": "alpha-secret"}, pluck="name"))
		self.assertEqual(expected, ["s1", "s2"])
		filters = [["target.secret", "=", "alpha-secret"]]
		out = page_api.get_rows(self.rows_of(SOURCE, ["name"], filters=filters))
		self.assertEqual(sorted(r["name"] for r in out["rows"]), expected)
		self.assertEqual(out["total"], 2)
		out = rows(self.query([], filters=filters))
		self.assertEqual(sorted(r["name"] for r in out["rows"]), expected)
		self.assertEqual(out["total"], 2)

	def test_the_rows_behind_a_point_sort_by_a_related_date(self):
		frappe.set_user(RELATER)
		spec = {
			"version": 1,
			"metrics": [{"label": "N", "doctype": TARGET, "aggregate": "count", "date_field": "first"}],
			"related": [self.related("first", "posted", aggregate="min")],
			"time": {"range": {"from": "2026-01-01", "to": "2026-12-31"}},
		}
		out = rows(spec)
		# t1's first row is of 5 January, t2's of 1 February; t3 has none, so no date in the range
		self.assertEqual(
			[(r["name"], r["first"]) for r in out["rows"]], [("t2", "2026-02-01"), ("t1", "2026-01-05")]
		)
		self.assertEqual(out["total"], 2)

	# P1-2: a related summary's value

	def test_a_related_value_reads_only_readable_fields(self):
		# RELATER reads both without level 1
		frappe.set_user(RELATER)
		self.no_secret_in_get_list(SOURCE, ["name", "salary"], [s[4] for s in SOURCES])
		for aggregate in ("min", "max"):
			self.refused(
				page_api.get_rows,
				self.rows_of(TARGET, ["name", "r"], related=[self.related("r", "salary", aggregate)]),
			)
		# a field they read
		code = self.rows_of(TARGET, ["name", "r"], related=[self.related("r", "code", "min")])
		out = page_api.get_rows(code)
		self.assertEqual({r["name"]: r["r"] for r in out["rows"]}, {"t1": "A", "t2": "C", "t3": None})
		self.assertIn(SOURCE, {r["doctype"] for r in links.related_doctypes(TARGET)})
		# a value over the rows of a DocType the user only selects is refused, its search fields too,
		# and not offered: ANCHOR reads Target and only selects Source
		frappe.set_user(ANCHOR)
		self.refused(page_api.get_rows, code)
		self.assertEqual(api.chart_access(parse_rows(code)), [SOURCE])
		by_code = self.query(
			[], metric={"label": "N", "doctype": TARGET, "aggregate": "count"}, related=[code["related"][0]]
		)
		self.assertEqual(api.chart_access(api.parse({**by_code, "group_by": ["r"]})), [SOURCE])
		self.assertEqual(page_api.get_rows(self.rows_of(TARGET, ["name"]))["total"], 3)
		self.assertNotIn(SOURCE, {r["doctype"] for r in links.related_doctypes(TARGET)})

	# P2-1: a group by a field the user may not read is refused, not one wrong row

	def test_a_plain_group_reads_only_readable_fields(self):
		frappe.set_user(SELECTOR)
		self.no_secret_in_get_list(SOURCE, ["name", "secret"], [s[3] for s in SOURCES])
		self.refused(page_api.query, self.query(["secret"]))
		self.refused(page_api.get_rows, self.rows_of(SOURCE, ["name", "secret"]))
		frappe.set_user(READER)
		self.refused(page_api.query, self.query(["salary"]))
		# a field they read groups as before
		out = page_api.query(self.query(["code"]))
		self.assertEqual({tuple(r) for r in out["rows"]}, {("A", 1), ("B", 1), ("C", 1)})

	# the sweep

	def test_a_date_period_of_a_related_value(self):
		frappe.set_user(RELATER)
		metric = {"label": "N", "doctype": SOURCE, "aggregate": "count", "date_field": "d"}
		spec = {
			"version": 1,
			"metrics": [metric],
			"time": {"interval": "year"},
			"related": [self.related("d", "creation", via="target")],
		}
		# creation is a standard field every reader reads
		self.assertEqual(page_api.query(spec)["rows"][0][1], 3)
		spec["related"] = [self.related("d", "salary", via="target")]
		self.refused(page_api.query, spec)

	def test_a_step_reads_linked_fields_as_the_user(self):
		frappe.set_user(READER)
		step = {
			"metrics": [{"label": "N", "doctype": SOURCE, "aggregate": "count"}],
			"group_by": ["target"],
		}
		on_step = {"label": "Groups", "step": "by_target", "aggregate": "count"}
		spec = {
			"version": 1,
			"steps": {"by_target": step},
			"metrics": [on_step],
			"group_by": ["target.secret"],
		}
		self.refused(page_api.query, spec)
		spec["group_by"] = ["target.label"]
		self.assertEqual({tuple(r) for r in page_api.query(spec)["rows"]}, {("One", 1), ("Two", 1)})

	def test_the_rows_behind_a_point(self):
		frappe.set_user(READER)
		# a group value the user reads: the rows come back, without the fields they may not read
		out = rows(self.query(["target.label"]), {"group": {"target.label": "One"}})
		self.assertEqual({r["name"] for r in out["rows"]}, {"s1", "s2"})
		self.assertFalse(any("salary" in r for r in out["rows"]))
		self.assertFalse({c["name"] for c in out["columns"]} & {"salary", "target.salary"})

	def test_a_field_a_picker_does_not_list_is_named_and_said_unread(self):
		"""Critic 6 #6: a saved filter on a field the pickers do not list was said to be "Not a field
		of … any more" (Is Cancelled, which Desk keeps out of reports; Status of a DocType the
		reader may only select; User Type, of permission level 1). It is named by its label, and
		says whether the reader may read it."""
		frappe.set_user(READER)
		listed = {f["fieldname"] for f in page_api.describe_source({"doctype": SOURCE})["fields"]}
		self.assertFalse({"note", "salary"} & listed)
		named = {
			f["fieldname"]: f
			for f in page_api.get_field_labels(
				SOURCE, ["note", "salary", "code", "creation", "target.label", "target.secret", "gone"]
			)
		}
		self.assertEqual(
			{k: (f["label"], f["can_read"]) for k, f in named.items()},
			{
				"note": ("Note", True),
				"salary": ("Salary", False),
				"code": ("Code", True),
				"creation": ("Created On", True),
				"target.label": ("Target: Label", True),
				"target.secret": ("Target: Secret", False),
			},
		)
		# a DocType the reader only selects is no source of theirs: none of its fields reads there
		frappe.set_user(SELECTOR)
		named = {
			f["fieldname"]: f["can_read"] for f in page_api.get_field_labels(SOURCE, '["amount", "code"]')
		}
		self.assertEqual(named, {"amount": False, "code": False})
		frappe.set_user(LEVELED)
		self.assertTrue(page_api.get_field_labels(SOURCE, ["salary"])[0]["can_read"])

	def test_the_pickers_offer_of_a_linked_doctype_what_the_engine_lets_the_user_use(self):
		"""Critic 7 #2: Desk User reads Project's level 1 and only selects its level 0, so Sales
		Invoice offered Kaveri "Project > Copied From" (level 1), which the engine refuses, and its
		"Fields of Project" step was refused as a source. Every list asks the engine: the search
		fields are read, the other level-0 fields only filter, level 1 is offered nowhere."""
		for user in (READER, LEVEL_ONLY):
			frappe.set_user(user)
			fields = {f["fieldname"]: f for f in page_api.describe_source({"doctype": SOURCE})["fields"]}
			linked = {k: bool(f.get("filter_only")) for k, f in fields.items() if f.get("via") == "target"}
			self.assertEqual(
				linked,
				{"target.label": False, "target.secret": True, "target.grade": True, "target.lead": True},
				user,
			)
			# each as the engine answers it, grouped and filtered
			page_api.query(self.query(["target.label"]))
			self.refused(page_api.query, self.query(["target.secret"]))
			page_api.query(self.query([], filters=[["target.secret", "=", "gamma"]]))
			self.refused(page_api.query, self.query(["target.salary"]))
			named = {
				f["fieldname"]: (f["can_read"], f["can_filter"])
				for f in page_api.get_field_labels(SOURCE, ["target.label", "target.secret", "target.salary"])
			}
			self.assertEqual(
				named,
				{
					"target.label": (True, True),
					"target.secret": (False, True),
					"target.salary": (False, False),
				},
				user,
			)
			# the step into Target's own fields needs select, not read, and lists the same
			step = {
				f["fieldname"]: bool(f.get("filter_only"))
				for f in page_api.describe_link(SOURCE, "target")["fields"]
			}
			self.assertEqual({k: step[k] for k in ("label", "secret")}, {"label": False, "secret": True})
			self.assertNotIn("salary", step)
			# reached from a step's result, a linked field is read into its table: only those read
			own = {f["fieldname"] for f in page_api.describe_link(TARGET)["fields"]}
			self.assertEqual(own, {"label"}, user)
		# a refusal names the field by its label, not its fieldname
		with self.assertRaisesRegex(frappe.PermissionError, "You cannot read Salary of AP Target"):
			page_api.query(self.query(["target.salary"]))
		frappe.clear_last_message()
		# so does the framework's own refusal of a plain filter (a metric's, a saved chart's)
		with self.assertRaisesRegex(frappe.PermissionError, "You cannot read Salary of AP Source"):
			page_api.query(self.query([], filters=[["salary", "=", 30]]))
		frappe.clear_last_message()
		# a source the user may not read has no step into its Links
		frappe.set_user(SELECTOR)
		self.refused(page_api.describe_link, SOURCE, "target")

	def test_a_child_tables_fields_are_named_through_the_steps_own_parent(self):
		"""Has Role read through User names its `parent` User, not its first parent by name."""
		frappe.set_user("Administrator")
		named = {
			f["fieldname"]: f["label"]
			for f in page_api.get_field_labels(
				"Has Role", ["parent", "parent.full_name"], parent_doctype="User"
			)
		}
		self.assertEqual(named, {"parent": "User", "parent.full_name": "User: Full Name"})

	def test_only_a_desk_user_is_told_a_doctypes_field_labels(self):
		"""Desk sends a DocType's fields to a Desk user only: a Website User and Guest are refused."""
		website = "ap-website@example.com"
		if not frappe.db.exists("User", website):
			frappe.get_doc(
				{"doctype": "User", "email": website, "first_name": "Web", "user_type": "Website User"}
			).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "User", website, force=True, ignore_missing=True)
		for user in (website, "Guest"):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				page_api.get_field_labels(SOURCE, ["code"])
		frappe.set_user("Administrator")
