# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Dataset whose rows stay on its far database (`mvp/push-down-design.md`, F4).

A Table Dataset on a MariaDB or Postgres Data Source is read as a subquery there, aliased `ds`:
its declared columns, the reader's User Permissions as its WHERE. The engine writes each metric,
group, filter, range and new column as it does on rows loaded here (`steps.StepQuery`), with that
subquery where DuckDB's `ds` would be, and the far database runs it in a read-only transaction under
the live read's time limit: only the grouped rows come back. A path through a Link to another
Dataset of the same source is a join there; one to another source's Dataset or to a DocType of this
site is looked up where it lives and joined as a small table of its keys, and a conversion to one
currency joins its rates as a small table of dates. Whatever else needs the rows (too many keys or
rates) reads them here the first time it asks, as before, under the same row limits."""

import copy
import time
from decimal import Decimal

from pypika import Case, Field, Table
from pypika import Query as PlainQuery
from pypika import functions as fn
from pypika.dialects import MySQLQuery, PostgreSQLQuery
from pypika.terms import LiteralValue

import frappe
from frappe import _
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
		# the amounts in one currency, when this is a Dataset's rows converted (`converted`)
		self.conversion = None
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
		# the amount columns whose currencies are listed (`ensure_currencies`)
		self.currencies_said = set()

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
		if self.conversion is not None:
			return self.read_converted_here()
		began = time.monotonic()
		doc, label = self.doc, self.read_label
		limits = datasets.read_limits()
		names, rows = datasets.dataset_rows(doc, limits.rows + 1, label, limits.timeout)
		datasets.refuse_past_cap(rows, label, limits.rows)
		datasets.check_columns(doc.columns, names, label)
		self.typed = datasets.typed_table(doc, names, rows)
		self.pushed = False
		self.qb = PlainQuery
		self._con = datasets.DatasetSource.load(self, names, rows)
		for fieldname, allowed in self.allowed.items():
			datasets.keep_allowed(self._con, fieldname, allowed)
		for name in self.bare_columns():
			# a filter written while the rows were far names it: here it is the column itself
			steps.StepSource.add_term_column(self, bare(name), "Data", Field(name))
		for made in self.made:
			if made[0] == "join":
				_kind, name, head, other, inner = made
				mapping = dict(other.key_values(inner))
				steps.StepSource.add_column(self, name, self.columns[name].fieldtype, head, mapping)
			elif made[0] == "saved":
				steps.StepSource.add_term_column(self, *made[1:])
			else:
				steps.StepSource.add_column(self, *made[1:])
		self.read |= {
			"rows": self._con.execute("SELECT count(*) FROM ds").fetchone()[0],
			"pushed": False,
		}
		self.read["seconds"] = round(self.read["seconds"] + time.monotonic() - began, 2)

	def read_converted_here(self):
		"""The converted rows read here: as the far query converts them, every column made so far
		with them, under the live read's row limit."""
		began = time.monotonic()
		label, cap = self.read_label, datasets.read_limits().rows
		names, rows = self.run_sql(f"SELECT * FROM ({self.base_sql()}) {self.quote('ds')} LIMIT {cap + 1}")
		datasets.refuse_past_cap(rows, label, cap)
		self.pushed = False
		self.qb = PlainQuery
		# the far columns beside a link are no column of the rows: made again here, as `read_here` does
		bares = {bare(name) for name in self.bare_columns()}
		kept = [i for i, name in enumerate(names) if name not in bares]
		self._con = steps.StepSource.load(
			self, [names[i] for i in kept], [[plain(row[i]) for i in kept] for row in rows]
		)
		for name in self.bare_columns():
			steps.StepSource.add_term_column(self, bare(name), "Data", Field(name))
		self.read |= {"rows": len(rows), "pushed": False}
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
		the columns made on the far side, less the rows their User Permissions leave out; its
		amounts in one currency when it is converted."""
		sql, names = self.rows_sql()
		if self.conversion is None:
			return sql
		return self.conversion.converted_sql(sql, names)

	def rows_sql(self) -> tuple[str, list[str]]:
		"""`base_sql` before any conversion, and the names of its columns."""
		q = self.quote
		exprs = {c.fieldname: self.declared_sql(c.fieldname) for c in self.doc.columns}
		for name in self.bare_columns():
			# beside it as the far table holds it, for a filter that can read its index (R482)
			exprs[bare(name)] = f"b.{q(name)}"
		joins, saved = [], []
		for i, made in enumerate(self.made):
			alias = f"m{i}"
			if made[0] == "saved":
				# a saved column of the rows, written over the columns made before it
				saved.append(made)
				continue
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
		names = list(exprs)
		if saved:
			terms = ", ".join(f"{self.term_sql(term)} AS {q(name)}" for _kind, name, _type, term in saved)
			sql = f"SELECT x.*, {terms} FROM ({sql}) x"
			names += [name for _kind, name, _type, _term in saved]
		return sql, names

	def bare_columns(self) -> list[str]:
		"""The far DocType's Link and Select columns, which the rows read with empty text as no
		value (`declared_sql`): an equality with a value that is not empty is the same on the column
		as the far table holds it, and there the far database reads its index."""
		if not self.doc.get("source_doctype"):
			return []
		return [
			c.fieldname
			for c in self.doc.columns
			if c.fieldname != self.key_column and self.types.get(c.fieldname) in ("Link", "Select")
		]

	def bare_column(self, name: str) -> str | None:
		"""The column a filter `name = value` (or `in`) is written on: `name` as the far table holds
		it, when it has one."""
		return bare(name) if name in self.bare_columns() else None

	def term_sql(self, term) -> str:
		"""A term of the engine's, in the far database's SQL."""
		builder = self.qb._builder()
		return term.get_sql(
			quote_char=builder.QUOTE_CHAR,
			secondary_quote_char=builder.SECONDARY_QUOTE_CHAR,
			dialect=builder.dialect,
		)

	def run_sql(self, sql: str) -> tuple[list[str], list]:
		began = time.monotonic()
		limits = datasets.read_limits()
		frappe.local.analytics_far_read = None
		names, rows = datasets.far_read(self.doc.data_source, sql, self.read_label, limits.timeout)
		self.read["seconds"] = round(self.read["seconds"] + time.monotonic() - began, 2)
		as_of, kept = getattr(frappe.local, "analytics_far_read", None) or (None, False)
		if kept:
			# what a card says: its oldest kept answer's time, and that it was kept
			self.read["kept"] = True
			self.read["as_of"] = min(self.read["as_of"], as_of)
			self.read["keep_results"] = self.keep_results()
		return names, rows

	def keep_results(self) -> str:
		from frappe.analytics import far_cache

		settings = datasets.source_settings(self.doc.data_source)
		return (settings and settings.get("keep_results")) or far_cache.DEFAULT_KEEP

	def run(self, query) -> list[dict]:
		if not self.pushed:
			# a query written while the rows were far, run on them here: in DuckDB's words
			sql = query.get_sql(quote_char='"', dialect=None)
			cursor = self.con.execute(sql)
			names = [d[0] for d in cursor.description]
			return [frappe._dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
		capped = query._limit is None
		cap = datasets.read_limits().rows
		if capped:
			query = query.limit(cap + 1)
		names, rows = self.run_sql(query.get_sql())
		if capped:
			datasets.refuse_past_cap(rows, self.read_label, cap)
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

	def keys_among(self, column: str, values: list[str]) -> set[str]:
		"""Asked of the far table, as many values as there are: its rows stay there (R512)."""
		if not self.pushed:
			return super().keys_among(column, values)
		if not values:
			return set()
		# compared as text, as the rows here compare keys: a far name of numbers (autoincrement)
		# refuses text left uncast
		key = LiteralValue(self.text(self.quote(column)))
		q = self.qb.from_(self.table).select(key.as_("_k")).distinct().where(key.isin(list(values)))
		return {str(r["_k"]) for r in self.run(q.limit(len(values) + 1))}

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

	def add_term_column(self, name: str, fieldtype: str, term):
		if self.pushed:
			self.made.append(("saved", name, fieldtype, term))
			return
		super().add_term_column(name, fieldtype, term)

	def converted(self, key: str, step):
		"""(why not, None), or (None, these rows with `step.field` in one currency): the rates the
		user reads join the far query as a table of the days each rate holds from, so a row
		converts there at the rate it would here (`datasets.convert_rows`), and a row that holds an
		amount with no rate stops it the same way. None when the rates are too many to send: the
		rows are read here."""
		plan = datasets.to_convert(self, step)
		if isinstance(plan, str):
			return plan, None
		to = step.convert.to
		spans = rate_spans(datasets.rate_rows(step.convert), to)
		if len(spans) > MAP_KEYS:
			return None
		conversion = Conversion(self, plan, step.date_field, to, spans)
		if gap := conversion.first_gap(step.within):
			return datasets.no_rate_words(plan.name, _(step.convert.rates), to, *gap), None
		out = copy.copy(self)
		datasets.one_currency_columns(out, self, step, plan.amounts, key)
		out.made = list(self.made)
		out.conversion = conversion
		out.table = FarTable(out)
		out._con = None
		conversion.source = out
		return None, out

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

	def ensure_currencies(self, names):
		"""Each of the amount columns `names` whose rows say their own currency lists the currencies
		of the rows the user sees that hold an amount: one far query for each column that holds the
		currency, a currency by row with a mark for each amount it holds one of. Asked only for the
		columns a filter or a value reads (each far query reads every row), never on the way in."""
		if self.conversion is not None:
			return
		by_holder = {}
		for name in names:
			c = self.result_columns.get(name) or {}
			if name not in self.currencies_said and (holder := c.get("currency_field")):
				by_holder.setdefault(holder, []).append(name)
				self.currencies_said.add(name)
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


def bare(name: str) -> str:
	"""The name of a column as the far table holds it, beside the column (`FarSource.bare_columns`):
	never a declared column's, as a fieldname has no colon."""
	return f"{name}:bare"


def plain(value):
	"""A far value as the rows here hold it: a decimal is a float, as DuckDB reads an amount."""
	return float(value) if isinstance(value, Decimal) else value


def rate_spans(rates, to: str) -> list[tuple]:
	"""The rates to `to` (`datasets.rate_rows`) as (currency, first day, day after the last or None,
	rate): on each day the latest rate from the currency on or before it, else 1 over the latest
	the other way, as `datasets.convert_rows` takes them; the last of a pair's rates on one day.
	A row of `to` itself is at 1 and needs none."""
	last = {}
	for f, t, d, rate, n in zip(
		*(rates.column(c).to_pylist() for c in ("f", "t", "d", "rate", "n")), strict=True
	):
		if (f, t, d) not in last or n > last[(f, t, d)][1]:
			last[(f, t, d)] = (rate, n)
	direct, back = {}, {}
	for (f, t, d), (rate, _n) in last.items():
		if t == to and f != to:
			direct.setdefault(f, {})[d] = rate
		elif f == to and t != to:
			back.setdefault(t, {})[d] = rate
	out = []
	for currency in sorted(set(direct) | set(back)):
		by_day, other_way = direct.get(currency, {}), back.get(currency, {})
		spans, latest, latest_back = [], None, None
		for day in sorted(set(by_day) | set(other_way)):
			latest = by_day.get(day, latest)
			latest_back = other_way.get(day, latest_back)
			rate = latest if latest is not None else 1 / latest_back
			if not spans or spans[-1][1] != rate:
				spans.append((day, rate))
		for i, (day, rate) in enumerate(spans):
			out.append((currency, day, spans[i + 1][0] if i + 1 < len(spans) else None, rate))
	return out


class Conversion:
	"""A far Dataset's amounts in one currency: each row's amount times the rate of its currency on
	its date, joined from the rates sent as literals (`rate_spans`)."""

	def __init__(self, source: FarSource, plan, date_field: str, to: str, spans: list):
		self.source = source
		self.amounts = plan.amounts
		self.currency_field = plan.currency_field
		self.currency = plan.currency
		self.date_field = date_field
		self.to = to
		self.spans = spans

	def double(self, sql: str) -> str:
		maria = self.source.db_type == MARIADB
		return f"CAST({sql} AS {'DOUBLE' if maria else 'DOUBLE PRECISION'})"

	def number(self, value: float) -> str:
		"""A rate as the same double there: written as Python writes it back, read as a double."""
		text = repr(float(value))
		if self.source.db_type != MARIADB:
			return f"CAST('{text}' AS DOUBLE PRECISION)"
		return text if "e" in text else f"{text}e0"

	def day(self, value) -> str:
		return f"DATE '{frappe.utils.getdate(value).isoformat()}'"

	def text(self, sql: str) -> str:
		# compared byte for byte, as the rows here compare a currency with its rates
		return f"BINARY {sql}" if self.source.db_type == MARIADB else sql

	def joined(self, sql: str) -> tuple[str, str, str, str]:
		"""`sql` (aliased c), and each row's rate, currency and day. The rate is a CASE on the row's
		currency, then a search of its spans' first days: a currency's spans follow one another
		from its first day on (`rate_spans`), so the latest first day on or before the row's day is
		its span. No join: the far database merges the subquery and reads the table's indexes."""
		q, lit = self.source.quote, self.source.literal
		currency = f"c.{q(self.currency_field)}" if self.currency_field else lit(self.currency)
		day = f"c.{q(self.date_field)}"
		if self.source.types.get(self.date_field) != "Date":
			# a Date column is a date already (`declared_sql`): left bare, a range on it reads its index
			day = f"CAST({day} AS DATE)"
		by_currency = {}
		for c, first, _after, r in self.spans:
			by_currency.setdefault(c, []).append((first, r))
		rate = f"CASE WHEN {self.text(currency)} = {lit(self.to)} THEN {self.number(1)}"
		for c, spans in by_currency.items():
			rate += f" WHEN {self.text(currency)} = {lit(c)} THEN {self.search(day, spans, 0, len(spans) - 1, False)}"
		return f"({sql}) c", f"{rate} END", currency, day

	def search(self, day: str, spans: list, lo: int, hi: int, bounded: bool) -> str:
		"""The rate of the span of `spans[lo:hi + 1]` that holds `day`: the latest whose first day is
		on or before it; none before the first (`bounded`: the day is known to be on or after it)."""
		if lo == hi:
			first, rate = spans[lo]
			if bounded:
				return self.number(rate)
			return f"CASE WHEN {day} >= {self.day(first)} THEN {self.number(rate)} END"
		mid = (lo + hi + 1) // 2
		return (
			f"CASE WHEN {day} >= {self.day(spans[mid][0])} THEN {self.search(day, spans, mid, hi, True)}"
			f" ELSE {self.search(day, spans, lo, mid - 1, bounded)} END"
		)

	def converted_sql(self, sql: str, names: list[str]) -> str:
		"""The rows of `sql` with each amount converted, the amount as it is beside it (M3)."""
		q = self.source.quote
		source, rate, _currency, _day = self.joined(sql)
		columns, kept = [], []
		for name in names:
			a = f"c.{q(name)}"
			if name not in self.amounts:
				columns.append(a)
				continue
			columns.append(
				f"CASE WHEN {a} IS NULL OR {a} = 0 THEN {a} ELSE {self.double(a)} * ({rate}) END AS {q(name)}"
			)
			kept.append(f"{a} AS {q(datasets.as_it_is(name))}")
		return f"SELECT {', '.join(columns + kept)} FROM {source}"

	def first_gap(self, within) -> tuple | None:
		"""(currency, day) of the first row by day, then currency, that holds an amount and has no
		rate, of the days `within` the value reads; None when every such row has one."""
		q = self.source.quote
		sql, _names = self.source.rows_sql()
		source, _rate, currency, day = self.joined(sql)
		holds = " OR ".join(f"(c.{q(a)} IS NOT NULL AND c.{q(a)} <> 0)" for a in self.amounts)
		# a row has a rate when it is in the currency read, or on or after its currency's first
		# span: the spans follow one another from there (`joined`)
		firsts = {}
		for c, first, _after, _r in self.spans:
			firsts.setdefault(c, first)
		has_rate = f"CASE WHEN {self.text(currency)} = {self.source.literal(self.to)} THEN 1"
		for c, first in firsts.items():
			has_rate += f" WHEN {self.text(currency)} = {self.source.literal(c)} AND {day} >= {self.day(first)} THEN 1"
		where = [f"({holds})", f"({has_rate} ELSE 0 END) = 0"]
		first, last = within or (None, None)
		if first:
			where.append(f"{day} >= {self.day(first)}")
		if last:
			where.append(f"{day} <= {self.day(last)}")
		# no value first, as the rows here order them; a currency named by its code is one
		order = (day, currency) if self.currency_field else (day,)
		nulls_first = ", ".join(f"CASE WHEN {t} IS NULL THEN 0 ELSE 1 END, {t}" for t in order)
		_names, rows = self.source.run_sql(
			f"SELECT {currency} AS _c, {day} AS _d FROM {source} WHERE {' AND '.join(where)}"
			f" ORDER BY {nulls_first} LIMIT 1"
		)
		return tuple(rows[0]) if rows else None
