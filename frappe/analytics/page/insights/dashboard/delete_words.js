// What Delete asks about a dashboard, on its page and in the Dashboards list: one question, which
// names its maker when the person did not make it (std 8: who may change a thing is not surprised).
// Pure, so it is tested with `node --test`.

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

/** `maker`: the full name of who made it, or "" when it is the person's own. */
export function delete_words(maker, __ = ID) {
	const kept = __("Its charts are kept. This cannot be undone.");
	return maker
		? `${__("{0} made it, and it goes for everyone who opens it.", [maker])} ${kept}`
		: kept;
}
