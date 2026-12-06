// Refresh now (ticket 196): a System Manager asks for a Stored Dataset's refresh, a background job,
// and the screen waits for it to end, asking how it stands every two seconds.
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Ask for the refresh of `name` and wait while it is queued or running: the last `stored_state`,
 * or null when `alive()` turns false (the screen closed, or moved on). */
export async function refresh_and_wait(call, name, options = {}) {
	const state = await call("frappe.analytics.page.insights.api.refresh_dataset", { name });
	return wait_refresh(call, name, state, options);
}

/** Wait while the refresh `state` says is queued or running, as `refresh_and_wait`. */
export async function wait_refresh(
	call,
	name,
	state,
	{ alive = () => true, every = 2000, tries = 300 } = {}
) {
	for (let i = 0; state?.refreshing && i < tries; i++) {
		await sleep(every);
		if (!alive()) return null;
		try {
			state = await call("frappe.analytics.page.insights.api.get_stored_state", { name });
		} catch {
			// asked again on the next tick
		}
	}
	return alive() ? state : null;
}
