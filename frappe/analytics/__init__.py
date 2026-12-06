import inspect

import frappe
from frappe import _
from frappe.analytics.result import Refused

MODULE = "Analytics"
# the fields the user's saved charts group each DocType by (`api.often_grouped`): a hash by user,
# dropped when a chart changes (`Chart.clear_cache`) and with the user's other caches
# (`cache_manager.user_cache_keys`)
OFTEN_GROUPED = "analytics_often_grouped"


def is_enabled() -> bool:
	"""Return whether the site has turned on Insights (Beta), System Settings' `enable_analytics`."""
	return bool(frappe.get_system_settings("enable_analytics"))


def check_enabled() -> None:
	"""Refuse the request while Insights is off. Every whitelisted method of the module calls it first."""
	if not is_enabled():
		frappe.throw(_("Insights is not enabled for this site"), frappe.PermissionError)


# the public Python API: what an app or a script calls. Each runs as the session user, with the
# permissions the Insights page has: a source the user may not read is refused. In beta the names,
# the arguments and the result's shape of version 1 are stable (`frappe.analytics.result`): a key may
# be added, never changed. They read the primary database, not a replica as the page's requests
# may: a caller's own unsaved writes count.


def run(spec: dict | str, *, filters=None, time_range=None, interval=None, as_dict=False) -> dict:
	"""The result of a query spec (the JSON of `frappe.analytics.spec`, as a dict or as text):
	`version`, `columns` and `rows`, and the notes `frappe.analytics.result` lists.

	`filters`: `{fieldname: value}` or `[[fieldname, operator, value], ...]`, applied to each metric
	whose source has the field. `time_range`: a range of the spec, such as `{"last": 3, "unit":
	"month"}` or `{"from": "2026-01-01"}`, or `"any"` for every date, in place of the spec's.
	`interval`: in place of the spec's, such as `"month"`. `as_dict`: rows as dicts by column name.

	Raises `frappe.PermissionError` when the user may not read a source or a filter names a record
	their User Permissions leave out, and `Refused` when a number would add amounts in several
	currencies: its `ways` are specs that read it apart."""
	from frappe.analytics import api

	return inspect.unwrap(api.query)(
		spec, filters=filters, time_range=time_range, interval=interval, as_dict=as_dict
	)


def run_metric(name: str, *, filters=None, time_range=None, group_by=None, as_dict=False) -> dict:
	"""The value of the saved Metric `name`, as `run` gives it, grouped by `group_by` when given: a
	field, or a list of them, of the Metric's source."""
	groups = [group_by] if isinstance(group_by, str) else list(group_by or [])
	spec = {"version": 2, "metrics": [{"metric": name}], "group_by": groups}
	return run(spec, filters=filters, time_range=time_range, as_dict=as_dict)


def run_chart(name: str, *, filters=None, time_range=None, as_dict=False) -> dict:
	"""The result of the saved Chart `name`, as `run` gives it; a List chart's first page of rows, with
	`total`. Raises as `run` does, and `frappe.PermissionError` when the user may not read a source
	of the chart."""
	from frappe.analytics import api

	return inspect.unwrap(api.get_chart_data)(name, filters=filters, time_range=time_range, as_dict=as_dict)


# sidebar rows of the Insights page that only a System Manager may follow: a URL row has no
# permission of its own, so the boot drops them for anyone else
SYSTEM_MANAGER_ROWS = ("/desk/insights/data-sources",)


def hide_system_manager_rows(bootinfo) -> None:
	"""Drop the Insights sidebar's Data Sources row from the boot of a user who is not a System
	Manager: its list and pages refuse them, so the row would lead nowhere."""
	sidebar = (bootinfo.get("module_sidebars") or {}).get("Insights")
	if not sidebar or "System Manager" in frappe.get_roles():
		return
	sidebar["items"] = [i for i in sidebar.get("items") or [] if i.get("url") not in SYSTEM_MANAGER_ROWS]
