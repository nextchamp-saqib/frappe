// A home Metric as frappe-ui's own NumberCard draws it (choice 35): one value and nothing else (no
// period line, no change, no second figure: one number a card). A Metric
// in several currencies shows its first; the others are the card's tooltip. Pure, so it is tested
// with `node --test`.

import { figure_text } from "./builder_shell/number_figures.js";

/**
 * NumberCard's props for `number` (number_figures' answer), and the card's `tooltip`.
 * @param {Object|null} number  { figures }: its `delta` is not shown
 * @param {Object} opts  { locale, formats, empty: no value to show, empty_message: why }
 */
export function tile_card(
	number,
	{ locale, formats = null, empty = false, empty_message = "" } = {}
) {
	const figures = (!empty && number?.figures) || [];
	const first = figures.find((f) => f.value !== null && f.value !== undefined) || null;
	const text = (f) => figure_text(f, { locale, formats });
	const others = figures
		.filter((f) => f !== first)
		.map(text)
		.join(" · ");
	const card = {
		value: first ? first.value : null,
		format: first ? (v) => text({ ...first, value: v }) : undefined,
		tooltip: first ? others : empty_message,
	};
	return card;
}
