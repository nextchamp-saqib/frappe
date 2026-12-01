// A saved metric as a dashboard's card, one shape by both doors: Add Chart in a dashboard's Edit and
// Add to Dashboard on the metric's page (critic 7 #2). A Number of the metric with no date of its
// own, so the card and its panel say one period: the dashboard's (critic 7 #13). Pure, so it is
// tested with `node --test`.

import { card_width } from "../dashboard/grid_rows.js";

/** A number's width on a dashboard, as Add Chart gives every Number (grid_rows.js). */
export const METRIC_CARD_WIDTH = card_width("Number");

/** The spec of a metric's number, before any way. */
export const metric_number = (metric) => ({ version: 1, metrics: [{ metric }] });

/**
 * The card of `metric`: `{title, chart_type, width, spec}`, the plain number. A way kept on the
 * metric is one person's (grammar U1): the shared chart is made without it, and each reader's card
 * reads their own way (dashboard_card.vue, `metric_way`), or meets the refusal and its ways.
 */
export function metric_card(metric, { title = "" } = {}) {
	return {
		title: title || metric,
		chart_type: "Number",
		width: METRIC_CARD_WIDTH,
		spec: metric_number(metric),
	};
}
