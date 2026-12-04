# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Dataset: a named, read-only table, read as a source beside the DocTypes.

Its rows are what a SELECT on the site's own database gives, read live. A spec names it with
`dataset` beside `doctype`; the engine reads it as an earlier step's rows (`DatasetSource`), so
everything a step can do works on it.

The rules that make one safe live here, once:
- who reads it (`can_read`): a System Manager, or a user with one of the roles on its list; an
  empty list is System Manager only. Its rows skip the permissions of the tables its SQL reads, so
  the list is the gate. A reader gets its columns and rows through the analytics API, never the
  document, so never its SQL.
- how its SQL runs (`read_rows`): the framework's check of a Query Report's SQL, then on a
  connection of its own, in that connection's read-only transaction, under a statement timeout,
  stopped by the database at `MAX_ROWS` + 1 rows.
"""

import datetime
import re
import time
from decimal import Decimal

import frappe
from frappe import _
from frappe.analytics.steps import StepSource, convert
from frappe.analytics.terms import MAX_ROWS, local_dict
from frappe.utils.safe_exec import check_safe_sql_query

# how long one read of a Dataset's SQL may run; a chart runs it on every view
TIMEOUT = 15
# rows read on save, to learn and check the columns; also the rows a run shows its writer
SAMPLE = 100
# a column's name: what a spec can name and a step's rows keep as it is (`steps.column_name`)
FIELDNAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
FIELDTYPES = ("Data", "Int", "Float", "Currency", "Date", "Datetime", "Check", "Link", "Select")
CURRENCY_CODE = re.compile(r"[A-Z]{3}")


# who reads one


def can_read(name: str, user: str | None = None) -> bool:
	"""Whether `user` (the session user) may read the Dataset's rows: a System Manager always, anyone
	else when one of their roles is on its list. Asked once per request and user."""
	user = user or frappe.session.user
	answers = local_dict("analytics_dataset_read")
	key = (user, name)
	if key not in answers:
		roles = frappe.get_roles(user)
		if "System Manager" in roles:
			answers[key] = bool(frappe.db.exists("Dataset", name, cache=True))
		else:
			allowed = frappe.get_all(
				"Has Role", filters={"parenttype": "Dataset", "parent": name}, pluck="role"
			)
			answers[key] = bool(set(allowed) & set(roles))
	return answers[key]


def need_read(name: str):
	"""Refuse a read the user may not make, in the words a DocType's refusal uses. A name that is no
	Dataset is not found, said only to one who could read it."""
	if not frappe.db.exists("Dataset", name, cache=True) and "System Manager" in frappe.get_roles():
		frappe.throw(_("Dataset {0} not found").format(frappe.bold(name)), frappe.DoesNotExistError)
	if not can_read(name):
		frappe.throw(
			_("Insufficient Permission for {0}").format(frappe.bold(_("Dataset {0}").format(name))),
			frappe.PermissionError,
		)


def readable() -> list[dict]:
	"""The Datasets the user may read, with their descriptions, by name."""
	rows = frappe.get_all("Dataset", fields=["name", "description"], order_by="name asc")
	return [r for r in rows if can_read(r.name)]


def declared(name: str) -> list[frappe._dict]:
	"""A Dataset's declared columns, for a user who may read it."""
	need_read(name)
	return [
		frappe._dict(
			fieldname=c.fieldname,
			label=c.label or c.fieldname,
			fieldtype=c.fieldtype,
			options=c.options or None,
			ignore_user_permissions=c.ignore_user_permissions,
		)
		for c in frappe.get_cached_doc("Dataset", name).columns
	]


def only_writers():
	"""A Dataset's SQL reads any table of the site, so only a System Manager writes one, whatever
	door the write comes through (as `Report.validate` asks Script Manager of a Query Report)."""
	frappe.only_for("System Manager")


# how its SQL runs


def read_rows(query: str, limit: int, label: str | None = None) -> tuple[list[str], list[tuple]]:
	"""The column names and at most `limit` rows of a Dataset's SQL, read safely: only a SELECT, on a
	connection of its own (the caller's transaction is not touched, and only committed rows are
	read), in that connection's read-only transaction, for at most `TIMEOUT` seconds."""
	label = label or _("The Dataset")
	check_safe_sql_query(query or "")
	# one statement, stopped by the database at the limit; the newline ends a trailing comment
	sql = re.sub(r"[\s;]+$", "", query)
	if sql.count("/*") > sql.count("*/"):
		# SQLite reads an unclosed comment to the end: it would hide the limit below
		frappe.throw(
			_("{0}: its query has a comment that is not closed").format(label), title=_("Dataset query")
		)
	wrapped = f"select * from (\n{sql}\n) dataset_rows limit {int(limit)}"
	db = own_connection()
	try:
		with db.read_only(), db.execution_timeout(TIMEOUT):
			stop_sqlite_after(db, TIMEOUT)
			rows = db.sql(wrapped)
			names = [d[0] for d in db.get_description() or ()]
	except frappe.InReadOnlyMode:
		frappe.clear_last_message()
		frappe.throw(
			_("{0}: its query writes, and a Dataset only reads").format(label), title=_("Dataset query")
		)
	except frappe.ValidationError:
		raise
	except Exception as e:
		if isinstance(e, frappe.QueryTimeoutError) or db.is_statement_timeout(e) or stopped_sqlite(db, e):
			frappe.throw(
				_("{0} ran longer than {1} seconds: group or filter in its query").format(label, TIMEOUT),
				title=_("Dataset too slow"),
			)
		# the database's words quote the SQL: only for one who may read it; a reader is told who can help
		if "System Manager" in frappe.get_roles():
			frappe.throw(
				_("{0}: the database refused its query: {1}").format(label, e), title=_("Dataset query")
			)
		frappe.throw(
			_("{0} could not be read just now. A System Manager can see why.").format(label),
			title=_("Dataset query"),
		)
	finally:
		db.close()
	return names, list(rows)


def refuse_past_cap(rows: list, label: str):
	if len(rows) > MAX_ROWS:
		frappe.throw(
			_("{0} gives more than {1} rows: group or filter in its query").format(
				label, frappe.format(MAX_ROWS, "Int")
			),
			title=_("Too many rows"),
		)


def reads_in_request() -> list[dict]:
	"""The Datasets this request read, each with its rows and how long its query took."""
	return list(local_dict("analytics_dataset_reads").values())


def stop_sqlite_after(db, seconds: float):
	"""SQLite's `execution_timeout` only waits for a lock: stop a statement that runs past `seconds`
	from its progress handler. Set on the connection the read-only transaction opened."""
	if db.db_type != "sqlite":
		return
	deadline = time.monotonic() + seconds
	db._conn.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)


def stopped_sqlite(db, e: Exception) -> bool:
	return db.db_type == "sqlite" and "interrupted" in str(e)


def own_connection():
	"""A new connection to the site's database, as `frappe.connect` makes one."""
	from frappe.database import get_db

	conf = frappe.conf
	db = get_db(
		socket=conf.db_socket,
		host=conf.db_host,
		port=conf.db_port,
		user=conf.db_user or conf.db_name,
		password=conf.db_password,
		cur_db_name=conf.db_name,
	)
	if db.db_type == "sqlite":
		# read-only from its first transaction: a write request's (`is_write_request`) would wait for
		# the writer lock the request's own connection holds
		db.in_read_only_transaction = True
	db.connect()
	return db


def guess_columns(names: list[str], rows: list[tuple]) -> list[dict]:
	"""Columns for what a query gives, typed by its first values, for the writer to confirm: the
	drivers' type codes differ by database, a value's Python type does not."""
	out = []
	for i, name in enumerate(names):
		value = next((r[i] for r in rows if r[i] is not None), None)
		if isinstance(value, bool):
			fieldtype = "Check"
		elif isinstance(value, int):
			fieldtype = "Int"
		elif isinstance(value, float | Decimal):
			fieldtype = "Float"
		elif isinstance(value, datetime.datetime):
			fieldtype = "Datetime"
		elif isinstance(value, datetime.date):
			fieldtype = "Date"
		else:
			fieldtype = "Data"
		out.append({"fieldname": name, "label": frappe.unscrub(name), "fieldtype": fieldtype})
	return out


def preview(query: str) -> dict:
	"""What a query gives, for its writer before it is saved: its columns typed as a save would type
	them (a Data column whose first values are all names of one DocType says which), its first rows,
	how many it gives and how long it took, and the DocTypes it reads. Every guard a read has."""
	only_writers()
	label = _("The query")
	began = time.monotonic()
	names, rows = read_rows(query, MAX_ROWS + 1, label)
	seconds = round(time.monotonic() - began, 2)
	refuse_past_cap(rows, label)
	reads = doctypes_read(query)
	columns = guess_columns(names, rows)
	for i, c in enumerate(columns):
		if c["fieldtype"] == "Data":
			c["names_of"] = names_of(c["fieldname"], [r[i] for r in rows[:SAMPLE]], reads)
	return {
		"columns": columns,
		"rows": [list(r) for r in rows[:SAMPLE]],
		"total": len(rows),
		"seconds": seconds,
		"reads": reads,
	}


# a table a query names: `tabToDo`, "tabToDo", tabToDo
TABLE = re.compile(r"[`\"]tab([^`\"]{1,140})[`\"]|\btab([A-Za-z][A-Za-z0-9_]{0,139})\b")


def doctypes_read(query: str) -> list[str]:
	"""The DocTypes whose tables the query names, in the order it names them: whose User Permissions
	and rules its readers skip."""
	found = []
	for quoted, bare in TABLE.findall(query or ""):
		name = quoted or bare
		if name not in found and frappe.db.exists("DocType", name, cache=True):
			found.append(name)
	return found


def names_of(fieldname: str, values: list, reads: list[str]) -> str | None:
	"""The DocType whose names all of a column's first values are, of a few likely ones: what a
	field of that name links to on a DocType the query reads, a DocType named as the column, and
	User for values that look like users'. None when no one holds them all."""
	values = sorted({str(v) for v in values if v not in (None, "")})
	if not values:
		return None
	likely = []
	for doctype in reads:
		f = frappe.get_meta(doctype).get_field(fieldname)
		if f and f.fieldtype == "Link" and f.options:
			likely.append(f.options)
	base = re.sub(r"_(id|name)$", "", fieldname)
	likely.append(frappe.unscrub(base))
	if any("@" in v for v in values) or {"Administrator", "Guest"} & set(values):
		likely.append("User")
	for doctype in dict.fromkeys(likely):
		if not frappe.db.exists("DocType", doctype, cache=True):
			continue
		meta = frappe.get_meta(doctype)
		if meta.issingle or meta.istable or meta.is_virtual:
			continue
		if frappe.db.count(doctype, {"name": ["in", values]}) == len(values):
			return doctype
	return None


def check_columns(columns, names: list[str], label: str):
	"""Each declared column is one the query gives, named as a spec can name it, once."""
	seen = set()
	for c in columns:
		if not FIELDNAME.fullmatch(c.fieldname or ""):
			frappe.throw(
				_(
					"{0}: {1} is not a column name: use lower-case letters, digits and _, starting with a letter (in the query: {2})"
				).format(label, frappe.bold(c.fieldname), "<code>... as total_amount</code>"),
				title=_("Dataset column"),
			)
		if c.fieldname in seen:
			frappe.throw(_("{0}: {1} is declared twice").format(label, frappe.bold(c.fieldname)))
		seen.add(c.fieldname)
		if c.fieldname not in names:
			frappe.throw(
				_("{0}: its query gives no column {1}").format(label, frappe.bold(c.fieldname)),
				title=_("Dataset column"),
			)


# its rows as an earlier step's


def source(key: str, name: str) -> "DatasetSource":
	"""The Dataset `name` as the rows of the internal step `key`, for a user who may read it: read
	once per request and user."""
	need_read(name)
	cache = local_dict("analytics_dataset_sources")
	if (frappe.session.user, key, name) not in cache:
		cache[(frappe.session.user, key, name)] = DatasetSource(key, frappe.get_cached_doc("Dataset", name))
	return cache[(frappe.session.user, key, name)]


class DatasetSource(StepSource):
	"""A Dataset's rows in the shape of an earlier step's result: its declared columns, typed as
	declared, in DuckDB's `ds`. A column the query no longer gives is refused by name; one it gives
	that is not declared is not read. A Currency column says its currency as a DocField does: a code
	in `options`, or the column that holds each row's."""

	def __init__(self, key: str, doc):
		columns = doc.columns
		began = time.monotonic()
		names, rows = read_rows(doc.query, MAX_ROWS + 1, _("Dataset {0}").format(frappe.bold(doc.name)))
		refuse_past_cap(rows, _("Dataset {0}").format(frappe.bold(doc.name)))
		# what Explore's foot says: "read from its query now, in 0.21 s"
		local_dict("analytics_dataset_reads")[doc.name] = {
			"name": doc.name,
			"rows": len(rows),
			"seconds": round(time.monotonic() - began, 2),
		}
		check_columns(columns, names, _("Dataset {0}").format(frappe.bold(doc.name)))
		at = {n: i for i, n in enumerate(names)}
		self.dataset = doc.name
		self.declared = {c.fieldname: c for c in columns}
		result = {
			"columns": [self.result_column(c, rows, at) for c in columns],
			"rows": [[r[at[c.fieldname]] for c in columns] for r in rows],
			"skipped_filters": [],
		}
		super().__init__(key, None, result)
		self.label = doc.name

	@staticmethod
	def result_column(c, rows, at) -> dict:
		column = {
			"name": c.fieldname,
			"label": c.label or c.fieldname,
			"kind": "column",
			"fieldtype": c.fieldtype,
			"options": c.options or None,
			"ignore_user_permissions": c.ignore_user_permissions,
		}
		if c.fieldtype != "Currency":
			return column
		if CURRENCY_CODE.fullmatch(c.options or ""):
			return {**column, "currency": c.options}
		# each row says its own: the currencies of the rows that hold an amount
		own, holder = at[c.fieldname], at[c.options]
		currencies = {r[holder] for r in rows if r[own] not in (None, 0) and r[holder]}
		return {**column, "currency_field": c.options, "currencies": sorted(currencies)}

	def load(self, names, rows):
		import duckdb
		import pyarrow as pa

		from frappe.analytics.steps import arrow_type

		con = duckdb.connect(":memory:", config={"enable_external_access": False})
		arrays = []
		for i, name in enumerate(names):
			fieldtype = self.columns[name].fieldtype
			values = []
			for row in rows:
				try:
					values.append(convert(row[i], fieldtype))
				except (TypeError, ValueError):
					frappe.throw(
						_("Dataset {0}: column {1} is declared {2}, but its query gives {3}").format(
							frappe.bold(self.dataset), frappe.bold(name), _(fieldtype), repr(row[i])
						),
						title=_("Dataset column"),
					)
			arrays.append(pa.array(values, type=arrow_type(fieldtype)))
		table = pa.Table.from_arrays(arrays, names=names) if names else pa.table({})
		con.register("_result", table)
		con.execute("CREATE TABLE ds AS SELECT * FROM _result")
		con.unregister("_result")
		return con
