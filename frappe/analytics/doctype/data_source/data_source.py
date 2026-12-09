# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

import re
import time

import frappe
from frappe import _
from frappe.analytics import check_enabled, datasets, sources
from frappe.model.document import Document
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, now_datetime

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
# the settings a kind may take (`sources.Connector.fields`)
SETTINGS = ("host", "port", "database_name", "schema", "username", "ssl_mode", "duckdb_file", "file_name")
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
		account_rights_known: DF.Check
		database_name: DF.Data | None
		database_type: DF.Literal["MariaDB", "Postgres", "DuckDB", "ClickHouse"]
		duckdb_file: DF.Attach | None
		enabled: DF.Check
		file_name: DF.Data | None
		frappe_site: DF.Check
		host: DF.Data | None
		last_checked: DF.Datetime | None
		last_error: DF.SmallText | None
		metadata_error: DF.SmallText | None
		metadata_synced_on: DF.Datetime | None
		password: DF.Password | None
		port: DF.Int
		schema: DF.Data | None
		site_apps: DF.SmallText | None
		ssl_ca: DF.SmallText | None
		ssl_mode: DF.Literal["Off", "Required"]
		sync_changes: DF.Code | None
		sync_every: DF.Literal["Daily", "Weekly", "By hand"]
		title: DF.Data
		username: DF.Data | None
	# end: auto-generated types

	def validate(self):
		"""Only a System Manager writes one. An enabled one must point at an address the address
		guard lets through (`datasets.check_address`)."""
		datasets.only_writers()
		kind = sources.kind(self.database_type)
		self.title = (self.title or "").strip()
		for fieldname in ("host", "file_name"):
			self.set(fieldname, (self.get(fieldname) or "").strip() or None)
		# a setting its kind does not take is not kept
		for fieldname in SETTINGS:
			if fieldname not in kind.fields:
				self.set(fieldname, None)
		for fieldname in kind.required:
			if not self.get(fieldname):
				frappe.throw(
					_("Data Source {0}: give its {1}").format(
						frappe.bold(self.title), _(self.meta.get_label(fieldname)).lower()
					),
					frappe.MandatoryError,
					title=_("Data Source"),
				)
		if "port" in kind.fields:
			self.port = cint(self.port) or kind.default_port
			if not 0 < self.port < 65536:
				frappe.throw(_("Port is a number from 1 to 65535"), title=_("Data Source"))
		if "schema" in kind.fields:
			self.schema = (self.schema or "").strip() or "public"
		if not isinstance(kind, sources.FrappeDatabase):
			# only a MariaDB or Postgres database holds a Frappe site
			self.frappe_site = 0
		self.sync_every = self.sync_every or "Daily"
		self.check_kept_password()
		if self.enabled:
			try:
				kind.check(self)
			except datasets.SourceError as e:
				frappe.throw(
					_("Data Source {0}: {1}").format(frappe.bold(self.title), e), title=_("Data Source")
				)

	def _validate_selects(self):
		"""Its kind may be one an app adds (`sources.kinds`), which the field's options do not list:
		`validate` checks it."""
		kind, self.database_type = self.database_type, None
		try:
			super()._validate_selects()
		finally:
			self.database_type = kind

	def check_kept_password(self):
		"""A kept password goes only to the host and the kind of database it was typed for: one
		pointed elsewhere takes a password typed with it (`datasets.kept_secret_for`)."""
		before = None if self.is_new() else self.get_doc_before_save()
		if not before or (self.host, self.database_type) == (
			(before.host or "").strip(),
			before.database_type,
		):
			return
		typed = (
			self.password
			and set(self.password) != {"*"}
			and "password" not in (self.flags.ignore_save_passwords or ())
		)
		if not typed and datasets.has_kept_secret(self.name):
			frappe.throw(
				_(
					"Data Source {0}: its kept password is for {1}: type the password to connect to {2}"
				).format(frappe.bold(self.title), frappe.bold(before.host), frappe.bold(self.host)),
				title=_("Data Source"),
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
		self.forget_metadata()
		frappe.cache.delete_value(f"analytics_site_rows:{self.name}")

	def on_update(self):
		self.forget_metadata()

	def forget_metadata(self):
		"""A far site's metadata is kept for ten minutes by the source's name: a source saved to
		another database, or made again under the same name, reads its own."""
		from frappe.analytics.frappe_sites import forget_metadata

		forget_metadata(self.name)

	def before_rename(self, old: str, new: str, merge: bool = False) -> None:
		datasets.only_writers()
		if merge:
			frappe.throw(_("A Data Source cannot be merged into another"), title=_("Data Source"))

	def after_rename(self, old: str, new: str, merge: bool = False) -> None:
		"""The Datasets that read it now name it by its new name (the framework moved their link);
		their cached copies still hold the old one."""
		self.db_set("title", new, update_modified=False)
		for name in frappe.get_all("Dataset", filters={"data_source": new}, pluck="name"):
			frappe.clear_document_cache("Dataset", name)

	@frappe.whitelist()
	@rate_limit(limit=10, seconds=60, user_based=True)
	def test_connection(self) -> dict:
		"""Connect as it is saved, run `select 1` in a read-only transaction and ask whether its
		account can write. Keeps the answer in `account_can_write`, `last_checked`, `last_error`."""
		check_enabled()
		datasets.only_writers()
		return self.run_test()

	def run_test(self) -> dict:
		"""`test_connection`, without the rate limit of a request: its answer is kept."""
		datasets.only_writers()
		out = test(datasets.source_settings(self.name))
		values = {
			"account_can_write": int(bool(out.get("can_write"))),
			"account_rights_known": int(out.get("can_write") is not None),
			"last_checked": now_datetime(),
			"last_error": out.get("error"),
		}
		if out.get("frappe_site") is not None:
			# the test says whether it is a Frappe site, and which apps it runs
			values["frappe_site"] = int(out["frappe_site"])
			values["site_apps"] = out.get("site_apps") or None
		frappe.db.set_value("Data Source", self.name, values, update_modified=False)
		return out

	@frappe.whitelist()
	def get_tables(self) -> list[str]:
		"""The tables and views of its database (its schema, on Postgres), by name."""
		check_enabled()
		datasets.only_writers()
		return [r[0] for r in self.read_schema("tables")]

	@frappe.whitelist()
	def get_tables_with_rows(self) -> list[dict]:
		"""Its tables and views, each with about how many rows it has, as the database estimates
		them (None when it has not counted yet): a table picker's list."""
		check_enabled()
		datasets.only_writers()
		return [{"name": name, "rows": rows} for name, rows in self.read_schema("table_rows")]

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
		kind = sources.kind(self.database_type)
		con = datasets.source_connection(self.name, label)
		try:
			return kind.schema(con, what, table)
		finally:
			kind.close(con)


def test(settings, password: str | None = None) -> dict:
	"""A connection test of `settings`, saved or as typed: connect, run `select 1` in a read-only
	transaction and ask whether the account can write. `{ok, title, detail, message, can_write,
	seconds}`: `title` and `detail` are what a screen shows, `message` both in one sentence, and on
	a failure `error` the reason a Data Source keeps as its last error."""
	began = time.monotonic()
	label = _("Data Source {0}").format(frappe.bold(settings.title or settings.name or _("New")))
	try:
		db = datasets.connect(settings, password)
	except datasets.SourceError as e:
		said = _("The database said: {0}").format(e.said) if e.said else ""
		# the reason's first sentence is the title; its hint says the rest
		first = e.reason.split(". ", 1)[0]
		return {
			"ok": False,
			"title": first[:1].upper() + first[1:],
			"detail": " ".join(w for w in (str(e.hint), said) if w),
			"message": _("{0}: {1}").format(label, e),
			"error": str(e),
			"can_write": None,
		}
	kind = sources.kind(settings.database_type)
	try:
		kind.read(db, "select 1", datasets.TIMEOUT)
		can_write = kind.account_can_write(db, settings)
		site = frappe_site_of(kind, db)
	except Exception as e:
		frappe.clear_last_message()
		reason = _("it connected, then refused a read")
		return {
			"ok": False,
			"title": reason[:1].upper() + reason[1:],
			"detail": _("Check what its account may read. The database said: {0}").format(e),
			"message": _("{0}: {1} (the database said: {2})").format(label, reason, e),
			"error": _("{0} (the database said: {1})").format(reason, e),
			"can_write": None,
		}
	finally:
		kind.close(db)
	seconds = round(time.monotonic() - began, 2)
	# "Connected in 0.0 s" says nothing a plain "Connected" does not
	title = _("Connected") if seconds < 0.1 else _("Connected in {0} s").format(round(seconds, 1))
	if not kind.has_password:
		detail = _("It is opened read-only: no read can change it.")
	elif can_write:
		detail = _(
			"Its account can change data. Every read runs in a read-only transaction, but an account that can only read is safer."
		)
	elif can_write is None:
		detail = _("Whether its account can change data is not known: its rights come from a role.")
	else:
		detail = _("Its account can only read.")
	if site.get("secrets"):
		detail += " " + _(
			"It can also read the site's encrypted secrets: give its account SELECT on the tab tables only."
		)
	return {
		"ok": True,
		"title": title,
		"detail": detail,
		"message": f"{title}. {detail}",
		"can_write": can_write,
		"seconds": seconds,
		"frappe_site": site.get("frappe_site"),
		"site_apps": site.get("apps"),
	}


def frappe_site_of(kind, db) -> dict:
	"""Whether a MariaDB or Postgres database holds a Frappe site, its apps, and whether the
	account can read its secrets; {} for another kind."""
	from frappe.analytics import frappe_sites

	if not isinstance(kind, sources.FrappeDatabase):
		return {}
	if not frappe_sites.is_frappe_site(kind, db):
		return {"frappe_site": False}
	apps = (
		frappe_sites.read(
			kind, db, f"select app_name, app_version from {kind.quote('tabInstalled Application')}"
		)
		if frappe_sites.table_columns(kind, db, ["tabInstalled Application"])["tabInstalled Application"]
		else []
	)
	return {
		"frappe_site": True,
		"apps": "\n".join(f"{a['app_name']} {a['app_version'] or ''}".strip() for a in apps),
		"secrets": frappe_sites.can_read_secrets(kind, db),
	}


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
