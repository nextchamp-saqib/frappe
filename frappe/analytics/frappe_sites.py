# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A Data Source that is a Frappe site (`mvp/frappe-site-source-design.md`, F1 to F3).

A MariaDB or Postgres Data Source whose database holds `tabDocType` and `tabDocField` is a Frappe
site. Its metadata is read from its own tables over the same read-only connection, merged as the
far site's `get_meta` merges it (DocField, then Custom Field, then Property Setter), and every
column a far version may lack is asked of `information_schema` first.

A picked DocType becomes a Table Dataset that names it (`source_doctype`, and for a child table its
parent, `source_parent_doctype`): its columns come from the far fields, its Links point at the same
source's Datasets, its key is `name` and its title the DocType's title field. The engine reads it as
any Table Dataset. A sync keeps it in step: the far site owns each column's label, type and
options; the central person owns which columns are shown, the roles, the description and how rows
are kept. A far field that goes is said in words wherever it is named, never read as nothing.

What the sync knows of each far field is kept on the Dataset in `source_fields`, a JSON list of
`{fieldname, label, fieldtype, options, state, column?, why?, via?, field?, in_standard_filter?}`, `state` one of:
`column` (a column now), `hidden` (left out by the person, or by the width rule, and offered
back), `left_out` (a kind not carried: long text, files), `derived` (a column read through Links in
the far database, the currency of an amount), `gone` (gone from the far site). A field the far form
hides is a column: the site reads it too."""

import json
import re
import time

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

# the tables a Frappe site's metadata is in, and the columns read of each when the table has them
META = {
	"tabDocType": (
		"name",
		"module",
		"istable",
		"issingle",
		"is_virtual",
		"is_submittable",
		"is_tree",
		"title_field",
		"custom",
		"description",
	),
	"tabDocField": (
		"parent",
		"parenttype",
		"idx",
		"fieldname",
		"label",
		"fieldtype",
		"options",
		"hidden",
		"is_virtual",
		"in_standard_filter",
	),
	"tabCustom Field": (
		"dt",
		"idx",
		"fieldname",
		"label",
		"fieldtype",
		"options",
		"hidden",
		"is_virtual",
		"in_standard_filter",
	),
	"tabProperty Setter": ("doc_type", "doctype_or_field", "field_name", "property", "value"),
	"tabModule Def": ("name", "app_name"),
	"tabInstalled Application": ("app_name", "app_version", "idx"),
}
# without these a database is not a Frappe site
NEEDED = {"tabDocType": ("name", "module"), "tabDocField": ("parent", "fieldname", "fieldtype")}
# the properties a Property Setter may change that this reads
FIELD_PROPERTIES = ("label", "fieldtype", "options", "hidden", "in_standard_filter")
# the properties that are a yes or no
FLAGS = ("hidden", "in_standard_filter")
DOCTYPE_PROPERTIES = ("title_field",)

# far fieldtype -> Dataset column fieldtype
PLAIN = {
	"Data": "Data",
	"Small Text": "Data",
	"Text": "Data",
	"Read Only": "Data",
	"Phone": "Data",
	"Autocomplete": "Data",
	"Color": "Data",
	"Time": "Data",
	"Dynamic Link": "Data",
	"Int": "Int",
	"Float": "Float",
	"Percent": "Float",
	"Rating": "Float",
	"Duration": "Float",
	"Check": "Check",
	"Date": "Date",
	"Datetime": "Datetime",
	"Select": "Select",
}
# kept out by default: the heaviest to move, rarely grouped (long text), or no value to chart
LEFT_OUT = {
	"Long Text": "long",
	"Text Editor": "long",
	"HTML Editor": "long",
	"Markdown Editor": "long",
	"Code": "long",
	"JSON": "long",
	"Attach": "file",
	"Attach Image": "file",
	"Signature": "file",
	"Barcode": "file",
	"Password": "secret",
	"Geolocation": "long",
	"Icon": "file",
}
# fields with no value of their own
NO_VALUE = {
	"Section Break",
	"Column Break",
	"Tab Break",
	"HTML",
	"Button",
	"Image",
	"Fold",
	"Heading",
	"Table",
	"Table MultiSelect",
}
# a DocType this wide shows a new far field hidden
WIDE = 60
# a DocType's name, as Frappe allows it, safe inside a quoted SQL text
DOCTYPE_NAME = re.compile(r"[^\\\x00'\"`]{1,140}")
CACHE_SECONDS = 600


class NotAFrappeSite(frappe.ValidationError):
	pass


def standard_columns(meta: dict, parent: str | None) -> list[dict]:
	"""The columns every DocType's table has, as the far site names them."""
	out = [
		{"fieldname": "name", "label": _("ID"), "fieldtype": "Data"},
		{"fieldname": "owner", "label": _("Created By"), "fieldtype": "Link", "options": "User"},
		{"fieldname": "creation", "label": _("Created On"), "fieldtype": "Datetime"},
		{"fieldname": "modified", "label": _("Last Updated On"), "fieldtype": "Datetime"},
	]
	if meta.get("is_submittable"):
		out.append({"fieldname": "docstatus", "label": _("Document Status"), "fieldtype": "Int"})
	if meta.get("is_tree"):
		out += [
			{"fieldname": "lft", "label": _("Left"), "fieldtype": "Int"},
			{"fieldname": "rgt", "label": _("Right"), "fieldtype": "Int"},
		]
	if parent:
		out += [
			{"fieldname": "parent", "label": _(parent), "fieldtype": "Link", "options": parent},
			{"fieldname": "idx", "label": _("Row"), "fieldtype": "Int"},
		]
	return out


# -- reading the far site


def connection(source: str):
	"""An open connection to the Data Source `source`, and its kind."""
	from frappe.analytics import datasets, sources

	kind = sources.kind(datasets.source_type(source))
	con = datasets.source_connection(source, _("Data Source {0}").format(frappe.bold(source)))
	return kind, con


def current_schema(con) -> str:
	return "database()" if con.db_type == "mariadb" else "current_schema()"


def text(value: str) -> str:
	"""A SQL text of a name this module put together itself (a table's or a DocType's)."""
	if not DOCTYPE_NAME.fullmatch(value or ""):
		frappe.throw(_("{0} is not a DocType's name").format(frappe.bold(value)))
	return "'" + value + "'"


def read(kind, con, sql: str) -> list[dict]:
	from frappe.analytics import datasets

	names, rows = kind.read(con, sql, datasets.TIMEOUT)
	return [dict(zip(names, r, strict=False)) for r in rows]


def table_columns(kind, con, tables) -> dict[str, set[str]]:
	"""The columns each of `tables` has in the far database, by table: none for a table it lacks."""
	tables = sorted(set(tables))
	out = {t: set() for t in tables}
	if not tables:
		return out
	rows = read(
		kind,
		con,
		f"""select table_name as t, column_name as c from information_schema.columns
		where table_schema = {current_schema(con)} and table_name in ({", ".join(text(t) for t in tables)})""",
	)
	lower = {t.lower(): t for t in tables}
	for r in rows:
		# MariaDB may give the table's name in another case
		t = r["t"] if r["t"] in out else lower.get(str(r["t"]).lower())
		if t:
			out[t].add(r["c"])
	return out


def is_frappe_site(kind, con) -> bool:
	"""Whether the database holds a Frappe site's DocTypes: its DocType and DocField tables."""
	have = table_columns(kind, con, NEEDED)
	return all(set(cols) <= have[t] for t, cols in NEEDED.items())


def can_read_secrets(kind, con) -> bool:
	"""Whether the account can read `__Auth`, where the site keeps its encrypted secrets."""
	try:
		kind.read(con, f"select 1 from {kind.quote('__Auth')} where 1 = 0", 5)
	except Exception:
		frappe.clear_last_message()
		return False
	return True


def read_metadata(kind, con) -> dict:
	"""The far site's DocTypes, each with its fields merged as its own `get_meta` merges them, its
	module's app, and about how many rows its table has; and its installed apps. Columns an older
	version lacks are left out of each read."""
	began = time.monotonic()
	have = table_columns(kind, con, META)
	if not all(set(cols) <= have[t] for t, cols in NEEDED.items()):
		raise NotAFrappeSite(_("its database holds no Frappe site: it has no DocType tables"))

	def rows_of(table, where=""):
		cols = [c for c in META[table] if c in have[table]]
		if not cols:
			return []
		return read(
			kind,
			con,
			f"select {', '.join(kind.quote(c) for c in cols)} from {kind.quote(table)} {where}",
		)

	apps_of_module = {r["name"]: r.get("app_name") for r in rows_of("tabModule Def")}
	doctypes = {}
	for r in rows_of("tabDocType"):
		doctypes[r["name"]] = {
			"name": r["name"],
			"module": r.get("module"),
			"app": apps_of_module.get(r.get("module")),
			"istable": cint(r.get("istable")),
			"issingle": cint(r.get("issingle")),
			"is_virtual": cint(r.get("is_virtual")),
			"is_submittable": cint(r.get("is_submittable")),
			"is_tree": cint(r.get("is_tree")),
			"title_field": r.get("title_field") or None,
			"custom": cint(r.get("custom")),
			"description": r.get("description") or None,
			"fields": [],
		}
	where = "where parenttype = 'DocType'" if "parenttype" in have["tabDocField"] else ""
	fields = rows_of("tabDocField", where)
	fields.sort(key=lambda f: cint(f.get("idx")))
	for f in fields:
		if d := doctypes.get(f["parent"]):
			d["fields"].append(field_of(f))
	custom = rows_of("tabCustom Field")
	custom.sort(key=lambda f: cint(f.get("idx")))
	for f in custom:
		d = doctypes.get(f.get("dt"))
		if d and f.get("fieldname") and not any(x["fieldname"] == f["fieldname"] for x in d["fields"]):
			d["fields"].append(field_of(f))
	for p in rows_of("tabProperty Setter"):
		d = doctypes.get(p.get("doc_type"))
		if not d:
			continue
		prop, value = p.get("property"), p.get("value")
		if p.get("doctype_or_field") == "DocType" and prop in DOCTYPE_PROPERTIES:
			d[prop] = value or None
		elif p.get("doctype_or_field") == "DocField" and prop in FIELD_PROPERTIES:
			for f in d["fields"]:
				if f["fieldname"] == p.get("field_name"):
					f[prop] = cint(value) if prop in FLAGS else value
	apps = rows_of("tabInstalled Application")
	apps.sort(key=lambda a: cint(a.get("idx")))
	from frappe.analytics import datasets

	rows = {}
	try:
		with_rows = kind.schema(con, "table_rows")
		rows = {name: n for name, n in with_rows if str(name).startswith("tab")}
	except Exception:
		frappe.clear_last_message()
	for d in doctypes.values():
		table = "tab" + d["name"]
		d["rows"] = rows.get(table)
		d["has_table"] = table in rows if rows else None
	return {
		"apps": [{"app": a.get("app_name"), "version": a.get("app_version")} for a in apps],
		"doctypes": doctypes,
		"seconds": round(time.monotonic() - began, 2),
		"read_on": str(now_datetime()),
	}


def field_of(f: dict) -> dict:
	return {
		"fieldname": f.get("fieldname"),
		"label": f.get("label") or None,
		"fieldtype": f.get("fieldtype"),
		"options": f.get("options") or None,
		"hidden": cint(f.get("hidden")),
		"is_virtual": cint(f.get("is_virtual")),
		# a field the far site's list filters by: a dashboard offers it through a Link
		"in_standard_filter": cint(f.get("in_standard_filter")),
	}


def metadata(source: str, fresh: bool = False) -> dict:
	"""The far site's metadata, read at most once in ten minutes unless `fresh`."""
	key = f"analytics_site_metadata:{source}"
	if not fresh and (kept := frappe.cache.get_value(key)):
		return kept
	kind, con = connection(source)
	try:
		meta = read_metadata(kind, con)
	finally:
		kind.close(con)
	frappe.cache.set_value(key, meta, expires_in_sec=CACHE_SECONDS)
	# kept past the metadata's ten minutes: a page shows them while the site cannot be reached
	frappe.cache.set_value(
		f"analytics_site_rows:{source}", {n: d.get("rows") for n, d in meta["doctypes"].items()}
	)
	return meta


def last_rows(source: str) -> dict:
	"""Each DocType's rows as the far site last counted them; empty before a first read."""
	return frappe.cache.get_value(f"analytics_site_rows:{source}") or {}


def forget_metadata(source: str):
	frappe.cache.delete_value(f"analytics_site_metadata:{source}")


def apps_text(meta: dict) -> str:
	return "\n".join(f"{a['app']} {a['version'] or ''}".strip() for a in meta["apps"] if a["app"])


# -- what a DocType becomes


def offered(d: dict) -> bool:
	"""A DocType a Dataset can read: one with a table of rows."""
	return not d["issingle"] and not d["is_virtual"] and d.get("has_table") is not False


def children_of(meta: dict, doctype: str) -> list[dict]:
	"""The child tables of a DocType: each child DocType once, with the label of its first field."""
	out, seen = [], set()
	for f in meta["doctypes"][doctype]["fields"]:
		child = meta["doctypes"].get(f["options"] or "")
		if f["fieldtype"] in ("Table", "Table MultiSelect") and child and child["name"] not in seen:
			if offered(child):
				seen.add(child["name"])
				out.append({"name": child["name"], "label": f["label"] or child["name"]})
	return out


def dataset_name(source: str, doctype: str, parent: str | None = None) -> str:
	"""`Sales Invoice (ERP)`; a child table under one parent `Sales Taxes and Charges of Sales
	Invoice (ERP)`, unless the child's own name starts with its parent's."""
	if parent and not doctype.startswith(parent):
		return _("{0} of {1} ({2})").format(doctype, parent, source)
	return f"{doctype} ({source})"


def made_datasets(source: str) -> dict[tuple, str]:
	"""The Datasets that read the source's DocTypes, by (DocType, parent DocType or None)."""
	rows = frappe.get_all(
		"Dataset",
		filters={"data_source": source, "source_doctype": ["is", "set"]},
		fields=["name", "source_doctype", "source_parent_doctype"],
	)
	return {(r.source_doctype, r.source_parent_doctype or None): r.name for r in rows}


def plan(meta: dict, doctype: str, parent: str | None, columns: dict[str, set], made: dict) -> dict:
	"""What a DocType becomes as a Dataset: its columns, in the far order, and what is known of each
	far field (`source_fields`), its title column. `columns`: the far tables' columns, by table;
	`made`: the source's Datasets by (DocType, parent), the one planned among them."""
	d = meta["doctypes"][doctype]
	table = "tab" + doctype
	has = columns.get(table) or set()
	parent_meta = meta["doctypes"].get(parent) if parent else None
	far = list(standard_columns(d, parent))
	for f in d["fields"]:
		if f["fieldtype"] in NO_VALUE or f["is_virtual"] or not f["fieldname"]:
			continue
		far.append(f)
	from frappe.analytics.datasets import nameable

	entries, fieldnames = [], set()
	for f in far:
		if f["fieldname"] in fieldnames:
			continue
		fieldnames.add(f["fieldname"])
		entry = {
			"fieldname": f["fieldname"],
			"label": f.get("label") or frappe.unscrub(f["fieldname"]),
			"fieldtype": f["fieldtype"],
			"options": f.get("options") or None,
		}
		if f.get("in_standard_filter"):
			entry["in_standard_filter"] = 1
		entries.append(entry)
		if not nameable(f["fieldname"]):
			entry |= {"state": "left_out", "why": "name"}
		elif f["fieldname"] not in has:
			entry |= {"state": "left_out", "why": "no column"}
		elif f["fieldtype"] in LEFT_OUT:
			entry |= {"state": "left_out", "why": LEFT_OUT[f["fieldtype"]]}
		elif f["fieldtype"] not in PLAIN and f["fieldtype"] not in ("Link", "Currency"):
			entry |= {"state": "left_out", "why": "kind"}
		else:
			# a field the far form hides is still read, grouped and filtered on the site (an invoice's
			# Customer Group, an item's Item Group): only the person hides a column here
			entry["state"] = "column"
	by_name = {e["fieldname"]: e for e in entries}

	def link_target(target: str | None) -> str | None:
		return made.get((target, None)) if target else None

	derived = []
	for e in entries:
		if e["state"] not in ("column", "hidden"):
			continue
		ft = e["fieldtype"]
		column = {"fieldname": e["fieldname"], "label": e["label"]}
		if ft == "Link":
			target = link_target(e["options"])
			column |= (
				{"fieldtype": "Link", "link_to": "Dataset", "options": target}
				if target
				else {"fieldtype": "Data"}
			)
		elif ft == "Currency":
			holder = currency_holder(e, by_name, meta, d, parent_meta, has, derived, made)
			column |= {"fieldtype": "Currency", "options": holder} if holder else {"fieldtype": "Float"}
		elif ft == "Select":
			options = "\n".join(o for o in (e["options"] or "").split("\n") if o.strip())
			column |= {"fieldtype": "Select", "options": options or None}
		else:
			column["fieldtype"] = PLAIN[ft]
		e["column"] = column
	for x in derived:
		if x["fieldname"] not in by_name:
			entries.append(x)
			by_name[x["fieldname"]] = x
	title = d.get("title_field")
	return {
		"entries": entries,
		"title_column": title
		if title and title != "name" and by_name.get(title, {}).get("state") == "column"
		else None,
		"description": d.get("description"),
	}


def currency_holder(e, by_name, meta, d, parent_meta, has, derived, made) -> str | None:
	"""The column that says an amount's currency, as the far site finds it: a field of the row, of
	its parent row (a child's `currency`), or the three-part `Company:company:default_currency`
	read through the Link. Through a Link whose target is a Dataset of the source, it is that path
	(`company.default_currency`, `parent.currency`), as a DocField's options read on the site: a
	filter or a group on the company then says the currency. Else a `derived` column, read in the
	far database."""
	options = (e["options"] or "").strip()
	if not options:
		return None
	parent_ds = made.get((parent_meta["name"], None)) if parent_meta else None
	parts = options.split(":")
	if len(parts) == 1:
		holder = by_name.get(options)
		if (
			holder
			and holder["state"] in ("column", "hidden")
			and holder["fieldtype"] in ("Link", "Data", "Select", "Read Only")
		):
			# the amount needs it: it is read even if hidden on the far site
			holder["state"] = "column"
			return options
		if parent_meta and has_field(parent_meta, options):
			if parent_ds and dataset_has(parent_ds, options):
				return f"parent.{options}"
			return add_derived(derived, options, [("parent", parent_meta["name"])], options, by_name)
		return None
	if len(parts) != 3:
		return None
	target, link, field = parts
	if not (meta["doctypes"].get(target) and has_field(meta["doctypes"][target], field)):
		return None
	target_ds = made.get((target, None))
	name = f"{link}_{field}"
	if link in has and has_field(d, link):
		own = by_name.get(link)
		if (
			target_ds
			and own
			and own["fieldtype"] == "Link"
			and own["options"] == target
			and own["state"] in ("column", "hidden")
			and dataset_has(target_ds, field)
		):
			own["state"] = "column"
			return f"{link}.{field}"
		return add_derived(derived, name, [(link, target)], field, by_name)
	if parent_meta and has_field(parent_meta, link):
		if target_ds and parent_ds and dataset_has(parent_ds, link, "Link") and dataset_has(target_ds, field):
			return f"parent.{link}.{field}"
		return add_derived(derived, name, [("parent", parent_meta["name"]), (link, target)], field, by_name)
	return None


def dataset_has(dataset: str, fieldname: str, fieldtype: str | None = None) -> bool:
	"""Whether a Dataset of the source has the column `fieldname` (of `fieldtype`)."""
	filters = {"parenttype": "Dataset", "parent": dataset, "fieldname": fieldname}
	if fieldtype:
		filters["fieldtype"] = fieldtype
	return bool(frappe.db.exists("Dataset Column", filters))


def has_field(d: dict, fieldname: str) -> bool:
	return any(f["fieldname"] == fieldname and not f["is_virtual"] for f in d["fields"])


def add_derived(derived: list, name: str, via: list, field: str, by_name: dict) -> str | None:
	from frappe.analytics.datasets import nameable

	if not nameable(name) or (name in by_name and by_name[name].get("state") != "derived"):
		return None
	if not any(x["fieldname"] == name for x in derived):
		derived.append(
			{
				"fieldname": name,
				"label": frappe.unscrub(name),
				"fieldtype": "Data",
				"options": None,
				"state": "derived",
				"via": [list(v) for v in via],
				"field": field,
				"column": {"fieldname": name, "label": frappe.unscrub(name), "fieldtype": "Data"},
			}
		)
	return name


# -- reading a Dataset of a DocType


def entries_of(doc) -> list[dict]:
	return json.loads(doc.get("source_fields") or "[]")


def doctype_query(doc, label: str) -> str:
	"""`select <its columns> from tab<DocType> t`, a child's only of its parent's rows, each derived
	column read through its Links in the far database."""
	from frappe.analytics import datasets, sources

	kind = sources.kind(datasets.source_type(doc.data_source))
	q = kind.quote
	derived = {e["fieldname"]: e for e in entries_of(doc) if e.get("state") == "derived"}
	parts = []
	for c in doc.columns:
		if e := derived.get(c.fieldname):
			parts.append(f"{lookup(q, e['via'], e['field'])} as {q(c.fieldname)}")
		else:
			parts.append(f"t.{q(c.fieldname)}")
	sql = f"select {', '.join(parts) or '*'} from {q('tab' + doc.source_doctype)} t"
	if doc.get("source_parent_doctype"):
		sql += f" where t.{q('parenttype')} = {text(doc.source_parent_doctype)}"
	return sql


def lookup(q, via: list, field: str) -> str:
	"""A value read through Links: `[["company", "Company"]]`, `default_currency` is the default
	currency of each row's company."""
	expr = f"t.{q(via[0][0])}"
	for i, (_link, target) in enumerate(via):
		wanted = via[i + 1][0] if i + 1 < len(via) else field
		expr = f"(select {q(wanted)} from {q('tab' + target)} where {q('name')} = {expr})"
	return expr


def gone_words(dataset: str, fieldname: str) -> str | None:
	"""R252 for a far field: "Sales Invoice (ERP) reads Remarks, which ERP no longer has on Sales
	Invoice"; for one the Dataset leaves out, where it is offered. None for any other column."""
	if not dataset or not frappe.db.exists("Dataset", dataset, cache=True):
		return None
	doc = frappe.get_cached_doc("Dataset", dataset)
	if not doc.get("source_doctype"):
		return None
	entry = next((e for e in entries_of(doc) if e["fieldname"] == fieldname), None)
	if not entry:
		return None
	if entry["state"] == "gone":
		return _("{0} reads {1}, which {2} no longer has on {3}").format(
			frappe.bold(dataset), frappe.bold(entry["label"]), doc.data_source, doc.source_doctype
		)
	if entry["state"] == "hidden":
		return _("{0} leaves out {1}: add it back on the Dataset's page").format(
			frappe.bold(dataset), frappe.bold(entry["label"])
		)
	return None


def preview(dataset: str, fieldnames: list[str] | None) -> dict:
	"""A DocType's Dataset's first rows, for its page: the columns it names that the Dataset may
	read (its own and those it offers back), in that order."""
	from frappe.analytics import datasets

	datasets.only_writers()
	doc = frappe.get_doc("Dataset", dataset)
	can = {
		e["fieldname"]: e["column"]
		for e in entries_of(doc)
		if e["state"] in ("column", "hidden", "derived") and e.get("column")
	}
	wanted = [f for f in fieldnames or [c.fieldname for c in doc.columns] if f in can]
	doc.set("columns", [])
	for f in wanted:
		doc.append("columns", can[f])
	began = time.monotonic()
	label = _("Dataset {0}").format(frappe.bold(dataset))
	_names, rows = datasets.dataset_rows(doc, datasets.MAX_ROWS + 1, label)
	datasets.refuse_past_cap(rows, label)
	return {
		"columns": [dict(can[f]) for f in wanted],
		"left_out": [],
		"rows": [list(r) for r in rows[: datasets.SAMPLE]],
		"total": len(rows),
		"seconds": round(time.monotonic() - began, 2),
		"reads": [],
	}


def no_column_words(dataset: str, name: str) -> str:
	"""`<Dataset> has no column <name>`; for a far field gone or left out, which (`gone_words`)."""
	return gone_words(dataset, name) or _("{0} has no column {1}").format(dataset, frappe.bold(name))


# -- making and syncing


def check_site(source: str):
	from frappe.analytics import datasets

	datasets.only_writers()
	if not frappe.db.get_value("Data Source", source, "frappe_site"):
		frappe.throw(
			_("Data Source {0} is not a Frappe site: test its connection first").format(frappe.bold(source)),
			title=_("Data Source"),
		)


def doctype_list(source: str, fresh: bool = False) -> dict:
	"""The far site's DocTypes a Dataset can read, by app and module, each with about how many rows
	it has, its child tables and the Dataset already made of it."""
	check_site(source)
	meta = metadata(source, fresh)
	made = made_datasets(source)

	def linkable(f: dict) -> bool:
		t = meta["doctypes"].get(f["options"]) if f["fieldtype"] == "Link" else None
		return bool(t) and offered(t) and not t["istable"]

	out = []
	for d in meta["doctypes"].values():
		if d["istable"] or not offered(d):
			continue
		out.append(
			{
				"name": d["name"],
				"module": d["module"],
				"app": d["app"],
				"rows": d.get("rows"),
				"custom": d["custom"],
				"dataset": made.get((d["name"], None)),
				"links": sorted({f["options"] for f in d["fields"] if linkable(f)}),
				# the Links the far site's own list filters by: what a pick brings along
				"filter_links": sorted(
					{
						f["options"]
						for f in d["fields"]
						if linkable(f) and f.get("in_standard_filter") and not f.get("hidden")
					}
				),
				"children": [
					{
						**c,
						"rows": meta["doctypes"][c["name"]].get("rows"),
						"dataset": made.get((c["name"], d["name"])),
					}
					for c in children_of(meta, d["name"])
				],
			}
		)
	out.sort(key=lambda r: ((r["app"] or "~"), (r["module"] or ""), r["name"]))
	return {
		"doctypes": out,
		"apps": meta["apps"],
		"seconds": meta["seconds"],
		"read_on": meta["read_on"],
	}


def make(source: str, picks: list[dict]) -> list[str]:
	"""A Table Dataset of each picked DocType (`{doctype, parent?}`) not made yet, readable by System
	Manager only until roles are granted; then every Dataset of the source is synced, so a Link to a
	DocType picked now points at its Dataset."""
	check_site(source)
	meta = metadata(source)
	made = made_datasets(source)
	wanted = []
	for p in picks:
		doctype, parent = p.get("doctype"), p.get("parent") or None
		d = meta["doctypes"].get(doctype)
		if not d or not offered(d) or (parent and parent not in meta["doctypes"]):
			frappe.throw(_("{0} has no DocType {1}").format(source, frappe.bold(doctype)), title=_("DocType"))
		if bool(d["istable"]) != bool(parent):
			frappe.throw(
				_("{0} is a child table: pick it under its parent").format(frappe.bold(doctype))
				if d["istable"]
				else _("{0} is not a child table").format(frappe.bold(doctype)),
				title=_("DocType"),
			)
		if (doctype, parent) not in made and (doctype, parent) not in wanted:
			wanted.append((doctype, parent))
	if not wanted:
		return []
	tables = {"tab" + t for t, _p in wanted}
	kind, con = connection(source)
	try:
		columns = table_columns(kind, con, tables)
	finally:
		kind.close(con)
	names = []
	for doctype, parent in wanted:
		name = dataset_name(source, doctype, parent)
		if frappe.db.exists("Dataset", name):
			frappe.throw(
				_("A Dataset named {0} exists already").format(frappe.bold(name)), title=_("Dataset")
			)
		made_now = {**made, (doctype, parent): name}
		p = plan(meta, doctype, parent, columns, made_now)
		doc = frappe.get_doc(
			{
				"doctype": "Dataset",
				"dataset_name": name,
				"kind": "Table",
				"data_source": source,
				"source_doctype": doctype,
				"source_parent_doctype": parent,
				"description": p["description"],
				"refresh": "Live",
			}
		)
		apply(doc, p)
		doc.insert()
		made[(doctype, parent)] = doc.name
		names.append(doc.name)
	# a Link to a DocType made now points at its Dataset; not a change on the far site
	sync(source, meta=meta, record=False)
	return names


def apply(doc, p: dict, before: list[dict] | None = None) -> None:
	"""Set a Dataset's columns and `source_fields` from a plan, keeping what the person owns: a
	column they left out stays out, and one the far site no longer has is marked gone. A new far
	field on a wide DocType is left out, and offered."""
	old = {e["fieldname"]: e for e in before or ()}
	shown = sum(1 for e in old.values() if e["state"] in ("column", "derived"))
	entries = []
	for e in p["entries"]:
		was = old.get(e["fieldname"])
		if was and was["state"] == "hidden" and e["state"] in ("column", "hidden"):
			e = {**e, "state": "hidden"}
		elif before is not None and not was and e["state"] == "column" and shown > WIDE:
			e = {**e, "state": "hidden"}
		entries.append(e)
	now = {e["fieldname"] for e in entries}
	for name, was in old.items():
		if name not in now:
			entries.append({**was, "state": "gone", "column": None})
	by_name = {e["fieldname"]: e for e in entries}
	columns = [e["column"] for e in entries if e["state"] in ("column", "derived") and e.get("column")]
	# a derived column reads only for an amount that is a column
	used = {c["options"] for c in columns if c["fieldtype"] == "Currency"}
	columns = [c for c in columns if by_name[c["fieldname"]]["state"] != "derived" or c["fieldname"] in used]
	# a link the person declared to another source's Dataset (part 3) is theirs: kept as they set it
	declared = {
		c.fieldname: c
		for c in doc.get("columns") or ()
		if c.fieldtype == "Link"
		and c.link_to == "Dataset"
		and frappe.db.get_value("Dataset", c.options, "data_source") != doc.data_source
	}
	doc.set("columns", [])
	for c in columns:
		if own := declared.get(c["fieldname"]):
			c = {**c, "fieldtype": "Link", "link_to": "Dataset", "options": own.options}
		doc.append("columns", c)
	doc.key_column = "name"
	title = p["title_column"]
	doc.title_column = title if title and any(c["fieldname"] == title for c in columns) else None
	doc.source_fields = json.dumps(entries, indent=1, default=str)
	doc.table = "tab" + doc.source_doctype


def field_changes(before: list[dict], after: list[dict]) -> dict:
	"""What a sync changed of a Dataset's far fields, by their labels: `gone`, `added` (a far field
	new since), `renamed` (`[old, new]`). Empty when nothing a person would name changed."""
	was = {e["fieldname"]: e for e in before if e["state"] != "derived"}
	out = {"gone": [], "added": [], "renamed": []}
	for e in after:
		if e["state"] == "derived":
			continue
		old = was.get(e["fieldname"])
		if e["state"] == "gone":
			if old and old["state"] != "gone":
				out["gone"].append(e["label"])
		elif not old or old["state"] == "gone":
			# new, or back
			out["added"].append(e["label"])
		elif old.get("label") != e.get("label"):
			out["renamed"].append([old.get("label"), e.get("label")])
	return {k: v for k, v in out.items() if v}


def sync(source: str, meta: dict | None = None, fresh: bool = False, record: bool = True) -> dict:
	"""Read the far metadata again and bring each Dataset of the source in step with it: labels,
	types, options and Links from the far site; new fields added (left out on a wide DocType); a
	field gone marked gone. Roles, description, refresh and the columns the person left out are
	never touched. Keeps when it ran, the far apps and any error on the Data Source, and (`record`)
	what changed, by Dataset, in `sync_changes`: a sync that finds nothing clears it."""
	check_site(source)
	out = {"changed": [], "failed": {}, "fields": {}}
	try:
		meta = meta or metadata(source, fresh=True)
	except Exception as e:
		frappe.db.set_value("Data Source", source, "metadata_error", str(e)[:1000], update_modified=False)
		raise
	made = made_datasets(source)
	kind, con = connection(source)
	try:
		columns = table_columns(kind, con, {"tab" + t for t, _p in made})
	finally:
		kind.close(con)
	for (doctype, parent), name in sorted(made.items(), key=lambda x: x[1]):
		doc = frappe.get_doc("Dataset", name)
		try:
			if doctype not in meta["doctypes"] or not columns.get("tab" + doctype):
				raise frappe.ValidationError(_("{0} no longer has the DocType {1}").format(source, doctype))
			before = json.dumps(
				[
					doc.source_fields,
					[c.as_dict(no_default_fields=True) for c in doc.columns],
					doc.title_column,
				],
				default=str,
			)
			was = entries_of(doc)
			apply(doc, plan(meta, doctype, parent, columns, made), was)
			if fields := field_changes(was, entries_of(doc)):
				out["fields"][name] = fields
			doc.synced_on = now_datetime()
			after = json.dumps(
				[
					doc.source_fields,
					[c.as_dict(no_default_fields=True) for c in doc.columns],
					doc.title_column,
				],
				default=str,
			)
			if before != after:
				doc.save()
				out["changed"].append(name)
			else:
				doc.db_set("synced_on", doc.synced_on, update_modified=False)
		except Exception as e:
			frappe.clear_last_message()
			out["failed"][name] = str(e)
	values = {
		"metadata_synced_on": now_datetime(),
		"site_apps": apps_text(meta),
		"metadata_error": "\n".join(f"{k}: {v}" for k, v in out["failed"].items())[:1000] or None,
	}
	if record:
		values["sync_changes"] = json.dumps(out["fields"]) if out["fields"] else None
	frappe.db.set_value("Data Source", source, values, update_modified=False)
	return out


def gone_readers(source: str) -> list[dict]:
	"""The Charts that read a far field the site no longer has, on a Dataset of the source: each
	with the field's label and its Dataset, for the source's page to name what broke."""
	from frappe.analytics.usage import dataset_users

	out = []
	for name in frappe.get_all(
		"Dataset", filters={"data_source": source, "source_doctype": ["is", "set"]}, pluck="name"
	):
		gone = [e for e in entries_of(frappe.get_cached_doc("Dataset", name)) if e["state"] == "gone"]
		if not gone:
			continue
		for c in dataset_users(name)["charts"]:
			if not frappe.has_permission("Chart", "read", c["name"]):
				continue
			spec = frappe.db.get_value("Chart", c["name"], "spec") or ""
			for e in gone:
				# a spec names a field by its fieldname, alone or at the end of a path
				if re.search(rf"(?<![\w]){re.escape(e['fieldname'])}(?![\w])", spec):
					out.append(
						{"chart": c["name"], "title": c["title"], "field": e["label"], "dataset": name}
					)
					break
	return out


def sync_due():
	"""The scheduler's daily tick: each Frappe site Data Source due by its `sync_every`."""
	for s in frappe.get_all(
		"Data Source",
		filters={"frappe_site": 1, "enabled": 1, "sync_every": ["in", ["Daily", "Weekly", ""]]},
		fields=["name", "sync_every", "metadata_synced_on"],
	):
		if not frappe.db.exists("Dataset", {"data_source": s.name, "source_doctype": ["is", "set"]}):
			continue
		days = 7 if s.sync_every == "Weekly" else 1
		if (
			s.metadata_synced_on
			and (now_datetime() - s.metadata_synced_on).total_seconds() < days * 86400 - 3600
		):
			continue
		frappe.enqueue(
			"frappe.analytics.frappe_sites.sync_job",
			source=s.name,
			queue="long",
			job_id=f"analytics_site_sync:{frappe.local.site}:{s.name}",
			deduplicate=True,
		)


def sync_job(source: str):
	try:
		sync(source)
	except Exception:
		frappe.logger().exception(f"Data Source {source}: the sync failed")


def standard_filters(dataset: str) -> set[str] | None:
	"""The columns of a DocType's Dataset that the far site's list filters by (`in_standard_filter`),
	which a dashboard offers through a Link as the site offers its own; None for another Dataset."""
	doc = frappe.get_cached_doc("Dataset", dataset)
	if not doc.get("source_doctype"):
		return None
	return {e["fieldname"] for e in entries_of(doc) if e.get("in_standard_filter")}
