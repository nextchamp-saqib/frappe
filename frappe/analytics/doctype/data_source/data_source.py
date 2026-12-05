# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import re
import time

import frappe
from frappe import _
from frappe.analytics import check_enabled, datasets
from frappe.model.document import Document
from frappe.rate_limiter import rate_limit
from frappe.utils import now_datetime

# MariaDB privileges that change data or the schema (`SHOW GRANTS`)
WRITES = frozenset(
	(
		"ALL",
		"ALL PRIVILEGES",
		"INSERT",
		"UPDATE",
		"DELETE",
		"CREATE",
		"DROP",
		"ALTER",
		"INDEX",
		"TRIGGER",
		"CREATE VIEW",
		"CREATE ROUTINE",
		"ALTER ROUTINE",
		"EXECUTE",
		"EVENT",
		"LOCK TABLES",
		"DELETE HISTORY",
		"FILE",
		"SUPER",
	)
)
GRANT = re.compile(r"GRANT (.+?) ON (\S+) TO ", re.IGNORECASE)
# a column's type, as information_schema names it, to the fieldtype a Dataset column would take
FIELDTYPES = (
	(("int", "serial", "year"), "Int"),
	(("decimal", "numeric", "float", "double", "real", "money"), "Float"),
	(("timestamp", "datetime"), "Datetime"),
	(("date",), "Date"),
	(("bool",), "Check"),
)


class DataSource(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		account_can_write: DF.Check
		database_name: DF.Data
		database_type: DF.Literal["MariaDB", "Postgres"]
		enabled: DF.Check
		host: DF.Data
		last_checked: DF.Datetime | None
		last_error: DF.SmallText | None
		password: DF.Password | None
		port: DF.Int
		schema: DF.Data | None
		ssl_ca: DF.SmallText | None
		ssl_mode: DF.Literal["Off", "Required"]
		title: DF.Data
		username: DF.Data
	# end: auto-generated types

	def validate(self):
		"""Only a System Manager writes one. An enabled one must point at an address the address
		guard lets through (`datasets.check_address`)."""
		datasets.only_writers()
		self.title = (self.title or "").strip()
		self.host = (self.host or "").strip()
		self.port = self.port or datasets.DEFAULT_PORTS[self.database_type]
		if not 0 < self.port < 65536:
			frappe.throw(_("Port is a number from 1 to 65535"), title=_("Data Source"))
		if self.database_type == "Postgres":
			self.schema = (self.schema or "").strip() or "public"
		else:
			self.schema = None
		if self.enabled:
			try:
				allowed = datasets.allowed_hosts()
				for address in datasets.resolve(self.host, self.port):
					datasets.check_address(self.host, address, allowed)
			except datasets.SourceError as e:
				frappe.throw(
					_("Data Source {0}: {1}").format(frappe.bold(self.title), e), title=_("Data Source")
				)

	def get_password(self, fieldname="password", raise_exception=True):
		"""A Data Source's password is never read back, by anyone: only its connect uses it."""
		frappe.throw(
			_("A Data Source's password is never shown. To change it, type a new one."),
			frappe.PermissionError,
			title=_("Not Permitted"),
		)

	def on_trash(self):
		"""A Data Source that a Dataset reads stays: deleting it would break the Dataset."""
		datasets.only_writers()
		used = frappe.get_all("Dataset", filters={"data_source": self.name}, pluck="name", order_by="name")
		if used:
			frappe.throw(
				_("Data Source {0} is read by {1}. Remove it from them first.").format(
					frappe.bold(self.name), ", ".join(_("Dataset {0}").format(d) for d in used)
				),
				frappe.LinkExistsError,
				title=_("Data Source in Use"),
			)

	@frappe.whitelist()
	@rate_limit(limit=10, seconds=60, user_based=True)
	def test_connection(self) -> dict:
		"""Connect as it is saved, run `select 1` in a read-only transaction and ask whether its
		account can write. Keeps the answer in `account_can_write`, `last_checked`, `last_error`."""
		check_enabled()
		datasets.only_writers()
		began = time.monotonic()
		can_write, error = None, None
		try:
			db = datasets.connect(datasets.source_settings(self.name))
		except datasets.SourceError as e:
			error = str(e)
		else:
			try:
				with db.read_only(), db.execution_timeout(datasets.TIMEOUT):
					db.sql("select 1")
					can_write = account_can_write(db, self.database_name)
			except Exception as e:
				frappe.clear_last_message()
				error = _("it connected, then refused a read (the database said: {0})").format(e)
			finally:
				db.close()
		frappe.db.set_value(
			"Data Source",
			self.name,
			{"account_can_write": int(bool(can_write)), "last_checked": now_datetime(), "last_error": error},
			update_modified=False,
		)
		if error:
			return {"ok": False, "message": _("Data Source {0}: {1}").format(frappe.bold(self.name), error)}
		seconds = round(time.monotonic() - began, 2)
		message = _("Connected in {0} s.").format(seconds)
		if can_write:
			message += " " + _(
				"Its account can change data: every read runs in a read-only transaction, but an account that can only read is safer."
			)
		elif can_write is None:
			message += " " + _("Whether its account can change data is not known.")
		return {"ok": True, "message": message, "can_write": can_write, "seconds": seconds}

	@frappe.whitelist()
	def get_tables(self) -> list[str]:
		"""The tables and views of its database (its schema, on Postgres), by name."""
		check_enabled()
		datasets.only_writers()
		return [r[0] for r in self.read_schema("tables")]

	@frappe.whitelist()
	def get_columns(self, table: str) -> list[dict]:
		"""A table's columns, each with its database type and the fieldtype a Dataset would give it."""
		check_enabled()
		datasets.only_writers()
		return [
			{"name": name, "type": kind, "fieldtype": fieldtype_of(kind)}
			for name, kind in self.read_schema("columns", table)
		]

	def read_schema(self, what: str, table: str | None = None) -> list:
		label = _("Data Source {0}").format(frappe.bold(self.name))
		db = datasets.source_connection(self.name, label)
		current = "database()" if db.db_type == "mariadb" else "current_schema()"
		try:
			with db.read_only(), db.execution_timeout(datasets.TIMEOUT):
				if what == "tables":
					return db.sql(
						f"select table_name from information_schema.tables where table_schema = {current} order by table_name"
					)
				schema, name = table.split(".", 1) if "." in table else (None, table)
				return db.sql(
					f"""select column_name, data_type from information_schema.columns
					where table_schema = {"%(schema)s" if schema else current} and table_name = %(name)s
					order by ordinal_position""",
					{"schema": schema, "name": name},
				)
		finally:
			db.close()


def account_can_write(db, database: str) -> bool | None:
	"""Whether the connected account may change data, as its grants say: None when they do not say
	it cheaply (a role's grants on MariaDB)."""
	if db.db_type == "postgres":
		if db.sql("select rolsuper from pg_roles where rolname = current_user")[0][0]:
			return True
		if db.sql("select has_schema_privilege(current_schema(), 'CREATE')")[0][0]:
			return True
		return bool(
			db.sql(
				"""select exists(select 1 from information_schema.tables
				where table_schema = current_schema() and table_type = 'BASE TABLE'
				and has_table_privilege(quote_ident(table_schema) || '.' || quote_ident(table_name),
					'INSERT, UPDATE, DELETE, TRUNCATE'))"""
			)[0][0]
		)
	known = True
	for (line,) in db.sql("show grants"):
		grant = GRANT.match(line)
		if not grant:
			# a role granted to the account: its own grants are not read here
			known = False
			continue
		scope = grant.group(2).split(".")[0].strip("`")
		writes = bool({p.split("(")[0].strip().upper() for p in grant.group(1).split(",")} & WRITES)
		if scope in ("*", database, database.replace("_", "\\_")):
			if writes:
				return True
		elif "%" in scope and writes:
			# a pattern of database names, which may hold this one
			known = False
	return False if known else None


def fieldtype_of(kind: str) -> str:
	kind = (kind or "").lower()
	for marks, fieldtype in FIELDTYPES:
		if any(m in kind for m in marks):
			return fieldtype
	return "Data"
