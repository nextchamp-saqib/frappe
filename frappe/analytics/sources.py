# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""The kinds of Data Source (`mvp/remaining-gaps-design.md` part 2). A Data Source's
`database_type` names its kind, and each kind is a connector: how it connects, how it reads one
query read-only and under a timeout, how it quotes a name, whether its account can write, and
where it is (an address checked, or a file). Everything after the rows arrive is DuckDB and does
not know the kind.

The kinds are registered here, and an app adds one with the hook `analytics_source_kinds`: a list
of dotted paths, each to a `Connector` subclass."""

import os
import re
import threading

import frappe
from frappe import _

# ClickHouse privileges that change data or the schema (`SHOW GRANTS`)
CLICKHOUSE_WRITES = (
	"ALL",
	"INSERT",
	"ALTER",
	"CREATE",
	"DROP",
	"TRUNCATE",
	"OPTIMIZE",
	"UNDROP",
	"BACKUP",
	"KILL",
	"SYSTEM",
)
GRANT = re.compile(r"GRANT (.+?) ON (\S+) TO ", re.IGNORECASE)
# a file in the analytics folder: a plain name, no folder
FOLDER_FILE = re.compile(r"[^/\\\x00]{1,255}")
FILE_SUFFIXES = (".duckdb", ".db")


class ReadWrites(Exception):
	"""The query tried to change data, and the database refused it."""


class ReadTooSlow(Exception):
	"""The query ran past its timeout, and was stopped."""


class Connector:
	"""A kind of Data Source. `fields`: the Data Source's settings it takes, beside its title;
	`required`: those that must be given. A kind whose driver is an optional extra says what it
	needs in `missing()`."""

	name = ""
	# what its SQL is called where it is typed
	dialect = ""
	fields: tuple[str, ...] = ()
	required: tuple[str, ...] = ()
	default_port: int | None = None
	# its account has a password, kept encrypted
	has_password = True

	def missing(self) -> str | None:
		"""What it needs that this server lacks, in words for a System Manager; None when it runs."""
		return None

	def check(self, settings):
		"""Refuse settings that point where a read may not go: raises `datasets.SourceError`."""

	def connect(self, settings, secret: str | None):
		"""An open connection, for one read or one test; raises `datasets.SourceError` in words a
		System Manager can act on."""
		raise NotImplementedError

	def read(self, con, sql: str, timeout: int) -> tuple[list[str], list]:
		"""The column names and rows of one SELECT, read-only, stopped after `timeout` seconds.
		Raises `ReadWrites` or `ReadTooSlow`; any other failure is the database's own."""
		raise NotImplementedError

	def close(self, con):
		con.close()

	def quote(self, name: str) -> str:
		return '"' + name.replace('"', '""') + '"'

	def account_can_write(self, con, settings) -> bool | None:
		"""Whether the connected account may change data: None when that is not known cheaply."""
		return None

	def schema(self, con, what: str, table: str | None = None) -> list:
		"""`tables`: [(name,)]; `table_rows`: [(name, rows or None)]; `columns` of `table`:
		[(name, database type)]."""
		raise NotImplementedError

	def as_dict(self) -> dict:
		"""What the Data Source page knows of the kind."""
		return {
			"name": self.name,
			"dialect": self.dialect,
			"fields": list(self.fields),
			"required": list(self.required),
			"default_port": self.default_port,
			"has_password": self.has_password,
			"missing": self.missing(),
		}


class FrappeDatabase(Connector):
	"""MariaDB or Postgres, through the framework's own `Database` class: a read-only transaction
	and `execution_timeout`, the address checked before and after it connects. Also the site's own
	database (`site`), on any database the framework runs."""

	fields = ("host", "port", "database_name", "username", "password", "ssl_mode")
	required = ("host", "database_name", "username")

	def __init__(self, name: str, db_type: str, default_port: int | None, dialect: str):
		self.name, self.db_type, self.default_port, self.dialect = name, db_type, default_port, dialect
		if db_type == "postgres":
			self.fields = (*self.fields, "schema")

	def check(self, settings):
		from frappe.analytics import datasets

		allowed = datasets.allowed_hosts()
		for address in datasets.resolve(settings.host, settings.port):
			datasets.check_address(settings.host, address, allowed)

	def connect(self, settings, secret):
		from frappe.analytics import datasets
		from frappe.database import get_db

		host = (settings.host or "").strip()
		port = int(settings.port or self.default_port)
		allowed = datasets.allowed_hosts()
		for address in datasets.resolve(host, port):
			datasets.check_address(host, address, allowed)
		db = get_db(
			host=host,
			port=port,
			user=settings.username,
			password=secret,
			cur_db_name=settings.database_name,
			db_type=self.db_type,
			ssl={"mode": "required" if settings.ssl_mode == "Required" else "disabled"},
			schema=(settings.schema or "public") if self.db_type == "postgres" else None,
			connect_timeout=datasets.CONNECT_TIMEOUT,
		)
		try:
			try:
				db.connect()
			finally:
				db.password = None
			# the address it reached, not the one checked: a name that resolves anew is checked again
			datasets.check_address(host, datasets.peer_address(db), allowed)
		except datasets.SourceError:
			db.close()
			raise
		except Exception as e:
			db.close()
			raise datasets.connect_failed(settings, host, port, e) from None
		return db

	def read(self, db, sql, timeout):
		from frappe.analytics import datasets

		try:
			with db.read_only(), db.execution_timeout(timeout):
				datasets.stop_sqlite_after(db, timeout)
				rows = db.sql(sql)
				names = [d[0] for d in db.get_description() or ()]
		except frappe.InReadOnlyMode:
			frappe.clear_last_message()
			raise ReadWrites() from None
		except frappe.ValidationError:
			raise
		except Exception as e:
			if (
				isinstance(e, frappe.QueryTimeoutError)
				or db.is_statement_timeout(e)
				or datasets.stopped_sqlite(db, e)
			):
				raise ReadTooSlow() from e
			raise
		return names, list(rows)

	def quote(self, name):
		mark = '"' if self.db_type == "postgres" else "`"
		return mark + name.replace(mark, mark * 2) + mark

	def account_can_write(self, db, settings):
		from frappe.analytics import datasets
		from frappe.analytics.doctype.data_source.data_source import account_can_write

		with db.read_only(), db.execution_timeout(datasets.TIMEOUT):
			return account_can_write(db, settings.database_name)

	def schema(self, db, what, table=None):
		from frappe.analytics import datasets

		current = "database()" if db.db_type == "mariadb" else "current_schema()"
		with db.read_only(), db.execution_timeout(datasets.TIMEOUT):
			if what == "tables":
				return db.sql(
					f"select table_name from information_schema.tables where table_schema = {current} order by table_name"
				)
			if what == "table_rows" and db.db_type == "mariadb":
				return db.sql(
					"""select table_name, table_rows from information_schema.tables
					where table_schema = database() order by table_name"""
				)
			if what == "table_rows":
				# reltuples is -1 on a table not yet analysed, and 0 on a view
				return db.sql(
					"""select t.table_name, case when c.reltuples < 0 then null else c.reltuples::bigint end
					from information_schema.tables t
					left join pg_class c on c.oid = (quote_ident(t.table_schema) || '.' || quote_ident(t.table_name))::regclass
					where t.table_schema = current_schema() order by t.table_name"""
				)
			schema, name = table.split(".", 1) if "." in table else (None, table)
			return db.sql(
				f"""select column_name, data_type from information_schema.columns
				where table_schema = {"%(schema)s" if schema else current} and table_name = %(name)s
				order by ordinal_position""",
				{"schema": schema, "name": name},
			)


class DuckDBFile(Connector):
	"""A DuckDB file: a private File attached to the Data Source, or a file name inside the folder
	the site config names (`analytics_duckdb_folder`), for a file a job on the server rewrites. It
	is opened read-only, with no other file reachable: DuckDB refuses a write itself."""

	name = "DuckDB"
	dialect = "duckdb"
	fields = ("duckdb_file", "file_name")
	has_password = False

	def check(self, settings):
		self.check_file(self.path(settings))

	def check_file(self, path: str):
		"""Refuse a file that is no DuckDB database, by the mark DuckDB writes at its start."""
		from frappe.analytics import datasets

		with open(path, "rb") as f:
			head = f.read(12)
		if head[8:12] != b"DUCK":
			raise datasets.SourceError(
				_("{0} is not a DuckDB database file").format(frappe.bold(os.path.basename(path)))
			)

	def path(self, settings) -> str:
		"""The file's path on the server: an attached private File's, or a name resolved inside the
		folder, which it must stay in, with no link out."""
		from frappe.analytics import datasets

		if settings.get("duckdb_file") and settings.get("file_name"):
			raise datasets.SourceError(
				_("it names a file twice: give an uploaded file or a name in the folder")
			)
		if settings.get("duckdb_file"):
			return private_file_path(settings.duckdb_file, datasets.SourceError)
		name = (settings.get("file_name") or "").strip()
		if not name:
			raise datasets.SourceError(
				_("it has no file"), hint=_("Upload a DuckDB file, or give a name in the analytics folder.")
			)
		folder = frappe.conf.get("analytics_duckdb_folder")
		if not folder:
			raise datasets.SourceError(
				_("this site has no analytics folder"),
				hint=_("Only whoever runs this site's server can name one: {0} in the site's config.").format(
					"<code>analytics_duckdb_folder</code>"
				),
			)
		root = os.path.realpath(folder)
		path = os.path.realpath(os.path.join(root, name))
		if not FOLDER_FILE.fullmatch(name) or name in (".", "..") or os.path.dirname(path) != root:
			raise datasets.SourceError(
				_("{0} is not a file of the analytics folder: give a file's name alone").format(
					frappe.bold(name)
				)
			)
		if not os.path.isfile(path):
			raise datasets.SourceError(_("the analytics folder has no file {0}").format(frappe.bold(name)))
		return path

	def connect(self, settings, secret):
		import duckdb

		from frappe.analytics import datasets

		path = self.path(settings)
		try:
			con = duckdb.connect(path, read_only=True)
			# this one file, and then no other: neither setting can be turned back
			con.execute(f"SET allowed_paths = [{datasets.sql_text(path)}]")
			con.execute("SET enable_external_access = false")
		except duckdb.Error as e:
			said = str(e).split("\n", 1)[0]
			if "lock" in said.lower():
				raise datasets.SourceError(
					_(
						"it is being written by another program: read it again in a minute, or make the Dataset Stored"
					)
				) from None
			self.check_file(path)
			# DuckDB's words name the file's path on the server
			raise datasets.SourceError(
				_("its file could not be opened"), said.replace(path, os.path.basename(path))
			) from None
		return con

	def read(self, con, sql, timeout):
		import duckdb

		# DuckDB runs every statement of a string: one SELECT only (as `datasets.query_read`)
		statements = con.extract_statements(sql)
		if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
			raise ReadWrites()
		timer = threading.Timer(timeout, con.interrupt)
		timer.start()
		try:
			cursor = con.execute(sql)
			names = [d[0] for d in cursor.description or ()]
			rows = cursor.fetchall()
		except duckdb.InterruptException:
			raise ReadTooSlow() from None
		except duckdb.Error as e:
			said = str(e).split("\n", 1)[0]
			if "disabled by configuration" in said or "allowed_paths" in said:
				frappe.throw(
					_(
						"A file is uploaded or put in the analytics folder: reading from an address or another file is not built"
					),
					title=_("Dataset query"),
				)
			if "read-only mode" in said or "Cannot execute statement of type" in said:
				raise ReadWrites() from None
			raise
		finally:
			timer.cancel()
		return names, rows

	def account_can_write(self, con, settings):
		# opened read-only
		return False

	def schema(self, con, what, table=None):
		if what == "tables":
			return con.execute(
				"""select table_name from information_schema.tables
				where table_schema = current_schema() order by table_name"""
			).fetchall()
		if what == "table_rows":
			return con.execute(
				"""select t.table_name, d.estimated_size from information_schema.tables t
				left join duckdb_tables() d on d.schema_name = t.table_schema and d.table_name = t.table_name
				where t.table_schema = current_schema() order by t.table_name"""
			).fetchall()
		schema, name = table.split(".", 1) if "." in table else (None, table)
		return con.execute(
			"""select column_name, data_type from information_schema.columns
			where table_schema = coalesce(?, current_schema()) and table_name = ?
			order by ordinal_position""",
			[schema, name],
		).fetchall()


class ClickHouse(Connector):
	"""ClickHouse over HTTP(S), through `clickhouse-connect`, an optional extra
	(`frappe[clickhouse]`). Each read runs with `readonly=1` and `max_execution_time`, so ClickHouse
	itself stops a write and a long query. The address is checked, and the client is given that
	address, so a name that resolves anew cannot move it."""

	name = "ClickHouse"
	dialect = "clickhouse"
	fields = ("host", "port", "database_name", "username", "password", "ssl_mode")
	required = ("host", "database_name", "username")
	default_port = 8123

	def missing(self):
		try:
			import clickhouse_connect
		except ImportError:
			return _("needs the clickhouse extra: ask the server's admin")
		return None

	def check(self, settings):
		FrappeDatabase.check(self, settings)

	def connect(self, settings, secret):
		from frappe.analytics import datasets

		if missing := self.missing():
			raise datasets.SourceError(missing)
		import clickhouse_connect

		host = (settings.host or "").strip()
		port = int(settings.port or self.default_port)
		allowed = datasets.allowed_hosts()
		addresses = datasets.resolve(host, port)
		for address in addresses:
			datasets.check_address(host, address, allowed)
		try:
			return clickhouse_connect.get_client(
				host=addresses[0],
				port=port,
				username=settings.username,
				password=secret or "",
				database=settings.database_name,
				secure=settings.ssl_mode == "Required",
				# as the other kinds: encrypted, the certificate not checked
				verify=False,
				connect_timeout=datasets.CONNECT_TIMEOUT,
				autogenerate_session_id=False,
			)
		except Exception as e:
			raise datasets.connect_failed(settings, host, port, e) from None

	def read(self, client, sql, timeout):
		try:
			result = client.query(
				sql,
				settings={"readonly": 1, "max_execution_time": timeout},
			)
		except Exception as e:
			said = str(e)
			# ClickHouse's codes: 159 TIMEOUT_EXCEEDED, 164 READONLY
			if "TIMEOUT_EXCEEDED" in said or "Code: 159" in said or "timed out" in said.lower():
				raise ReadTooSlow() from e
			if "READONLY" in said or "Code: 164" in said:
				raise ReadWrites() from None
			raise
		return list(result.column_names), [tuple(r) for r in result.result_rows]

	def account_can_write(self, client, settings):
		known = True
		for (line,) in client.query("SHOW GRANTS").result_rows:
			grant = GRANT.match(line)
			if not grant:
				# a role granted to the account: its own grants are not read here
				known = False
				continue
			scope = grant.group(2).split(".")[0].strip('`"')
			rights = {p.strip().upper() for p in grant.group(1).split(",")}
			writes = any(r == w or r.startswith(w + " ") for r in rights for w in CLICKHOUSE_WRITES)
			if writes and scope in ("*", settings.database_name):
				return True
		return False if known else None

	def schema(self, client, what, table=None):
		if what == "tables":
			return client.query(
				"select name from system.tables where database = currentDatabase() order by name"
			).result_rows
		if what == "table_rows":
			return client.query(
				"select name, total_rows from system.tables where database = currentDatabase() order by name"
			).result_rows
		schema, name = table.split(".", 1) if "." in table else (None, table)
		return client.query(
			"""select name, type from system.columns
			where database = coalesce({schema:Nullable(String)}, currentDatabase()) and table = {name:String}
			order by position""",
			parameters={"schema": schema, "name": name},
		).result_rows


BUILT_IN = (
	FrappeDatabase("MariaDB", "mariadb", 3306, "mariadb"),
	FrappeDatabase("Postgres", "postgres", 5432, "postgres"),
	DuckDBFile(),
	ClickHouse(),
)


def kinds() -> dict[str, Connector]:
	"""Every kind, by its name: the built-in ones, then each an app adds."""
	out = {k.name: k for k in BUILT_IN}
	for path in frappe.get_hooks("analytics_source_kinds"):
		connector = frappe.get_attr(path)()
		out[connector.name] = connector
	return out


def kind(name: str) -> Connector:
	"""The kind named `name`; refused in words when none is."""
	found = kinds().get(name)
	if not found:
		frappe.throw(_("{0} is no kind of Data Source").format(frappe.bold(name)), title=_("Data Source"))
	return found


def site() -> Connector:
	"""The site's own database, as a kind."""
	return FrappeDatabase(None, frappe.db.db_type, None, frappe.db.db_type)


def private_file_path(file_url: str, error=frappe.ValidationError) -> str:
	"""The path on the server of a private File, by its URL: a public one is refused, as it is served
	to anyone."""
	if not (file_url or "").startswith("/private/files/"):
		raise error(_("its file must be private: upload it again as private"))
	name = frappe.db.get_value("File", {"file_url": file_url, "is_folder": 0}, "name")
	if not name:
		raise error(
			_("its file {0} is gone: upload it again").format(frappe.bold(file_url.rsplit("/", 1)[-1]))
		)
	path = frappe.get_doc("File", name).get_full_path()
	if not os.path.isfile(path):
		raise error(
			_("its file {0} is gone: upload it again").format(frappe.bold(file_url.rsplit("/", 1)[-1]))
		)
	return path
