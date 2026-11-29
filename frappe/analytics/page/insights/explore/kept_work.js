// Explore's unsaved work, kept in the browser per source ("DocType:Sales Invoice") and per chart
// ("chart:<name>"). A source the person picks starts fresh: what was kept on it moves aside under
// "kept:<key>" and stays offered, newest first, instead of being laid over the new start (ticket
// 111, trip 7). `storage` is localStorage, or anything with its four calls; it may throw (a
// private window), and then nothing is kept. Pure, so it is tested with `node --test`.

export const DRAFT = "insights-explore-v1:";
const ASIDE = "kept:";

function read(storage, key) {
	try {
		return JSON.parse(storage.getItem(DRAFT + key) || "null");
	} catch {
		return null;
	}
}

/** Moves the work kept on `key` aside, so a fresh start there does not write over it. */
export function keep_aside(storage, key) {
	const draft = read(storage, key);
	if (!draft?.steps?.length) return;
	try {
		storage.setItem(DRAFT + ASIDE + key, JSON.stringify(draft));
		storage.removeItem(DRAFT + key);
	} catch {
		// nothing kept
	}
}

/** The newest work kept on a source, other than `except`'s, as `{key, draft}`, or null. A chart's
 * unsaved changes come back on the chart itself, so they are not offered here. */
export function newest_kept(storage, except = null) {
	let best = null;
	try {
		for (let i = 0; i < storage.length; i++) {
			const full = storage.key(i);
			if (!full?.startsWith(DRAFT)) continue;
			const key = full.slice(DRAFT.length);
			if (key === except || key.startsWith("chart:")) continue;
			const draft = read(storage, key);
			if (!draft?.steps?.length) continue;
			if (!best || (draft.when || 0) > (best.draft.when || 0)) best = { key, draft };
		}
	} catch {
		return null;
	}
	return best;
}

/** Takes kept work back onto its source's key (`into`): what is kept there now moves aside in its
 * place. Returns the draft, or null when it is gone. */
export function take_kept(storage, key, into) {
	const draft = read(storage, key);
	if (!draft?.steps?.length) return null;
	if (key === into) return draft;
	const now = read(storage, into);
	try {
		storage.setItem(DRAFT + into, JSON.stringify(draft));
		if (now?.steps?.length) storage.setItem(DRAFT + ASIDE + into, JSON.stringify(now));
		if (!(now?.steps?.length && key === ASIDE + into)) storage.removeItem(DRAFT + key);
	} catch {
		// it stays where it was
	}
	return draft;
}

/** The source kept work is on: its first step's, which names a child table's parent too. */
export function kept_source(draft) {
	return draft?.steps?.[0]?.source || null;
}
