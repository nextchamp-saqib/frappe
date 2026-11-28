# The host shows an island's messages

An island tells the user something brief, such as "Link copied". In Desk that is `frappe.show_alert`, a global an island must not call: the island would not move to another host.

## Decision

The host context has `notify(message, indicator)`. Desk's loader answers it with `frappe.show_alert`. Another host answers it with its own toaster, or leaves it out, and an island then says nothing.

## Rejected: frappe-ui's `toast`

frappe-ui's `toast()` publishes to a `<Toaster>` that `FrappeUIProvider` renders. The mount contract renders the island's component alone, so nothing listens. A provider per island would also put one toaster per island on a Desk page, each in its own shadow root, where vue-sonner's stylesheet does not reach.

## Also: the default currency

A chart prints an amount whose column names no currency in the site's default currency. That is `frappe.boot.sysdefaults.currency` in Desk, so the host context carries it as `currency`, beside `locale` and `timezone`.
