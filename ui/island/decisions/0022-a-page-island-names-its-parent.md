# A page island names its parent

A record's page in Desk has a breadcrumb back to its list: a form shows "Metric / Net Sales", and the first crumb opens the Metric list. A page island that shows one record had only its title, so its page had no way back but the sidebar.

## Decision: `parent`, a report beside `title`

A page island reports `parent`, `{ label, href }` or `null`: the list the shown record belongs to. It is a plain event, like those of [0010](0010-a-page-island-reports-title-and-actions.md) and [0019](0019-a-page-island-names-its-doctype-and-can-replace.md). A desk caller passes `onParent`, a Vue host binds `@parent`.

Desk draws it as the crumb before the title, a link as a form's list crumb is. A frappe-ui host puts it in its own header's breadcrumbs, or ignores it. A page that reports nothing has the title alone, as before.

### Rejected: `title` as a list of crumbs

`title` would be a string or an array. Every host would read both shapes, and the browser tab's name would have to be picked out of the array.

### Rejected: Desk derives the list from `doctype`

The DocType's own list (`/desk/metric`) is the Desk list, not the island's list of the same records (`/desk/insights/metrics`), and an island list may have no DocType.
