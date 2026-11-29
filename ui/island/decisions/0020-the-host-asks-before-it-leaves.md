# The host asks before it leaves

An island can hold work the person has not saved: a dashboard in Edit, a changed metric. Every way out of the page is the host's: its sidebar and links, Back, the address bar, `navigate`. The island learns of a move only after the host made it, when its props change or it is hidden, and by then the address has moved and the work is gone. Desk's router had no step before a move that anything could answer.

## Decision

The host context has `before_leave(ask)`. While an island holds unsaved work it registers `ask(to)`, and releases it once the work is saved or thrown away. Before the host goes from the page to `to`, it calls every registered `ask` and stays when one answers false. `ask` may return a promise, so the island asks in its own dialog, the one its own Discard uses. A reload, a closed tab or a typed address cannot wait for a dialog: while anything is registered, the host raises the browser's own prompt.

Desk answers it with `frappe.router.hold_leave`. `set_route` asks before it pushes an address, so a sidebar link, an in-app link and `navigate` all ask; Back and Forward ask after the browser moved, and a refusal puts the page's address back on top. One question at a time: a move made while the page is asking is refused. A guard that throws lets the move through, so a broken island cannot hold the person on its page. With nothing registered, `set_route` stays synchronous, as before.

A frappe-ui host answers it from its router, such as vue-router's `beforeEach`, or leaves it out. An island without it adds its own `beforeunload` and loses nothing else.

## Rejected: the island intercepts clicks on the document

A capturing click handler on `document` that cancels links while there is work to lose. It sees only clicks, not Back, the awesomebar or a script's `set_route`, and it must know which anchors desk routes.

## Rejected: the island wraps `frappe.set_route`

Monkey-patching desk's router from an island. It breaks with a second island doing the same, uses a desk global inside the island, and a frappe-ui host has no such function.

## Rejected: a draft kept and offered back, alone

What the metric page did: unsaved changes went to `localStorage`, and the next visit said "Your unsaved changes are back". It loses nothing, but the person left without knowing, and may never come back to find it. The metric keeps its draft as a net under a crash; it is not the answer to a move.
