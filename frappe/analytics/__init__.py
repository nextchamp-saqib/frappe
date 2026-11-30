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
