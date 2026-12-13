# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A far site's Datasets queried where their rows are (ticket 243, F4): every question gives the same
figures pushed down to the far MariaDB or Postgres as read here, only grouped rows cross, and the
reader's rights hold as they do on rows read here. The far site is test_frappe_site's."""

import json
from unittest.mock import patch

import frappe
from frappe.analytics import datasets, engine
from frappe.analytics.page.insights import api as page_api
from frappe.analytics.spec import Filter
from frappe.analytics.tests.test_data_source import SOURCES, DataSourceTestCase, make_source
from frappe.analytics.tests.test_dataset import READER, ROLE
from frappe.analytics.tests.test_frappe_site import FarSite, build, far_tables
from frappe.analytics.tests.test_saved_columns import save_column

PREFIX = "T243"
# a plain far table keyed by a number, and one whose Link points at it
PLAIN = ("t243_kinds", "t243_lines")
# a Dataset of rates on this site (ticket 246)
RATES = "T246 Rates"
# from, to, date, rate: the far invoices are INR on 2 and 3 Nov 2026, USD on 4 and 5 Nov
RATE_ROWS = [
	("USD", "INR", "2026-10-01", 82.0),
	("USD", "INR", "2026-11-03", 83.0),
	("USD", "INR", "2026-11-03", 83.3),  # the last of one day's two is read
	("USD", "INR", "2026-11-05", 84.5),
	("EUR", "USD", "2026-10-01", 1.1),
]


# what a request keeps of the Datasets it read (`terms.local_dict`)
REQUEST_CACHES = (
	"analytics_can_read",
	"analytics_converted_sources",
	"analytics_dataset_read",
	"analytics_dataset_reads",
	"analytics_dataset_sources",
	"analytics_doctype_sources",
	"analytics_saved_columns",
	"analytics_sources_down",
	"analytics_step_sources",
)


def fresh():
	"""A new request's caches: each Dataset is read again."""
	for name in REQUEST_CACHES:
		setattr(frappe.local, name, None)


def delete_datasets():
	names = frappe.get_all("Dataset", filters={"data_source": ["like", f"{PREFIX}%"]}, pluck="name")
	for n in names:
		frappe.db.delete("Dataset Column", {"parenttype": "Dataset", "parent": n})
		frappe.db.delete("Has Role", {"parenttype": "Dataset", "parent": n})
		frappe.db.delete("Dataset", {"name": n})
		frappe.clear_document_cache("Dataset", n)


def figures(result) -> list:
	"""A result's rows, each value as the page shows it (amounts to the cent), in order."""
	out = []
	for row in result["rows"]:
		out.append([round(v, 2) if isinstance(v, float) else v for v in row])
	return out


class PushDownKind:
	KIND = None

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if cls.KIND not in SOURCES:
			raise __import__("unittest").SkipTest(f"no {cls.KIND} source in FRAPPE_TEST_DATA_SOURCES")
		cls.read = SOURCES[cls.KIND]["read"]
		cls.far = FarSite(SOURCES[cls.KIND]["write"], cls.read["username"])
		cls.source = f"{PREFIX} {cls.KIND}"
		frappe.set_user("Administrator")
		delete_datasets()
		build(cls.far)
		make_source(cls.source, cls.read)
		from frappe.analytics import frappe_sites

		frappe_sites.forget_metadata(cls.source)
		frappe.get_doc("Data Source", cls.source).test_connection()
		page_api.make_site_datasets(
			cls.source,
			[
				{"doctype": "Sales Invoice"},
				{"doctype": "Sales Invoice Item", "parent": "Sales Invoice"},
				{"doctype": "Customer"},
				{"doctype": "Company"},
				{"doctype": "Customer Group"},
			],
		)
		cls.invoices = cls.ds("Sales Invoice")
		cls.items = cls.ds("Sales Invoice Item", "Sales Invoice")
		cls.customers = cls.ds("Customer")
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.delete("Analytics Column", {"source": ("like", f"%{PREFIX}%")})
		delete_datasets()
		frappe.delete_doc("Data Source", cls.source, force=True, ignore_missing=True)
		frappe.db.commit()
		cls.far.drop([*far_tables(), *PLAIN])
		super().tearDownClass()

	@classmethod
	def ds(cls, doctype, parent=None):
		from frappe.analytics import frappe_sites

		return frappe_sites.dataset_name(cls.source, doctype, parent)

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		fresh()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.analytics_read_here = False
		frappe.delete_doc("Dataset", RATES, force=True, ignore_missing=True)
		frappe.db.delete("Analytics Column", {"source": ("like", f"%{PREFIX}%")})
		fresh()
		super().tearDown()

	def pushed(self, spec, options=None):
		"""The result read on the far database, and each far query with the rows it gave."""
		fresh()
		frappe.local.analytics_read_here = False
		sent = []
		real = datasets.far_read

		def far_read(source, sql, label, timeout=None):
			names, rows = real(source, sql, label, timeout)
			sent.append((sql, len(rows)))
			return names, rows

		with patch.object(datasets, "far_read", far_read):
			result = engine.run(spec, options)
		for read in datasets.reads_in_request():
			# the rates are a Dataset of this site's
			if read["name"] != RATES:
				self.assertTrue(read.get("pushed"), f"{read['name']} was read here")
		return result, sent

	def read_here(self, spec, options=None):
		fresh()
		frappe.local.analytics_read_here = True
		try:
			return engine.run(spec, options)
		finally:
			frappe.local.analytics_read_here = False

	def same(self, spec, options=None):
		"""The far query's figures are those of the rows read here; the far queries return no more
		rows than the result has groups (and the few a group's title or currency asks)."""
		spec = {"version": 5, **spec}
		pushed, sent = self.pushed(spec, options)
		here = self.read_here(spec, options)
		self.assertEqual(figures(pushed), figures(here), json.dumps(spec))
		self.assertTrue(sent, "nothing was pushed down")
		return pushed, sent

	def sales(self, **more):
		return {
			"key": "sales",
			"label": "Sales",
			"dataset": self.invoices,
			"aggregate": "sum",
			"field": "grand_total",
			"date_field": "posting_date",
			**more,
		}

	# the questions

	def test_the_same_figures_pushed_down_as_read_here(self):
		questions = {
			"by customer and currency": {"metrics": [self.sales()], "group_by": ["customer", "currency"]},
			"by month": {
				"metrics": [self.sales()],
				"group_by": ["currency"],
				"time": {"interval": "month", "range": {"from": "2026-01-01", "to": "2026-12-31"}},
			},
			"by week": {"metrics": [self.sales(aggregate="count")], "time": {"interval": "week"}},
			"by quarter and year": {
				"metrics": [self.sales(aggregate="count")],
				"time": {"interval": "quarter"},
			},
			"by a linked group (a join there)": {
				"metrics": [self.sales()],
				"group_by": ["customer.customer_group", "currency"],
			},
			"a filter through a link": {
				"metrics": [self.sales(filters=[["customer.customer_group", "=", "Retail"]])],
				"group_by": ["currency"],
			},
			"a tree filter through a link": {
				"metrics": [self.sales(aggregate="count")],
				"filters": [["customer.customer_group", "descendants of (inclusive)", "All Groups"]],
			},
			"count, distinct, average, min, max": {
				"metrics": [
					self.sales(key="n", aggregate="count"),
					self.sales(key="d", aggregate="count_distinct", field="customer"),
					self.sales(key="a", aggregate="avg"),
					self.sales(key="lo", aggregate="min"),
					self.sales(key="hi", aggregate="max"),
				],
				"group_by": ["currency"],
			},
			"a child's amount by its parent's field": {
				"metrics": [
					{
						"key": "amount",
						"dataset": self.items,
						"aggregate": "sum",
						"field": "amount",
						"filters": [["parent.docstatus", "=", 1]],
					}
				],
				"group_by": ["parent.currency", "parent.customer.customer_group"],
			},
			"ranges": {
				"metrics": [self.sales(aggregate="count")],
				"group_by": [
					{
						"key": "size",
						"field": "grand_total",
						"ranges": [{"label": "Large", "from": 60}, {"label": "Small", "to": 60}],
					}
				],
			},
			"new columns": {
				"metrics": [self.sales(field="net")],
				"group_by": ["first_word", "days"],
				"calculated": [
					{"key": "net", "arithmetic": "{grand_total} * 2 + 1"},
					{"key": "first_word", "text": "status", "take": "first_word", "case": "upper"},
					{"key": "days", "days_between": ["posting_date", "posting_date"]},
				],
			},
			"top 2 by rank_by, the rest as Other": {
				"metrics": [self.sales(), self.sales(key="n", aggregate="count")],
				"group_by": ["customer"],
				"limit": 2,
				"rank_by": [{"by": "n", "order": "desc"}],
				"order_by": [{"by": "customer", "order": "asc"}],
				"other": True,
			},
			"a formula": {
				"metrics": [
					self.sales(),
					self.sales(key="n", aggregate="count"),
					{"key": "per", "label": "Per invoice", "formula": "{sales} / {n}"},
				],
				"group_by": ["currency"],
			},
			"a Dataset's link to itself": {
				"metrics": [{"key": "n", "dataset": self.ds("Customer Group"), "aggregate": "count"}],
				"group_by": ["parent_customer_group.is_group"],
			},
			"a value of another Dataset": {
				"metrics": [
					{"key": "customers", "dataset": self.customers, "aggregate": "count"},
					self.sales(key="paid", aggregate="count", filters=[["status", "=", "Paid"]]),
				],
				"group_by": ["customer_group"],
			},
		}
		for name, spec in questions.items():
			with self.subTest(name):
				self.same(spec)

	def test_a_saved_column_and_a_dashboard_filter_through_a_link(self):
		save_column(self.invoices, "doubled", {"arithmetic": "{grand_total} * 2"})
		options = engine.RunOptions(filters=(Filter("customer.customer_group", "=", "Retail"),))
		pushed, _sent = self.same(
			{"metrics": [self.sales(field="doubled")], "group_by": ["currency"]}, options
		)
		self.assertTrue(pushed["rows"])

	def test_a_table_of_rows(self):
		from frappe.analytics.api import list_rows
		from frappe.analytics.spec import parse_rows

		def rows():
			spec = parse_rows(
				{
					"version": 2,
					"source": {"dataset": self.invoices},
					"columns": ["name", "customer", "customer.customer_group", "grand_total", "status"],
					"filters": [["docstatus", "=", 1]],
					"order_by": [{"by": "grand_total", "order": "desc"}],
				}
			)
			return list_rows(spec, engine.RunOptions())

		fresh()
		pushed = rows()
		self.assertTrue(all(r.get("pushed") for r in datasets.reads_in_request()))
		fresh()
		frappe.local.analytics_read_here = True
		here = rows()
		frappe.local.analytics_read_here = False
		self.assertEqual(pushed["rows"], here["rows"])
		self.assertEqual(pushed["total"], here["total"])
		self.assertTrue(pushed["rows"])

	def test_only_grouped_rows_cross(self):
		_result, sent = self.same({"metrics": [self.sales(aggregate="count")], "group_by": ["currency"]})
		# two groups, INR and USD: no far query returns more rows than that
		self.assertEqual(max(n for _sql, n in sent), 2, sent)

	# one currency on the far database (ticket 246)

	def make_rates(self, rows=RATE_ROWS, roles=(ROLE,)):
		from frappe.analytics.tests.test_dataset_links import column, dataset

		frappe.delete_doc("Dataset", RATES, force=True, ignore_missing=True)
		dataset(
			RATES,
			["from_currency", "to_currency", "date", "exchange_rate"],
			rows,
			[
				column("from_currency"),
				column("to_currency"),
				column("date", "Date"),
				column("exchange_rate", "Float"),
			],
			roles=roles,
		)

	def converted(self, to="USD", **more):
		return self.sales(convert={"to": to, "rates": {"dataset": RATES}}, **more)

	def assert_converted(self, result, converted=True):
		said = [c.get("not_converted") for c in result.get("convert") or ()]
		self.assertTrue(said, "no value was asked in one currency")
		self.assertEqual(all(not s for s in said), converted, said)

	def test_one_currency_is_read_on_the_far_database(self):
		"""The rates travel with the query: each row converts there at the rate it takes here, so the
		figures are the same and only the grouped rows cross (R478)."""
		self.make_rates()
		save_column(self.invoices, "net", {"arithmetic": "{grand_total} - 1", "format": "currency"})
		questions = {
			"in USD by customer": {"metrics": [self.converted()], "group_by": ["customer"]},
			"in INR by day": {"metrics": [self.converted("INR")], "time": {"interval": "day"}},
			"by a linked group (a join there)": {
				"metrics": [self.converted()],
				"group_by": ["customer.customer_group"],
			},
			"average, lowest, highest": {
				"metrics": [
					self.converted(key="a", aggregate="avg"),
					self.converted(key="lo", aggregate="min"),
					self.converted(key="hi", aggregate="max"),
				],
				"group_by": ["status"],
			},
			"a saved arithmetic of amounts": {
				"metrics": [self.converted(field="net")],
				"group_by": ["status"],
			},
			"a filter and a range": {
				"metrics": [self.converted(filters=[["status", "=", "Paid"]])],
				"time": {"interval": "month", "range": {"from": "2026-11-01", "to": "2026-11-30"}},
			},
		}
		for name, spec in questions.items():
			with self.subTest(name):
				pushed, sent = self.same(spec)
				self.assert_converted(pushed)
				self.assertTrue(pushed["rows"])
				# the rates travel in the far query, a search of their days (247); only groups come back
				self.assertTrue(any("* (CASE WHEN" in sql for sql, _n in sent), name)
				self.assertLessEqual(max(n for _sql, n in sent), 4, sent)
		pushed, _sent = self.same({"metrics": [self.converted()], "group_by": ["customer"]})
		# INR 100 and 50 on 2 and 3 Nov at 1/82 and 1/83.3; USD 20 and 10 as they are
		self.assertEqual(
			figures(pushed), [["C-001", round(100 / 82 + 50 / 83.3, 2)], ["C-002", 20.0], ["C-003", 10.0]]
		)

	def test_a_row_with_no_rate_is_said_the_same_way_pushed_down(self):
		# no rate for INR before 3 Nov: the invoice of 2 Nov has none
		self.make_rates([r for r in RATE_ROWS if r[2] >= "2026-11-03"])
		pushed, _sent = self.same({"metrics": [self.converted()], "group_by": ["currency"]})
		here = self.read_here({"version": 5, "metrics": [self.converted()], "group_by": ["currency"]})
		self.assert_converted(pushed, converted=False)
		self.assertEqual(pushed["convert"], here["convert"])
		self.assertIn("No rate from INR to USD", pushed["convert"][0]["not_converted"])
		# no rate from INR to EUR at all
		pushed, _sent = self.same({"metrics": [self.converted("EUR")], "group_by": ["currency"]})
		self.assert_converted(pushed, converted=False)
		# a value of the days after it converts: that row is not read
		pushed, _sent = self.same(
			{
				"metrics": [self.converted()],
				"time": {"interval": "day", "range": {"from": "2026-11-03", "to": "2026-11-30"}},
			}
		)
		self.assert_converted(pushed)

	def test_rates_from_currency_exchange_and_rates_a_reader_may_not_read(self):
		made = []
		for day, rate in (("2026-10-01", 81.0), ("2026-11-03", 82.5)):
			made.append(
				frappe.get_doc(
					{
						"doctype": "Currency Exchange",
						"from_currency": "USD",
						"to_currency": "INR",
						"date": day,
						"exchange_rate": rate,
						"for_selling": 1,
						"for_buying": 1,
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		try:
			spec = {
				"metrics": [self.sales(convert={"to": "USD", "rates": {"doctype": "Currency Exchange"}})],
				"group_by": ["customer"],
			}
			pushed, _sent = self.same(spec)
			self.assert_converted(pushed)
			# a reader of the invoices who may not read the rates: one figure per currency, as here
			self.make_rates(roles=("System Manager",))
			self.give_readers()
			frappe.set_user(READER)
			pushed, _sent = self.same({"metrics": [self.converted()], "group_by": ["currency"]})
			self.assert_converted(pushed, converted=False)
		finally:
			frappe.set_user("Administrator")
			for name in made:
				frappe.delete_doc("Currency Exchange", name, force=True)

	def test_a_saved_column_that_names_its_currency_is_in_it(self):
		"""An amount times a rate, naming USD, is an amount in USD whatever its rows' currency: added
		up, not refused as ₹ and $ (R479); and converted from USD."""
		save_column(self.invoices, "in_usd", {"arithmetic": "{grand_total} * 2", "currency": "USD"})
		pushed, _sent = self.same({"metrics": [self.sales(field="in_usd")], "group_by": ["status"]})
		self.assertEqual(sum(r[1] for r in figures(pushed)), 2 * (100 + 50 + 20 + 10))
		self.assertEqual(pushed["columns"][-1].get("currency"), "USD")
		self.make_rates()
		pushed, _sent = self.same({"metrics": [self.converted("INR", field="in_usd")]})
		self.assert_converted(pushed)
		# every row's amount is USD: at 82, 83.3, 83.3 and 84.5 on its date
		self.assertEqual(figures(pushed), [[round(200 * 82 + 100 * 83.3 + 40 * 83.3 + 20 * 84.5, 2)]])

	def test_a_path_to_a_saved_column_of_a_linked_dataset(self):
		"""`customer.size`, a saved column of the Customers: a column of their subquery, joined (R481)."""
		save_column(
			self.customers,
			"size",
			{"if": [{"when": [["customer_type", "=", "Company"]], "then": "Firm"}], "else": "Person"},
		)
		pushed, _sent = self.same({"metrics": [self.sales()], "group_by": ["customer.size", "currency"]})
		self.assertEqual(
			sorted(r[:2] for r in figures(pushed)), [["Firm", "INR"], ["Firm", "USD"], ["Person", "USD"]]
		)
		self.same({"metrics": [self.sales(aggregate="count", filters=[["customer.size", "=", "Person"]])]})

	def test_a_path_to_a_saved_column_that_reads_another(self):
		"""R515, R516: `customer.kind`, the first set of the Customers' Firm (an If) and their group,
		pushed as read here; a Chart that saves the path is saved."""
		save_column(
			self.customers, "firm", {"if": [{"when": [["customer_type", "=", "Company"]], "then": "Firm"}]}
		)
		save_column(self.customers, "kind", {"first_set": ["firm", "customer_group"], "else": "None"})
		spec = {"metrics": [self.sales(aggregate="count")], "group_by": ["customer.kind"]}
		pushed, _sent = self.same(spec)
		self.assertIn("Firm", {r[0] for r in pushed["rows"]})
		# both, the one read first
		self.same({**spec, "group_by": ["customer.firm", "customer.kind"]})
		self.same({**spec, "group_by": ["customer.kind", "customer.firm"]})
		chart = frappe.get_doc(
			{
				"doctype": "Chart",
				"chart_name": f"{PREFIX} kind",
				"chart_type": "Table",
				"spec": json.dumps({"version": 5, **spec}),
			}
		).insert()
		frappe.delete_doc("Chart", chart.name, force=True)

	def test_a_stored_query_over_a_far_dataset_refreshes_under_the_refresh_limits(self):
		"""Its save and refresh read the far Dataset for as long and as many groups as a refresh may,
		not a view's (R483)."""
		name = f"{PREFIX} Stored {self.KIND}"
		spec = {"version": 5, "metrics": [self.sales(aggregate="count")], "group_by": ["customer"]}
		timeouts = []
		real = datasets.far_read

		def far_read(source, sql, label, timeout=None):
			timeouts.append(timeout)
			return real(source, sql, label, timeout)

		try:
			# a view may read 2 groups: these are 3
			with patch.object(datasets, "MAX_ROWS", 2), patch.object(datasets, "far_read", far_read):
				fresh()
				with self.assertRaisesRegex(frappe.ValidationError, "more than 2 rows"):
					frappe.analytics.run(spec)
				self.assertEqual(set(timeouts), {datasets.TIMEOUT})
				timeouts.clear()
				page_api.save_as_dataset(name, json.dumps(spec), refresh="Stored", roles=[ROLE])
				datasets.refresh(name)
			self.assertEqual(set(timeouts), {datasets.REFRESH_TIMEOUT})
			doc = frappe.get_doc("Dataset", name)
			self.assertFalse(doc.last_error)
			fresh()
			rows = frappe.analytics.run(
				{"version": 5, "metrics": [{"key": "n", "dataset": name, "aggregate": "count"}]}
			)
			self.assertEqual(rows["rows"], [[3]])
		finally:
			frappe.delete_doc("Dataset", name, force=True, ignore_missing=True)

	def test_a_stored_summarys_link_check_reads_no_far_rows_here(self):
		"""R512: the save of a Stored summary by customer checks a sample of its customers against
		the far Customers on the far side, however many keys they have: their rows are never read
		here, which on a large far table passes the rows a refresh may read."""
		from frappe.analytics import pushed as pushed_module

		name = f"{PREFIX} Linked {self.KIND}"
		spec = {"version": 5, "metrics": [self.sales(aggregate="count")], "group_by": ["customer"]}

		def read_here(source):
			raise AssertionError(f"{source.doc.name} read here")

		try:
			with (
				patch.object(pushed_module, "MAP_KEYS", 1),
				patch.object(pushed_module.FarSource, "read_here", read_here),
			):
				fresh()
				page_api.save_as_dataset(name, json.dumps(spec), refresh="Stored", roles=[ROLE])
				doc = frappe.get_doc("Dataset", name)
				column = next(c for c in doc.columns if c.fieldname == "customer")
				self.assertEqual((column.link_to, column.options), ("Dataset", self.customers))
				fresh()
				self.assertEqual(datasets.keys_meet(doc, column), (3, 3))
		finally:
			frappe.delete_doc("Dataset", name, force=True, ignore_missing=True)

	def test_a_stored_summary_reads_a_far_links_column_by_its_keys(self):
		"""R524: a Stored summary of two far customers, filtered and grouped by the customer's group
		(a column of the far Customers). The filter is asked of the far Customers and keeps the
		summary's rows by their keys; a group looks up the summary's own customers there. The far
		Customers are never read whole, here or there, and past as many keys as a live read may give
		rows the reader is told why, never left with a filter skipped."""
		from frappe.analytics import pushed as pushed_module

		name = f"{PREFIX} By Customer {self.KIND}"
		spec = {
			"version": 5,
			"metrics": [self.sales(aggregate="count")],
			"group_by": ["customer"],
			"filters": [["customer", "in", ["C-001", "C-002"]]],
		}

		def read_here(source):
			raise AssertionError(f"{source.doc.name} read here")

		def chart(by=(), filters=()):
			return {
				"version": 5,
				"metrics": [{"key": "n", "dataset": name, "aggregate": "sum", "field": "sales"}],
				"group_by": list(by),
				"filters": [list(f) for f in filters],
			}

		retail = [("customer.customer_group", "=", "Retail")]
		try:
			page_api.save_as_dataset(name, json.dumps(spec), refresh="Stored", roles=[ROLE])
			datasets.refresh(name)
			self.assertFalse(frappe.db.get_value("Dataset", name, "last_error"))
			sent = []
			real = datasets.far_read

			def far_read(source, sql, label, timeout=None):
				sent.append(sql)
				return real(source, sql, label, timeout)

			# a live read may give 2 rows: the far Customers are 3
			with (
				patch.object(datasets, "MAX_ROWS", 2),
				patch.object(datasets, "far_read", far_read),
				patch.object(pushed_module.FarSource, "read_here", read_here),
			):
				fresh()
				# C-001's two invoices: C-003 is Retail too, and not in the summary
				self.assertEqual(frappe.analytics.run(chart(filters=retail))["rows"], [[2]])
				self.assertTrue(any("Retail" in sql for sql in sent), sent)
				fresh()
				by_group = frappe.analytics.run(chart(by=["customer.customer_group"]))
				self.assertEqual(by_group["rows"], [["Retail", 2], ["Wholesale", 1]])
				fresh()
				both = frappe.analytics.run(chart(by=["customer.customer_group"], filters=retail))
				self.assertEqual(both["rows"], [["Retail", 2]])
			# as read here, where the far Customers are rows of this site
			for by, filters in (((), retail), (["customer.customer_group"], ())):
				fresh()
				pushed_result = frappe.analytics.run(chart(by=by, filters=filters))
				self.assertEqual(
					figures(pushed_result), figures(self.read_here(chart(by=by, filters=filters)))
				)
			# more keys than a far query holds: the filter looks up the summary's own keys instead
			with (
				patch.object(pushed_module, "MAP_KEYS", 1),
				patch.object(pushed_module.FarSource, "read_here", read_here),
			):
				fresh()
				self.assertEqual(frappe.analytics.run(chart(filters=retail))["rows"], [[2]])
			# an empty value in `in` also keeps a summary row whose customer has no group
			fresh()
			either = chart(filters=[("customer.customer_group", "in", ["", "Wholesale"])])
			self.assertEqual(figures(frappe.analytics.run(either)), figures(self.read_here(either)))
			# more keys here than a live read may give rows: said, never a filter skipped
			with patch.object(datasets, "MAX_ROWS", 1):
				fresh()
				with self.assertRaisesRegex(frappe.ValidationError, "holds more than 1 keys of"):
					frappe.analytics.run(chart(by=["customer.customer_group"]))
				fresh()
				with (
					patch.object(pushed_module, "MAP_KEYS", 1),
					self.assertRaisesRegex(frappe.ValidationError, "holds more than 1 keys of"),
				):
					frappe.analytics.run(chart(filters=retail))
		finally:
			frappe.delete_doc("Dataset", name, force=True, ignore_missing=True)

	def test_a_far_links_keys_are_those_the_reader_reads(self):
		"""R524: the keys a filter on a far link's column asks for are of the far rows the reader
		reads (their User Permissions are a WHERE there): a customer of a group they may not read
		passes no filter on its group, and its group is no value, as when the rows are read here."""
		name = f"{PREFIX} By Customer UP {self.KIND}"
		spec = {"version": 5, "metrics": [self.sales(aggregate="count")], "group_by": ["customer"]}
		self.give_readers()
		doc = frappe.get_doc("Dataset", self.customers)
		column = next(c for c in doc.columns if c.fieldname == "customer_group")
		was = (column.fieldtype, column.link_to, column.options)
		column.update({"fieldtype": "Link", "link_to": "DocType", "options": "Customer Group"})
		doc.save()
		perm = frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": READER,
				"allow": "Customer Group",
				"for_value": "Wholesale",
			}
		).insert(ignore_permissions=True, ignore_links=True)
		frappe.clear_cache(user=READER)

		def chart(by=(), filters=()):
			return {
				"version": 5,
				"metrics": [{"key": "n", "dataset": name, "aggregate": "sum", "field": "sales"}],
				"group_by": list(by),
				"filters": [list(f) for f in filters],
			}

		try:
			page_api.save_as_dataset(name, json.dumps(spec), refresh="Stored", roles=[ROLE])
			datasets.refresh(name)
			frappe.set_user(READER)
			fresh()
			retail = chart(filters=[("customer.customer_group", "=", "Retail")])
			# no row passes: the sum of none, as read here
			self.assertEqual(frappe.analytics.run(retail)["rows"], [[None]])
			self.assertEqual(figures(frappe.analytics.run(retail)), figures(self.read_here(retail)))
			fresh()
			wholesale = chart(filters=[("customer.customer_group", "in", ["Wholesale", "Retail"])])
			self.assertEqual(frappe.analytics.run(wholesale)["rows"], [[1]])
			fresh()
			grouped = chart(by=["customer.customer_group"])
			rows = frappe.analytics.run(grouped)["rows"]
			self.assertEqual(rows, [["Wholesale", 1], [None, 3]])
			self.assertEqual(figures({"rows": rows}), figures(self.read_here(grouped)))
		finally:
			frappe.set_user("Administrator")
			perm.delete(ignore_permissions=True)
			frappe.clear_cache(user=READER)
			frappe.delete_doc("Dataset", name, force=True, ignore_missing=True)
			doc = frappe.get_doc("Dataset", self.customers)
			column = next(c for c in doc.columns if c.fieldname == "customer_group")
			column.update(dict(zip(("fieldtype", "link_to", "options"), was, strict=True)))
			doc.save()

	def test_save_as_datasets_list_of_columns_reads_no_value(self):
		"""R526: the columns "Save as Dataset" lists for a far result are those its save gives, each
		with its meaning (an amount's currency, a Link's Dataset), and every far query of a value
		ran with LIMIT 0: none returned a row."""
		spec = {
			"version": 5,
			"metrics": [self.sales(aggregate="count", key="n", label="Invoices"), self.sales()],
			"group_by": ["customer", "currency"],
		}
		fresh()
		full = datasets.spec_columns(page_api.result_dataset(spec))
		sent = []
		real = datasets.far_read

		def far_read(source, sql, label, timeout=None):
			names, rows = real(source, sql, label, timeout)
			sent.append((sql, len(rows)))
			return names, rows

		fresh()
		with patch.object(datasets, "far_read", far_read):
			described = page_api.describe_result(json.dumps(spec))
		self.assertEqual(described["columns"], full)
		values = [(sql, n) for sql, n in sent if "_value" in sql]
		self.assertTrue(values, sent)
		self.assertEqual([n for _sql, n in values], [0] * len(values), values)
		sales = next(c for c in described["columns"] if c["fieldname"] == "sales")
		self.assertEqual(sales["fieldtype"], "Currency")

	# what a reader may read

	def test_a_reader_without_the_dataset_is_refused_before_any_far_query(self):
		frappe.set_user(READER)
		with self.assertRaises(frappe.PermissionError):
			self.pushed({"version": 5, "metrics": [self.sales()]})
		sent = []
		with patch.object(datasets, "far_read", lambda *a: sent.append(a)):
			with self.assertRaises(frappe.PermissionError):
				engine.run({"version": 5, "metrics": [self.sales()]})
		self.assertEqual(sent, [])

	def test_user_permissions_are_a_where_of_the_far_query(self):
		"""A column that links to this site's Currency DocType is limited by the reader's User
		Permissions on Currency, in the far query of the Dataset and of one joined to it."""
		self.give_readers()
		doc = frappe.get_doc("Dataset", self.invoices)
		column = next(c for c in doc.columns if c.fieldname == "currency")
		column.update({"fieldtype": "Link", "link_to": "DocType", "options": "Currency"})
		doc.save()
		perm = frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": "Currency", "for_value": "USD"}
		).insert(ignore_permissions=True, ignore_links=True)
		frappe.clear_cache(user=READER)
		try:
			frappe.set_user(READER)
			spec = {"metrics": [self.sales(aggregate="count")], "group_by": ["currency"]}
			pushed, sent = self.same(spec)
			self.assertEqual([r[0] for r in pushed["rows"]], ["USD"])
			# every far query that reads the invoices keeps only the reader's
			invoices = [sql for sql, _n in sent if "tabSales Invoice" in sql]
			self.assertTrue(invoices)
			self.assertTrue(all("IN ('USD')" in sql for sql in invoices), invoices)
			# the invoice items read their invoice's currency through a join: limited there too
			items = {
				"metrics": [{"key": "n", "dataset": self.items, "aggregate": "count"}],
				"group_by": ["parent.currency"],
			}
			pushed, sent = self.same(items)
			self.assertEqual([r[0] for r in pushed["rows"] if r[0]], ["USD"])
		finally:
			frappe.set_user("Administrator")
			perm.delete(ignore_permissions=True)
			frappe.clear_cache(user=READER)

	def test_a_column_the_dataset_does_not_declare_is_never_named(self):
		# `terms` is a column of the far table that the Dataset leaves out
		sent = []
		real = datasets.far_read

		def far_read(*a):
			sent.append(a)
			return real(*a)

		with patch.object(datasets, "far_read", far_read):
			with self.assertRaises(frappe.ValidationError):
				engine.run({"version": 5, "metrics": [self.sales(aggregate="count")], "group_by": ["terms"]})
		self.assertFalse([a for a in sent if "`terms`" in a[1] or '"terms"' in a[1]], sent)

	def test_a_value_with_quotes_and_backslashes_is_only_a_value(self):
		for value in ("x\\' OR 1=1 -- ", "x' OR '1'='1", "C-0\\", "it''s"):
			with self.subTest(value):
				self.same(
					{
						"metrics": [self.sales(aggregate="count")],
						"filters": [["customer", "in", [value, "C-001"]]],
					}
				)
				self.same(
					{
						"metrics": [self.sales(aggregate="count")],
						"filters": [["customer", "like", f"{value}%"]],
					}
				)

	def test_a_plain_table_with_a_number_key_and_empty_values_last(self):
		number, text = self.far.column_type("Int"), self.far.column_type("Data")
		amount = self.far.column_type("Currency")
		self.far.create(
			PLAIN[0], {"id": number, "label": text}, [{"id": 1, "label": "One"}, {"id": 2, "label": "Two"}]
		)
		self.far.create(
			PLAIN[1],
			{"id": number, "kind_id": number, "amount": amount, "note": text},
			[
				{"id": 1, "kind_id": 1, "amount": 10, "note": "b"},
				{"id": 2, "kind_id": 2, "amount": 7, "note": None},
				{"id": 3, "kind_id": 2, "amount": 5, "note": "a"},
				{"id": 4, "kind_id": None, "amount": 1, "note": ""},
			],
		)
		kinds = self.plain_dataset(PLAIN[0], "id", [("id", "Int", None), ("label", "Data", None)])
		lines = self.plain_dataset(
			PLAIN[1],
			"id",
			[
				("id", "Int", None),
				("kind_id", "Link", kinds),
				("amount", "Float", None),
				("note", "Data", None),
			],
		)
		self.same(
			{
				"metrics": [{"key": "a", "dataset": lines, "aggregate": "sum", "field": "amount"}],
				"group_by": ["kind_id.label"],
			}
		)
		# a quotient of whole numbers keeps its decimals there as here
		self.same(
			{
				"metrics": [{"key": "a", "dataset": lines, "aggregate": "sum", "field": "third"}],
				"calculated": [{"key": "third", "arithmetic": "{id} / 3"}],
			}
		)
		from frappe.analytics.api import list_rows
		from frappe.analytics.spec import parse_rows

		def rows(direction):
			spec = {"version": 2, "source": {"dataset": lines}, "columns": ["id", "note"]}
			spec["order_by"] = [{"by": "note", "order": direction}]
			return list_rows(parse_rows(spec), engine.RunOptions())["rows"]

		for direction in ("asc", "desc"):
			fresh()
			pushed = rows(direction)
			fresh()
			frappe.local.analytics_read_here = True
			here = rows(direction)
			frappe.local.analytics_read_here = False
			self.assertEqual(pushed, here, direction)
			self.assertIsNone(pushed[-1]["note"] if isinstance(pushed[-1], dict) else pushed[-1][-1])

	# fewer far queries, one deadline, results kept (ticket 247)

	def sent_by(self, spec, options=None, fresh_read=False):
		"""A request's result and the SQL of each query the far database ran for it."""
		fresh()
		frappe.local.analytics_fresh = fresh_read
		sent = []
		real = datasets.run_read

		def run_read(sql, label, source, timeout, far=False, **kw):
			if far:
				sent.append(sql)
			return real(sql, label, source, timeout, far, **kw)

		try:
			with patch.object(datasets, "run_read", run_read):
				result = engine.run({"version": 5, **spec}, options)
		finally:
			frappe.local.analytics_fresh = False
		return result, sent

	def keep(self, value="An hour"):
		from frappe.analytics import far_cache

		frappe.db.set_value("Data Source", self.source, "keep_results", value)
		far_cache.clear_all()
		self.addCleanup(frappe.db.set_value, "Data Source", self.source, "keep_results", "Not kept")
		self.addCleanup(far_cache.clear_all)

	def currency_as_link(self):
		"""The invoices' currency a Link to this site's Currency, so a User Permission or a
		dashboard's filter on a Currency reaches it."""
		doc = frappe.get_doc("Dataset", self.invoices)
		column = next(c for c in doc.columns if c.fieldname == "currency")
		was = {k: column.get(k) for k in ("fieldtype", "link_to", "options")}
		column.update({"fieldtype": "Link", "link_to": "DocType", "options": "Currency"})
		doc.save()

		def put_back():
			frappe.set_user("Administrator")
			doc = frappe.get_doc("Dataset", self.invoices)
			next(c for c in doc.columns if c.fieldname == "currency").update(was)
			doc.save()

		self.addCleanup(put_back)

	def test_a_kept_result_is_shown_again_until_a_reader_asks_it_fresh(self):
		self.keep()
		spec = {"metrics": [self.sales()], "group_by": ["currency"]}
		first, sent = self.sent_by(spec)
		self.assertTrue(sent)
		again, sent = self.sent_by(spec)
		self.assertEqual(sent, [])
		self.assertEqual(figures(again), figures(first))
		read = next(r for r in datasets.reads_in_request() if r["name"] == self.invoices)
		self.assertTrue(read.get("kept"))
		self.assertEqual(read["keep_results"], "An hour")
		self.assertLessEqual(read["as_of"], frappe.utils.now_datetime())
		_fresh, sent = self.sent_by(spec, fresh_read=True)
		self.assertTrue(sent)
		# "Not kept": every read is sent
		self.keep("Not kept")
		self.sent_by(spec)
		_again, sent = self.sent_by(spec)
		self.assertTrue(sent)

	def test_one_query_is_sent_once_in_a_request(self):
		# the value with its own filter and the groups it keeps as 0 are one query (`only`), and a
		# second value of the same question is not sent again
		spec = {
			"metrics": [
				self.sales(filters=[["grand_total", ">", 50]]),
				self.sales(key="again", filters=[["grand_total", ">", 50]]),
			],
			"group_by": ["currency", "customer"],
		}
		pushed, sent = self.sent_by(spec)
		self.assertEqual(len(sent), len(set(sent)), sent)
		self.assertEqual(len([sql for sql in sent if "_value" in sql]), 1, sent)
		self.assertEqual(figures(pushed), figures(self.read_here({"version": 5, **spec})))
		# a customer with no invoice over 50 is kept, as 0
		self.assertIn(0, [r[2] for r in pushed["rows"]])

	def test_a_running_week_is_against_the_same_days_of_the_last(self):
		# the range ends on Tue 10 Nov, inside its week: that week (from 8 or 9 Nov, as weeks start)
		# is set against the same days of the week before, 1 or 2 to 3 Nov, which hold the
		# invoices of 2 and 3 Nov, not all four
		spec = {
			"metrics": [self.sales(aggregate="count", key="change", show_as="change")],
			"time": {"interval": "week", "range": {"from": "2026-10-26", "to": "2026-11-10"}},
		}
		pushed, _sent = self.same(spec)
		self.assertEqual(pushed["rows"][-1][1], -2)
		column = pushed["columns"][-1]
		self.assertEqual(column["against_days"]["to"], "2026-11-03")
		# the main query and the one for the same days, no more
		_result, again = self.sent_by(spec)
		self.assertLessEqual(len([sql for sql in again if "posting_date" in sql]), 2, again)
		# a Number card on that week: the same days of the week before, pushed as read here
		number = {"version": 5, **spec, "metrics": [self.sales(aggregate="count")]}
		options = engine.RunOptions(compare_to_date=True)
		far, _sent = self.pushed(number, options)
		here = self.read_here(number, options)
		self.assertEqual(far["partial"]["last"]["previous"], here["partial"]["last"]["previous"])
		self.assertEqual(far["partial"]["last"]["previous"]["values"], {"sales": 2})

	def test_a_range_of_one_period_has_its_change_pushed_down(self):
		"""R511: a range of one whole day reads the day before, pushed as read here; a customer gone
		that day changes by all it had, a new one by all it has."""
		count = self.sales(aggregate="count", key="change", show_as="change")
		one_day = {"interval": "day", "range": {"from": "2026-11-04", "to": "2026-11-04"}}
		pushed, _sent = self.same({"metrics": [count], "time": one_day})
		# SINV-3 on the 4th against SINV-2 on the 3rd
		self.assertEqual(figures(pushed), [["2026-11-04", 0]])
		pushed, _sent = self.same({"metrics": [count], "time": one_day, "group_by": ["customer"]})
		self.assertEqual(sorted(figures(pushed)), [["2026-11-04", "C-001", -1], ["2026-11-04", "C-002", 1]])
		# November against an October with no rows: no change
		month = {"interval": "month", "range": {"from": "2026-11-01", "to": "2026-11-30"}}
		pushed, _sent = self.same({"metrics": [count], "time": month})
		self.assertEqual(figures(pushed), [["2026-11-01", None]])

	def test_a_limit_ranked_by_a_change_pushed_down(self):
		"""R517: on the 5th C-003 is new (+1) and C-002 gone (-1): a limit of one ranked by the change
		keeps those, pushed as read here."""
		count = self.sales(aggregate="count")
		spec = {
			"metrics": [count, self.sales(aggregate="count", key="change", show_as="change")],
			"time": {"interval": "day", "range": {"from": "2026-11-03", "to": "2026-11-05"}},
			"group_by": ["customer"],
			"limit": 1,
		}
		for order, customer in (("asc", "C-002"), ("desc", "C-003")):
			pushed, _sent = self.same({**spec, "order_by": [{"by": "change", "order": order}]})
			self.assertEqual({r[1] for r in pushed["rows"]}, {customer}, order)

	def test_a_figure_opened_by_another_column_is_pushed_down_and_kept(self):
		from frappe.analytics import breakdown

		self.keep()
		spec = {"version": 5, "metrics": [self.sales()], "group_by": ["currency"]}
		point = {"group": {"currency": "USD"}}
		fresh()
		frappe.local.analytics_read_here = False
		pushed = breakdown.breakdown(spec, point, "customer")
		for read in datasets.reads_in_request():
			self.assertTrue(read.get("pushed"), f"{read['name']} was read here")
		fresh()
		frappe.local.analytics_read_here = True
		try:
			here = breakdown.breakdown(spec, point, "customer")
		finally:
			frappe.local.analytics_read_here = False
		self.assertEqual(figures(pushed), figures(here))
		chart = dict(figures(self.read_here(spec)))
		self.assertAlmostEqual(sum(r[1] for r in figures(pushed)), chart["USD"], places=2)
		# a column through a Link, and the same again from what was kept
		_result, sent = self.sent_by_breakdown(spec, point, "customer.customer_group")
		self.assertTrue(sent)
		_result, sent = self.sent_by_breakdown(spec, point, "customer.customer_group")
		self.assertEqual(sent, [])

	def sent_by_breakdown(self, spec, point, by):
		from frappe.analytics import breakdown

		fresh()
		sent = []
		real = datasets.run_read

		def run_read(sql, label, source, timeout, far=False, **kw):
			if far:
				sent.append(sql)
			return real(sql, label, source, timeout, far, **kw)

		with patch.object(datasets, "run_read", run_read):
			return breakdown.breakdown(spec, point, by), sent

	def readers_for_this_test(self):
		self.give_readers()
		self.addCleanup(self.take_readers)

	def take_readers(self):
		frappe.set_user("Administrator")
		for name in (
			self.invoices,
			self.items,
			self.customers,
			self.ds("Company"),
			self.ds("Customer Group"),
		):
			doc = frappe.get_doc("Dataset", name)
			doc.roles = [r for r in doc.roles if r.role != ROLE]
			doc.save()

	def test_a_kept_result_never_reaches_a_reader_with_other_rights(self):
		self.keep()
		self.readers_for_this_test()
		self.currency_as_link()
		spec = {"metrics": [self.sales(aggregate="count")], "group_by": ["currency"]}
		everything, _sent = self.sent_by(spec)
		self.assertEqual({r[0] for r in everything["rows"]}, {"INR", "USD"})
		perm = frappe.get_doc(
			{"doctype": "User Permission", "user": READER, "allow": "Currency", "for_value": "USD"}
		).insert(ignore_permissions=True, ignore_links=True)
		frappe.clear_cache(user=READER)
		try:
			frappe.set_user(READER)
			mine, sent = self.sent_by(spec)
			self.assertTrue(sent, "the reader was given another's kept result")
			self.assertEqual([r[0] for r in mine["rows"]], ["USD"])
			# the reader's own result is kept for the reader's rights
			_again, sent = self.sent_by(spec)
			self.assertEqual(sent, [])
			# the User Permission taken away: the reader reads every row, not the kept USD only
			frappe.set_user("Administrator")
			perm.delete(ignore_permissions=True)
			perm = None
			frappe.clear_cache(user=READER)
			frappe.set_user(READER)
			after, _sent = self.sent_by(spec)
			self.assertEqual(figures(after), figures(everything))
		finally:
			frappe.set_user("Administrator")
			if perm:
				perm.delete(ignore_permissions=True)
			frappe.clear_cache(user=READER)

	def test_a_dashboards_filter_on_a_record_is_part_of_what_is_kept(self):
		self.keep()
		self.currency_as_link()
		spec = {"metrics": [self.sales(aggregate="count")], "group_by": ["currency"]}
		everything, _sent = self.sent_by(spec)
		record = engine.RecordFilter("currency", "Currency", "=", "USD")
		usd, sent = self.sent_by(spec, engine.RunOptions(record_filters=(record,)))
		self.assertTrue(sent)
		self.assertEqual([r[0] for r in usd["rows"]], ["USD"])
		again, sent = self.sent_by(spec)
		self.assertEqual(sent, [])
		self.assertEqual(figures(again), figures(everything))

	def test_a_column_or_a_role_taken_away_stops_the_next_read_whatever_is_kept(self):
		self.keep()
		self.readers_for_this_test()
		spec = {"metrics": [self.sales(aggregate="count")], "group_by": ["territory"]}
		frappe.set_user(READER)
		self.sent_by(spec)
		_again, sent = self.sent_by(spec)
		self.assertEqual(sent, [])
		frappe.set_user("Administrator")
		# the column left out of the Dataset: a chart that names it is refused before any query
		doc = frappe.get_doc("Dataset", self.invoices)
		kept_column = next(c for c in doc.columns if c.fieldname == "territory").as_dict()
		doc.columns = [c for c in doc.columns if c.fieldname != "territory"]
		doc.save()
		try:
			frappe.set_user(READER)
			with self.assertRaises(frappe.ValidationError):
				self.sent_by(spec)
		finally:
			frappe.set_user("Administrator")
			doc = frappe.get_doc("Dataset", self.invoices)
			doc.append("columns", {k: v for k, v in kept_column.items() if k not in ("name", "idx")})
			doc.save()
		frappe.set_user(READER)
		self.sent_by(spec)
		_again, sent = self.sent_by(spec)
		self.assertEqual(sent, [])
		# the reader's role taken away from the Dataset: refused, though the result is kept
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Dataset", self.invoices)
		doc.roles = [r for r in doc.roles if r.role != ROLE]
		doc.save()
		frappe.set_user(READER)
		with self.assertRaises(frappe.PermissionError):
			self.sent_by(spec)

	def test_one_deadline_for_a_request(self):
		spec = {"metrics": [self.sales()], "group_by": ["currency"]}
		timeouts = []
		real = datasets.run_read

		def run_read(sql, label, source, timeout, far=False, **kw):
			if far:
				timeouts.append((timeout, kw.get("said")))
			return real(sql, label, source, timeout, far, **kw)

		fresh()
		with patch.object(datasets, "run_read", run_read):
			engine.run({"version": 5, **spec})
		# what is left of the request's 30 seconds, not 15 for each
		self.assertTrue(timeouts)
		self.assertTrue(
			all(16 <= t <= datasets.REQUEST_TIMEOUT and said == 30 for t, said in timeouts), timeouts
		)
		# past it, the next far query is not sent and the reader is told the request's limit
		timeouts.clear()
		fresh()
		with patch.object(datasets, "REQUEST_TIMEOUT", 0), patch.object(datasets, "run_read", run_read):
			with self.assertRaises(datasets.DatasetTooSlow) as said:
				engine.run({"version": 5, **spec})
		self.assertEqual(timeouts, [])
		self.assertIn("ran longer than 0 seconds", str(said.exception))
		frappe.clear_last_message()
		# a Stored Dataset's refresh keeps its own limit for each query
		timeouts.clear()
		fresh()
		with datasets.refresh_limits(), patch.object(datasets, "run_read", run_read):
			engine.run({"version": 5, **spec})
		self.assertTrue(all(t == datasets.REFRESH_TIMEOUT for t, _said in timeouts), timeouts)

	def test_an_equality_on_a_link_is_written_on_the_far_column_itself(self):
		for f in (
			["customer", "=", "C-001"],
			["customer", "in", ["C-001", "C-002"]],
			["status", "=", "Paid"],
		):
			with self.subTest(f):
				spec = {"metrics": [self.sales(aggregate="count")], "filters": [f], "group_by": ["currency"]}
				_pushed, sent = self.same(spec)
				where = [sql.rsplit("WHERE", 1)[-1] for sql, _n in sent if "_value" in sql]
				self.assertTrue(where)
				self.assertTrue(all(f"{f[0]}:bare" in w for w in where), where)
		# an empty value is no value: left on the column the rows read
		spec = {"metrics": [self.sales(aggregate="count")], "filters": [["customer", "in", ["", "C-001"]]]}
		_pushed, sent = self.same(spec)
		where = [sql.rsplit("WHERE", 1)[-1] for sql, _n in sent if "_value" in sql]
		self.assertTrue(where)
		self.assertFalse([w for w in where if "customer:bare" in w], where)

	def test_no_far_query_lists_currencies_a_value_does_not_read(self):
		# a sum of its own field reads its currencies with its own filters, not every amount's
		pushed, sent = self.same({"metrics": [self.sales()], "group_by": ["currency", "customer"]})
		self.assertTrue(pushed["rows"])
		self.assertFalse([sql for sql, _n in sent if "_h0" in sql], sent)

	def test_converted_rows_read_here_when_a_link_has_too_many_keys(self):
		"""Rows converted there, then read here for a map too long to send: the far column beside a
		link (`pushed.bare`) is made here again, not taken for a declared column."""
		from frappe.analytics import pushed as far

		self.make_rates()

		def by_keys(source, path, head, other, inner, fieldtype):
			keys = source.keys_of(head)
			source.add_column(path, fieldtype, head, dict(other.key_values(inner, keys)))

		spec = {"version": 5, "metrics": [self.converted()], "group_by": ["customer.customer_group"]}
		with patch.object(far, "MAP_KEYS", 0), patch.object(far.FarSource, "add_linked", by_keys):
			fresh()
			converted_there = engine.run(spec)
		self.assert_converted(converted_there)
		self.assertTrue(converted_there["rows"])
		self.assertEqual(figures(converted_there), figures(self.read_here(spec)))

	def plain_dataset(self, table, key, columns) -> str:
		name = f"{table} ({self.source})"
		frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": name,
				"kind": "Table",
				"data_source": self.source,
				"table": table,
				"key_column": key,
				"columns": [
					{
						"fieldname": f,
						"label": f,
						"fieldtype": t,
						**({"link_to": "Dataset", "options": o} if o else {}),
					}
					for f, t, o in columns
				],
			}
		).insert()
		return name

	def give_readers(self):
		for name in (
			self.invoices,
			self.items,
			self.customers,
			self.ds("Company"),
			self.ds("Customer Group"),
		):
			doc = frappe.get_doc("Dataset", name)
			if ROLE not in [r.role for r in doc.roles]:
				doc.append("roles", {"role": ROLE})
				doc.save()


class TestMariaDBPushDown(PushDownKind, DataSourceTestCase):
	KIND = "MariaDB"


class TestPostgresPushDown(PushDownKind, DataSourceTestCase):
	KIND = "Postgres"
