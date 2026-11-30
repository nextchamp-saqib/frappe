# The host asks before it leaves

An island can hold work the person has not saved: a dashboard in Edit, a changed metric. Every way out of the page is the host's: its sidebar and links, Back, the address bar, `navigate`. The island learns of a move only after the host made it, when its props change or it is hidden, and by then the address has moved and the work is gone. Desk's router had no step before a move that anything could answer.

## Decision

The host context has `before_leave(ask)`. While an island holds unsaved work it registers `ask(to)`, and releases it once the work is saved or thrown away. Before the host goes from the page to `to`, it calls every registered `ask` and stays when one answers false. `ask` may return a promise, so the island asks in its own dialog, the one its own Discard uses. A reload, a closed tab or a typed address cannot wait for a dialog: while anything is registered, the host raises the browser's own prompt.

Desk answers it with `frappe.router.hold_leave`. `set_route` asks before it pushes an address, so a sidebar link, an in-app link and `navigate` all ask, and it resolves false when the page refused. Back and Forward ask after the browser moved; a refusal goes back to the page's own history entry with `history.go`, by the Navigation API's index, so the address the page wrote into it (a dashboard's filters) and the history on either side stay. One question at a time: a move made while the page is asking is refused, and its route flags and options are its own, so the first move still goes as it was asked. A Back pressed while the page asks waits for that answer. With nothing registered, `set_route` stays synchronous, as before, and no `beforeunload` listener is on: Desk adds it with the first guard and removes it with the last, as a form does while it has unsaved changes.

A guard that throws counts as a yes for itself, and the others are still asked: a broken island cannot hold the person on its page, nor let another island's work go without asking.

Desk keeps a page's island mounted while the page is hidden, and with it the island's work and its guard. A hidden page is not asked: the person is elsewhere, and the work is still there when they come back, where the guard asks again. Desk's loader registers the guard with a check of whether the island is on screen (`hold_leave(guard, on_screen)`), so a move from another page stays synchronous, as with no guard. A reload or a closed tab does lose it, so while any guard is held the browser still asks, the same as for a form with unsaved changes that the person left for another page.

Where the browser has no Navigation API, a refused Back or Forward pushes the address Desk last rendered for the page, which loses what the page wrote into its address since, and the forward history. Firefox (161) also loses its count after a load of the address already on screen (typing it and pressing Enter): its `currentEntry` turns null, and Desk falls back the same way.

A frappe-ui host answers it from its router, such as vue-router's `beforeEach`, or leaves it out. An island without it adds its own `beforeunload` and loses nothing else.

## Rejected: the island intercepts clicks on the document

A capturing click handler on `document` that cancels links while there is work to lose. It sees only clicks, not Back, the awesomebar or a script's `set_route`, and it must know which anchors desk routes.

## Rejected: the island wraps `frappe.set_route`

Monkey-patching desk's router from an island. It breaks with a second island doing the same, uses a desk global inside the island, and a frappe-ui host has no such function.

## Rejected: a draft kept and offered back, alone

What the metric page did: unsaved changes went to `localStorage`, and the next visit said "Your unsaved changes are back". It loses nothing, but the person left without knowing, and may never come back to find it. The metric keeps its draft as a net under a crash; it is not the answer to a move.
