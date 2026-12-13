# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""An earlier step's result as rows to query.

A step's spec (a name of the spec's `steps`) runs through the engine as the session user, so the
user's own permissions hold inside it. Its result is loaded into an in-memory DuckDB table `ds`,
where the next step's metrics, related values, ranges, filters and group-bys run.
"""

import datetime
from decimal import Decimal

from pypika import Order, Table
from pypika import Query as PlainQuery
from pypika import functions as fn
from pypika.analytics import RowNumber
from pypika.terms import Case, Criterion, Field, Term

import frappe
from frappe import _
from frappe.analytics.calculated import Column, is_calculated
from frappe.analytics.frappe_sites import no_column_words
from frappe.analytics.links import (
	Links,
	check_path,
	check_related,
	derived_fieldtype,
	derived_group_column,
	related_fieldtype,
	related_query,
	select_terms,
)
from frappe.analytics.spec import (
	GRAINS,
	ZERO_WHEN_EMPTY,
	AllOf,
	AnyOf,
	Filter,
	RangeGroup,
	Related,
	is_currency_code,
	leaves,
	refuse,
)
from frappe.analytics.terms import (
	MARIADB,
	POSTGRES,
	AsText,
	RowsTerm,
	aggregate_term,
	filter_criterion,
	only_columns,
	range_case,
)
from frappe.utils import get_datetime, getdate
from frappe.utils.data import get_first_day_of_the_week

# a Select keeps its options: a status grouped on a Dataset or a step reads as on its DocType
COLUMN_TYPES = {"Data", "Int", "Float", "Currency", "Date", "Datetime", "Link", "Select"}
# the operators a row with no value fails: a filter of one on a path is the keys of the rows it keeps
KEYED_OPERATORS = (
	"=",
	"!=",
	"<",
	">",
	"<=",
	">=",
	"in",
	"not in",
	"like",
	"not like",
	"between",
	"timespan",
)


def quoted(identifier: str) -> str:
	"""A DuckDB identifier, quoted so that no column name can end the quote."""
	return '"' + str(identifier).replace('"', '""') + '"'


def column_name(name: str) -> str:
	"""A column's name in a step's result: `customer.territory` becomes `customer_territory`."""
	name = frappe.scrub(str(name).replace(".", "_")) or "column"
	return name if name[0].isalpha() or name[0] == "_" else f"c_{name}"


def column_names(columns: list[dict]) -> list[str]:
	"""The column names of a step's result: `period`, a group's field name (`customer.territory`
	becomes `customer_territory`), a metric's label scrubbed."""
	names = []
	for c in columns:
		name = column_name(c["name"])
		base, n = name, 2
		while name in names:
			name = f"{base}_{n}"
			n += 1
		names.append(name)
	return names


# what a step's column keeps of how its amounts say their currency (`amount_currency`)
CURRENCY_KEYS = (
	"currency",
	"currencies",
	"currency_unread",
	"currency_field",
	"currency_by",
	"currency_group",
	"currency_apart",
)


def step_columns(result_columns: list[dict], names: list[str] | None = None) -> list[dict]:
	"""The columns of a step's result: a group keeps its fieldtype and options, so a Link stays a
	Link."""
	from frappe.analytics.datasets import links_to_a_dataset

	out = []
	names = names or column_names(result_columns)
	# a result's column says another by its name in the result; the step's rows name it as below
	by_name = {c["name"]: n for n, c in zip(names, result_columns, strict=True)}
	time = next((c for c in result_columns if c.get("kind") == "time"), None)
	for name, c in zip(names, result_columns, strict=True):
		fieldtype = c.get("fieldtype") or "Data"
		if c.get("kind") == "time":
			# an hour keeps its time
			fieldtype = "Datetime" if fieldtype == "Datetime" else "Date"
		elif fieldtype in ("Percent",):
			fieldtype = "Float"
		elif fieldtype == "Check":
			fieldtype = "Int"
		elif fieldtype not in COLUMN_TYPES:
			fieldtype = "Data"
		out.append(
			{
				"column_name": name,
				"label": c.get("label") or name,
				"fieldtype": fieldtype,
				"options": c.get("options") if fieldtype in ("Link", "Select") else None,
				# a group on a Dataset's Link column may not say so: a path through it reads that
				# Dataset's rows, never a DocType of its name
				"link_to": "Dataset"
				if links_to_a_dataset(c)
				else c.get("link_to")
				if fieldtype == "Link"
				else None,
				"ignore_user_permissions": c.get("ignore_user_permissions"),
				# a period keeps its grain: grouped again, it is still a time axis
				"interval": c.get("interval") if c.get("kind") in ("time", "column") else None,
				# a Check is read as a whole number, and said Yes or No wherever it is shown
				"check": True if c.get("fieldtype") == "Check" else None,
				**amount_currency(c, by_name),
				**level_kept(c, time, by_name),
			}
		)
	return out


def level_kept(column: dict, time: dict | None, by_name: dict) -> dict:
	"""A level read by a period (a balance or a snapshot by month) is, in the step's rows, a level
	stated for each period of that grain: a later step that sums it by a longer period reads that
	period's last one (`level_date`, the rows' period column), not their sum. A Dataset's column
	saved from such a step says so itself (`datasets.result_column`)."""
	if column.get("kind") == "column" and column.get("level_date"):
		return {k: column[k] for k in ("over_time", "grain", "level_date")}
	if column.get("kind") != "metric" or not column.get("over_time") or not time:
		return {}
	# a level's change from the period before is what moved in the period: it adds up
	if column.get("show_as"):
		return {}
	if time.get("interval") not in GRAINS:
		return {}
	return {"over_time": "snapshot", "grain": time["interval"], "level_date": by_name[time["name"]]}


def amount_currency(column: dict, by_name: dict) -> dict:
	"""How each of a result's rows says the currency of its amount, or which groups keep the
	currencies apart, named as the step's rows name their columns: a later step that shows those
	rows prints each in its own currency and keeps them apart (critic 5 A-2)."""
	out = {k: column[k] for k in ("currency", "currencies", "currency_unread") if column.get(k)}
	if field := column.get("currency_field"):
		out["currency_field"] = by_name.get(field, field)
	if by := column.get("currency_by"):
		out["currency_by"] = {**by, "field": by_name.get(by["field"], by["field"])}
	out |= {k: True for k in ("currency_group", "currency_apart") if column.get(k)}
	return out


class DuckDateTrunc(RowsTerm):
	"""The first day of the period a date falls in, on rows: in DuckDB, or in the far database a
	Dataset's query is pushed down to (`written_for`); for an hour, its start as a TIMESTAMP. Weeks
	start on System Settings' `first_day_of_the_week`, as the engine's own truncation does."""

	def __init__(self, unit: str, term: Term, alias=None):
		super().__init__(term, alias=alias)
		self.unit = unit
		self.shift = 0
		if unit == "week":
			days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
			# a week truncated starts on Monday: shift the date so the configured day lands on one
			self.shift = (7 - days.index(get_first_day_of_the_week())) % 7

	def sql(self, db, term):
		if db == MARIADB:
			return self.mariadb(term)
		if db == POSTGRES:
			return self.postgres(term)
		inner = f"CAST({term} AS DATE)"
		if self.unit == "hour":
			return f"date_trunc('hour', CAST({term} AS TIMESTAMP))"
		if self.shift:
			return (
				f"CAST(date_trunc('{self.unit}', {inner} + INTERVAL {self.shift} DAY)"
				f" - INTERVAL {self.shift} DAY AS DATE)"
			)
		return f"CAST(date_trunc('{self.unit}', {inner}) AS DATE)"

	def postgres(self, term):
		if self.unit == "hour":
			return f"date_trunc('hour', CAST({term} AS TIMESTAMP))"
		day = f"CAST({term} AS DATE)"
		if self.shift:
			return (
				f"(CAST(date_trunc('week', CAST({day} + {self.shift} AS TIMESTAMP)) AS DATE) - {self.shift})"
			)
		return f"CAST(date_trunc('{self.unit}', CAST({day} AS TIMESTAMP)) AS DATE)"

	def mariadb(self, term):
		day = f"CAST({term} AS DATE)"
		if self.unit == "hour":
			return f"DATE_ADD(CAST({day} AS DATETIME), INTERVAL HOUR({term}) HOUR)"
		if self.unit == "day":
			return day
		if self.unit == "week":
			shifted = f"DATE_ADD({day}, INTERVAL {self.shift} DAY)"
			return (
				f"DATE_SUB(DATE_SUB({shifted}, INTERVAL WEEKDAY({shifted}) DAY), INTERVAL {self.shift} DAY)"
			)
		if self.unit == "month":
			return f"DATE_SUB({day}, INTERVAL DAYOFMONTH({day}) - 1 DAY)"
		year = f"MAKEDATE(YEAR({day}), 1)"
		if self.unit == "quarter":
			return f"DATE_ADD({year}, INTERVAL QUARTER({day}) - 1 QUARTER)"
		return year


class StepSource:
	"""An earlier step's result (the engine computes it from `spec`, as the session user), held in
	an in-memory DuckDB table `ds`."""

	dialect = "duckdb"

	def __init__(self, name: str, spec, result: dict, unread_mixed=(), ways=(), names=None):
		self.name = name
		self.label = name
		self.spec = spec
		self.result = result
		# a skip keeps its reason (a filter on a record the map has no field for names its DocType)
		self.skipped_filters = [
			{**{k: v for k, v in s.items() if k != "metric"}, "via": f"{self.label}: {s['metric']}"}
			for s in result["skipped_filters"]
		]
		# a DocType's rows keep their fields' own names and paths (`engine.doctype_source`)
		names = names or column_names(result["columns"])
		self.names = names
		self.result_columns = dict(zip(names, result["columns"], strict=True))
		# when the step is refused for adding amounts of several currencies, its ways (`currency.Way`)
		self.ways = ways
		# the amount columns whose rows are in several currencies the user may not read
		self.unread_mixed = {
			n
			for n, c in self.result_columns.items()
			if c.get("kind") == "metric" and c["name"] in unread_mixed
		}
		self.columns = {c["column_name"]: frappe._dict(c) for c in step_columns(result["columns"], names)}
		self.qb = PlainQuery
		self.table = Table("ds")
		# a related value's column by its definition (`add_related`)
		self.related_made = {}
		self.con = self.load(names, result["rows"])

	def load(self, names, rows):
		import duckdb
		import pyarrow as pa

		con = duckdb.connect(":memory:", config={"enable_external_access": False})
		arrays = []
		for i, name in enumerate(names):
			fieldtype = self.columns[name].fieldtype
			values = [convert(row[i], fieldtype) for row in rows]
			arrays.append(pa.array(values, type=arrow_type(fieldtype)))
		table = pa.Table.from_arrays(arrays, names=names) if names else pa.table({})
		con.register("_result", table)
		con.execute("CREATE TABLE ds AS SELECT * FROM _result")
		con.unregister("_result")
		return con

	def period(self, unit, term):
		return DuckDateTrunc(unit, term)

	# links on a result: a Link column's record is looked up as the user, and the value
	# added as a column of `ds`

	def ensure_currencies(self, names):
		"""The currencies of the amount columns `names`, listed on their columns before they are read:
		a far Dataset lists them only when asked (`pushed.FarSource`); every other source has."""

	def keys_of(self, column: str) -> list:
		column = quoted(column)
		cursor = self.con.execute(f"SELECT DISTINCT {column} FROM ds WHERE {column} IS NOT NULL")
		return [r[0] for r in cursor.fetchall()]

	def keys_among(self, column: str, values: list[str]) -> set[str]:
		"""Which of `values` are values of `column`, compared as text."""
		if not values:
			return set()
		column = quoted(column)
		marks = ", ".join("?" for _ in values)
		cursor = self.con.execute(
			f"SELECT DISTINCT CAST({column} AS VARCHAR) FROM ds WHERE CAST({column} AS VARCHAR) IN ({marks})",
			list(values),
		)
		return {r[0] for r in cursor.fetchall()}

	def add_column(self, name: str, fieldtype: str, key: str, mapping: dict, zero=False):
		"""A new column of `ds`, its value looked up in `mapping` by the row's `key` column."""
		import pyarrow as pa

		arrow = arrow_type(fieldtype)
		name, key = quoted(name), quoted(key)
		self.con.execute(f"ALTER TABLE ds ADD COLUMN {name} {DUCK_TYPES.get(fieldtype, 'VARCHAR')}")
		if mapping:
			table = pa.Table.from_arrays(
				[
					pa.array([str(k) for k in mapping], type=pa.string()),
					pa.array([convert(v, fieldtype) for v in mapping.values()], type=arrow),
				],
				names=["k", "v"],
			)
			self.con.register("_map", table)
			self.con.execute(
				f"UPDATE ds SET {name} = _map.v FROM _map WHERE CAST(ds.{key} AS VARCHAR) = _map.k"
			)
			self.con.unregister("_map")
		if zero:
			self.con.execute(f"UPDATE ds SET {name} = 0 WHERE {name} IS NULL")

	def add_term_column(self, name: str, fieldtype: str, term):
		"""A new column of `ds`, each row's value `term` over its other columns."""
		value = term.get_sql(quote_char='"')
		self.con.execute(f"ALTER TABLE ds ADD COLUMN {quoted(name)} {DUCK_TYPES.get(fieldtype, 'VARCHAR')}")
		self.con.execute(f"UPDATE ds SET {quoted(name)} = {value}")

	def saved_column(self, name: str) -> str | None:
		"""A saved column of the Dataset these rows are, made a column of `ds`, so a path from
		another Dataset reads it as one of its columns (R481): written over the rows the user reads
		of this Dataset, from its declared columns only. None when it has no saved column `name`."""
		from frappe.analytics.datasets import path_saved_columns, saved_columns

		dataset = getattr(self, "dataset", None)
		if not dataset or name not in path_saved_columns(dataset):
			return None
		query = StepQuery(self, saved_columns(dataset))
		term = query.term(name)
		meta = query.column_meta(name)
		fieldtype = meta["fieldtype"] if meta["fieldtype"] in COLUMN_TYPES else "Data"
		if fieldtype == "Check":
			fieldtype = "Int"
		self.add_term_column(name, fieldtype, term)
		self.columns[name] = frappe._dict(
			column_name=name,
			label=meta.get("label") or name,
			fieldtype=fieldtype,
			options=meta.get("options") if fieldtype in ("Link", "Select") else None,
			currency=meta.get("currency"),
			saved=True,
		)
		return name

	def link_column(self, name: str):
		"""The Link column a path starts from, and the DocType or Dataset it links to."""
		c = self.columns.get(name)
		if not c or c.fieldtype != "Link" or not c.options:
			frappe.throw(_("{0} is not a Link column of {1}").format(name, self.label))
		return c, c.options

	def linked_column(self, path: str) -> str:
		"""`customer.territory` on a result with a Link column `customer`: the territory of each
		row's customer, read as the session user (a customer they may not read gives no value)."""
		if path in self.columns:
			return path
		check_path(path)
		head, rest = path.split(".", 1)
		c, target = self.link_column(head)
		if c.get("link_to") == "Dataset":
			return self.dataset_linked_column(path, c, target)
		links = Links(target)
		term = links.term(rest)
		column = links.column(rest)
		mapping = {}
		keys = self.keys_of(head)
		for i in range(0, len(keys), 1000):
			q = select_terms(
				target,
				["name as _k", term.as_("_v")],
				filters=[["name", "in", keys[i : i + 1000]]],
				ignore_permissions=False,
			)
			for row in links.apply(q).run(as_dict=True):
				mapping[str(row["_k"])] = row["_v"]
		fieldtype = column["fieldtype"] if column["fieldtype"] in COLUMN_TYPES else "Data"
		if column["fieldtype"] == "Check":
			fieldtype = "Int"
		self.add_column(path, fieldtype, head, mapping)
		label = frappe._dict(self.columns[head]).label or head
		self.columns[path] = frappe._dict(
			column_name=path,
			label=column["label"],
			path_label=f"{label}: {column['path_label']}",
			fieldtype=fieldtype,
			options=column["options"] if fieldtype in ("Link", "Select") else None,
		)
		return path

	def dataset_linked_column(self, path: str, c, target: str) -> str:
		"""`account.region` on rows whose Link column `account` points at the Dataset Accounts: the
		region of each row's account, from the rows of Accounts the session user reads (an account
		left out, or with no row, gives no value). Deeper paths are followed in Accounts' own rows,
		so each Dataset is read once per request whatever the path."""
		from frappe.analytics.datasets import link_source

		head, rest = path.split(".", 1)
		other = link_source(target)
		inner = other.linked_column(rest) if "." in rest else rest
		if inner not in other.columns and not other.saved_column(inner):
			frappe.throw(no_column_words(other.label, inner))
		column = other.columns[inner]
		self.add_linked(path, head, other, inner, column.fieldtype)
		self.columns[path] = frappe._dict(
			column_name=path,
			label=column.label,
			path_label=f"{c.label or head}: {column.get('path_label') or column.label}",
			fieldtype=column.fieldtype,
			options=column.options if column.fieldtype in ("Link", "Select") else None,
			link_to=column.get("link_to"),
			currency=column.get("currency"),
		)
		return path

	def add_linked(self, path: str, head: str, other: "StepSource", inner: str, fieldtype: str):
		"""The column `path`: the value `inner` of the row of `other` each row's `head` names. Of a
		Dataset whose rows stay on its far database, only the keys these rows hold are looked up
		there (`too_many_keys`): its rows are never read here (R524)."""
		keys = None
		if getattr(other, "pushed", False):
			keys = self.keys_of(head)
			too_many_keys(len(keys), self.label, other.label)
		self.add_column(path, fieldtype, head, dict(other.key_values(inner, keys)))

	def linked_keys(self, f) -> list | None:
		"""For a filter on a path into a Dataset whose rows stay on its far database (`team.region =
		North` on a Stored summary of far teams): the keys of its rows the filter keeps, asked there
		as the user reads them, at most `pushed.MAP_KEYS` (R524). These rows are then kept by their
		Link column alone, and no value of the path is looked up. None when the filter is read on a
		column of these rows: a path made already, a deeper one, more keys than a query holds, or a
		filter that a row with no value of the path would pass (`is not set`, `in` with an empty
		value), which no key of the far rows can say."""
		if getattr(self, "pushed", False) or isinstance(f, AnyOf | AllOf) or f[0] in self.columns:
			return None
		op = (f[1] or "=").lower()
		if op not in KEYED_OPERATORS and not (op == "is" and str(f[2] or "").lower() == "set"):
			return None
		values = f[2] if isinstance(f[2], list | tuple) else [f[2]]
		if op != "is" and any(v in ("", None) for v in values):
			# `in` with an empty value also keeps a row with no value (`func_in`)
			return None
		head, dot, rest = str(f[0]).partition(".")
		c = self.columns.get(head)
		if not dot or "." in rest or not c or c.fieldtype != "Link" or c.get("link_to") != "Dataset":
			return None
		from frappe.analytics import pushed
		from frappe.analytics.datasets import link_source

		other = link_source(c.options)
		if not getattr(other, "pushed", False):
			return None
		if rest not in other.columns and not other.saved_column(rest):
			frappe.throw(no_column_words(other.label, rest))
		key = Field(other.key_column)
		q = (
			other.qb.from_(other.table)
			.select(AsText(key).as_("_k"))
			.distinct()
			.where(key.notnull())
			.where(StepQuery(other, {}).condition(Filter(rest, f[1], f[2])))
		)
		rows = other.run(q.limit(pushed.MAP_KEYS + 1))
		if len(rows) > pushed.MAP_KEYS:
			# too many to write into a query: the path's values are looked up for these rows' keys
			return None
		return [r["_k"] for r in rows]

	def key_values(self, value: str, keys=None) -> list[tuple]:
		"""(each row's key as text, its `value`), of the rows with a key; of those with one of `keys`
		only, when given."""
		key = Field(self.key_column)
		q = (
			self.qb.from_(self.table)
			.select(AsText(key).as_("_k"), Field(value).as_("_v"))
			.where(key.notnull())
		)
		if keys is None:
			return [(r["_k"], r["_v"]) for r in self.run(q)]
		keys = [str(k) for k in keys]
		out = []
		for i in range(0, len(keys), 1000):
			out += [(r["_k"], r["_v"]) for r in self.run(q.where(AsText(key).isin(keys[i : i + 1000])))]
		return out

	def keys_under(self, values: list[str]) -> list:
		"""The keys of the rows of `values` and of every row under them, read as a tree by their
		`lft` and `rgt` (`datasets.tree_keys`)."""
		tree, node = self.table.as_("t"), Table("ds").as_("n")
		if getattr(self, "pushed", False):
			node = type(self.table)(self).as_("n")
		key = self.key_column
		q = (
			self.qb.from_(tree)
			.join(node)
			.on(
				(Field("lft", table=tree) >= Field("lft", table=node))
				& (Field("rgt", table=tree) <= Field("rgt", table=node))
			)
			.select(Field(key, table=tree).as_("_k"))
			.distinct()
			.where(AsText(Field(key, table=node)).isin(values))
		)
		return [r["_k"] for r in self.run(q)]

	def repeated_key(self):
		"""A key two rows hold, the first in order, or None."""
		key = Field(self.key_column)
		q = (
			self.qb.from_(self.table)
			.select(key.as_("_k"))
			.where(key.notnull())
			.groupby(key)
			.having(fn.Count("*") > 1)
			.orderby(key)
			.limit(1)
		)
		rows = self.run(q)
		return rows[0]["_k"] if rows else None

	def related_column(self, r: Related) -> str:
		"""A summary of related records for each row: of the records that point at the row's
		linked record (`via`, a Link column or a path from one). Computed as the session user."""
		made = self.related_made.get(repr(r))
		if made:
			return made
		if r.dataset:
			return self.dataset_related_column(r)
		check_related(r)
		if not r.via and getattr(self, "anchor", None):
			# a DocType's rows: the records that point at each row itself
			anchor, anchor_doctype = self.anchor
			mapping = {}
			keys = self.keys_of(anchor)
			for i in range(0, len(keys), 1000):
				for row in related_query(r, anchor_doctype, key_in=keys[i : i + 1000]).run(as_dict=True):
					mapping[str(row["_k"])] = row["_v"]
			return self.add_related(r, anchor, mapping)
		if not r.via:
			frappe.throw(
				_("A summary on {0} needs `via`: the Link column whose records the others point at").format(
					self.label
				)
			)
		anchor = self.linked_column(r.via) if "." in r.via else r.via
		_c, anchor_doctype = self.link_column(anchor)
		mapping = {}
		keys = self.keys_of(anchor)
		for i in range(0, len(keys), 1000):
			inner = related_query(r, anchor_doctype, key_in=keys[i : i + 1000])
			for row in inner.run(as_dict=True):
				mapping[str(row["_k"])] = row["_v"]
		return self.add_related(r, anchor, mapping)

	def add_related(self, r: Related, anchor: str, mapping: dict) -> str:
		"""The related value's column, by its key; a request's source is read once for every chart, so
		another value of the same key (another chart's) gets a column of its own."""
		name, n = r.key, 2
		while name in self.columns:
			name = f"{r.key}__{n}"
			n += 1
		fieldtype = related_column_type(r)
		self.add_column(name, fieldtype, anchor, mapping, zero=r.aggregate in ZERO_WHEN_EMPTY)
		self.columns[name] = frappe._dict(
			column_name=name, label=r.label or r.key, fieldtype=fieldtype, options=None
		)
		self.related_made[repr(r)] = name
		return name

	def dataset_related_column(self, r: Related) -> str:
		"""A summary of the rows of the Dataset `r.dataset` that point at each row: through `via`, a
		Link column (or a path to one), or, on a Dataset's own rows, through its key column. Its
		Link column `r.link_field` must point where the anchor is: the same Dataset or DocType. Over
		the related rows the session user reads, so a count never counts a row they cannot."""
		from frappe.analytics.datasets import link_source, source

		if r.via:
			anchor = self.linked_column(r.via) if "." in r.via else r.via
			c, anchor_target = self.link_column(anchor)
			anchor_kind = c.get("link_to") or "DocType"
		elif getattr(self, "anchor", None):
			# a DocType's rows: the Dataset's rows that point at each record
			anchor, anchor_target = self.anchor
			anchor_kind = "DocType"
		else:
			anchor = getattr(self, "key_column", None)
			if not anchor:
				frappe.throw(
					_(
						"A summary on {0} needs `via`, or {0} needs a key column: the rows of {1} point at it"
					).format(self.label, r.dataset)
				)
			# the anchor's key must name one row, as a link into it asks
			link_source(self.dataset)
			anchor_target, anchor_kind = self.dataset, "Dataset"
		related = source(f"dataset:{r.dataset}", r.dataset)
		link = related.columns.get(r.link_field)
		if (
			not link
			or link.fieldtype != "Link"
			or (link.get("link_to") or "DocType") != anchor_kind
			or link.options != anchor_target
		):
			frappe.throw(
				_("{0}.{1} is not a Link to {2}").format(r.dataset, r.link_field, anchor_target),
				title=_("Related rows"),
			)
		for f in (r.field, r.order_by):
			if f and f not in related.columns:
				frappe.throw(no_column_words(r.dataset, f))
		if r.order_by and related.columns[r.order_by].fieldtype not in ("Date", "Datetime"):
			frappe.throw(_("{0} orders the related rows by a date: {1} is not one").format(r.key, r.order_by))
		return self.add_related(r, anchor, dict(related.summary_by(r)))

	def summary_by(self, r: Related) -> list[tuple]:
		"""(the Link's value as text, the summary) of these rows, by `r.link_field`, under the related
		filters. `first` and `last`: the field of the earliest or latest row by `r.order_by`; a row
		with no date is never either, and on one date the smaller key (or value) is first and the
		larger last."""
		from frappe.analytics.links import related_saved

		saved = related_saved(r, "Dataset", r.dataset)
		for f in leaves(r.filters):
			if "." in f[0]:
				refuse(_("A filter of related records names one of their own fields: {0}").format(f[0]))
		# a filter on a column saved on the related Dataset is made on its rows here (R274: one level)
		query = StepQuery(self, saved)
		link = Field(r.link_field)
		q = self.qb.from_(self.table).where(link.notnull())
		for condition in query.conditions(r.filters):
			q = q.where(condition)
		if r.aggregate in ("first", "last"):
			direction = Order.asc if r.aggregate == "first" else Order.desc
			tie = Field(getattr(self, "key_column", None) or r.field)
			number = RowNumber().over(link).orderby(Field(r.order_by), order=direction)
			inner = q.where(Field(r.order_by).notnull()).select(
				AsText(link).as_("_k"),
				Field(r.field).as_("_v"),
				number.orderby(tie, order=direction).as_("_n"),
			)
			q = self.qb.from_(inner).select(Field("_k"), Field("_v")).where(Field("_n") == 1)
		else:
			arg = Field(r.field) if r.field else None
			q = q.select(AsText(link).as_("_k"), aggregate_term(r.aggregate, arg).as_("_v")).groupby(link)
		return [(row["_k"], row["_v"]) for row in self.run(q)]

	def run(self, query) -> list[dict]:
		sql = query.get_sql(quote_char='"')
		cursor = self.con.execute(sql)
		names = [d[0] for d in cursor.description]
		return [frappe._dict(zip(names, row, strict=True)) for row in cursor.fetchall()]

	def point_of(self, row: dict) -> dict:
		"""The point of the step's spec a row stands for, to drill one level further."""
		point = {"time": None, "group": {}}
		for name, c in self.result_columns.items():
			value = row.get(name)
			if isinstance(value, datetime.date):
				value = value.isoformat()
			if c.get("kind") == "time":
				point["time"] = value
			elif c.get("kind") == "group":
				point["group"][c["name"]] = value
		return point


class StepQuery:
	"""Queries over an earlier step's result for one metric of a spec: its aggregate by time and
	group, and the rows behind a point. A Link column's field and a related value are added to the
	result as columns when a term first names them (`StepSource.linked_column`, `related_column`)."""

	def __init__(self, source: "StepSource", derived: dict, metric=None):
		self.source = source
		self.derived = derived
		self.metric = metric
		self.made = {}  # a new column's key -> its term

	def new_column(self, d) -> Column:
		return Column(d, StepFields(self), self.derived)

	def term(self, name):
		if name in self.derived:
			d = self.derived[name]
			if is_calculated(d):
				# made in DuckDB on the rows, checked as on a DocType's (`calculated.Column`)
				if d.key not in self.made:
					column = self.new_column(d)
					# a saved column a path made a column of these rows was checked then: its name
					# is its own, not a field it would hide (R515)
					if not self.source.columns.get(d.key, {}).get("saved"):
						column.check()
					self.made[d.key] = column.term(for_filtering=False)
				return self.made[d.key]
			if isinstance(d, Related):
				return Field(self.source.related_column(d))
			if d.field in self.derived and isinstance(self.derived[d.field], RangeGroup):
				frappe.throw(_("A group in ranges cannot read another group in ranges: {0}").format(d.field))
			return range_case(self.term(d.field), d.ranges)
		if "." in name and name not in self.source.columns:
			return Field(self.source.linked_column(name))
		if name not in self.source.columns:
			frappe.throw(no_column_words(self.source.label, name))
		return Field(name)

	def conditions(self, filters):
		return [self.condition(f) for f in filters]

	def condition(self, f):
		if isinstance(f, AnyOf):
			return Criterion.any([self.condition(x) for x in f.items])
		if isinstance(f, AllOf):
			return Criterion.all([self.condition(x) for x in f.items])
		if (keys := self.source.linked_keys(f)) is not None:
			# its far rows stay there: these rows are kept by the keys of those the filter keeps
			head = AsText(self.term(f[0].split(".", 1)[0]))
			return head.isin(keys) if keys else head.isnull() & head.notnull()
		# a path's column is made by its term: its Link's target is known after
		term = self.term(f[0])
		if (bare := self.bare_term(f)) is not None:
			term = bare
		column = self.source.columns.get(f[0])
		target = column.options if column and column.fieldtype == "Link" else None
		# a step's rows are not in the site's database: its tree is read here
		return filter_criterion(term, f[1], f[2], self.fieldtype_of(f[0]), target, names=True)

	def bare_term(self, f):
		"""A far Dataset's column as its table holds it, for `= value` or `in values` where no value
		is empty: the same rows, and the far database reads the column's index (R482)."""
		bare_column = getattr(self.source, "bare_column", None)
		if bare_column is None or f[0] in self.derived or f[1] not in ("=", "in"):
			return None
		values = f[2] if f[1] == "in" else [f[2]]
		if not isinstance(values, list | tuple) or not values:
			return None
		if not all(isinstance(v, str) and v for v in values):
			return None
		name = bare_column(f[0])
		return Field(name) if name else None

	def fieldtype_of(self, name) -> str | None:
		if name in self.derived:
			d = self.derived[name]
			return self.new_column(d).fieldtype_of_result() if is_calculated(d) else derived_fieldtype(d)
		if "." in name and name not in self.source.columns:
			self.source.linked_column(name)
		column = self.source.columns.get(name)
		return column.fieldtype if column else None

	def column_meta(self, name):
		if name in self.derived:
			d = self.derived[name]
			if is_calculated(d):
				self.term(name)
				return self.new_column(d).column()
			return derived_group_column(d)
		if "." in name and name not in self.source.columns:
			self.source.linked_column(name)
		c = self.source.columns[name]
		column = {
			"name": name,
			"label": c.label or name,
			"kind": "group",
			"fieldtype": "Check" if c.get("check") else c.fieldtype,
			"options": c.options,
		}
		if c.get("interval"):
			# the step's period, grouped again (a filter on its result): a time column of its grain
			column |= {"kind": "time", "interval": c.interval}
		if c.get("path_label"):
			column["path_label"] = c.path_label
		if c.get("ignore_user_permissions"):
			column["ignore_user_permissions"] = 1
		return column

	def select(self, *terms):
		return self.source.qb.from_(self.source.table).select(*terms)

	def aggregate(self, filters, interval: str | None, group_by, only=None) -> list[dict]:
		"""The metric by the period of `interval` and the groups `group_by`, over the rows `filters`
		keep: `_period`, `_g<i>` and `_value`. With `only` (a count or a sum's own filters), every
		group of those rows, its value of the rows `only` keeps too, and how many those are (`_n`):
		one query where a group with none is kept as 0 (`engine.keeps_empty_groups`)."""
		metric = self.metric
		select, groups = [], []
		if interval:
			period = self.source.period(interval, self.term(metric.date_field))
			select.append(period.as_("_period"))
			groups.append(period)
		for i, g in enumerate(group_by):
			term = self.term(g.key)
			select.append(term.as_(f"_g{i}"))
			groups.append(self.term(g.key))
		arg = self.term(metric.field) if metric.field else None
		if only:
			kept = Criterion.all(self.conditions(only))
			select.append(fn.Count(Case().when(kept, 1)).as_("_n"))
			arg = Case().when(kept, arg if arg is not None else 1)
		select.append(aggregate_term(metric.aggregate, arg).as_("_value"))
		q = self.select(*select)
		for condition in self.conditions(filters):
			q = q.where(condition)
		if groups:
			q = q.groupby(*groups)
		return self.source.run(q.limit(0) if only_columns() else q)

	def rows(
		self, filters, fields: list[str], start=0, limit=50, order_by=None, order="desc"
	) -> tuple[list, int]:
		terms = [self.term(f).as_(f) for f in fields]
		if only_columns():
			return [], 0
		q = self.select(*terms)
		count = self.select(fn.Count("*").as_("_n"))
		for condition in self.conditions(filters):
			q = q.where(condition)
			count = count.where(condition)
		# no value last either way, as DuckDB orders: MariaDB and Postgres put it first one way each
		for by, direction in order_by or ():
			term = self.term(by)
			q = q.orderby(Case().when(term.isnull(), 1).else_(0))
			q = q.orderby(term, order=Order.asc if direction == "asc" else Order.desc)
		# every column breaks ties, so pages neither repeat nor skip a row
		sorted_by = {by for by, _d in order_by or ()}
		for f in fields:
			if f not in sorted_by:
				q = q.orderby(Case().when(Field(f).isnull(), 1).else_(0), Field(f))
		q = q.limit(limit).offset(start)
		total = self.source.run(count)[0]["_n"]
		return self.source.run(q), total


class StepFields:
	"""What a new column (`calculated.Column`) asks of the rows it is made on, for a step's or a
	Dataset's rows in DuckDB: a column, a path through a Link column, or another value the spec
	makes, by the same names as on a DocType's rows."""

	dialect = "duckdb"

	def __init__(self, query: StepQuery):
		self.query = query
		self.source = query.source
		self.doctype = query.source.label

	def has(self, name: str) -> bool:
		if name in self.source.columns:
			return True
		if "." not in name:
			return False
		try:
			self.source.linked_column(name)
			return True
		except frappe.ValidationError:
			frappe.clear_last_message()
			return False

	def fieldtype_of(self, name: str, derived: dict) -> str:
		fieldtype = self.query.fieldtype_of(name)
		c = self.source.columns.get(name)
		return "Check" if c and c.get("check") else fieldtype

	def column(self, name: str) -> dict:
		if name not in self.source.columns:
			self.source.linked_column(name)
		c = self.source.columns[name]
		return {
			"fieldtype": c.fieldtype,
			"options": c.options,
			"label": c.label or name,
			"path_label": c.get("path_label") or c.label or name,
		}

	def field_term(self, name: str, derived: dict, *, for_filtering: bool = False):
		return self.query.term(name)

	def condition(self, item, derived: dict, *, for_filtering: bool = True):
		return self.query.condition(item)

	def currency_path_of(self, name: str | None, derived: dict) -> str | None:
		"""The column a row's currency of an amount is read from, or its one code."""
		if name in derived:
			d = derived[name]
			return self.query.new_column(d).currency_path() if is_calculated(d) else None
		c = self.source.columns.get(name)
		return (c.get("currency_field") or c.get("currency")) if c else None

	def currency_said(self, said: str) -> str:
		if is_currency_code(said):
			return said
		c = self.source.columns.get(said)
		if c and c.fieldtype == "Link" and c.options == "Currency":
			return said
		if c and (path := self.currency_path_of(said, {})):
			return path
		frappe.throw(
			_(
				"{0} does not say a currency: name a currency, a Link to Currency, or an amount that says its own"
			).format(frappe.bold(said)),
			title=_("Currency"),
		)

	def period(self, unit: str, term):
		return DuckDateTrunc(unit, term)


# a column's type in DuckDB, by its fieldtype; text for any other
DUCK_TYPES = {
	"Date": "DATE",
	"Datetime": "TIMESTAMP",
	"Int": "BIGINT",
	"Float": "DOUBLE",
	"Currency": "DOUBLE",
}


def arrow_type(fieldtype):
	import pyarrow as pa

	return {
		"Date": pa.date32(),
		"Datetime": pa.timestamp("us"),
		"Int": pa.int64(),
		"Float": pa.float64(),
		"Currency": pa.float64(),
	}.get(fieldtype, pa.string())


def convert(value, fieldtype):
	if value is None or value == "":
		return None
	if fieldtype == "Date":
		return getdate(value)
	if fieldtype == "Datetime":
		return get_datetime(value)
	if fieldtype == "Int":
		return int(value)
	if fieldtype in ("Float", "Currency"):
		return float(value)
	if isinstance(value, Decimal):
		value = float(value)
	return str(value)


def related_column_type(r: Related) -> str:
	fieldtype = related_fieldtype(r)
	return fieldtype if fieldtype in COLUMN_TYPES else "Float"


def too_many_keys(count: int, label: str, other: str):
	"""R524: a column of a far Dataset is looked up for at most as many keys of rows here as a live
	read may give rows (in batches of `KEYS_AT_ONCE`); past them it is refused in words, never read
	here whole nor left out."""
	from frappe.analytics.datasets import read_limits

	cap = read_limits().rows
	if count > cap:
		frappe.throw(
			_("{0} holds more than {1} keys of {2}, whose rows stay on its database: filter it first").format(
				frappe.bold(label), cap, frappe.bold(other)
			),
			title=_("Link"),
		)
