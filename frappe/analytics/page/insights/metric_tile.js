// A home Metric as frappe-ui's own NumberCard draws it (choice 35): one value, its change as the
// card's delta, and nothing the card has no place for (no period line, no second figure). A Metric
// in several currencies shows its first; the others are the card's tooltip. Pure, so it is tested
// with `node --test`.

import { figure_text } from "./builder_shell/number_figures.js";

/**
 * NumberCard's props for `number` (number_figures' answer), and the card's `tooltip`.
 * @param {Object|null} number  { figures, delta }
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
	// a change only for one figure: two currencies have no one change (U1)
	const d = figures.length === 1 && number?.delta;
	if (first && d && d.value !== null && d.value !== undefined) {
		const round = (m) => Math.round(m * 10) / 10;
		Object.assign(card, {
			delta: d.value,
			deltaCaption: d.caption || "",
			// from nothing the change is in the value's own unit ("₹ 1,200"), else a percent or points
			deltaSuffix: d.figure ? "" : d.unit || "%",
			deltaFormat: d.figure
				? (m) => text({ ...d.figure, value: m })
				: (m) => round(m).toLocaleString(locale),
			// NumberCard reads good news from the sign: a fall that is good, or a rise that is bad,
			// flips it; a Metric with no better direction keeps the card's own colours
			negativeIsBetter:
				(d.tone === "good" && d.value < 0) || (d.tone === "bad" && d.value > 0),
		});
	}
	return card;
}
