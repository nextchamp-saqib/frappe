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
- which of its rows a reader sees (`allowed_values`): each Link column keeps the rows whose value
  the reader's User Permissions on its DocType allow, as `frappe.get_list` limits a DocType's rows
  through its Link fields, unless the column ignores User Permissions. A System Manager sees every
  row.
- where it runs: the site's database, or another one a Data Source names (`source_connection`).
  Only a System Manager reads or writes a Data Source; its secret is read here alone, to connect,
  and its address must be global unless the site config's `data_source_allowed_hosts` lists it.
- when its rows are read (`refresh`): Live reads its query on every read; Stored reads a Parquet
  file a background job writes on a schedule, one per Dataset and definition (`stored_path`), in a
  folder no backup takes and no URL serves. The role gate and User Permissions apply at read, as
  for live rows. With no file for its definition yet, it reads live.
- a Query Dataset (`kind` Query, `query_read`): SQL in DuckDB's dialect over other Datasets, its
  `inputs`, each read whole as the system reads it, in a DuckDB of its own with no file access,
  under the same check, timeout and row cap as a SQL Dataset. It is always Stored, refreshed after
  its inputs (`dependents`); its rows are as of its oldest input's. Its own role list decides who
  reads it, as a SQL Dataset over the site's tables.
"""

import contextlib
import dataclasses
import datetime
import functools
import hashlib
import json
import math
import os
import re
import socket
import threading
import time
import typing
from decimal import Decimal
from urllib.parse import quote

import frappe
from frappe import _, _lt
from frappe.analytics import sources, steps
from frappe.analytics.spec import GRAINS, Related, is_currency_code
from frappe.analytics.steps import StepSource, convert
from frappe.analytics.terms import MAX_ROWS, local_dict, reading_only_columns
from frappe.analytics.user_permissions import MAX_LIMITED_BY, restricting_doctype
from frappe.core.doctype.user_permission.user_permission import get_user_permissions
from frappe.utils.safe_exec import BlockedRequest, check_safe_sql_query, validate_request_address

# how long one read of a Dataset's SQL may run; a chart runs it on every view
TIMEOUT = 15
# rows read on save, to learn and check the columns; also the rows a run shows its writer
SAMPLE = 100
# a column's name: what a spec can name and a step's rows keep as it is (`steps.column_name`)
FIELDNAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
FIELDTYPES = ("Data", "Int", "Float", "Currency", "Date", "Datetime", "Check", "Link", "Select")
CURRENCY_CODE = re.compile(r"[A-Z]{3}")
# how long a Data Source may take to answer a connect, so a host that is down fails fast
CONNECT_TIMEOUT = 5
# a File Dataset's file
FILE_SUFFIXES = (".parquet", ".csv")
# a Table Dataset's table: `table` or `schema.table`
TABLE_NAME = re.compile(r"[^.`\"\x00]{1,64}(\.[^.`\"\x00]{1,64})?")
# a Stored Dataset's rows: a refresh is a background job, so it reads more, for longer, than a view
STORED_MAX_ROWS = 1_000_000
REFRESH_TIMEOUT = 300


class ReadLimits(typing.NamedTuple):
	"""How long a query a Dataset's rows are read by may run, and how many rows it may give."""

	timeout: int
	rows: int


def read_limits() -> ReadLimits:
	"""The limits of the reads the engine sends now: a view's, or, inside `refresh_limits`, those
	of a Stored Dataset's save and refresh (R483)."""
	return getattr(frappe.local, "analytics_read_limits", None) or ReadLimits(TIMEOUT, MAX_ROWS)


@contextlib.contextmanager
def refresh_limits():
	"""Inside, the engine's reads run under a Stored Dataset's refresh limits: its steps over a far
	Dataset are queried there for up to `REFRESH_TIMEOUT` seconds and `STORED_MAX_ROWS` groups."""
	kept = getattr(frappe.local, "analytics_read_limits", None)
	frappe.local.analytics_read_limits = ReadLimits(REFRESH_TIMEOUT, STORED_MAX_ROWS)
	try:
		yield
	finally:
		frappe.local.analytics_read_limits = kept


REFRESH_EVERY = {
	"Hourly": datetime.timedelta(hours=1),
	"Daily": datetime.timedelta(days=1),
	"Weekly": datetime.timedelta(days=7),
}
# the scheduler's hourly tick is not on the minute: a refresh this close to due is due
DUE_SLACK = datetime.timedelta(minutes=10)
# a Query Dataset's input, by the name its query reads it by
ALIAS = re.compile(r"[a-z_][a-z0-9_]{0,63}")
# Query Datasets over Query Datasets: at most this many, one over another
MAX_QUERY_DEPTH = 3
# the time a Query Dataset's rows are of, kept in its file
AS_OF_KEY = b"frappe_analytics_as_of"


class SourceError(frappe.ValidationError):
	"""A Data Source that is off, cannot be reached, or refused its login. `reason` says why in plain
	words, `said` is the database's own words, if any, and `hint` what a System Manager can do."""

	hint = ""

	def __init__(self, reason: str = "", said: str | None = None, hint: str | None = None):
		self.reason, self.said = str(reason), said
		if hint is not None:
			self.hint = hint
		super().__init__(_("{0} (the database said: {1})").format(self.reason, said) if said else self.reason)


class DatasetTooSlow(frappe.ValidationError):
	"""A Dataset's query ran past `TIMEOUT`: it may be read in time later, or made lighter."""


class SourceUnreachable(SourceError):
	"""Nothing answered at its host and port, or its host was not found."""

	hint = _lt("Check the host and the port, and that this server may reach it through any firewall.")


class SourceLoginRefused(SourceError):
	hint = _lt("Check the user name and the password: the password may have changed on the database.")


class SourceAddressRefused(SourceError):
	"""Its host is at an address of a private network that the site's config does not list."""

	hint = _lt(
		"Only whoever runs this site's server can allow it: they add the host to {0} in the site's config."
	)


class SourceOff(SourceError):
	hint = _lt("Turn it on to read it again.")


# who reads one


def can_read(name: str, user: str | None = None) -> bool:
	"""Whether `user` (the session user) may read the Dataset's rows: a System Manager always, anyone
	else when one of their roles is on its list or it is shared with them (Share), as its Desk form
	reads it. Asked once per request and user."""
	user = user or frappe.session.user
	answers = local_dict("analytics_dataset_read")
	key = (user, name)
	if key not in answers:
		roles = frappe.get_roles(user)
		if "System Manager" in roles:
			answers[key] = bool(frappe.db.exists("Dataset", name, cache=True))
		elif live_spec(name):
			# read as the reader: whoever may read what its steps read (R1)
			answers[key] = not denied_by_steps(name)
		else:
			allowed = frappe.get_all(
				"Has Role", filters={"parenttype": "Dataset", "parent": name}, pluck="role"
			)
			answers[key] = bool(set(allowed) & set(roles)) or is_shared_with(name, user)
	return answers[key]


def is_shared_with(name: str, user: str) -> bool:
	"""Whether the Dataset is shared with `user`, or with everyone, for reading."""
	import frappe.share

	return bool(frappe.share.get_shared("Dataset", user, ["read"], filters=[["share_name", "=", name]]))


def need_read(name: str):
	"""Refuse a read the user may not make, in the words a DocType's refusal uses. A name that is no
	Dataset is not found, said only to one who could read it."""
	if not frappe.db.exists("Dataset", name, cache=True) and "System Manager" in frappe.get_roles():
		frappe.throw(_("Dataset {0} not found").format(frappe.bold(name)), frappe.DoesNotExistError)
	if not can_read(name):
		# a Dataset read as each reader is locked as its sources are: their names say why
		denied = denied_by_steps(name) if live_spec(name) else []
		frappe.throw(
			_("Insufficient Permission for {0}").format(
				frappe.bold(", ".join(denied) or _("Dataset {0}").format(name))
			),
			frappe.PermissionError,
		)


def live_spec(name: str) -> bool:
	"""Whether the Dataset `name` is defined in steps and read as each reader."""
	if not frappe.db.exists("Dataset", name, cache=True):
		return False
	return is_live_spec(frappe.get_cached_doc("Dataset", name))


def denied_by_steps(name: str) -> list[str]:
	"""What the session user lacks to read a Live Dataset's steps, as a chart's lock names it: the
	DocTypes, Datasets and Metrics they read. Asked once per request and user."""
	from frappe.analytics.api import _denied_sources

	answers = local_dict("analytics_dataset_steps_denied")
	key = (frappe.session.user, name)
	if key not in answers:
		answers[key] = []
		try:
			answers[key] = _denied_sources(parsed_spec(frappe.get_cached_doc("Dataset", name)))
		except frappe.ValidationError:
			# steps this version cannot read are refused when they run, not hidden here
			frappe.clear_last_message()
	return answers[key]


def readable() -> list[dict]:
	"""The Datasets the user may read, with their descriptions, by name."""
	rows = frappe.get_all("Dataset", fields=["name", "description"], order_by="name asc")
	return [r for r in rows if can_read(r.name)]


def declared(name: str) -> list[frappe._dict]:
	"""A Dataset's declared columns, for a user who may read it; a saved result's also say what
	each is of its steps (its period's grain, the Metric it holds)."""
	need_read(name)
	return [
		frappe._dict(
			fieldname=c.fieldname,
			label=c.label or c.fieldname,
			fieldtype=c.fieldtype,
			options=c.options or None,
			ignore_user_permissions=c.ignore_user_permissions,
			link_to=links_to_dataset(c),
			**{f: c.get(f) for f in ("grain", "metric", "level_date") if c.get(f)},
		)
		for c in frappe.get_cached_doc("Dataset", name).columns
	]


def column_of(name: str, fieldname: str | None):
	"""A declared column of the Dataset `name`, or None."""
	if not fieldname or not frappe.db.exists("Dataset", name, cache=True):
		return None
	return next((c for c in frappe.get_cached_doc("Dataset", name).columns if c.fieldname == fieldname), None)


def links_to_dataset(c) -> str | None:
	""" "Dataset" for a Link column that points at a Dataset, else None: an empty `link_to`, as on
	every column saved before it, is a DocType."""
	return "Dataset" if c.get("fieldtype") == "Link" and c.get("link_to") == "Dataset" else None


def no_key_words(name: str) -> str:
	return _("Dataset {0} has no key column: a Link cannot point at it").format(frappe.bold(name))


def two_rows_words(name: str, key) -> str:
	"""R221: a link needs one row per key, and says the first key that has two."""
	return _("{0} has two rows for {1}: a link needs one row per key").format(
		frappe.bold(name), frappe.bold(str(key))
	)


def link_source(name: str) -> "DatasetSource":
	"""The Dataset a Link column points at, as the rows a follow reads: for a user who may read it,
	with a key column, one row per key among the rows they read. Asked once per request."""
	target = source(f"dataset:{name}", name)
	if not target.key_column:
		frappe.throw(no_key_words(name), title=_("Link"))
	if not target.key_checked:
		two = target.repeated_key()
		if two is not None:
			frappe.throw(two_rows_words(name, two), title=_("Link"))
		target.key_checked = True
	return target


# a link between two sources is checked on a sample of this many distinct values, read from at most
# LINK_ROWS rows
LINK_SAMPLE, LINK_ROWS = 200, 20000


def keys_meet(doc, column) -> tuple[int, int]:
	"""How many of a sample of the distinct values of `column` of the Dataset `doc` (saved or not)
	are keys of the Dataset it links to, among its rows the user reads; and how many were sampled."""
	label = doc.name or doc.dataset_name
	names, rows = dataset_rows(doc, LINK_ROWS, label)
	if column.fieldname not in names:
		return 0, 0
	i = names.index(column.fieldname)
	values = list(dict.fromkeys(str(r[i]) for r in rows if r[i] not in (None, "")))[:LINK_SAMPLE]
	target = link_source(column.options)
	# asked of the target for the sample only: a far one's rows are not read here
	keys = target.keys_among(target.key_column, values)
	return sum(v in keys for v in values), len(values)


def tree_keys(name: str, value) -> list:
	"""The keys of `value` and of every row under it in the Dataset `name` read as a tree (its rows'
	`lft` and `rgt`, `terms.is_tree`), among the rows the user reads: under any of them, for a list."""
	other = link_source(name)
	values = [str(v) for v in (value if isinstance(value, list | tuple) else [value])]
	if not values:
		return []
	return other.keys_under(values)


def linking_columns(name: str) -> list[frappe._dict]:
	"""The columns of other Datasets that link to the Dataset `name` (`parent`, `fieldname`)."""
	rows = frappe.get_all(
		"Dataset Column",
		filters={
			"parenttype": "Dataset",
			"fieldtype": "Link",
			"link_to": "Dataset",
			"options": name,
			"parent": ("!=", name),
		},
		fields=["parent", "fieldname"],
		order_by="parent asc, idx asc",
	)
	return rows


def followed(names, paths) -> list[str]:
	"""The Datasets that `paths` reach from the Datasets `names` through their Links to Datasets,
	whoever asks: what a chart reads besides its own sources."""
	out = []
	for name in names:
		for path in paths:
			at = name
			for segment in path.split(".")[:-1]:
				c = column_of(at, segment)
				if not c or not links_to_dataset(c):
					break
				at = c.options
				out.append(at)
	return list(dict.fromkeys(out))


def column_words(columns) -> str:
	""" "Bills.account, Payments.account"."""
	return ", ".join(f"{c.parent}.{c.fieldname}" for c in columns)


def only_writers(doc=None):
	"""A Dataset's SQL reads any table of the site, so only a System Manager writes one, whatever
	door the write comes through (as `Report.validate` asks Script Manager of a Query Report). One
	defined in steps and read as each reader is a chart's steps with a name: whoever may save a Chart
	writes their own, as the DocType's permissions say."""
	if doc is not None and doc.get("spec") and "System Manager" not in frappe.get_roles():
		if doc.get("refresh") == "Stored":
			frappe.throw(stored_by_makers_words(), frappe.PermissionError, title=_("Stored rows"))
	if doc is not None and is_live_spec(doc):
		before = None if doc.is_new() else doc.get_doc_before_save()
		# a Dataset that held SQL, or stored rows, is changed by a writer only
		if before is None or is_live_spec(before):
			return
	frappe.only_for("System Manager")


# how its SQL runs


def may_write(doc) -> bool:
	"""Whether the session user may change the Dataset: a System Manager, or the owner of one read as
	each reader (`only_writers`)."""
	if "System Manager" in frappe.get_roles():
		return True
	return is_live_spec(doc) and bool(frappe.has_permission("Dataset", "write", doc))


def stored_by_makers_words() -> str:
	return _("Only a Dataset maker can store a result for others; this one is read as each reader")


def dataset_rows(
	doc, limit: int, label: str, timeout: int | None = None, system: bool = False
) -> tuple[list[str], list[tuple]]:
	"""The rows of a Dataset document, saved or not: its SQL, or its table's declared columns (all of
	them while none is declared), on its Data Source or the site's database; a Query Dataset's, over
	its inputs (`query_read`), or its steps' (`spec_rows`, as the reader unless `system`)."""
	if doc.kind == "Query" and doc.get("spec"):
		return spec_rows(doc, limit, label, system)
	if doc.kind == "Query":
		names, rows, _as_of = query_read(doc, limit, label, timeout)
		return names, rows
	if doc.kind == "File":
		return file_read(doc.file, limit, label, timeout)
	if doc.kind == "Table" and doc.get("source_doctype"):
		from frappe.analytics.frappe_sites import doctype_query

		query = doctype_query(doc, label)
	elif doc.kind == "Table":
		query = table_query(doc.data_source, doc.table, [c.fieldname for c in doc.columns], label)
	else:
		query = doc.query
	return read_rows(query, limit, label, doc.data_source, timeout)


def file_read(file_url: str | None, limit: int, label: str, timeout: int | None = None):
	"""A File Dataset's column names and at most `limit` rows: its private Parquet or CSV file, read
	by a DuckDB that may open that one file and then no file at all, stopped after `timeout`
	seconds."""
	import duckdb

	path = file_path(file_url, label)
	reader = "read_parquet" if path.lower().endswith(".parquet") else "read_csv"
	con = duckdb.connect(":memory:")
	try:
		# neither setting can be turned back
		con.execute(f"SET allowed_paths = [{sql_text(path)}]")
		con.execute("SET enable_external_access = false")
		names, rows = sources.DuckDBFile().read(
			con, f"select * from {reader}({sql_text(path)}) limit {int(limit)}", timeout or TIMEOUT
		)
		return file_column_names(names), rows
	except sources.ReadTooSlow:
		frappe.throw(
			_("{0} took longer than {1} seconds to read its file").format(label, timeout or TIMEOUT),
			DatasetTooSlow,
			title=_("Dataset too slow"),
		)
	except duckdb.Error:
		# DuckDB's words name the file's path on the server
		frappe.throw(
			_("{0}: {1} could not be read as a {2} file: upload another").format(
				label,
				frappe.bold(file_url.rsplit("/", 1)[-1]),
				"Parquet" if reader == "read_parquet" else "CSV",
			),
			title=_("Dataset file"),
		)
	finally:
		con.close()


def file_column_names(names: list[str]) -> list[str]:
	"""A file's column names as a spec can name them: `Customer Name` is `customer_name`, a name
	that starts with a digit gets `c_` before it, and a name met twice a number after it. A file has
	no SQL to rename one in."""
	out = []
	for name in names:
		plain = re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")[:60] or "column"
		if not plain[0].isalpha():
			plain = f"c_{plain}"
		taken, n = plain, 2
		while taken in out:
			taken, n = f"{plain}_{n}", n + 1
		out.append(taken)
	return out


def file_path(file_url: str | None, label: str) -> str:
	"""Where a File Dataset's file is on the server: a private Parquet or CSV File."""
	if not file_url:
		frappe.throw(_("{0}: upload a Parquet or CSV file").format(label), title=_("Dataset file"))
	if not file_url.lower().endswith(FILE_SUFFIXES):
		frappe.throw(
			_("{0}: {1} is not a Parquet or CSV file").format(
				label, frappe.bold(file_url.rsplit("/", 1)[-1])
			),
			title=_("Dataset file"),
		)
	try:
		return sources.private_file_path(file_url, SourceError)
	except SourceError as e:
		frappe.throw(_("{0}: {1}").format(label, e.reason), title=_("Dataset file"))


def table_query(source: str | None, table: str | None, columns: list[str], label: str) -> str:
	"""`select <columns> from <table>`, each name quoted for the database it runs on."""
	table = (table or "").strip()
	if not TABLE_NAME.fullmatch(table):
		frappe.throw(
			_("{0}: give one table name, such as {1} or {2}").format(
				label, "<code>orders</code>", "<code>sales.orders</code>"
			),
			title=_("Dataset table"),
		)
	quote = (sources.kind(source_type(source)) if source else sources.site()).quote
	names = ", ".join(quote(c) for c in columns) if columns else "*"
	return f"select {names} from {'.'.join(quote(p) for p in table.split('.'))}"


def read_rows(
	query: str, limit: int, label: str | None = None, source: str | None = None, timeout: int | None = None
) -> tuple[list[str], list[tuple]]:
	"""The column names and at most `limit` rows of a Dataset's SQL, read safely: only a SELECT, on a
	connection of its own (the caller's transaction is not touched, and only committed rows are
	read), in that connection's read-only transaction, for at most `timeout` seconds. With
	`source`, on that Data Source's database."""
	label = label or _("The Dataset")
	names, rows = run_read(limited_query(query, limit, label), label, source, timeout)
	return names, plain_rows(names, rows, label)


def far_read(source: str, sql: str, label: str, timeout: int | None = None) -> tuple[list[str], list]:
	"""A query the engine wrote for a Dataset's rows on its Data Source (`pushed`), run there as a
	Dataset's own query runs: read-only, within the request's deadline (`one_deadline`), or for at
	most `timeout` seconds under a Stored Dataset's refresh. Its values are written in it, so on
	MariaDB a backslash is read as itself, as Postgres reads one. The answer is kept for the
	source's "Keep results for" (`far_cache`); `frappe.local.analytics_far_read` says when it was
	read and whether it was kept from before."""
	from frappe.analytics import far_cache

	settings = source_settings(source)
	if not settings or not settings.enabled:
		# said as any read of it says it
		return run_read(sql, label, source, timeout, far=True)

	def run():
		left, said = far_time_left(label, timeout)
		return run_read(sql, label, source, left, far=True, said=said)

	names, rows, as_of, kept = far_cache.read(settings, sql, run)
	frappe.local.analytics_far_read = (as_of, kept)
	return names, rows


# how long all the far queries of one request may take together: a chart's, or a page's call
REQUEST_TIMEOUT = 30


def one_deadline(function):
	"""The far queries `function` sends, and those of what it calls, end by one deadline,
	`REQUEST_TIMEOUT` seconds after it begins (R474), not each its own 15 seconds; and one of them
	sent twice is sent once."""

	@functools.wraps(function)
	def wrapper(*args, **kwargs):
		if getattr(frappe.local, "analytics_deadline", None) is not None:
			return function(*args, **kwargs)
		frappe.local.analytics_deadline = time.monotonic() + REQUEST_TIMEOUT
		# a query sent twice in it is sent once (`far_cache`)
		frappe.local.analytics_far_results = {}
		try:
			return function(*args, **kwargs)
		finally:
			frappe.local.analytics_deadline = None
			frappe.local.analytics_far_results = None

	return wrapper


def far_time_left(label: str, timeout: int | None) -> tuple[int, int]:
	"""How long the next far query may run, and the limit a reader is told when it passes: what is
	left of the request's deadline, or a Stored Dataset's refresh limit inside one."""
	limits = getattr(frappe.local, "analytics_read_limits", None)
	deadline = getattr(frappe.local, "analytics_deadline", None)
	if limits is not None or deadline is None:
		timeout = timeout or read_limits().timeout
		return timeout, timeout
	left = deadline - time.monotonic()
	if left < 0.5:
		frappe.throw(too_slow_words(label, REQUEST_TIMEOUT), DatasetTooSlow, title=_("Dataset too slow"))
	return max(1, math.ceil(left)), REQUEST_TIMEOUT


def too_slow_words(label: str, seconds: int) -> str:
	return _("{0} ran longer than {1} seconds: group or filter in its query").format(label, seconds)


def run_read(
	sql: str, label: str, source: str | None, timeout: int | None, far: bool = False, said: int | None = None
):
	"""The column names and rows of one SELECT, on a connection of its own (the caller's transaction
	is not touched, and only committed rows are read), in that connection's read-only transaction,
	for at most `timeout` seconds (said as `said` when it passes). With `source`, on that Data
	Source's database."""
	timeout = timeout or TIMEOUT
	kind = sources.kind(source_type(source)) if source else sources.site()
	db = source_connection(source, label) if source else own_connection()
	try:
		if far:
			if db.db_type == "mariadb":
				db.sql("SET SESSION sql_mode = CONCAT(@@sql_mode, ',NO_BACKSLASH_ESCAPES')")
			else:
				db.sql("SET standard_conforming_strings = on")
			# Postgres undoes a SET with its transaction, and the read begins with a rollback
			db.commit()
		names, rows = kind.read(db, sql, timeout)
	except sources.ReadWrites:
		frappe.throw(
			_("{0}: its query writes, and a Dataset only reads").format(label), title=_("Dataset query")
		)
	except frappe.ValidationError:
		raise
	except Exception as e:
		if isinstance(e, sources.ReadTooSlow):
			frappe.throw(too_slow_words(label, said or timeout), DatasetTooSlow, title=_("Dataset too slow"))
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
		kind.close(db)
	return names, rows


def limited_query(query: str, limit: int, label: str) -> str:
	"""The query as one read of at most `limit` rows: checked (`check_read_query`), then inside
	`select * from (...)`, where only a select can stand. The newline ends a trailing comment."""
	check_read_query(query or "")
	sql = re.sub(r"[\s;]+$", "", query)
	if sql.count("/*") > sql.count("*/"):
		# SQLite reads an unclosed comment to the end: it would hide the limit below
		frappe.throw(
			_("{0}: its query has a comment that is not closed").format(label), title=_("Dataset query")
		)
	return f"select * from (\n{sql}\n) dataset_rows limit {int(limit)}"


def check_read_query(query: str):
	"""The framework's check of a Query Report's SQL, which lets a query start only with `select` or
	`explain`; here a query may also start with `with`, its common table expressions. It stays one
	read: `read_rows` runs it inside `select * from (...)`, where only a select can stand, in a
	read-only transaction."""
	if re.match(r"\s*with\b", query, re.IGNORECASE):
		query = f"select {query}"
	check_safe_sql_query(query)


def plain_rows(names: list[str], rows: list, label: str) -> list:
	"""The rows with each value a column type can hold: JSON, arrays, UUIDs, intervals and the like as
	text, a time with a zone in the site's time zone without it. A binary value refuses its column:
	the query casts it. A column's values share a type, so its first value decides."""
	turn = {}
	for i, name in enumerate(names):
		value = next((r[i] for r in rows if r[i] is not None), None)
		if isinstance(value, bytes | bytearray | memoryview):
			frappe.throw(
				_("{0}: column {1} holds binary values: cast it to text in the query").format(
					label, frappe.bold(name)
				),
				title=_("Dataset column"),
			)
		if isinstance(value, datetime.datetime) and value.tzinfo:
			turn[i] = in_site_time
		elif isinstance(value, int) and any(
			isinstance(r[i], int) and not -(2**63) <= r[i] < 2**63 for r in rows
		):
			# past a 64-bit integer (ClickHouse's UInt64, UInt128): as text, whole
			turn[i] = str
		elif isinstance(value, dict | list | tuple):
			turn[i] = as_json
		elif value is not None and not isinstance(
			value, str | int | float | Decimal | datetime.date | datetime.datetime
		):
			turn[i] = str
	if not turn:
		return rows
	return [tuple(turn[i](v) if i in turn and v is not None else v for i, v in enumerate(r)) for r in rows]


def in_site_time(value: datetime.datetime) -> datetime.datetime:
	from zoneinfo import ZoneInfo

	from frappe.utils import get_system_timezone

	return value.astimezone(ZoneInfo(get_system_timezone())).replace(tzinfo=None)


def as_json(value) -> str:
	return json.dumps(value, default=str, ensure_ascii=False)


def refuse_past_cap(rows: list, label: str, cap: int | None = None):
	cap = cap or MAX_ROWS
	if len(rows) > cap:
		frappe.throw(
			_("{0} gives more than {1} rows: group or filter in its query").format(
				label, frappe.format(cap, "Int")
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


# a Data Source's database


def source_type(name: str) -> str:
	"""The kind of the Data Source `name` (`sources.kinds`): MariaDB, Postgres, DuckDB, ClickHouse."""
	database_type = frappe.db.get_value("Data Source", name, "database_type", cache=True)
	if not database_type:
		frappe.throw(_("Data Source {0} not found").format(frappe.bold(name)), frappe.DoesNotExistError)
	return database_type


def source_connection(name: str, label: str):
	"""A new connection to the Data Source's database, for one read: checked against the address
	guard before and after it connects. A source that could not be reached is not tried again in
	the same request."""
	down = local_dict("analytics_sources_down")
	if name in down:
		say_source_failed(name, label, down[name])
	settings = source_settings(name)
	if not settings:
		frappe.throw(_("Data Source {0} not found").format(frappe.bold(name)), frappe.DoesNotExistError)
	if not settings.enabled:
		say_source_failed(name, label, SourceOff(_("it is turned off")))
	try:
		return connect(settings)
	except SourceError as e:
		down[name] = e
		say_source_failed(name, label, e)


def source_settings(name: str):
	"""A Data Source's settings, without its secret."""
	return frappe.db.get_value(
		"Data Source",
		name,
		[
			"name",
			"enabled",
			"database_type",
			"host",
			"port",
			"database_name",
			"schema",
			"username",
			"ssl_mode",
			"duckdb_file",
			"file_name",
			"modified",
			"keep_results",
		],
		as_dict=True,
	)


def connect(settings, password: str | None = None):
	"""An open connection to a Data Source, every setting its own: nothing is taken from the site's
	config. Its secret is read here, given to its kind's connector and dropped; `password`, one
	typed and not saved yet, is used in its place. Raises SourceError in words a System Manager can
	act on."""
	kind = sources.kind(settings.database_type)
	if missing := kind.missing():
		raise SourceError(missing)
	secret = None
	if kind.has_password:
		host = (settings.host or "").strip()
		secret = password or (kept_secret_for(settings, host) if settings.get("name") else None)
	return kind.connect(settings, secret)


def kept_secret_for(settings, host: str) -> str | None:
	"""The kept password of the Data Source `settings.name`, for the host and the kind of database
	it was kept for only: settings that point elsewhere, as a test of an unsaved change may, would
	send it to a server its System Manager names, who may never read it."""
	saved = source_settings(settings.name)
	if saved and (host, settings.database_type) != ((saved.host or "").strip(), saved.database_type):
		raise SourceError(
			_("its kept password is for {0}: type the password to connect to {1}").format(
				frappe.bold(saved.host), frappe.bold(host)
			)
		)
	return source_secret(settings.name)


def has_kept_secret(name: str) -> bool:
	from frappe.utils.password import Auth

	return bool(
		frappe.qb.from_(Auth)
		.select(Auth.name)
		.where((Auth.doctype == "Data Source") & (Auth.name == name) & (Auth.fieldname == "password"))
		.limit(1)
		.run()
	)


def source_secret(name: str) -> str | None:
	"""The Data Source's password, for its connect only."""
	from frappe.utils.password import get_decrypted_password

	try:
		return get_decrypted_password("Data Source", name, "password")
	except frappe.ValidationError:
		frappe.clear_last_message()
	if has_kept_secret(name):
		# a site restored without its encryption key
		raise SourceError(_("its password cannot be read on this site: a System Manager must enter it again"))
	return None


def allowed_hosts() -> set[str]:
	"""The hosts and addresses the site config lets a Data Source reach although not global."""
	listed = frappe.conf.get("data_source_allowed_hosts") or []
	if isinstance(listed, str):
		listed = [listed]
	return {str(h).strip().lower() for h in listed if str(h).strip()}


def resolve(host: str, port: int) -> list[str]:
	if not host:
		raise SourceUnreachable(_("it has no host"), hint=_("Give its host."))
	try:
		found = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
	except (socket.gaierror, UnicodeError):
		raise SourceUnreachable(_("its host {0} was not found").format(frappe.bold(host))) from None
	return list(dict.fromkeys(record[4][0] for record in found))


def check_address(host: str, address: str, allowed: set[str]):
	"""Refuse an address that is not global (loopback, private, link-local, reserved), as a Server
	Script's request is refused, unless the site config lists the host or the address."""
	if host.lower() in allowed or address.lower() in allowed:
		return
	try:
		validate_request_address(address)
	except BlockedRequest:
		where = (
			_("its host {0} is an address of a private network").format(frappe.bold(host))
			if host == address
			else _("its host {0} is at {1}, an address of a private network").format(
				frappe.bold(host), address
			)
		)
		raise SourceAddressRefused(
			_("{0}. The site's config allows one in {1}.").format(
				where, "<code>data_source_allowed_hosts</code>"
			),
			hint=str(SourceAddressRefused.hint).format("<code>data_source_allowed_hosts</code>"),
		) from None


def peer_address(db) -> str:
	"""The address the connection's socket reached."""
	fd = db._conn.fileno() if db.db_type == "mariadb" else db._conn.pgconn.socket
	with socket.socket(fileno=os.dup(fd)) as sock:
		return sock.getpeername()[0]


# what a failed connect says, by what the driver's words hold
CONNECT_FAILURES = (
	(
		# Postgres says "password authentication failed", ClickHouse "Authentication failed"
		("authentication failed", "access denied"),
		SourceLoginRefused,
		_lt("it refused the login of {user}"),
		None,
	),
	(
		("timeout expired", "timed out", "(110)", "handshake"),
		SourceUnreachable,
		_lt("{host} did not answer within {seconds} seconds"),
		None,
	),
	(
		("connection refused", "(111)", "can't connect", "could not connect"),
		SourceUnreachable,
		_lt("nothing answers at {host}, port {port}"),
		None,
	),
	(
		("does not exist", "unknown database"),
		SourceError,
		_lt("it has no database {database}"),
		_lt("Check the database's name."),
	),
	(
		("ssl", "tls"),
		SourceError,
		_lt("its SSL connection failed"),
		_lt("Check its SSL setting: the server may not offer an encrypted connection."),
	),
)


def failure_field(error: str | None) -> str | None:
	"""The setting a Data Source's last error points at ("password", "host", "database_name",
	"ssl_mode"), for its form to mark; None when it names none. Read from the reason's own words,
	as `connect_failed` wrote them."""
	if not error:
		return None
	for _marks, kind, reason, _hint in CONNECT_FAILURES:
		pattern = re.sub(r"\\\{\w+\\\}", ".+", re.escape(str(reason)))
		if not re.match(pattern, error):
			continue
		if kind is SourceLoginRefused:
			return "password"
		if kind is SourceUnreachable:
			return "host"
		return "database_name" if "{database}" in str(reason) else "ssl_mode"
	return None


def connect_failed(settings, host: str, port: int, e: Exception) -> SourceError:
	"""Why a connect failed, in plain words, with the database's own, as the error of its kind."""
	words = str(e)
	low = words.lower()
	values = {
		"user": frappe.bold(settings.username),
		"host": frappe.bold(host),
		"port": port,
		"seconds": CONNECT_TIMEOUT,
		"database": frappe.bold(settings.database_name),
	}
	for marks, kind, reason, hint in CONNECT_FAILURES:
		if any(m in low for m in marks):
			return kind(str(reason).format(**values), words, str(hint) if hint else None)
	return SourceUnreachable(_("it could not be reached"), words)


def dataset_label(name: str) -> str:
	"""A Dataset as its failures name it: for a System Manager, with a link to its page."""
	if "System Manager" not in frappe.get_roles():
		return _("Dataset {0}").format(frappe.bold(name))
	from urllib.parse import quote

	href = f"/desk/insights/datasets/{quote(name, safe='')}"
	return _("Dataset {0}").format(f'<a href="{href}">{frappe.utils.escape_html(name)}</a>')


def source_href(name: str) -> str:
	"""Where a Data Source's page is."""
	from urllib.parse import quote

	return f"/desk/insights/data-sources/{quote(name, safe='')}"


def say_source_failed(name: str, label: str, error: SourceError):
	"""A System Manager is told which Data Source failed, with a link to it, and why; anyone else,
	that a System Manager can see why: never its host, account or the database's words. Raised as
	the error's own kind, so a screen can say it in a few words and offer Retry."""
	kind = type(error) if isinstance(error, SourceError) else SourceError
	if "System Manager" in frappe.get_roles():
		link = f'<a href="{source_href(name)}">{frappe.utils.escape_html(name)}</a>'
		frappe.throw(
			_("{0}: Data Source {1} could not be read: {2}").format(label, link, error),
			kind,
			title=_("Data Source"),
		)
	frappe.throw(
		_("{0} could not be read just now. A System Manager can see why.").format(label),
		kind,
		title=_("Dataset query"),
	)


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


def carried_columns(doc, columns: list[dict]) -> list[dict]:
	"""A Query Dataset's guessed columns, each that its SQL selects unchanged from an input
	(`b.amount`, `b.amount as amount`) typed as the input declares it: a Link keeps its target, an
	amount its currency when the column that says it comes along too. Any other stays guessed."""
	aliases = {i.alias: i.dataset for i in doc.inputs or () if i.alias and i.dataset}
	if not aliases:
		return columns
	names = {c["fieldname"] for c in columns}
	select = re.split(r"\bfrom\b", doc.query or "", maxsplit=1, flags=re.IGNORECASE)[0]
	out = []
	for c in columns:
		name = re.escape(c["fieldname"])
		found = re.search(
			rf"(?<![\w.])(\w+)\.{name}\s*(?:as\s+{name}\s*)?(?=,|$)", select, flags=re.IGNORECASE
		)
		own = found and column_of(aliases.get(found.group(1), ""), c["fieldname"])
		if not own:
			out.append(c)
			continue
		carried = {**c, "fieldtype": own.fieldtype, "label": own.label or c["label"]}
		if own.fieldtype == "Link":
			carried |= {"options": own.options, "link_to": own.link_to}
		elif own.fieldtype == "Currency":
			if own.options and (own.options in names or is_currency_code(own.options)):
				carried["options"] = own.options
			else:
				carried["fieldtype"] = "Float"
		elif own.options:
			carried["options"] = own.options
		out.append(carried)
	return out


def preview(
	query: str,
	data_source: str | None = None,
	kind: str = "SQL",
	table: str | None = None,
	inputs: list | None = None,
	file: str | None = None,
) -> dict:
	"""What a query, a table or a file gives, for its writer before it is saved: its columns typed as a save
	would type them (a Data column whose first values are all names of one DocType says which), its
	first rows, how many it gives and how long it took, and the DocTypes it reads. Every guard a
	read has. A Query Dataset's query reads `inputs` (`[{dataset, alias}]`), up to the stored cap."""
	only_writers()
	label = {"Table": _("The table"), "File": _("The file")}.get(kind, _("The query"))
	if kind == "Table":
		query = table_query(data_source, table, [], label)
	began = time.monotonic()
	if kind == "Query":
		doc = frappe._dict(
			query=query,
			inputs=[frappe._dict(dataset=i.get("dataset"), alias=i.get("alias")) for i in inputs or ()],
		)
		check_inputs(doc)
		names, rows, _as_of = query_read(doc, STORED_MAX_ROWS + 1, label)
		refuse_past_cap(rows, label, STORED_MAX_ROWS)
	elif kind == "File":
		names, rows = file_read(file, STORED_MAX_ROWS + 1, label)
		refuse_past_cap(rows, label, STORED_MAX_ROWS)
	else:
		names, rows = read_rows(query, MAX_ROWS + 1, label, data_source)
		refuse_past_cap(rows, label)
	seconds = round(time.monotonic() - began, 2)
	# another database's tables are no DocType's, nor are a Query Dataset's inputs
	reads = [] if data_source or kind in ("Query", "File") else doctypes_read(query)
	columns = guess_columns(names, rows)
	if kind == "Query":
		columns = carried_columns(doc, columns)
	for i, c in enumerate(columns):
		if c["fieldtype"] == "Data" and not c.get("options"):
			c["names_of"] = names_of(c["fieldname"], [r[i] for r in rows[:SAMPLE]], reads)
	left_out = (
		[]
		if kind not in ("Table", "File")
		else [c["fieldname"] for c in columns if not nameable(c["fieldname"])]
	)
	# each row keeps the values of the columns kept, in their places
	kept = [i for i, c in enumerate(columns) if c["fieldname"] not in left_out]
	return {
		"columns": [columns[i] for i in kept],
		"left_out": left_out,
		"rows": [[r[i] for i in kept] for r in rows[:SAMPLE]],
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


def nameable(fieldname: str) -> bool:
	"""A column a spec can name. A table's other columns (`_user_tags`, `CustomerID`) are left out of
	a Table Dataset: a SQL Dataset can rename them."""
	return bool(FIELDNAME.fullmatch(fieldname or ""))


def check_columns(columns, names: list[str], label: str):
	"""Each declared column is one the query gives, named as a spec can name it, once."""
	seen = set()
	for c in columns:
		if not nameable(c.fieldname):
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


# a Query Dataset: SQL in DuckDB's dialect over other Datasets


def query_read(doc, limit: int, label: str, timeout: int | None = None):
	"""A Query Dataset's column names, at most `limit` rows, and the time they are of: its SQL, checked
	as a SQL Dataset's (`limited_query`), run in a DuckDB of its own with no file access that holds
	only its inputs, each as a table by its alias, stopped after `timeout` seconds. Its rows are as
	of its oldest input's."""
	import duckdb

	timeout = timeout or TIMEOUT
	aliases = [i.alias for i in doc.inputs]
	con = duckdb.connect(":memory:", config={"enable_external_access": False})
	times = []
	try:
		# a typo is DuckDB's syntax error, said where the person typed it, before the check that
		# would call any first word but SELECT a write
		con.extract_statements(doc.query or "")
		wrapped = limited_query(doc.query or "", limit, label)
		for i in doc.inputs:
			table, as_of = input_table(i.dataset, label)
			times.append(as_of)
			con.register("_input", table)
			con.execute(f"CREATE TABLE {steps.quoted(i.alias)} AS SELECT * FROM _input")
			con.unregister("_input")
		# DuckDB runs every statement of a string and answers the last: one closing the wrapper's
		# bracket would run past its cap (MariaDB runs one, so a SQL Dataset's check stops there)
		statements = con.extract_statements(wrapped)
		if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
			frappe.throw(_("{0}: its query must be one SELECT").format(label), title=_("Dataset query"))
		timer = threading.Timer(timeout, con.interrupt)
		timer.start()
		try:
			cursor = con.execute(wrapped)
			names = [d[0] for d in cursor.description or ()]
			rows = cursor.fetchall()
		finally:
			timer.cancel()
	except frappe.ValidationError:
		raise
	except duckdb.InterruptException:
		frappe.throw(
			_("{0} ran longer than {1} seconds: group or filter in its query").format(label, timeout),
			DatasetTooSlow,
			title=_("Dataset too slow"),
		)
	except duckdb.Error as e:
		said = str(e).split("\n", 1)[0]
		if missing := re.search(r"Table with name (.+?) does not exist", said):
			frappe.throw(
				_("{0}: its query reads {1}, which is none of its inputs: {2}").format(
					label, frappe.bold(missing.group(1)), ", ".join(aliases) or _("it has none")
				),
				title=_("Dataset query"),
			)
		if "System Manager" in frappe.get_roles():
			frappe.throw(
				_("{0}: DuckDB refused its query: {1}").format(label, said), title=_("Dataset query")
			)
		frappe.throw(
			_("{0} could not be read just now. A System Manager can see why.").format(label),
			title=_("Dataset query"),
		)
	finally:
		con.close()
	return names, plain_rows(names, rows, label), min(times, default=frappe.utils.now_datetime())


# a Query Dataset defined in steps (`spec`): a chart's steps, its rows the result of the last


def parsed_spec(doc):
	"""A Dataset's steps as a query, as a Chart of type Table holds one."""
	return parse_stored_spec(doc.spec)


def is_live_spec(doc) -> bool:
	"""A Dataset whose steps run as each reader, each time it is read: its lock is its sources'."""
	return bool(doc.get("spec")) and doc.get("refresh") != "Stored"


@contextlib.contextmanager
def as_system():
	"""The session user is Administrator inside: a Stored Dataset's steps read every row. The
	request's own session, form and caches come back after, as they were."""
	local = frappe.local
	kept = (local.session, local.form_dict, local.cache, local.role_permissions, local.user_perms)
	local.session = frappe._dict(local.session)
	try:
		frappe.set_user("Administrator")
		yield
	finally:
		local.session, local.form_dict, local.cache, local.role_permissions, local.user_perms = kept


def spec_step(doc, system: bool = False) -> StepSource:
	"""A Dataset's steps run as an earlier step is, through the engine: as the session user, or, for
	`system` (a Stored one, an input read for another), as Administrator."""
	from frappe.analytics.engine import run_step

	spec = parsed_spec(doc)
	steps_of = dict(spec.steps)
	name = doc.name or doc.dataset_name or "result"
	while name in steps_of:
		name += ":"
	steps_of[name] = dataclasses.replace(spec, steps={})
	if not system:
		return run_step(name, steps_of)
	limits = refresh_limits() if doc.get("refresh") == "Stored" else contextlib.nullcontext()
	with as_system(), limits:
		return run_step(name, steps_of)


def rename_in_steps(names: list[str], rename) -> None:
	"""Each Dataset `names` defined in steps reads a renamed Metric or Dataset by its new name:
	`rename` gives its spec renamed. A Stored one is refreshed for its new definition."""
	from frappe.analytics.spec import dump_stored

	for name in names:
		saved = frappe.db.get_value("Dataset", name, ["spec", "refresh"], as_dict=True)
		if not saved or not saved.spec:
			continue
		spec = rename(parse_stored_spec(saved.spec))
		frappe.db.set_value(
			"Dataset",
			name,
			"spec",
			frappe.as_json(dump_stored(spec, "Table"), indent=1),
			update_modified=False,
		)
		frappe.clear_document_cache("Dataset", name)
		if saved.refresh == "Stored":
			enqueue_refresh_after_commit(name)


def parse_stored_spec(value):
	from frappe.analytics.spec import parse_stored

	return parse_stored(value, "Table")


def spec_inputs(spec) -> list[str]:
	"""The Datasets a Dataset's steps read, through saved Metrics and Links too: its inputs, so it
	refreshes after them, never reads itself and stands no deeper than a Query Dataset may."""
	from frappe.analytics.api import spec_sources
	from frappe.analytics.engine import spec_datasets

	named = [name for kind, name, _parent in spec_sources(spec) if kind == "Dataset"]
	return list(dict.fromkeys([*sorted(spec_datasets(spec)), *named]))


def spec_key(spec) -> str | None:
	"""The column a Dataset's steps give one row for each value of, which may be its key: the one
	field they are grouped by, with no period (R221). None when they give a row for each of two."""
	from frappe.analytics.spec import FieldGroup

	if spec.interval or len(spec.group_by) != 1 or not isinstance(spec.group_by[0], FieldGroup):
		return None
	return steps.column_name(spec.group_by[0].key)


def grouped_words(spec) -> str:
	""" "Account and Month": what a Dataset's steps give one row for each of."""
	words = [frappe.unscrub(steps.column_name(g.key)) for g in spec.group_by]
	if spec.interval:
		words.append(_(frappe.unscrub(spec.interval)))
	return _(" and ").join(words) or _("nothing: it has one row")


def spec_rows(doc, limit: int, label: str, system: bool = False) -> tuple[list[str], list]:
	"""The column names and at most `limit` rows of a Dataset's steps, each column named as a step's
	result names it (`steps.column_names`)."""
	step = spec_step(doc, system or doc.get("refresh") == "Stored")
	try:
		rows = step.con.execute(f"SELECT * FROM ds LIMIT {int(limit)}").fetchall()
	finally:
		step.con.close()
	return list(step.names), [list(r) for r in rows]


def spec_columns(doc, only_columns: bool = False) -> list[dict]:
	"""A Dataset's columns as its steps give them, each with its meaning (`steps.step_columns`): a
	Link keeps its DocType or Dataset, an amount its currency, a Check reads Yes or No, a Metric's
	value names the Metric, a level by a period says which column is its period. With
	`only_columns`, no value is read (`terms.only_columns`, R526)."""
	with reading_only_columns() if only_columns else contextlib.nullcontext():
		step = spec_step(doc, doc.get("refresh") == "Stored")
	step.con.close()
	out = []
	for name, c in step.columns.items():
		own = step.result_columns[name]
		column = {"fieldname": name, "label": c.label or name, "fieldtype": c.fieldtype}
		if own.get("fieldtype") == "Check" or c.get("check"):
			column["fieldtype"] = "Check"
		if c.get("interval") in GRAINS and c.fieldtype == "Date":
			# a period keeps its grain: a month's rows read "Sep 2026", and a range takes whole months
			column["grain"] = c.interval
		if c.fieldtype == "Link":
			column |= {"options": c.options, "link_to": c.link_to or "DocType"}
		elif c.fieldtype == "Currency":
			said = c.get("currency") or c.get("currency_field")
			if said:
				column["options"] = said
			else:
				# amounts with no one currency said: a number
				column["fieldtype"] = "Float"
		if (
			own.get("kind") == "metric"
			and own.get("metric")
			and not own.get("show_as")
			and not own.get("offset")
		):
			column["metric"] = own["metric"]
			if c.get("level_date"):
				column["level_date"] = c.level_date
		out.append(column)
	return out


def input_table(name: str, label: str):
	"""An input's rows as the system reads them, whatever the reader: every row (no User Permission
	limits them), by its own path (its stored file, else its query), under its own cap; and the time
	they are of. An input whose last refresh failed is read from its last good file."""
	if not frappe.db.exists("Dataset", name):
		frappe.throw(_("{0}: its input {1} is no Dataset").format(label, frappe.bold(name)))
	source = DatasetSource(f"input:{name}", frappe.get_cached_doc("Dataset", name), system=True)
	try:
		return source.con.execute("SELECT * FROM ds").fetch_arrow_table(), source.as_of
	finally:
		source.con.close()


def query_inputs(name: str) -> list[str]:
	"""The Datasets a saved Query Dataset reads."""
	return frappe.get_all(
		"Dataset Input", filters={"parenttype": "Dataset", "parent": name}, pluck="dataset", order_by="idx"
	)


def dependents(name: str) -> list[str]:
	"""The Query Datasets that read the Dataset `name`."""
	rows = frappe.get_all(
		"Dataset Input", filters={"parenttype": "Dataset", "dataset": name}, pluck="parent", order_by="parent"
	)
	return list(dict.fromkeys(rows))


def check_inputs(doc):
	"""A Query Dataset names each input once by a SQL name, reads Datasets that exist, reads none
	that reads it back, and stands over at most `MAX_QUERY_DEPTH` Query Datasets, itself counted."""
	if not doc.inputs and not doc.get("spec"):
		frappe.throw(_("A Query Dataset reads other Datasets: name at least one"), title=_("Inputs"))
	seen = set()
	for i in doc.inputs:
		i.alias = (i.alias or "").strip()
		if not ALIAS.fullmatch(i.alias):
			frappe.throw(
				_(
					"{0} is not a name a query can read an input by: use lower case letters, digits and _"
				).format(frappe.bold(i.alias)),
				title=_("Inputs"),
			)
		if i.alias in seen:
			frappe.throw(_("Two inputs are named {0}").format(frappe.bold(i.alias)), title=_("Inputs"))
		seen.add(i.alias)
		if i.dataset in (doc.name, doc.dataset_name):
			frappe.throw(_("A Query Dataset cannot read itself"), title=_("Inputs"))
		if not frappe.db.exists("Dataset", i.dataset):
			frappe.throw(_("Dataset {0} not found").format(frappe.bold(i.dataset)), title=_("Inputs"))
	own = doc.name or doc.dataset_name

	def depth(name: str, trail: tuple) -> int:
		if name == own:
			frappe.throw(
				_("{0} reads itself through {1}: Query Datasets cannot read each other in a circle").format(
					frappe.bold(own), " → ".join(trail)
				),
				title=_("Inputs"),
			)
		if frappe.db.get_value("Dataset", name, "kind") != "Query":
			return 0
		return 1 + max((depth(n, (*trail, n)) for n in query_inputs(name)), default=0)

	deepest = 1 + max(depth(i.dataset, (own, i.dataset)) for i in doc.inputs)
	if deepest > MAX_QUERY_DEPTH:
		frappe.throw(
			_("{0} stands on {1} Query Datasets, one over another: at most {2}").format(
				frappe.bold(own), deepest, MAX_QUERY_DEPTH
			),
			title=_("Inputs"),
		)

	def above(name: str, trail: tuple) -> tuple[int, tuple]:
		# the Query Datasets that stand on this one, the longest chain of them up to its top
		chains = [above(d, (*trail, d)) for d in dependents(name) if d not in trail]
		return max(((n + 1, t) for n, t in chains), default=(0, trail))

	over, chain = above(own, (own,))
	if deepest + over > MAX_QUERY_DEPTH:
		# a lower one edited later deepens every chain that stands on it
		frappe.throw(
			_("{0} would stand on {1} Query Datasets, one over another: at most {2}").format(
				frappe.bold(chain[-1]), deepest + over, MAX_QUERY_DEPTH
			),
			title=_("Inputs"),
		)


def wider_readers(doc) -> list[dict]:
	"""R232: each role on a Query Dataset that cannot read one of its inputs. It is saved so: its
	readers see its rows, not the inputs'; the form says it."""
	roles = {r.role for r in doc.roles} - {"System Manager"}
	out = []
	for i in doc.inputs:
		if not frappe.db.exists("Dataset", i.dataset):
			continue
		allowed = set(
			frappe.get_all("Has Role", filters={"parenttype": "Dataset", "parent": i.dataset}, pluck="role")
		)
		if missing := sorted(roles - allowed):
			out.append({"dataset": i.dataset, "roles": missing})
	return out


# its rows as an earlier step's


def titles_of(name: str, keys) -> dict:
	"""The titles of the rows of Dataset `name` with these keys, by key as text: what a Link to it
	shows in place of a key where the Dataset has a `title_column` (P01 reads "Northwind"). Empty
	when it has none or the user may not read it: the key is shown, as before."""
	doc = frappe.get_cached_doc("Dataset", name) if frappe.db.exists("Dataset", name, cache=True) else None
	if not doc or not doc.get("title_column") or not doc.key_column or not keys or not can_read(name):
		return {}
	ds = source(f"dataset:{name}", name)
	rows = ds.key_values(doc.title_column, sorted({str(k) for k in keys}))
	return {k: str(t) for k, t in rows if t not in (None, "")}


def links_to_a_dataset(c: dict) -> bool:
	"""Whether a result column is a Link to a Dataset's rows: said so, or a path into one
	(`account.partner`), whose column names the Dataset alone."""
	if c.get("fieldtype") != "Link" or not c.get("options"):
		return False
	if c.get("link_to"):
		return c["link_to"] == "Dataset"
	return not frappe.db.exists("DocType", c["options"], cache=True) and bool(
		frappe.db.exists("Dataset", c["options"], cache=True)
	)


def titled_columns(columns: list[dict], rows: list) -> list[dict]:
	"""A result's columns, each group on a Link to a Dataset with a `title_column` given the
	`titles` of the keys its rows hold."""
	out = []
	for i, c in enumerate(columns):
		if c.get("kind") == "group" and links_to_a_dataset(c):
			if titles := titles_of(c["options"], {r[i] for r in rows if r[i] not in (None, "")}):
				c = {**c, "titles": titles}
		out.append(c)
	return out


def source(key: str, name: str) -> "DatasetSource":
	"""The Dataset `name` as the rows of the internal step `key`, for a user who may read it: read
	once per request and user."""
	need_read(name)
	from frappe.analytics.pushed import FarSource, pushes_down

	cache = local_dict("analytics_dataset_sources")
	if (frappe.session.user, key, name) not in cache:
		doc = frappe.get_cached_doc("Dataset", name)
		# a Table Dataset on a SQL source is queried there (`pushed`), its rows read here only if asked
		cache[(frappe.session.user, key, name)] = (FarSource if pushes_down(doc) else DatasetSource)(key, doc)
	return cache[(frappe.session.user, key, name)]


class DatasetSource(StepSource):
	"""A Dataset's rows in the shape of an earlier step's result: its declared columns, typed as
	declared, in DuckDB's `ds`, less the rows the user's User Permissions leave out
	(`allowed_values`). A column the query no longer gives is refused by name; one it gives that is
	not declared is not read. A Currency column says its currency as a DocField does: a code in
	`options`, the column that holds each row's, or a path to it through a Link to a Dataset. A
	Stored Dataset's rows come from its file for its definition when there is one, else live, and a
	refresh is asked for. Read for the `system` (a Query Dataset's input), every row is kept and the
	read is not the request's to say."""

	def __init__(self, key: str, doc, system: bool = False):
		columns = doc.columns
		began = time.monotonic()
		label = dataset_label(doc.name)
		self.dataset = doc.name
		self.declared = {c.fieldname: c for c in columns}
		self.key_column = doc.get("key_column") or None
		self.key_checked = False
		self.stored = stored_file(doc)
		as_of = None
		if not self.stored:
			# a file's rows are on disk already: it reads as a Stored Dataset's file does
			cap = STORED_MAX_ROWS if doc.kind == "File" else MAX_ROWS
			if doc.kind == "Query" and not doc.get("spec"):
				names, rows, as_of = query_read(doc, MAX_ROWS + 1, label)
			else:
				names, rows = dataset_rows(doc, cap + 1, label, system=system)
			if doc.kind == "File":
				as_of = file_time(file_path(doc.file, label))
			refuse_past_cap(rows, label, cap)
			check_columns(columns, names, label)
			self.typed = typed_table(doc, names, rows)
		# a Query Dataset's rows are as of its oldest input's
		as_of = self.as_of = as_of or (
			stored_as_of(self.stored) if self.stored else frappe.utils.now_datetime()
		)
		result = {
			"columns": [result_column(c) for c in columns],
			"rows": [],
			"skipped_filters": [],
		}
		super().__init__(key, None, result)
		self.label = doc.name
		del self.result["rows"]
		if doc.refresh == "Stored" and not self.stored and not doc.last_error:
			try:
				enqueue_refresh(doc.name)
			except Exception:
				# the rows are read live meanwhile: a read never fails for want of a refresh
				frappe.logger().exception(f"Dataset {doc.name}: could not ask for a refresh")
		allowed = {} if system else allowed_values(columns)
		for fieldname, names in allowed.items():
			keep_allowed(self.con, fieldname, names)
		# a filter on a record left out is said, not answered with no rows (`say_not_permitted_on`)
		for c in columns:
			if c.fieldtype == "Link":
				self.columns[c.fieldname]["allowed"] = allowed.get(c.fieldname)
		self.say_currencies()
		# what Explore's foot says: "read from its query now, in 0.21 s", or "rows as of 9:00"
		read = {
			"name": doc.name,
			"rows": self.con.execute("SELECT count(*) FROM ds").fetchone()[0],
			"seconds": round(time.monotonic() - began, 2),
			"table": doc.kind == "Table",
			"file": doc.kind == "File",
			"stored": bool(self.stored),
			"as_of": as_of,
		}
		if doc.refresh == "Stored":
			read["refresh_every"] = doc.refresh_every
			if doc.last_error and "System Manager" in frappe.get_roles():
				read["refresh_failed"] = doc.last_error
		if not system:
			local_dict("analytics_dataset_reads")[doc.name] = read

	def say_currencies(self):
		"""Each amount column whose rows say their own currency lists the currencies of the rows the
		user sees that hold an amount."""
		for name, c in self.result_columns.items():
			if not (holder := c.get("currency_field")):
				continue
			# a path through a Link (`company.default_currency`) is read from the linked Dataset
			own, of = (
				steps.quoted(name),
				steps.quoted(self.linked_column(holder) if "." in holder else holder),
			)
			found = self.con.execute(
				f"SELECT DISTINCT {of} FROM ds WHERE {own} IS NOT NULL AND {own} <> 0 AND {of} IS NOT NULL"
			).fetchall()
			c["currencies"] = self.columns[name]["currencies"] = sorted(r[0] for r in found if r[0])

	def load(self, names, rows):
		import duckdb

		if self.stored:
			con = duckdb.connect(":memory:")
			# this one file, and then no file at all: neither setting can be turned back
			con.execute(f"SET allowed_paths = [{sql_text(self.stored)}]")
			con.execute("SET enable_external_access = false")
			con.execute(f"CREATE TABLE ds AS SELECT * FROM read_parquet({sql_text(self.stored)})")
			return con
		con = duckdb.connect(":memory:", config={"enable_external_access": False})
		con.register("_result", self.typed)
		con.execute("CREATE TABLE ds AS SELECT * FROM _result")
		con.unregister("_result")
		del self.typed
		return con


def result_column(c) -> dict:
	"""A Dataset's declared column as a step's result column."""
	column = {
		"name": c.fieldname,
		"label": c.label or c.fieldname,
		"kind": "column",
		"fieldtype": c.fieldtype,
		"options": c.options or None,
		"ignore_user_permissions": c.ignore_user_permissions,
	}
	if links_to_dataset(c):
		column["link_to"] = "Dataset"
	if c.get("grain"):
		# a period of a step's result, saved: still a time axis of its grain (`steps.step_columns`)
		column["interval"] = c.grain
	if c.get("level_date") and (grain := level_grain(c.get("metric"))):
		# a level stated for each period of its grain stays one: summed by a longer period, it
		# reads that period's last (`steps.level_kept`)
		column |= {"over_time": "snapshot", "grain": grain, "level_date": c.level_date}
	if c.fieldtype != "Currency":
		return column
	if CURRENCY_CODE.fullmatch(c.options or ""):
		return {**column, "currency": c.options}
	# each row says its own (`say_currencies`)
	return {**column, "currency_field": c.options}


# where a Data Source's DuckDB file and a File Dataset's file are uploaded: one never saved is
# removed after a day (`remove_unsaved_uploads`), and no other upload is touched
UPLOADS_FOLDER = "Home/Analytics Uploads"


def uploads_folder() -> str:
	"""The folder analytics uploads go to, made the first time it is asked for."""
	if not frappe.db.exists("File", UPLOADS_FOLDER):
		frappe.get_doc(
			{"doctype": "File", "is_folder": 1, "file_name": "Analytics Uploads", "folder": "Home"}
		).insert(ignore_permissions=True, ignore_if_duplicate=True)
	return UPLOADS_FOLDER


def remove_unsaved_uploads():
	"""Daily: an upload to the analytics folder that no saved Data Source or Dataset took within a
	day is deleted (R373). One a saved document names is kept, attached to it or not."""
	named = {
		*frappe.get_all("Data Source", {"duckdb_file": ("is", "set")}, pluck="duckdb_file"),
		*frappe.get_all("Dataset", {"file": ("is", "set")}, pluck="file"),
	}
	for f in frappe.get_all(
		"File",
		{
			"folder": UPLOADS_FOLDER,
			"is_folder": 0,
			"attached_to_doctype": ("is", "not set"),
			"creation": ("<", frappe.utils.add_days(frappe.utils.now_datetime(), -1)),
		},
		["name", "file_url"],
	):
		if f.file_url not in named:
			frappe.delete_doc("File", f.name, ignore_permissions=True)


def column_grain(dataset: str, fieldname: str | None) -> str | None:
	"""The grain of a Dataset's date column saved from a step's period ("month"), else None."""
	if not dataset or not fieldname or not frappe.db.exists("Dataset", dataset, cache=True):
		return None
	for c in frappe.get_cached_doc("Dataset", dataset).columns:
		if c.fieldname == fieldname:
			return c.get("grain") or None
	return None


def level_grain(metric: str | None) -> str | None:
	"""The grain of a saved Metric read as a level (`over_time: snapshot`), as it is saved now; None
	for any other. Read once per request."""
	if not metric:
		return None
	answers = local_dict("analytics_level_grains")
	if metric not in answers:
		saved = frappe.db.get_value("Metric", metric, "spec")
		try:
			value = json.loads(saved) if saved else {}
		except ValueError:
			value = {}
		answers[metric] = value.get("grain") if value.get("over_time") == "snapshot" else None
	return answers[metric]


def typed_table(doc, names: list[str], rows: list):
	"""A Dataset's rows as the Arrow table its `ds` is made of: its declared columns, in order, each
	typed as a step's column of its type. A live read loads it, a refresh writes it."""
	import pyarrow as pa

	from frappe.analytics.steps import arrow_type

	at = {n: i for i, n in enumerate(names)}
	declared = steps.step_columns([result_column(c) for c in doc.columns])
	arrays = []
	for c, step_column in zip(doc.columns, declared, strict=True):
		i, fieldtype = at[c.fieldname], step_column["fieldtype"]
		values = []
		for row in rows:
			try:
				values.append(convert(row[i], fieldtype))
			except (TypeError, ValueError):
				frappe.throw(
					_("Dataset {0}: column {1} is declared {2}, but its query gives {3}").format(
						frappe.bold(doc.name), frappe.bold(c.fieldname), _(fieldtype), repr(row[i])
					),
					title=_("Dataset column"),
				)
		arrays.append(pa.array(values, type=arrow_type(fieldtype)))
	if not arrays:
		return pa.table({})
	return pa.Table.from_arrays(arrays, names=[c["column_name"] for c in declared])


def sql_text(value: str) -> str:
	"""A DuckDB string literal."""
	return "'" + value.replace("'", "''") + "'"


# a Dataset's amounts in one currency (`mvp/central-site-design.md` part 5)

# a DocType's rows summed per day before they convert (`engine.doctype_sums`): how many of a
# group's rows hold an amount
HELD = "_held"

# the columns a Dataset of rates has, as ERPNext's Currency Exchange names them
RATE_COLUMNS = ("from_currency", "to_currency", "date", "exchange_rate")


def missing_rate_columns(have) -> list[str]:
	"""The rates' columns that the columns `have` lack. The date may be `period`, as a Dataset made
	from a query grouped by a period names it, each rate taken from the period's first day (R480)."""
	return [c for c in RATE_COLUMNS if c not in have and not (c == "date" and "period" in have)]


def converted(key: str, step) -> StepSource:
	"""The rows of the Dataset `step.dataset` the user reads, in one currency (`converted_rows`).
	Read once per request and user."""
	cache = local_dict("analytics_converted_sources")
	at = (frappe.session.user, key, step)
	if at not in cache:
		cache[at] = converted_rows(key, source(f"dataset:{step.dataset}", step.dataset), step)
	return cache[at]


def converted_rows(key: str, plain: StepSource, step) -> StepSource:
	"""`plain`, a Dataset's or a DocType's rows, with its amount column `step.field` in the currency
	`step.convert.to`: each row at the latest rate from its currency on or before its
	`step.date_field`, else 1 over the latest rate the other way; a row already in it at 1. When a
	row that holds an amount has no rate, or the user may not read the rates, no row is converted:
	the rows as they are, one figure per currency (R1), and why, kept for the result to say
	(`not_converted`)."""
	if not can_read_rates(step.convert):
		why, out = _("You cannot read the rates in {0}").format(frappe.bold(_(step.convert.rates))), None
	elif getattr(plain, "pushed", False) and (far := plain.converted(key, step)):
		# rows on a far database convert there, the rates sent with the query (R478)
		why, out = far
	else:
		why, table = convert_rows(plain, step)
		out = None if why else in_one_currency(key, plain, step, table)
	if why:
		local_dict("analytics_not_converted")[key] = why
		return plain
	# a read of these rows over other days that did not convert, earlier in the request, is not this
	# one's (ticket 221)
	local_dict("analytics_not_converted").pop(key, None)
	return out


def can_read_rates(convert) -> bool:
	"""Whether the user reads the rates a value converts with: the Dataset's roles, or the DocType's
	read."""
	if convert.rates_kind == "DocType":
		from frappe.analytics.links import can_read as can_read_doctype

		return frappe.db.exists("DocType", convert.rates, cache=True) and can_read_doctype(convert.rates)
	return can_read(convert.rates)


def rate_rows(convert):
	"""The rates a value converts with, as an Arrow table of from (f), to (t), day (d), rate and
	the order they were read in (n), read as the user. From a DocType, as Currency Exchange keeps
	them: a rate for buying only is left out."""
	if convert.rates_kind == "DocType":
		import pyarrow as pa

		meta = frappe.get_meta(convert.rates)
		filters = [["exchange_rate", "!=", 0]]
		rows = frappe.get_list(
			convert.rates,
			fields=[*RATE_COLUMNS, *(["for_buying", "for_selling"] if meta.has_field("for_selling") else [])],
			filters=filters,
			order_by="creation asc",
			limit_page_length=0,
		)
		rows = [r for r in rows if not (r.get("for_buying") and not r.get("for_selling"))]
		rows = [r for r in rows if r.from_currency and r.to_currency and r.date]
		return pa.table(
			{
				"f": pa.array([r.from_currency for r in rows], pa.string()),
				"t": pa.array([r.to_currency for r in rows], pa.string()),
				"d": pa.array([frappe.utils.getdate(r.date) for r in rows], pa.date32()),
				"rate": pa.array([float(r.exchange_rate) for r in rows], pa.float64()),
				"n": pa.array(list(range(1, len(rows) + 1)), pa.int64()),
			}
		)
	rates = source(f"dataset:{convert.rates}", convert.rates)
	if missing := missing_rate_columns(rates.columns):
		frappe.throw(
			_("Dataset {0} holds no rates: it needs the columns {1}; it lacks {2}").format(
				frappe.bold(convert.rates), ", ".join(RATE_COLUMNS), ", ".join(missing)
			)
		)
	day = steps.quoted("date" if "date" in rates.columns else "period")
	# R241: two rates of one pair on one day, the last row read
	return rates.con.execute(
		f"SELECT from_currency AS f, to_currency AS t, CAST({day} AS DATE) AS d,"
		" CAST(exchange_rate AS DOUBLE) AS rate, row_number() OVER () AS n FROM ds"
		f" WHERE from_currency IS NOT NULL AND to_currency IS NOT NULL AND {day} IS NOT NULL"
		" AND exchange_rate IS NOT NULL AND exchange_rate <> 0"
	).fetch_arrow_table()


def check_convert(dataset: str, field: str, date_field: str, convert, label: str):
	"""What a save can check of a value in one currency without reading rows: its field is an amount
	of the Dataset, its date a date column, and its rates a Dataset with the rates' columns."""
	columns = {c.fieldname: c for c in declared(dataset)}
	if (columns.get(field) is None or columns[field].fieldtype != "Currency") and not amount_parts(
		columns, saved_columns(dataset), field, label
	):
		frappe.throw(
			_("{0}: {1} is not an amount in a currency, so it is not read in one currency").format(
				frappe.bold(label), frappe.bold(field)
			)
		)
	if columns.get(date_field) is None or columns[date_field].fieldtype not in ("Date", "Datetime"):
		frappe.throw(
			_("{0}: each row converts at the rate on its own date: {1} is not a date column of {2}").format(
				frappe.bold(label), frappe.bold(date_field), frappe.bold(dataset)
			)
		)
	check_rates(convert, label)


def check_convert_fields(label: str, field: str, fieldtype: str, date_field: str, date_type: str | None):
	"""A DocType's value in one currency: its field is an amount, its date a date."""
	if fieldtype != "Currency":
		frappe.throw(
			_("{0}: {1} is not an amount in a currency, so it is not read in one currency").format(
				frappe.bold(label), frappe.bold(field)
			)
		)
	if date_type not in ("Date", "Datetime"):
		frappe.throw(
			_("{0}: each row converts at the rate on its own date: {1} is not a date").format(
				frappe.bold(label), frappe.bold(date_field or "")
			)
		)


def currency_said(column) -> str | None:
	"""Where an amount column says its currency: the column each row names it in, or a code."""
	if (column or {}).get("fieldtype") != "Currency":
		return None
	return column.get("currency_field") or column.get("currency") or column.get("options") or None


def amount_parts(columns: dict, derived: dict, field: str, label: str) -> list[str] | None:
	"""The amounts a saved arithmetic column `field` adds or subtracts, when they all say their
	currency in one column or code: each converted at its row's rate, the column's value is in the
	currency they are converted to, as theirs is (ticket 220, C1). None when `field` is no such
	column, or names no amount. Refused, naming them, when two of its amounts say their currency in
	different columns: no one rate converts that row."""
	from frappe.analytics.spec import Arithmetic

	c = derived.get(field)
	if not isinstance(c, Arithmetic):
		return None
	parts, said = [], {}
	for name in c.names():
		if name in derived:
			inner = amount_parts(columns, derived, name, label)
			# a column that names its currency is in it, whatever its amounts say (R479)
			code = named_currency(derived, name)
			for part in inner or ():
				said.setdefault(code or currency_said(columns.get(part)), part)
			parts += inner or ()
		elif where := currency_said(columns.get(name)):
			said.setdefault(where, name)
			parts.append(name)
	if len(said) > 1 and not named_currency(derived, field):
		(a, x), (b, y) = list(said.items())[:2]
		frappe.throw(
			_(
				"{0}: {1} is an amount only when its amounts say their currency in one column: {2} says it in {3}, {4} in {5}"
			).format(
				frappe.bold(label),
				frappe.bold(field),
				frappe.bold(x),
				frappe.bold(a),
				frappe.bold(y),
				frappe.bold(b),
			),
			title=_("Column"),
		)
	return list(dict.fromkeys(parts)) or None


def named_currency(derived: dict, field: str) -> str | None:
	"""The currency code a saved arithmetic column names: its value is an amount in that currency,
	whatever currency the amounts it reads are in, as the formula makes it (an amount times a rate
	column, naming USD, is in USD) (R479)."""
	from frappe.analytics.spec import Arithmetic

	c = derived.get(field)
	if isinstance(c, Arithmetic) and c.currency and is_currency_code(c.currency):
		return c.currency
	return None


def check_rates(convert, label: str):
	"""The rates a value converts with exist and have the rates' fields: a Dataset's columns, or a
	DocType's fields."""
	if convert.rates_kind == "DocType":
		if not frappe.db.exists("DocType", convert.rates, cache=True):
			frappe.throw(
				_("{0}: this site has no DocType of rates {1}: name a Dataset of rates").format(
					frappe.bold(label), frappe.bold(convert.rates)
				)
			)
		meta = frappe.get_meta(convert.rates)
		have = {c for c in RATE_COLUMNS if meta.has_field(c)}
	else:
		if not frappe.db.exists("Dataset", convert.rates):
			frappe.throw(
				_("{0}: this site has no Dataset of rates {1}: name one").format(
					frappe.bold(label), frappe.bold(convert.rates)
				)
			)
		have = {c.fieldname for c in frappe.get_cached_doc("Dataset", convert.rates).columns}
	if missing := missing_rate_columns(have):
		frappe.throw(
			_("{0} {1} holds no rates: it needs the columns {2}; it lacks {3}").format(
				_(convert.rates_kind), frappe.bold(convert.rates), ", ".join(RATE_COLUMNS), ", ".join(missing)
			)
		)


def not_converted(key: str) -> str | None:
	"""Why the rows of the step `key` were not converted in this request (`converted`)."""
	return local_dict("analytics_not_converted").get(key)


def saved_columns(dataset: str, source_type: str = "Dataset") -> dict:
	"""The saved columns of a Dataset (or a DocType), as a spec's `derived` holds them."""
	from frappe.analytics.columns import of_source

	return {name: c for name, (_doc, c) in of_source(source_type, dataset).items()}


def path_saved_columns(dataset: str) -> dict:
	"""The saved columns of `dataset` that a path from another Dataset reads as its columns (R481,
	`steps.saved_column`): all but a summary of related rows. One rule for the engine, a Chart's
	save (`engine.dataset_has`) and the fields the pickers and "Open by" list (`describe_dataset`)."""
	return {k: v for k, v in saved_columns(dataset).items() if not isinstance(v, Related)}


def saved_of(plain, step) -> dict:
	"""The saved columns of the rows `plain` holds: its Dataset's, or the DocType's a step reads."""
	if dataset := getattr(plain, "dataset", None):
		return saved_columns(dataset)
	if doctype := getattr(step, "doctype", None):
		return saved_columns(doctype, "DocType")
	return {}


class ToConvert(typing.NamedTuple):
	"""What a value in one currency converts on rows (`to_convert`): the name the words give them,
	the amount columns, and where each row's currency is: a column of the rows, or a code."""

	name: str
	amounts: list[str]
	currency_field: str | None
	currency: str | None


def to_convert(plain: "StepSource", step) -> ToConvert | str:
	"""The amounts of `plain` that `step.field` converts, or why none can be: the user cannot read
	their currency. Refuses a field that is no amount and a date that is no date."""
	field, to = step.field, step.convert.to
	# what the words name: the Dataset, or the DocType whose rows these are
	name = getattr(plain, "dataset", None) or plain.label
	column = plain.result_columns.get(field)
	amounts = [field]
	saved = saved_of(plain, step)
	named = None if column else named_currency(saved, field)
	if not column or column.get("fieldtype") != "Currency":
		parts = amount_parts(plain.result_columns, saved, field, name)
		if not parts:
			frappe.throw(
				_("{0} of {1} is not an amount in a currency: it is not converted").format(
					frappe.bold(field), frappe.bold(name)
				)
			)
		amounts, field = parts, parts[0]
		column = plain.result_columns[field]
	date = plain.columns.get(step.date_field)
	if not date or date.fieldtype not in ("Date", "Datetime"):
		frappe.throw(
			_("Each row of {0} converts at the rate on its own date: {1} is not a date column of it").format(
				frappe.bold(name), frappe.bold(step.date_field)
			)
		)
	if named:
		# its formula makes each row's amounts that currency: each converts from it (R479)
		return ToConvert(name, amounts, None, named)
	if not column.get("currency_field") and not column.get("currency"):
		return _("You cannot read the currency of {0}, so it has no rate to {1}").format(
			frappe.bold(column.get("label") or field), to
		)
	said = plain.columns[field]
	return ToConvert(name, amounts, said.get("currency_field"), said.get("currency"))


def convert_rows(plain: "DatasetSource", step) -> tuple[str | None, object]:
	"""The rows of `plain` with `step.field` converted (an Arrow table), or why not: the first row
	with an amount and no rate, by date."""
	to, rates_name = step.convert.to, step.convert.rates
	plan = to_convert(plain, step)
	if isinstance(plan, str):
		return plan, None
	name, amounts = plan.name, plan.amounts
	rates = rate_rows(step.convert)
	quoted = [steps.quoted(a) for a in amounts]
	# the column each row's currency is in, as the rows name it
	of = steps.quoted(plan.currency_field) if plan.currency_field else sql_text(plan.currency)
	code = sql_text(to)
	con = plain.con
	con.register("_rates", rates)
	try:
		con.execute(
			f"""CREATE TEMP TABLE _converted AS
			WITH r AS (SELECT f, t, d, arg_max(rate, n) AS rate FROM _rates GROUP BY f, t, d),
			src AS (SELECT ds.*, {of} AS _cur, CAST({steps.quoted(step.date_field)} AS DATE) AS _day,
				row_number() OVER () AS _n FROM ds)
			SELECT src.*, CASE WHEN src._cur = {code} THEN 1.0 ELSE coalesce(direct.rate, 1 / back.rate) END AS _rate
			FROM src
			ASOF LEFT JOIN (SELECT * FROM r WHERE t = {code}) direct
				ON direct.f = src._cur AND src._day >= direct.d
			ASOF LEFT JOIN (SELECT * FROM r WHERE f = {code}) back
				ON back.t = src._cur AND src._day >= back.d"""
		)
		# only a row the value reads undoes it: one of another year with no rate is never summed
		first, last = step.within or (None, None)
		read = "".join(f" AND _day {op} CAST(? AS DATE)" for op, day in ((">=", first), ("<=", last)) if day)
		# a row that holds an amount, or a day's sum of rows that held one
		holds = (
			f"{HELD} > 0"
			if HELD in plain.columns
			else "(" + " OR ".join(f"({a} IS NOT NULL AND {a} <> 0)" for a in quoted) + ")"
		)
		gap = con.execute(
			f"SELECT _cur, _day FROM _converted WHERE {holds} AND _rate IS NULL"
			f"{read} ORDER BY _day NULLS FIRST, _cur NULLS FIRST LIMIT 1",
			[d for d in (first, last) if d],
		).fetchone()
		if gap:
			return no_rate_words(name, _(rates_name), to, *gap), None
		# the amount as it is stays beside the converted one, for the rows behind a point (M3)
		replaced = ", ".join(
			f"CASE WHEN {a} IS NULL OR {a} = 0 THEN {a} ELSE {a} * _rate END AS {a}" for a in quoted
		)
		kept = "".join(f", {q} AS {steps.quoted(as_it_is(a))}" for a, q in zip(amounts, quoted, strict=True))
		table = con.execute(
			f"SELECT * EXCLUDE (_cur, _day, _n, _rate) REPLACE ({replaced}){kept} FROM _converted ORDER BY _n"
		).fetch_arrow_table()
	finally:
		con.execute("DROP TABLE IF EXISTS _converted")
		con.unregister("_rates")
	return None, table


def no_rate_words(dataset: str, rates: str, to: str, currency: str | None, day) -> str:
	"""Why an amount is not shown in one currency: the first row without a rate (R242, R244)."""
	if not currency:
		return _("A row of {0} says no currency, so it has no rate to {1}").format(frappe.bold(dataset), to)
	if not day:
		return _("A row of {0} in {1} has no date, so it has no rate to {2}").format(
			frappe.bold(dataset), currency, to
		)
	return _("No rate from {0} to {1} on or before {2} in {3}").format(
		currency, to, frappe.utils.formatdate(day), frappe.bold(rates)
	)


def as_it_is(field: str) -> str:
	"""The column of a converted source that keeps `field`'s amount in its own currency."""
	return f"{field}__as_it_is"


def in_one_currency(key: str, plain: "DatasetSource", step, table) -> "DatasetSource":
	"""`plain` read from `table`, its rows converted: its amount column says `step.convert.to` as its
	one currency, as a column with a currency code in its options does."""
	import copy

	import duckdb

	out = copy.copy(plain)
	amounts = [step.field]
	if step.field not in plain.result_columns:
		# a saved arithmetic of amounts: each of them is converted (`convert_rows`)
		amounts = amount_parts(plain.result_columns, saved_of(plain, step), step.field, key)
	one_currency_columns(out, plain, step, amounts, key)
	out.con = duckdb.connect(":memory:", config={"enable_external_access": False})
	out.con.register("_result", table)
	out.con.execute("CREATE TABLE ds AS SELECT * FROM _result")
	out.con.unregister("_result")
	return out


def one_currency_columns(out, plain, step, amounts: list[str], key: str):
	"""`out`, a copy of `plain`, says `step.convert.to` as the one currency of its `amounts`, each
	beside its amount as it is (`as_it_is`)."""
	out.name = key
	out.result_columns = dict(plain.result_columns)
	out.columns = {n: frappe._dict(c) for n, c in plain.columns.items()}
	said = {}
	for field in amounts:
		column = {
			k: v for k, v in plain.result_columns[field].items() if k not in ("currency_field", "currencies")
		}
		column["currency"] = step.convert.to
		out.result_columns[field] = said[field] = column
		for k in ("currency_field", "currencies"):
			out.columns[field].pop(k, None)
		out.columns[field]["currency"] = step.convert.to
		own = plain.columns[field]
		# beside the amount as it is, which keeps the field's name: "In USD", whole in a narrow list
		out.columns[field]["label"] = _("In {0}").format(step.convert.to)
		out.columns[as_it_is(field)] = frappe._dict(
			{**own, "column_name": as_it_is(field), "label": own.label or field, "as_it_is": True}
		)
	out.result = {**plain.result, "columns": [said.get(c["name"], c) for c in plain.result["columns"]]}
	out.related_made = {}


# a Stored Dataset's file


def stored_folder() -> str:
	"""Where the site's Stored Datasets keep their rows: under `private`, outside the two folders a
	file backup takes (`public/files`, `private/files`) and outside what the site serves."""
	return os.path.abspath(frappe.get_site_path("private", "analytics", "datasets"))


def definition_hash(doc) -> str:
	"""What a Dataset's rows depend on: where and what it reads, and its declared columns' names and
	types. A file of another definition is never read."""
	definition = {
		"data_source": doc.data_source or None,
		"kind": doc.kind,
		"query": (doc.query or "").strip() if doc.kind != "Table" else None,
		"table": (doc.table or "").strip() if doc.kind == "Table" else None,
		"columns": [[c.fieldname, c.fieldtype] for c in doc.columns],
	}
	if doc.get("source_doctype"):
		# only a DocType's Dataset: every other Dataset's file keeps its name
		definition["doctype"] = [doc.source_doctype, doc.get("source_parent_doctype") or None]
		definition["derived"] = [
			[e["fieldname"], e.get("via"), e.get("field")]
			for e in json.loads(doc.get("source_fields") or "[]")
			if e.get("state") == "derived"
		]
	if doc.kind == "File":
		# only a File Dataset's: every other Dataset's file keeps its name
		definition["file"] = doc.file
	if doc.kind == "Query":
		# only a Query Dataset's: every other Dataset's file keeps its name
		definition["inputs"] = [[i.dataset, i.alias] for i in doc.inputs]
		if doc.get("spec"):
			definition["spec"] = json.loads(doc.spec)
	return hashlib.sha256(json.dumps(definition, sort_keys=True).encode()).hexdigest()[:16]


def file_stem(name: str) -> str:
	return quote(name, safe="")


def stored_path(doc) -> str:
	"""`<folder>/<name>-<hash of its definition>.parquet`, the name quoted to stay one file name."""
	return os.path.join(stored_folder(), f"{file_stem(doc.name)}-{definition_hash(doc)}.parquet")


def stored_file(doc) -> str | None:
	"""The file a Stored Dataset's rows are read from now: one written for its definition. None for a
	Live Dataset, or before a refresh writes one."""
	if doc.get("refresh") != "Stored":
		return None
	path = stored_path(doc)
	return path if os.path.isfile(path) else None


def stored_files(name: str) -> list[str]:
	"""Every file of the Dataset `name`, of any definition."""
	folder = stored_folder()
	if not os.path.isdir(folder):
		return []
	own = re.compile(re.escape(file_stem(name)) + r"-[0-9a-f]{16}\.parquet")
	return [os.path.join(folder, f) for f in os.listdir(folder) if own.fullmatch(f)]


def remove_stored(name: str, keep: str | None = None):
	"""Delete the Dataset's files, but `keep`. A reader that opened one reads on: the rows stay until
	it closes."""
	for path in stored_files(name):
		if path != keep:
			try:
				os.remove(path)
			except FileNotFoundError:
				pass


def move_stored(old: str, new: str):
	"""A renamed Dataset's files are its new name's: its definition is the same."""
	for path in stored_files(old):
		folder, base = os.path.split(path)
		os.replace(path, os.path.join(folder, file_stem(new) + base[len(file_stem(old)) :]))


def stored_as_of(path: str) -> datetime.datetime:
	"""The time a stored file's rows are of: a Query Dataset's oldest input's, kept in the file, else
	when the file was written."""
	import pyarrow.parquet as pq

	said = (pq.read_schema(path).metadata or {}).get(AS_OF_KEY)
	return frappe.utils.get_datetime(said.decode()) if said else file_time(path)


def file_time(path: str) -> datetime.datetime:
	"""When a file was written, in the site's time zone."""
	written = datetime.datetime.fromtimestamp(os.stat(path).st_mtime, tz=datetime.UTC)
	return in_site_time(written)


def stored_size(doc) -> int | None:
	"""The bytes of the file in use, if any."""
	path = stored_file(doc)
	return os.path.getsize(path) if path else None


# its refresh


def refresh_job_id(name: str) -> str:
	return f"analytics_dataset_refresh::{name}"


def enqueue_refresh(name: str):
	"""Ask for a refresh on the `long` queue: one waits per Dataset. One asked while a refresh runs
	waits under its own id, as the running one may have read a definition changed since."""
	from rq.job import JobStatus

	from frappe.utils.background_jobs import get_job

	job_id = refresh_job_id(name)
	job = get_job(job_id)
	if job and job.get_status(refresh=False) == JobStatus.STARTED:
		job_id = f"{job_id}::after"
	frappe.enqueue(
		"frappe.analytics.datasets.refresh",
		queue="long",
		timeout=REFRESH_TIMEOUT + 300,
		job_id=job_id,
		deduplicate=True,
		name=name,
	)


def enqueue_refresh_after_commit(name: str):
	"""`enqueue_refresh` once a save is committed, so the job reads the saved definition."""
	frappe.db.after_commit.add(lambda: enqueue_refresh(name))


def refreshing(name: str) -> bool:
	"""Whether a refresh of the Dataset is queued or running."""
	from frappe.utils.background_jobs import is_job_enqueued

	job_id = refresh_job_id(name)
	return is_job_enqueued(job_id) or is_job_enqueued(f"{job_id}::after")


def refresh_due():
	"""The scheduler's hourly tick: ask for a refresh of each Stored Dataset whose rows are older than
	its interval, or that has no file for its definition."""
	now = frappe.utils.now_datetime()
	for d in frappe.get_all(
		"Dataset", filters={"refresh": "Stored"}, fields=["name", "refresh_every", "last_refreshed"]
	):
		every = REFRESH_EVERY.get(d.refresh_every) or REFRESH_EVERY["Daily"]
		doc = frappe.get_cached_doc("Dataset", d.name)
		if not stored_file(doc) or not d.last_refreshed or now - d.last_refreshed >= every - DUE_SLACK:
			enqueue_refresh(d.name)


def refresh(name: str):
	"""Write a Stored Dataset's rows to its file: read as a live read is (`read_rows`), up to
	`STORED_MAX_ROWS` and for `REFRESH_TIMEOUT` seconds, written whole to a file beside it and moved
	over the one in use, so a reader never sees half a file. A failed refresh keeps the rows before
	it and says why in `last_error`. Runs as Administrator: the role gate and User Permissions apply
	when the rows are read, never here."""
	if not frappe.db.exists("Dataset", name):
		return
	doc = frappe.get_doc("Dataset", name)
	if doc.refresh != "Stored":
		return
	user = frappe.session.user
	frappe.set_user("Administrator")
	began = time.monotonic()
	label = _("Dataset {0}").format(name)
	as_of = None
	try:
		if doc.kind == "Query" and not doc.get("spec"):
			names, rows, as_of = query_read(doc, STORED_MAX_ROWS + 1, label, REFRESH_TIMEOUT)
		else:
			names, rows = dataset_rows(doc, STORED_MAX_ROWS + 1, label, REFRESH_TIMEOUT)
		refuse_past_cap(rows, label, STORED_MAX_ROWS)
		check_columns(doc.columns, names, label)
		table = typed_table(doc, names, rows)
		check_key(doc, table)
		if as_of:
			table = table.replace_schema_metadata({AS_OF_KEY: str(as_of).encode()})
		if not still_defined(doc):
			return
		path = write_stored(doc, table)
	except Exception as e:
		if not isinstance(e, frappe.ValidationError):
			frappe.log_error(title=_("Dataset {0} could not refresh").format(name))
		frappe.clear_last_message()
		if not still_defined(doc):
			return
		# said beside the Dataset's name, so without it in front
		said = frappe.utils.strip_html(str(e)).removeprefix(f"{label}: ") or repr(e)
		set_refreshed(name, {"last_error": said})
		return
	finally:
		frappe.set_user(user)
	remove_stored(name, keep=path)
	set_refreshed(
		name,
		{
			"last_refreshed": file_time(path),
			"refreshed_rows": len(rows),
			"refresh_seconds": round(time.monotonic() - began, 2),
			"last_error": None,
		},
	)
	# Q2: the Query Datasets that read it read its new rows
	for dependent in dependents(name):
		enqueue_refresh_after_commit(dependent)


def check_key(doc, table):
	"""A refresh of a Dataset that Links point at fails when its key names two rows (R221), so the
	last good file stays."""
	if not doc.get("key_column") or doc.key_column not in table.column_names:
		return
	import pyarrow.compute as pc

	counts = pc.value_counts(table.column(doc.key_column).drop_null())
	two = counts.filter(pc.greater(counts.field("counts"), 1))
	if len(two):
		frappe.throw(two_rows_words(doc.name, min(v.as_py() for v in two.field("values"))))


def still_defined(doc) -> bool:
	"""Whether the Dataset is still Stored as `doc` read it, its row locked until the refresh commits:
	a save, rename or delete meanwhile waits for it. A refresh that read a definition changed since
	writes and says nothing; the change asked for its own (`enqueue_refresh`)."""
	try:
		if not frappe.db.get_value("Dataset", doc.name, "name", for_update=True):
			return False
		now = frappe.get_doc("Dataset", doc.name, for_update=True)
	except Exception as e:
		# the row changed after this transaction began (snapshot isolation)
		if not frappe.db.is_deadlocked(e):
			raise
		frappe.db.rollback()
		return False
	return now.refresh == "Stored" and definition_hash(now) == definition_hash(doc)


def write_stored(doc, table) -> str:
	"""Write the table to a file beside the one in use and move it over that one."""
	import pyarrow.parquet as pq

	path = stored_path(doc)
	os.makedirs(os.path.dirname(path), exist_ok=True)
	partial = f"{path}.{os.getpid()}.partial"
	try:
		pq.write_table(table, partial)
		os.replace(partial, path)
	finally:
		if os.path.exists(partial):
			os.remove(partial)
	return path


def set_refreshed(name: str, values: dict):
	"""What a refresh says of itself, on the Dataset, without a save: no one changed it."""
	frappe.db.set_value("Dataset", name, values, update_modified=False)
	frappe.clear_document_cache("Dataset", name)


# which rows a reader sees


def allowed_values(columns) -> dict[str, set[str]]:
	"""For each of a Dataset's Link columns that limits the user, the names their User Permissions
	allow in it: every User Permission on the column's DocType counts, whichever DocTypes it applies
	to, as a Dataset's rows are no one DocType's. Empty for a System Manager, for a user with no
	User Permissions, and for a column that ignores them. A tree's records under an allowed one are
	allowed, as the framework expands them."""
	if "System Manager" in frappe.get_roles():
		return {}
	permissions = get_user_permissions(frappe.session.user)
	if not permissions:
		return {}
	out = {}
	for c in columns:
		target = restricting_doctype(c)
		if target and (entries := permissions.get(target)):
			out[c.fieldname] = {e.doc for e in entries}
	return out


def keep_allowed(con, column: str, allowed: set[str]):
	"""Delete from DuckDB's `ds` each row whose `column` holds a value not in `allowed`: a value that
	is no record's name too. A row with no value stays unless System Settings' strict User
	Permissions are on, as in `frappe.get_list`."""
	import pyarrow as pa

	con.register("_allowed", pa.table({"name": pa.array(sorted(allowed), type=pa.string())}))
	try:
		name = steps.quoted(column)
		# a row with no value is NULL here, and `NULL NOT IN (...)` keeps it
		con.execute(f"DELETE FROM ds WHERE {name} NOT IN (SELECT name FROM _allowed)")
		if frappe.get_system_settings("apply_strict_user_permissions"):
			con.execute(f"DELETE FROM ds WHERE {name} IS NULL")
	finally:
		con.unregister("_allowed")


def limited_by(names) -> list[dict]:
	"""What the user's User Permissions limit the rows of the Datasets `names` to, as
	`user_permissions.limited_by` says it of a DocType: for each Link column that limits them, its
	Dataset, the column, its DocType, the first names allowed and their count."""
	out = []
	for name in sorted(names):
		if not can_read(name):
			continue
		columns = frappe.get_cached_doc("Dataset", name).columns
		for fieldname, allowed in allowed_values(columns).items():
			column = next(c for c in columns if c.fieldname == fieldname)
			out.append(
				{
					"dataset": name,
					"column": fieldname,
					"doctype": column.options,
					"values": sorted(allowed)[:MAX_LIMITED_BY],
					"count": len(allowed),
				}
			)
	return out
