// What the save-conflict alert of a dashboard says: who changed it, named as the lists name a
// person (their full name, from the server's `*_by_name`), never by login (critic 6 #15).
// Pure, so it is tested with `node --test`.

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

/** `changed`: {by, by_name, at, chart?}; `user`: the session user; `when`: "now", "5 minutes ago". */
export function stale_words(changed, user, when, __ = ID) {
	if (!changed?.by)
		return __("This dashboard or one of its charts has been modified after you opened it");
	const who = changed.by === user ? __("You") : changed.by_name || __("Someone");
	return changed.chart
		? __("{0} changed the chart {1} {2}, after you opened this dashboard", [
				who,
				changed.chart,
				when,
		  ])
		: __("{0} changed this dashboard {1}, after you opened it", [who, when]);
}
