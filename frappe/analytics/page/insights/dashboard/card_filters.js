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

const OPS = {
	"=": "is",
	"!=": "is not",
	in: "is",
	"not in": "is not",
	">": "more than",
	">=": "at least",
	"<": "less than",
	"<=": "at most",
	like: "contains",
	"not like": "does not contain",
	is: "is",
	between: "between",
	timespan: "",
};

/** A chart's own filters as a card's subtitle says them: "Territory is South India",
 * "Creation last month". `label_of` names a field. */
export function describe_filters(
	filters,
	{ __ = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]), label_of = (f) => f } = {}
) {
	const out = [];
	for (const f of filters || []) {
		// any of several conditions: each said, joined by "or"
		if (f && !Array.isArray(f) && Array.isArray(f.any)) {
			const parts = describe_filters(f.any, { __, label_of });
			if (parts.length) out.push(parts.join(` ${__("or")} `));
			continue;
		}
		if (!Array.isArray(f) || f.length < 3) continue;
		const [field, op, value] = f;
		const label = label_of(field);
		const words = OPS[op] ?? op;
		let v = value;
		if (op === "between" && Array.isArray(value)) v = __("{0} to {1}", value);
		else if (Array.isArray(value))
			v = value.slice(0, 2).join(", ") + (value.length > 2 ? ` +${value.length - 2}` : "");
		else if (op === "is") v = value === "set" ? __("set") : __("not set");
		else if (op === "timespan") v = __(String(value).replace(/^./, (c) => c.toUpperCase()));
		out.push([label, words && __(words), v].filter(Boolean).join(" "));
	}
	return out;
}
