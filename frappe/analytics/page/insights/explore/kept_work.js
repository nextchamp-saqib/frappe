// Explore's unsaved work, kept in the browser per source ("DocType:Sales Invoice") and per chart
// ("chart:<name>"). A source the person picks starts fresh: what was kept on it moves aside under
// "kept:<key>:<when>", each its own, and stays offered, newest first, instead of being laid over the new start (ticket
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

// work moved aside is kept up to this many pieces, the oldest dropped first
const MOST_ASIDE = 20;

/** Moves the work kept on `key` aside, each piece under a key of its own, so a fresh start there
 * writes over nothing. */
export function keep_aside(storage, key) {
	const draft = read(storage, key);
	if (!draft?.steps?.length) return;
	try {
		let at = `${ASIDE}${key}:${draft.when || Date.now()}`;
		while (storage.getItem(DRAFT + at) !== null) at += "+";
		storage.setItem(DRAFT + at, JSON.stringify(draft));
		storage.removeItem(DRAFT + key);
		drop_oldest(storage);
	} catch {
		// nothing kept
	}
}

function drop_oldest(storage) {
	const aside = [];
	for (let i = 0; i < storage.length; i++) {
		const full = storage.key(i);
		if (full?.startsWith(DRAFT + ASIDE))
			aside.push([full, read(storage, full.slice(DRAFT.length))?.when || 0]);
	}
	aside.sort((a, b) => b[1] - a[1]);
	for (const [full] of aside.slice(MOST_ASIDE)) storage.removeItem(full);
}

/** The newest work kept on a source, other than `except`'s, as `{key, draft, count}` (`count`: all
 * the pieces kept besides `except`'s), or null. A chart's
 * unsaved changes come back on the chart itself, so they are not offered here. */
export function newest_kept(storage, except = null) {
	let best = null;
	let count = 0;
	try {
		for (let i = 0; i < storage.length; i++) {
			const full = storage.key(i);
			if (!full?.startsWith(DRAFT)) continue;
			const key = full.slice(DRAFT.length);
			if (key === except || key.startsWith("chart:")) continue;
			const draft = read(storage, key);
			if (!draft?.steps?.length) continue;
			count++;
			if (!best || (draft.when || 0) > (best.draft.when || 0)) best = { key, draft };
		}
	} catch {
		return null;
	}
	return best && { ...best, count };
}

/** Takes kept work back onto its source's key (`into`): what is kept there now moves aside.
 * Returns the draft, or null when it is gone. */
export function take_kept(storage, key, into) {
	const draft = read(storage, key);
	if (!draft?.steps?.length) return null;
	if (key === into) return draft;
	keep_aside(storage, into);
	// taken back, it is the work last on screen: Explore with no source opens it first
	draft.when = Date.now();
	try {
		storage.setItem(DRAFT + into, JSON.stringify(draft));
		storage.removeItem(DRAFT + key);
	} catch {
		// it stays where it was
	}
	return draft;
}

/** The source kept work is on: its first step's, which names a child table's parent too. */
export function kept_source(draft) {
	return draft?.steps?.[0]?.source || null;
}
