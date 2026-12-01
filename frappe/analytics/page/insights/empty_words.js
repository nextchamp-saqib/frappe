// What a result with nothing to show says, and the buttons under it (grammar T3, N7): one function
// for every shape (a number, a chart, a table, a list, a dashboard's card, home's tile, a saved
// chart, a metric's page), so no two places say an empty result two ways (critic 6 #11). The cases
// are written as a table in `empty_words.test.mjs`. Pure: the caller passes its `__`.

import { joined_conditions } from "./dashboard/card_filters.js";
import { has_values } from "./builder_shell/number_figures.js";
import { left_out_note } from "./chart/chart_config.js";

const ID = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, i) => args[i] ?? "");
const lower = (t) => (t ? t.charAt(0).toLowerCase() + t.slice(1) : t);

/** The narrowest cause the server could tell (`why`, the result's `empty`: `api.why_empty`), with
 * what left nothing named, and a button for each that opens it:
 * - `none`: no row of the DocType the reader may read at all ("No Opportunities yet", or "…you can
 *   read" when their permissions narrow it): no button, no filter would change it;
 * - `bar` (a card): rows, but none under the dashboard's period and filters that reached it: those
 *   named, each a button that opens it in the bar;
 * - `own`: rows, but none under the shape's own period and filters: those named. On a card they
 *   are changed in Explore (Open in Explore); on a page (`where: "page"`: Explore, a saved chart)
 *   each is a button that opens that filter in the panel (`filter:period`, `filter:<fieldname>`).
 * A number whose last period is empty while those before are not (`last`: `{period, grain,
 * partial}`) names that period. When nothing is named, the value's own conditions left nothing:
 * "No Items that Active Subcontracted Items counts", by the value's name (`title`), or "No Items".
 * `many` is the DocType's plural ("Sales Invoices"); `reached` is `[key, label, words, fixed]` of the
 * bar's filters that reached a card (`fixed`: the reader may pick no other value); `period` the bar's period in words where it reaches;
 * `own_period` and `own` (words) the shape's own; `own_keys` `[key, label]` of the own filters a
 * page can open; `limited`: the reader's permissions narrow what they see. */
export function empty_words(
	{
		why = null,
		where = "card",
		many = "",
		title = "",
		period = "",
		period_reaches = false,
		own_period = "",
		own = [],
		own_keys = [],
		reached = [],
		last = null,
		limited = false,
	},
	__ = ID
) {
	const noun = many || __("data");
	const page = where === "page";
	const change_period = [
		{ key: "period", label: __("Change the period"), icon: "lucide-calendar" },
	];
	// a filter the reader cannot change (their User Permissions pin it to its one value: `fixed`)
	// is named, but offers no button that would change nothing (critic 6 #11)
	const change_filters = reached
		.filter(([, , , fixed]) => !fixed)
		.map(([key, label]) => ({
			key: `filter:${key}`,
			label: __("Change {0}", [label]),
			icon: "lucide-filter",
		}));
	// a page opens its own period and filters where they are set: the panel's items
	const own_buttons = [
		...(own_period
			? [{ key: "filter:period", label: __("Change the period"), icon: "lucide-calendar" }]
			: []),
		...own_keys.map(([key, label]) => ({
			key: `filter:${key}`,
			label: __("Change {0}", [label]),
			icon: "lucide-filter",
		})),
	];
	const explore = [{ key: "explore", label: __("Open in Explore"), icon: "lucide-compass" }];
	// every row it read was left out for its currencies: that is said, with what to fill in, not
	// a filter that kept none (critic 6 #2)
	if (why?.cause === "left_out")
		return { message: left_out_note(why.left_out, { __ }), actions: page ? [] : explore };
	if (why?.cause === "none")
		return {
			message:
				why.limited || limited
					? __("No {0} you can read", [noun])
					: __("No {0} yet", [noun]),
			actions: [],
		};
	if (last?.period) {
		const message = last.partial
			? __("No {0} yet this {1}", [noun, __(last.grain || "period")])
			: __("No {0} in {1}", [noun, last.period]);
		const actions = page
			? own_buttons.filter((b) => b.key === "filter:period")
			: period_reaches
			? change_period
			: explore;
		return { message, actions };
	}
	const own_range = own_period && !period_reaches ? own_period : "";
	if (!page && (why?.cause === "bar" || (!why && !own.length && !own_range))) {
		const parts = reached.map(([, , words]) => words).filter(Boolean);
		const when = period_reaches && period ? lower(period) : "";
		let message;
		if (when && parts.length)
			message = __("No {0} in {1} for {2}", [noun, when, parts.join(", ")]);
		else if (when) message = __("No {0} in {1}", [noun, when]);
		else if (parts.length) message = __("No {0} for {1}", [noun, parts.join(", ")]);
		else message = __("No {0}", [noun]);
		return { message, actions: [...(period_reaches ? change_period : []), ...change_filters] };
	}
	// the shape's own: its period, its filters, or else the value's own conditions
	const conditions = joined_conditions(own, __);
	let message;
	if (own_range && own.length)
		message = __("No {0} in {1} where {2}", [noun, lower(own_range), conditions]);
	else if (own_range) message = __("No {0} in {1}", [noun, lower(own_range)]);
	else if (own.length) message = __("No {0} where {1}", [noun, conditions]);
	// a card names its value, or itself; a page with no cause told (a later step) names nothing
	// it does not know
	else if (!page) message = __("No {0} that {1} counts", [noun, title || __("this card")]);
	else if (title && why?.cause === "own") message = __("No {0} that {1} counts", [noun, title]);
	else message = __("No {0}", [noun]);
	// a card's own conditions are changed in Explore, always one step away (T3)
	return { message, actions: page ? own_buttons : explore };
}

/** What an empty number says, wherever a number is drawn: a dashboard's card, Explore, a saved
 * chart, a metric's page and home's tile (critic 5 A-5). `result` is the engine's, `number` its
 * `number_figures`; its last period empty while those before are not, or a period to date with
 * nothing yet, is named ("No Sales Invoices yet this month"); else `empty_words`' cause. A tile
 * with no room cuts these words, never says others. The rest is `empty_words`' own. */
export function number_empty({ result, number, ...rest }, __ = ID) {
	const r = result || {};
	let last = null;
	if (number?.period && (number.nothing_yet || has_values(r.columns || [], r.rows || []))) {
		const bucket = String(number.bucket ?? "").slice(0, 10);
		last = {
			period: number.period,
			grain: r.covers?.interval || "",
			partial:
				Boolean(number.nothing_yet) ||
				(Boolean(bucket) && String(r.partial?.last?.period || "").slice(0, 10) === bucket),
		};
	}
	return empty_words({ why: r.empty || null, last, ...rest }, __);
}
