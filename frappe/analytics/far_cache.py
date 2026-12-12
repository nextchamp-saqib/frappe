# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
"""Results of the queries sent to a far database, kept for a while (`mvp/push-down-design.md`, step
5): a chart on a far Data Source is read there once, and shown again until its source's "Keep
results for" passes, the source is synced or saved, or a reader asks for it fresh.

What is kept is what the far database answered to one exact SQL text: the key is that text, the
Data Source and its `modified`, and the source's generation (`forget`). The engine writes into that
text everything that narrows a reader's rows: the Dataset's declared columns, the reader's User
Permissions, a dashboard's filter on a record, the spec's filters, the rates of a conversion. Two
readers share a result only when the far database would give them the same rows. Every check of
rights (who may read a Dataset or a column) runs before a query is written, on every read, so a
right taken away stops the next read whatever is kept. Within one request the same query is sent
once whatever the setting (a card's value and its groups, two parts of one formula)."""

import hashlib

import frappe

# "Keep results for", in seconds
KEEP = {"Not kept": 0, "15 minutes": 15 * 60, "An hour": 60 * 60, "A day": 24 * 60 * 60}
DEFAULT_KEEP = "An hour"
# a result of more rows is not kept: it is read again each time
MAX_KEPT_ROWS = 20_000
PREFIX = "analytics_far_result:"


def generation(source: str) -> str:
	return frappe.cache.get_value(f"analytics_far_generation:{source}") or ""


def forget(source: str):
	"""Nothing kept of `source` is served again: its sync changed what its Datasets read, or a person
	asked."""
	frappe.cache.set_value(f"analytics_far_generation:{source}", frappe.generate_hash(length=12))


def clear_all():
	frappe.cache.delete_keys(PREFIX)
	if getattr(frappe.local, "analytics_far_results", None):
		frappe.local.analytics_far_results.clear()


def fresh_asked() -> bool:
	"""A reader asked for the chart read anew (its card's Refresh), or a Stored Dataset is saved or
	refreshed (`datasets.refresh_limits`): nothing kept is served, and what is read is kept."""
	return bool(getattr(frappe.local, "analytics_fresh", False)) or (
		getattr(frappe.local, "analytics_read_limits", None) is not None
	)


def read(settings, sql: str, run) -> tuple[list[str], list, object, bool]:
	"""The names and rows `run()` gives for `sql` on the source of `settings`, and when they were
	read and whether they were kept from before this request."""
	# within one call of the engine or a card (`datasets.one_deadline`), else none
	memo = getattr(frappe.local, "analytics_far_results", None)
	if memo is None:
		memo = {}
	key = (
		PREFIX
		+ hashlib.sha256(
			"\x00".join((settings.name, str(settings.modified), generation(settings.name), sql)).encode()
		).hexdigest()
	)
	if key in memo:
		names, rows, as_of, kept = memo[key]
		return names, rows, as_of, kept
	lifetime = KEEP.get(settings.get("keep_results") or DEFAULT_KEEP, 0)
	if lifetime and not fresh_asked():
		found = frappe.cache.get_value(key)
		if found:
			names, rows, as_of = found
			memo[key] = (names, rows, as_of, True)
			return names, rows, as_of, True
	names, rows = run()
	as_of = frappe.utils.now_datetime()
	memo[key] = (names, rows, as_of, False)
	if lifetime and len(rows) <= MAX_KEPT_ROWS:
		frappe.cache.set_value(key, (names, list(rows), as_of), expires_in_sec=lifetime)
	return names, rows, as_of, False
