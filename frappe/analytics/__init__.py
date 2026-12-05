import inspect

import frappe
from frappe import _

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
# permissions the Insights page has: a source the user may not read is refused. In beta the names
# and arguments are stable; the result's shape is not versioned yet, and may gain keys. They read the
# primary database, not a replica as the page's requests may: a caller's own unsaved writes count.


def run(spec: dict | str, *, filters=None, time_range=None, interval=None) -> dict:
	"""The result of a query spec (the JSON of `frappe.analytics.spec`, as a dict or as text), as
	`frappe.analytics.api.query` gives it: `columns` and `rows`, and more keys a result may gain.

	`filters`: `{fieldname: value}` or `[[fieldname, operator, value], ...]`, applied to each metric
	whose source has the field. `time_range`: a range of the spec, such as `{"last": 3, "unit":
	"month"}` or `{"from": "2026-01-01"}`, or `"any"` for every date, in place of the spec's.
	`interval`: in place of the spec's, such as `"month"`."""
	from frappe.analytics import api

	return inspect.unwrap(api.query)(spec, filters=filters, time_range=time_range, interval=interval)


def run_metric(name: str, *, filters=None, time_range=None, group_by=None) -> dict:
	"""The value of the saved Metric `name`, as `run` gives it, grouped by `group_by` when given: a
	field, or a list of them, of the Metric's source."""
	groups = [group_by] if isinstance(group_by, str) else list(group_by or [])
	spec = {"version": 2, "metrics": [{"metric": name}], "group_by": groups}
	return run(spec, filters=filters, time_range=time_range)


def run_chart(name: str, *, filters=None, time_range=None) -> dict:
	"""The saved Chart `name` and its result, as `frappe.analytics.api.get_chart_data` gives them:
	`chart`, `run`, and `result`, or `locked` with the reason when the user may not read a source."""
	from frappe.analytics import api

	return inspect.unwrap(api.get_chart_data)(name, filters=filters, time_range=time_range)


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
