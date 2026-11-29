// What a dashboard's filters reach. Pure, so it is tested with `node --test`.

/**
 * The filters after the last card of `chart` leaves `items` (the items left): a filter no longer
 * names it, and a filter that reached only cards that are gone goes too. Returns the filters
 * kept and the labels of those that went.
 */
export function filters_after_removal(filters, items, chart) {
	if (!chart || items.some((i) => i.chart === chart)) return { filters, gone: [] };
	const charts_left = items.some((i) => i.item_type === "Chart" && i.chart);
	const kept = [];
	const gone = [];
	for (const f of filters) {
		const named = Array.isArray(f.applies_to) ? f.applies_to.filter((c) => c !== chart) : null;
		// a filter that named this chart and no other goes with it; one that named none stays
		const served_only_this = named && !named.length && f.applies_to.includes(chart);
		if (served_only_this || (!named && !charts_left)) gone.push(f.label || f.fieldname);
		else kept.push(named ? { ...f, applies_to: named } : f);
	}
	return { filters: kept, gone };
}
