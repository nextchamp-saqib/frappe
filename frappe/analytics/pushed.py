# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Dataset whose rows stay on its far database (`mvp/push-down-design.md`, F4).

A Table Dataset on a MariaDB or Postgres Data Source is read as a subquery there, aliased `ds`:
its declared columns, the reader's User Permissions as its WHERE. The engine writes each metric,
group, filter, range and new column as it does on rows loaded here (`steps.StepQuery`), with that
subquery where DuckDB's `ds` would be, and the far database runs it in a read-only transaction under
the live read's time limit: only the grouped rows come back. A path through a Link to another
Dataset of the same source is a join there; one to another source's Dataset or to a DocType of this
site is looked up where it lives and joined as a small table of its keys. Whatever else needs the
rows (a conversion to one currency, a tree, too many keys) reads them here the first time it asks,
as before, under the same row limits."""

import time
from decimal import Decimal

from pypika import Case, Field, Table
from pypika import Query as PlainQuery
from pypika import functions as fn
from pypika.dialects import MySQLQuery, PostgreSQLQuery

import frappe
from frappe.analytics import datasets, sources, steps
from frappe.analytics.terms import MARIADB, MAX_ROWS
from frappe.analytics.terms import local_dict as request_dict

# a column looked up elsewhere joins the far query as a table of literals of at most this many keys;
# a Dataset with more reads its rows here
MAP_KEYS = 5000
# keys asked for at once, of a Dataset that holds the values of a path
KEYS_AT_ONCE = 1000
KINDS = ("mariadb", "postgres")


def pushes_down(doc) -> bool:
	"""Whether a Dataset's rows are read where they are: a Table Dataset (a table, or a far site's
	DocType) on a MariaDB or Postgres Data Source, with no stored copy to read here."""
	if getattr(frappe.local, "analytics_read_here", False):
		return False
	if doc.kind != "Table" or not doc.data_source:
		return False
	kind = sources.kind(datasets.source_type(doc.data_source))
	if not isinstance(kind, sources.FrappeDatabase) or kind.db_type not in KINDS:
		return False
	return not datasets.stored_file(doc)


class FarTable(Table):
	"""`ds` in a query on a pushed Dataset: its far subquery while its rows stay there, else DuckDB's
	table of its rows read here."""

	def __init__(self, source: "FarSource"):
		super().__init__("ds")
		self.source = source

	def get_sql(self, **kwargs):
		if not self.source.pushed:
			return super().get_sql(**kwargs)
		return f"({self.source.base_sql()}) {self.source.quote(self.alias or 'ds')}"


class FarSource(datasets.DatasetSource):
	"""A Dataset's rows on its far database, in the shape of the rows a step reads here: the same
	columns, the same names, the reader's User Permissions kept, its paths made as columns of `ds`.
	`con`, the rows here in DuckDB, is read the first time something asks for it."""

	def __init__(self, key: str, doc):
		self.doc = doc
		self.dataset = doc.name
		self.declared = {c.fieldname: c for c in doc.columns}
		self.key_column = doc.get("key_column") or None
		self.key_checked = False
		self.stored = None
		self.pushed = True
		self.db_type = sources.kind(datasets.source_type(doc.data_source)).db_type
		self.read_label = datasets.dataset_label(doc.name)
		# columns made on the far side, in order: ("join", name, head, other, inner) for a path into
		# a Dataset of the same source, ("map", name, fieldtype, key, mapping, zero) for one looked up
		self.made = []
		self.as_of = frappe.utils.now_datetime()
		result = {
			"columns": [datasets.result_column(c) for c in doc.columns],
			"rows": [],
			"skipped_filters": [],
		}
		steps.StepSource.__init__(self, key, None, result)
		self.label = doc.name
		del self.result["rows"]
		self.qb = MySQLQuery if self.db_type == MARIADB else PostgreSQLQuery
		self.table = FarTable(self)
		self.types = {c["column_name"]: c["fieldtype"] for c in steps.step_columns(result["columns"])}
		if doc.refresh == "Stored" and not doc.last_error:
			try:
				datasets.enqueue_refresh(doc.name)
			except Exception:
				frappe.logger().exception(f"Dataset {doc.name}: could not ask for a refresh")
		self.allowed = datasets.allowed_values(doc.columns)
		for c in doc.columns:
			if c.fieldtype == "Link":
				self.columns[c.fieldname]["allowed"] = self.allowed.get(c.fieldname)
		# what Explore's foot says: read from its table now, in the time its queries took there
		self.read = {
			"name": doc.name,
			"rows": None,
			"seconds": 0.0,
			"table": True,
			"file": False,
			"stored": False,
			"as_of": self.as_of,
			"pushed": True,
		}
		if doc.refresh == "Stored":
			self.read["refresh_every"] = doc.refresh_every
			if doc.last_error and "System Manager" in frappe.get_roles():
				self.read["refresh_failed"] = doc.last_error
		request_dict("analytics_dataset_reads")[doc.name] = self.read
		self.say_currencies()

	# the rows here, only when asked for

	def load(self, names, rows):
		return None

	@property
	def con(self):
		if self._con is None:
			self.read_here()
		return self._con

	@con.setter
	def con(self, value):
		self._con = value

	def read_here(self):
		"""Read the Dataset's rows here, as a Dataset not pushed down is read, and make the columns
		already made on the far side again on them."""
		began = time.monotonic()
		doc, label = self.doc, self.read_label
		names, rows = datasets.dataset_rows(doc, datasets.MAX_ROWS + 1, label)
		datasets.refuse_past_cap(rows, label, datasets.MAX_ROWS)
		datasets.check_columns(doc.columns, names, label)
		self.typed = datasets.typed_table(doc, names, rows)
		self.pushed = False
		self.qb = PlainQuery
		self._con = datasets.DatasetSource.load(self, names, rows)
		for fieldname, allowed in self.allowed.items():
			datasets.keep_allowed(self._con, fieldname, allowed)
		for made in self.made:
			if made[0] == "join":
				_kind, name, head, other, inner = made
				mapping = dict(other.key_values(inner))
				steps.StepSource.add_column(self, name, self.columns[name].fieldtype, head, mapping)
			else:
				steps.StepSource.add_column(self, *made[1:])
		self.read |= {
			"rows": self._con.execute("SELECT count(*) FROM ds").fetchone()[0],
			"pushed": False,
		}
		self.read["seconds"] = round(self.read["seconds"] + time.monotonic() - began, 2)

	# the far query

	def quote(self, name: str) -> str:
		mark = "`" if self.db_type == MARIADB else '"'
		return mark + str(name).replace(mark, mark * 2) + mark

	def literal(self, value) -> str:
		"""A value in the far SQL. MariaDB reads it with NO_BACKSLASH_ESCAPES (`far_read`), as
		Postgres reads every string: only a quote is doubled."""
		if value is None:
			return "NULL"
		if isinstance(value, bool):
			return "1" if value else "0"
		if isinstance(value, int | float | Decimal):
			return repr(float(value)) if isinstance(value, float) else str(value)
		return "'" + str(value).replace("'", "''") + "'"

	def cast(self, sql: str, fieldtype: str) -> str:
		maria = self.db_type == MARIADB
		target = {
			"Date": "DATE",
			"Datetime": "DATETIME" if maria else "TIMESTAMP",
			"Int": "SIGNED" if maria else "BIGINT",
			"Float": "DECIMAL(38, 9)",
			"Currency": "DECIMAL(38, 9)",
		}.get(fieldtype, "CHAR" if maria else "VARCHAR")
		return f"CAST({sql} AS {target})"

	def text(self, sql: str) -> str:
		return f"CAST({sql} AS {'CHAR' if self.db_type == MARIADB else 'VARCHAR'})"

	def declared_sql(self, fieldname: str) -> str:
		"""A declared column of the Dataset's query, as its rows read here hold it: empty text is no
		value, as `steps.convert` reads it; a Dataset not synced from a DocType also takes the type
		it declares, as `typed_table` makes it."""
		sql = f"b.{self.quote(fieldname)}"
		fieldtype = self.types[fieldname]
		synced = bool(self.doc.get("source_doctype"))
		if synced and fieldname == self.key_column:
			# a record's name is never empty: left as it is, a join on it reads the far index
			return sql
		if fieldtype in ("Link", "Select") and synced:
			# text in the far table: left uncast, a filter or a join on it can read its index
			return f"NULLIF({sql}, '')"
		if fieldtype in ("Data", "Link", "Select"):
			# Data also holds what a step has no type for (a time, a long text): as text, as here
			return f"NULLIF({self.text(sql)}, '')"
		if not synced and fieldtype in ("Date", "Datetime", "Int"):
			return self.cast(sql, fieldtype)
		return sql

	def dataset_sql(self) -> str:
		"""The Dataset's own query on its far database, its declared columns only."""
		doc = self.doc
		if doc.get("source_doctype"):
			from frappe.analytics.frappe_sites import doctype_query

			return doctype_query(doc, self.read_label)
		return datasets.table_query(
			doc.data_source, doc.table, [c.fieldname for c in doc.columns], self.read_label
		)

	def base_sql(self) -> str:
		"""The Dataset's rows as the reader reads them, on the far database: its declared columns,
		the columns made on the far side, less the rows their User Permissions leave out."""
		q = self.quote
		exprs = {c.fieldname: self.declared_sql(c.fieldname) for c in self.doc.columns}
		joins = []
		for i, made in enumerate(self.made):
			alias = f"m{i}"
			if made[0] == "join":
				_kind, name, head, other, inner = made
				key, link = f"{alias}.{q(other.key_column)}", exprs[head]
				# as the rows here compare them, as text; a far DocType's name is text already, and
				# left uncast its index finds each row
				if not other.synced_key():
					key, link = self.text(key), self.text(link)
				elif not self.synced_link(head):
					link = self.text(link)
				joins.append(f"LEFT JOIN ({other.base_sql()}) {alias} ON {key} = {link}")
				exprs[name] = f"{alias}.{q(inner)}"
				continue
			_kind, name, fieldtype, key, mapping, zero = made
			value = "NULL"
			if mapping:
				pairs = " UNION ALL ".join(
					f"SELECT {self.literal(str(k))} AS k, {self.literal(v)} AS v" for k, v in mapping.items()
				)
				joins.append(
					f"LEFT JOIN ({pairs}) {alias} ON {self.text(alias + '.k')} = {self.text(exprs[key])}"
				)
				value = f"{alias}.v"
			value = self.cast(value, fieldtype) if fieldtype != "Data" else value
			exprs[name] = f"COALESCE({value}, 0)" if zero else value
		where = []
		for fieldname, allowed in self.allowed.items():
			names = ", ".join(self.literal(n) for n in sorted(allowed))
			# byte for byte, as the rows here keep them: never MariaDB's case-blind, space-padded match
			value = f"BINARY {exprs[fieldname]}" if self.db_type == MARIADB else exprs[fieldname]
			kept = f"{value} IN ({names})"
			if frappe.get_system_settings("apply_strict_user_permissions"):
				where.append(kept)
			else:
				where.append(f"({exprs[fieldname]} IS NULL OR {kept})")
		sql = f"SELECT {', '.join(f'{e} AS {q(n)}' for n, e in exprs.items())} FROM ({self.dataset_sql()}) b"
		for join in joins:
			sql += f" {join}"
		if where:
			sql += " WHERE " + " AND ".join(where)
		return sql

	def run(self, query) -> list[dict]:
		if not self.pushed:
			# a query written while the rows were far, run on them here: in DuckDB's words
			sql = query.get_sql(quote_char='"', dialect=None)
			cursor = self.con.execute(sql)
			names = [d[0] for d in cursor.description]
			return [frappe._dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
		capped = query._limit is None
		if capped:
			query = query.limit(MAX_ROWS + 1)
		began = time.monotonic()
		names, rows = datasets.far_read(self.doc.data_source, query.get_sql(), self.read_label)
		self.read["seconds"] = round(self.read["seconds"] + time.monotonic() - began, 2)
		if capped:
			datasets.refuse_past_cap(rows, self.read_label, MAX_ROWS)
		return [frappe._dict(zip(names, map(plain, row), strict=True)) for row in rows]

	# what the rows here would be asked, asked there

	def keys_of(self, column: str) -> list:
		if not self.pushed:
			return super().keys_of(column)
		q = (
			self.qb.from_(self.table)
			.select(Field(column).as_("_k"))
			.distinct()
			.where(Field(column).notnull())
		)
		rows = self.run(q.limit(MAP_KEYS + 1))
		if len(rows) > MAP_KEYS:
			# a map of more keys would make a far query too long: the rows are read here
			self.read_here()
			return super().keys_of(column)
		return [r["_k"] for r in rows]

	def add_column(self, name: str, fieldtype: str, key: str, mapping: dict, zero=False):
		if self.pushed and len(mapping) <= MAP_KEYS:
			self.made.append(("map", name, fieldtype, key, mapping, zero))
			return
		if self.pushed:
			self.read_here()
		super().add_column(name, fieldtype, key, mapping, zero)

	def add_linked(self, path: str, head: str, other, inner: str, fieldtype: str):
		"""A path into another Dataset: a join when both are on the same far database, else its values
		for this Dataset's keys only."""
		if (
			self.pushed
			and isinstance(other, FarSource)
			and other.pushed
			and other.doc.data_source == self.doc.data_source
			# a join never reaches back to this Dataset: its subquery would hold itself
			and self not in other.joined()
		):
			self.made.append(("join", path, head, other, inner))
			return
		keys = self.keys_of(head)
		self.add_column(path, fieldtype, head, dict(other.key_values(inner, keys)))

	def joined(self) -> set:
		"""This Dataset and every Dataset its far subquery joins, and theirs."""
		out = {self}
		for made in self.made:
			if made[0] == "join" and made[3] not in out:
				out |= made[3].joined()
		return out

	def synced_key(self) -> bool:
		"""A far DocType's own name as the key: text, never empty, the far table's index."""
		return bool(self.doc.get("source_doctype")) and self.key_column == "name"

	def synced_link(self, fieldname: str) -> bool:
		return bool(self.doc.get("source_doctype")) and self.types.get(fieldname) == "Link"

	def repeated_key(self):
		# a far DocType's name is its table's primary key: no two rows hold one
		return None if self.synced_key() else super().repeated_key()

	def say_currencies(self):
		"""Each amount column whose rows say their own currency lists the currencies of the rows the
		user sees that hold an amount: one far query for each column that holds the currency, a
		currency by row with a mark for each amount it holds one of."""
		by_holder = {}
		for name, c in self.result_columns.items():
			if holder := c.get("currency_field"):
				by_holder.setdefault(holder, []).append(name)
		for holder, names in by_holder.items():
			of = Field(self.linked_column(holder) if "." in holder else holder)
			held = [
				fn.Max(Case().when(Field(n).notnull() & (Field(n) != 0), 1)).as_(f"_h{i}")
				for i, n in enumerate(names)
			]
			q = self.qb.from_(self.table).select(of.as_("_c"), *held).where(of.notnull()).groupby(of)
			rows = self.run(q)
			for i, name in enumerate(names):
				found = sorted(r["_c"] for r in rows if r["_c"] and r[f"_h{i}"])
				self.result_columns[name]["currencies"] = self.columns[name]["currencies"] = found


def plain(value):
	"""A far value as the rows here hold it: a decimal is a float, as DuckDB reads an amount."""
	return float(value) if isinstance(value, Decimal) else value
