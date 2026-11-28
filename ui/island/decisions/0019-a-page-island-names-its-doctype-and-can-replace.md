# A page island names its DocType, and can replace the address

Two things a page island knows that its host needs: which row of the host's sidebar it is on, and that a move it makes should not leave a step for Back. Desk guessed the first from the URL, with one page's routes written into the sidebar. The second it could not be told.

## Decision: `doctype`, a report beside `title` and `actions`

A page island reports `doctype`, a DocType name or `null`: the DocType whose record or list it shows. It is a plain event, like the two of [0010](0010-a-page-island-reports-title-and-actions.md). A desk caller passes `onDoctype`, a Vue host binds `@doctype`.

Desk puts it on the page, `page.doctype`. The sidebar asks for that DocType's row first, by its own rule (`route_claim`), the way that DocType's list would light it; then the URL, when the sidebar has no such row. A page that reports nothing lights by its URL, as before. A frappe-ui host lights its own navigation from it, or ignores it.

The Insights page reports Chart on a saved chart, Dashboard on a dashboard and Metric on a metric. Explore and its home light by their own address.

### Rejected: the sidebar maps a page's routes

`{ charts: "Chart", … }` in `sidebar.js`, rewriting `/insights/charts/<name>` to the Chart form's path. It names one page's routes in Desk's generic sidebar, and every page island would add its own.

### Rejected: the page declares the map in its json

A `{ route: doctype }` map on the Page, read from boot. Static: the island owns its routes, and would keep two files in step. A frappe-ui host does not read Page json.

### Rejected: the item, by its label or href

What the sidebar item is called, or its URL. Both are Desk's: the island would have to know Desk's sidebar, which another host does not have. A DocType is a framework word every host knows.

### Rejected: the record, `{ doctype, name }`

It could also feed breadcrumbs or recent documents. Nothing reads the name today, so it is left out until something does.

## Decision: `navigate(route, { replace })`

`host.navigate` takes `{ replace: true }`, which takes the place of the address on screen instead of adding one, so Back skips it. Desk answers it with `frappe.route_flags.replace_route`, its own flag for the same thing; vue-router's word is also `replace`. Without the option nothing changes.

An island replaces for a forward Back must not return to: a dashboard with no items handed to Desk's own view, a deleted dashboard, a new chart or metric once saved (as a saved new form takes the place of `new-…`).

### Rejected: the island calls `history.replaceState`

It changes the address but not the host's route, so Desk would not render the new page, and a frappe-ui host's router would not know.
