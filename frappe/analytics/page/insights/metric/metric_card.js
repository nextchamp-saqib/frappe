// A saved metric as a dashboard's card, one shape by both doors: Add Chart in a dashboard's Edit and
// Add to Dashboard on the metric's page (critic 7 #2). A Number of the metric, read in the way the
// person keeps on it when its amounts are in several currencies (U1: the way's group, which the
// panel shows), and with no date of its own, so the card and its panel say one period: the
// dashboard's (critic 7 #13). Pure, so it is tested with `node --test`; `read_metric_card`
// (metric_ways.js) asks the engine for the refusal and the person for the way.

import { card_width } from "../dashboard/grid_rows.js";

/** A number's width on a dashboard, as Add Chart gives every Number (grid_rows.js). */
export const METRIC_CARD_WIDTH = card_width("Number");

/** The spec of a metric's number, before any way. */
export const metric_number = (metric) => ({ version: 1, metrics: [{ metric }] });

/**
 * The refusal a metric's page shows, as its card's: each way's grouping over the metric's number.
 * The page reads its own definition, and also by month; the card reads the saved metric over the
 * dashboard's period, so only the grouping each way adds carries over (critic 7 #13).
 */
export function card_refusal(metric, refusal) {
	if (!refusal) return null;
	return {
		...refusal,
		ways: (refusal.ways || []).map((w) => ({
			...w,
			spec: w.spec?.group_by
				? { ...metric_number(metric), group_by: w.spec.group_by }
				: null,
		})),
	};
}

/**
 * The card of `metric`: `{title, chart_type, width, spec}`. `refused` is the engine's refusal of
 * its number (null when it adds no currencies), `kept` the name of the way the person keeps on it.
 */
export function metric_card(metric, { title = "", refused = null, kept = "" } = {}) {
	const way = (kept && (refused?.ways || []).find((w) => w.way === kept && w.spec)) || null;
	return {
		title: title || metric,
		chart_type: "Number",
		width: METRIC_CARD_WIDTH,
		spec: way ? way.spec : metric_number(metric),
	};
}
