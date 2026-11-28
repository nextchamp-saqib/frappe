# The host names a user

An island shows who made a document, such as a saved chart's Created By. The document holds the user's ID (`sales.kaveri@example.com`); a person reads their name. Desk has every enabled user's name in boot and reads it with `frappe.user.full_name`, a global an island must not call.

## Decision

The host context has `full_name(user)`. Desk's loader answers it with `frappe.user.full_name`. Without it, an island shows the ID.

## Rejected: read the User document

`frappe.client.get_value("User", …)` is refused to a user without read on User, which is most Desk users, and it costs a request for a name the page already has.
