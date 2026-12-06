# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

from frappe.model.document import Document


class AnalyticsSource(Document):
	"""What a Chart or a Metric reads, kept beside its spec so a list query can leave out the ones its
	user may not compute (`frappe.analytics.api.list_conditions`)."""

	pass
