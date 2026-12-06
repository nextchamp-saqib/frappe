// The app's cards of a shipped dashboard in Customize: where one goes back, and when it can.

/** Whether the draft card `x` is the app's card `card`. */
function same_card(x, card) {
	return card.item_type === "Chart"
		? x.chart === card.chart
		: x.item_type === "Text" && x.text === card.text;
}

/** Where the app puts its card `chart` in `items`: after the nearest of the app's cards before it
 * that is in `items`, else first. */
export function app_place(shipped, items, chart) {
	const at = shipped.findIndex((c) => c.chart === chart);
	for (let i = at - 1; i >= 0; i--) {
		const before = items.findIndex((x) => same_card(x, shipped[i]));
		if (before >= 0) return before + 1;
	}
	return 0;
}

/** The app's width of its card `chart`. */
export function app_width(shipped, chart) {
	return shipped.find((c) => c.chart === chart)?.width || "Half";
}

/** Whether `item`, a card of the app's, is not as the app has it: moved or resized by the site. */
export function is_reset_offered(shipped, item) {
	if (item.added || !item.chart) return false;
	const app = shipped.find((c) => c.chart === item.chart);
	return Boolean(app && (item.customized || (item.width || "Half") !== app.width));
}

/** Reset this card: `items` with the card `key` back at the app's place and width. */
export function reset_card(shipped, items, key) {
	const at = items.findIndex((i) => i._key === key);
	if (at < 0) return items;
	const rest = items.filter((_, n) => n !== at);
	const item = items[at];
	rest.splice(app_place(shipped, rest, item.chart), 0, {
		...item,
		width: app_width(shipped, item.chart),
		customized: false,
	});
	return rest;
}
