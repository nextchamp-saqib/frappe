# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""What an app ships: its Datasets, Metrics, Charts and Dashboards as standard documents.

A standard document is one JSON file in its module, `<module>/<kind>/<name>/<name>.json` (a
Dashboard's in Desk's `<module>_dashboard/`), written by a save in developer mode and loaded by
`migrate`. A site cannot change or delete one: it duplicates it, as it does a standard Report. The
lock has one rule, `is_locked`, which the permission hook and each controller's checks ask.
"""

import json
import os

import frappe
from frappe import _
from frappe.modules.export_file import delete_folder, export_to_files
from frappe.modules.import_file import import_file_by_path, read_doc_from_file

# what the pass loads, each kind before the kinds that name it: a column is saved on a Dataset, a
# Metric reads a Dataset and columns, a Chart a Metric, a Dataset or columns. Dashboards, which name
# Charts, are Desk's and load after them, in `sync_dashboards`
KINDS = ("Dataset", "Analytics Column", "Metric", "Chart")
# what a site cannot change once an app ships it
LOCKED = (*KINDS, "Dashboard")
# the fields of each kind that hold a versioned JSON of `frappe.analytics.spec`
VERSIONED = {"Metric": ("spec",), "Chart": ("spec", "options")}
CHANGES = ("write", "create", "delete", "submit", "cancel", "amend")


def changes_allowed() -> bool:
	"""Whether this request may change a standard document: only in developer mode, and while
	`migrate`, an install or a patch loads or removes one."""
	return bool(
		frappe.conf.developer_mode
		or frappe.flags.in_migrate
		or frappe.flags.in_install
		or frappe.flags.in_patch
	)


def is_locked(doc) -> bool:
	"""Whether `doc` is, or was before this save, a standard document this request may not change."""
	if changes_allowed() or desk_draws(doc):
		return False
	before = None if doc.is_new() else doc.get_doc_before_save()
	return bool(doc.get("is_standard") or (before and before.get("is_standard")))


def desk_draws(doc) -> bool:
	"""Whether `doc` is a Dashboard of Desk's own charts and cards, which Desk draws: an app's keeps
	Desk's rule, which refuses only its save ("Cannot edit Standard Dashboards")."""
	return doc.doctype == "Dashboard" and not doc.get("items") and bool(doc.get("charts") or doc.get("cards"))


def check_change(doc) -> None:
	"""Refuse a change to a standard document, its delete or rename, outside developer mode."""
	if not is_locked(doc):
		return
	if doc.is_new():
		frappe.throw(
			_("Only developer mode makes a standard {0}: it is written to an app's files").format(
				_(doc.doctype)
			),
			frappe.PermissionError,
			title=_("Standard {0}").format(_(doc.doctype)),
		)
	else:
		frappe.throw(
			_("{0} {1} comes from {2}, and cannot be changed here: duplicate it to change it").format(
				_(doc.doctype), frappe.bold(doc.name), app_title(doc.module)
			),
			frappe.PermissionError,
			title=_("Standard {0}").format(_(doc.doctype)),
		)


def check_rename(doc) -> None:
	"""A standard document keeps its name, in developer mode too: its file is named by it, and a
	site that loaded the old file would keep that one as well."""
	check_change(doc)
	if doc.get("is_standard"):
		frappe.throw(
			_("A standard {0} keeps its name: duplicate it to have one of another name").format(
				_(doc.doctype)
			),
			title=_("Standard {0}").format(_(doc.doctype)),
		)


def remove_file(doc) -> None:
	"""On the delete of a standard document in developer mode, its file goes too, once the delete
	is committed: left, the next migrate would load it again."""
	if (
		frappe.conf.developer_mode
		and doc.get("is_standard")
		and doc.module
		and not (frappe.flags.in_migrate or frappe.flags.in_install or frappe.flags.in_uninstall)
	):
		module, doctype, name = doc.module, doc.doctype, doc.name
		frappe.db.after_commit(lambda: delete_folder(module, doctype, name))


def can_make_standard(doc) -> bool:
	"""Whether the user may ship the site's own `doc` with an app from the page: a System Manager,
	in developer mode, where its save writes its file."""
	return bool(
		frappe.conf.developer_mode
		and not doc.get("is_standard")
		and "System Manager" in frappe.get_roles()
		and frappe.has_permission(doc.doctype, "write", doc)
	)


def keep_if_used(doctype: str, name: str) -> bool:
	"""On the sweep of a Metric, Chart or Dataset whose app no longer ships it: one that a document
	still names stays, as the site's own, which the site may then change. The sweep passes over the
	site's own, so it says so once. True when it was kept."""
	users = users_of(doctype, name)
	if not users:
		return False
	frappe.db.set_value(doctype, name, {"is_standard": 0, "module": None}, update_modified=False)
	print(
		f"Kept {doctype} {name}, which its app no longer ships: {', '.join(users)} use it. It is now this site's own"
	)
	return True


def users_of(doctype: str, name: str) -> list[str]:
	"""What names the Metric, Chart, Dataset or Analytics Column `name`, as "<DocType> <name>"."""
	from frappe.analytics.usage import dataset_users, metric_users

	if doctype == "Chart":
		boards = frappe.get_all(
			"Dashboard Item", filters={"parenttype": "Dashboard", "chart": name}, pluck="parent"
		)
		# a card a site added to a shipped dashboard
		layers = frappe.get_all(
			"Custom Dashboard Item",
			filters={"parenttype": "Custom Dashboard", "chart": name, "added": 1},
			pluck="parent",
		)
		boards += frappe.get_all("Custom Dashboard", {"name": ["in", layers or [""]]}, pluck="dashboard")
		return [f"Dashboard {b}" for b in sorted(set(boards))]
	if doctype == "Analytics Column":
		from frappe.analytics.doctype.analytics_column.analytics_column import users

		used = users(name)
		return (
			[f"Metric {m}" for m in used["metrics"]]
			+ [f"Chart {c['title']}" for c in used["charts"]]
			+ [f"Analytics Column {c}" for c in used["columns"]]
			+ [f"Dataset {d}" for d in used["datasets"]]
		)
	users = metric_users(name) if doctype == "Metric" else dataset_users(name)
	return (
		[f"Metric {m}" for m in users["metrics"]]
		+ [f"Chart {c['title'] or c['name']}" for c in users["charts"]]
		+ [f"Dataset {d}" for d in users.get("datasets", ())]
	)


def has_permission(doc, ptype=None, user=None, debug=False) -> bool:
	"""The permission hook of Metric, Chart, Dataset and Dashboard: a standard one is read-only. A
	new one is left to its controller, whose `check_change` says why one cannot be made standard."""
	return ptype not in CHANGES or doc.is_new() or not is_locked(doc)


def app_title(module: str | None) -> str:
	"""The title of the app whose module holds a standard document, as a reader knows it."""
	app = frappe.local.module_app.get(frappe.scrub(module or ""))
	return (frappe.get_hooks("app_title", app_name=app) or [app])[0] if app else (module or _("an app"))


def validate(doc, named: dict[str, set[str]]) -> None:
	"""A standard document belongs to a module and names only standard documents (`named`, by
	DocType): an app's file cannot rely on what one site made."""
	if not doc.get("is_standard"):
		return
	if not doc.module:
		frappe.throw(
			_("A standard {0} needs its module").format(_(doc.doctype)),
			frappe.MandatoryError,
			title=_("Not Standard"),
		)
	if frappe.db.get_value("Module Def", doc.module, "custom"):
		# its file would be written in the site's folder, which no migrate reads
		frappe.throw(
			_("A standard {0} belongs to an app's module, and {1} is this site's own").format(
				_(doc.doctype), frappe.bold(doc.module)
			),
			title=_("Not Standard"),
		)
	if any(c in doc.name for c in "/\\"):
		frappe.throw(
			_("A standard {0} is named without a slash: its name is its file's").format(_(doc.doctype)),
			title=_("Not Standard"),
		)
	for doctype, names in named.items():
		if not names:
			continue
		own = frappe.get_all(doctype, filters={"name": ("in", sorted(names)), "is_standard": 0}, pluck="name")
		if own:
			frappe.throw(
				_("A standard {0} names only standard documents: {1} {2} is this site's own").format(
					_(doc.doctype), _(doctype), ", ".join(frappe.bold(n) for n in sorted(own))
				),
				title=_("Not Standard"),
			)


def export(doc) -> None:
	"""Write a standard document to its module's folder, on a save in developer mode."""
	if frappe.conf.developer_mode and doc.get("is_standard"):
		export_to_files(record_list=[[doc.doctype, doc.name]], record_module=doc.module)


# the migrate pass


def sync(app: str | None = None) -> None:
	"""Load the Datasets, Metrics and Charts the installed apps ship, all of one kind before the
	next, so a file loads after the files it names in any app. With `app`, that app's files only.

	A file is imported as `import_file_by_path` imports any standard file: when it changed. It is
	skipped, with a line that says why, when the site's own document or another app's has its name
	(names are one space, and the first app keeps one), or when its spec is of a version newer than
	this Frappe reads. A spec of an older version is stored as it is and upgraded when read."""
	modules = app_modules()
	owners = {frappe.scrub(module): a for a, module in modules}
	for kind in KINDS:
		for a, module in modules:
			if app and a != app:
				continue
			folder = os.path.join(module_root(module), frappe.scrub(kind))
			if not os.path.isdir(folder):
				continue
			for entry in sorted(os.listdir(folder)):
				path = os.path.join(folder, entry, f"{entry}.json")
				if os.path.isfile(path):
					load(path, kind, a, owners)


def app_modules() -> list[tuple[str, str]]:
	"""(app, module) of every module of every installed app, in the order the apps were installed."""
	return [(a, m) for a in frappe.get_installed_apps() for m in frappe.local.app_modules.get(a) or []]


def module_root(module: str) -> str:
	return frappe.get_module_path(module)


def load(path: str, kind: str, app: str, owners: dict[str, str]) -> bool:
	"""Import one file of `app`, unless it must be skipped. True when it was imported."""
	doc = read_doc_from_file(path)
	if not isinstance(doc, dict) or doc.get("doctype") != kind or not doc.get("name"):
		return False
	name = doc["name"]
	if not doc.get("is_standard"):
		return _skip(path, "it is not standard")
	if newer := newer_version(doc):
		return _skip(path, "its {} is of version {}, and this Frappe reads up to {}".format(*newer))
	row = frappe.db.get_value(kind, name, ["is_standard", "module"], as_dict=True)
	if row and not row.is_standard:
		return _skip(path, f"this site has its own {kind} {name}")
	if row and (holder := owners.get(frappe.scrub(row.module or ""), row.module)) != app:
		return _skip(path, f"{kind} {name} comes from {holder}")
	return import_file_by_path(path)


def newer_version(doc: dict) -> tuple[str, int, int] | None:
	"""(field, its version, the version this Frappe reads up to) of a field of `doc` stored by a
	newer version of Frappe; None when this one reads them all."""
	from frappe.analytics.spec import CURRENT_VERSION

	for fieldname in VERSIONED.get(doc["doctype"], ()):
		try:
			value = json.loads(doc.get(fieldname) or "{}")
		except ValueError:
			# not JSON: loaded as it is, and the card says what it says of any unreadable spec
			continue
		version = value.get("version") if isinstance(value, dict) else None
		if isinstance(version, int) and version > CURRENT_VERSION:
			return fieldname, version, CURRENT_VERSION
	return None


def _skip(path: str, reason: str) -> bool:
	print(f"Skipped {path}: {reason}")
	return False
