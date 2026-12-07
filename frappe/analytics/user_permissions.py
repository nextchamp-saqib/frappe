# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""A filter on a record the user's User Permissions leave out: said, never answered as an empty
result that reads as zero. The user's User Permissions are read as `frappe.get_list` reads them,
and a result says what they, or a rule of the DocType, limit it to (`limited_by`)."""

import frappe
from frappe.analytics.spec import Filter
from frappe.analytics.terms import DESCENDANTS, as_list, tree_names
from frappe.core.doctype.user_permission.user_permission import get_user_permissions
from frappe.permissions import get_allowed_docs_for_doctype


def restricting_doctype(df) -> str | None:
	"""The DocType whose User Permissions limit rows by a field, as `frappe.get_list` reads them: a
	Link's target, unless the field ignores User Permissions. A Link to a Dataset has none: the
	Dataset's own rows are limited when it is read."""
	if df and df.get("link_to") == "Dataset":
		return None
	if df and df.get("fieldtype") == "Link" and not df.get("ignore_user_permissions"):
		return df.get("options")
	return None


def not_permitted_values(
	doctype: str, values: list, source: str | None = None, tree=False, allowed=None
) -> list:
	"""The values among `values` that the user's User Permissions on `doctype` leave out (for a
	source DocType, the ones that apply to it), or that are not in `allowed` when given. Empty when
	the user is not restricted on it. With `tree`, a value is a group of a tree, left out only when
	no record under it is one of theirs."""
	if allowed is None:
		entries = get_user_permissions(frappe.session.user).get(doctype) or []
		allowed = set(get_allowed_docs_for_doctype(entries, source))
	if not allowed:
		return []
	out = [v for v in values if v not in (None, "") and v not in allowed]
	return [v for v in out if not has_under(doctype, v, allowed)] if tree else out


# a result names this many of the records it is limited to, and counts them all
MAX_LIMITED_BY = 10


def limited_by(sources) -> list[dict]:
	"""What the user's permissions limit the rows of `sources` to, as `frappe.get_list` applies them.
	For each DocType of a record the user's User Permissions restrict, the first records they may
	read and their count, where a source links it (or is it) by a field that does not ignore User
	Permissions. For a source a rule narrows besides (only the records they created, a permission
	query of an app or a Server Script), `{"doctype": source, "rule": True}`: what it leaves out has
	no record to name. Empty for a user nothing limits."""
	permissions = get_user_permissions(frappe.session.user)
	out = {}
	ruled = []
	for source in sources:
		if not frappe.db.exists("DocType", source, cache=True):
			continue
		if narrowed_by_rule(source):
			ruled.append(source)
		if not permissions:
			continue
		meta = frappe.get_meta(source)
		for target in {source, *(restricting_doctype(df) for df in meta.get_link_fields())} - {None}:
			if docs := get_allowed_docs_for_doctype(permissions.get(target) or [], source):
				out.setdefault(target, set()).update(docs)
	return [
		{"doctype": d, "values": sorted(v)[:MAX_LIMITED_BY], "count": len(v)} for d, v in sorted(out.items())
	] + [{"doctype": d, "rule": True} for d in sorted(set(ruled))]


def narrowed_by_rule(doctype: str) -> bool:
	"""Whether `frappe.get_list` reads fewer records of `doctype` for the user than there are, by a
	rule other than User Permissions: the role reads only what the user created, or a permission
	query (an app's hook, a Server Script) gives a condition. As `frappe.database.query` applies
	them."""
	from frappe.core.doctype.server_script.server_script_utils import get_server_script_map

	user = frappe.session.user
	if user == "Administrator":
		return False
	role = frappe.permissions.get_role_permissions(doctype, user=user)
	if frappe.permissions.requires_owner_constraint(role):
		return True
	hooks = frappe.get_hooks("permission_query_conditions", {})
	for method in hooks.get(doctype, []) + hooks.get("*", []):
		if frappe.call(frappe.get_attr(method), user, doctype=doctype):
			return True
	script = get_server_script_map().get("permission_query", {}).get(doctype)
	return bool(script and frappe.get_doc("Server Script", script).get_permission_query_conditions(user))


def has_under(doctype: str, value, names) -> bool:
	"""Whether one of `names` is `value` or under it in the tree of `doctype`."""
	tree = frappe.qb.DocType(doctype).as_("_tree")
	return bool(tree_names(doctype, value).where(tree.name.isin(list(names))).limit(1).run())


def say_not_permitted(
	out: list, key: str | None, f: Filter, target: str | None, source: str | None, allowed=None
):
	"""Add to `out` each record a filter names (`=`, `in`) of a Link the user's User Permissions
	restrict, and not one of theirs (or not in `allowed`): the answer would be an empty result that
	reads as zero."""
	field, op, value = f
	if not target or op not in ("=", "in", DESCENDANTS):
		return
	values = as_list(value) if op == "in" or isinstance(value, list | tuple) else [value]
	for v in not_permitted_values(target, values, source, tree=op == DESCENDANTS, allowed=allowed):
		entry = {**({"metric": key} if key else {}), "field": field, "doctype": target, "value": v}
		if not any(e["field"] == field and e["value"] == v for e in out):
			out.append(entry)


def say_not_permitted_on(out: list, key: str | None, f: Filter, df, source: str | None):
	"""`say_not_permitted` for a filter on the field or step column `df`. A Dataset's Link column
	says the names its rows were kept by for the user (`allowed`, None where it limits them not)."""
	if isinstance(df, dict) and "allowed" in df:
		if df["allowed"] is not None:
			say_not_permitted(out, key, f, df.get("options"), source, allowed=df["allowed"])
		return
	say_not_permitted(out, key, f, restricting_doctype(df), source)
