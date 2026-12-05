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
