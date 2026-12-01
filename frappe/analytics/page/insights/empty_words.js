// What a result with nothing to show says, and the buttons under it (grammar T3, N7): one function
// for every shape (a number, a chart, a table, a list, a dashboard's card, home's tile, a saved
// chart, a metric's page), so no two places say an empty result two ways (critic 6 #11). The cases
// are written as a table in `empty_words.test.mjs`. Pure: the caller passes its `__`.

import { joined_conditions } from "./dashboard/card_filters.js";
import { has_values } from "./builder_shell/number_figures.js";
import { left_out_note } from "./chart/chart_config.js";
import { plural } from "./explore/state.js";

const ID = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, i) => args[i] ?? "");
const lower = (t) => (t ? t.charAt(0).toLowerCase() + t.slice(1) : t);

/** What an empty result counts, in the plural: one DocType's ("Sales Invoices"), or several
 * joined ("Quotations, Sales Orders or Sales Invoices"), never "data" or "rows" (ticket 162's #6). */
export function many_of(doctypes = [], __ = ID, locale = "en") {
	const names = [...new Set(doctypes.filter(Boolean))].map((d) => plural(__(d)));
	// the list's commas and "or" in the reader's language
	return new Intl.ListFormat(locale || "en", { type: "disjunction" }).format(names);
}

// a period in a sentence as the subtitle says it: "today", "this month", "in the last 12 months",
// "in Nov 2026", never "in today" (ticket 162's #9)
const RELATIVE = /^(today|yesterday|this |last [a-z]|next [a-z]|any time|after |before )/i;
const COUNTED = /^(last \d|next \d|week of )/i;
function in_period(words, __) {
	if (!words) return "";
	if (RELATIVE.test(words)) return lower(words);
	if (COUNTED.test(words)) return __("in the {0}", [lower(words)]);
	return __("in {0}", [words]);
}
/** A Number's period on a page that shows its range too: which of the range it is, so the line
 * and the panel's period item read together ("Dec 2026 (to date), the last month of the last 12
 * months"; grammar U10, ticket 162's #7). Without a range or a grain, the period alone. */
export function number_period_of_range(figure, range, grain, __ = ID) {
	if (!figure || !range || !grain) return figure || "";
	const of = COUNTED.test(range)
		? __("the {0}", [lower(range)])
		: RELATIVE.test(range)
		? lower(range)
		: range;
	return __("{0}, the last {1} of {2}", [figure, __(grain), of]);
}
const no = (noun, when, __) => (when ? __("No {0} {1}", [noun, when]) : __("No {0}", [noun]));

/** The narrowest cause the server could tell (`why`, the result's `empty`: `api.why_empty`), with
 * what left nothing named, and a button for each that opens it:
 * - `none`: no row of the DocType the reader may read at all ("No Opportunities yet", or "…you can
 *   read" when their permissions narrow it): no button, no filter would change it;
 * - `bar` (a card): rows, but none under the dashboard's period and filters that reached it;
 * - `own`: rows, but none under the shape's own period and filters. On a card they are changed in
 *   Explore (Open in Explore); on a page (`where: "page"`: Explore, a saved chart) each is a button
 *   that opens that filter in the panel (`filter:period`, `filter:<fieldname>`).
 * Of these, only what `why.by` names is said and offered ("period", a fieldname): a filter whose
 * removal alone leaves rows, or, when none does, one that leaves nothing by itself; the period
 * alone when nothing at all is in it. `by` empty: they left nothing together, all are said and
 * none offered. A value whose own conditions leave nothing (`why.value`, a saved metric's filter)
 * is said in words, with no button: the reader cannot change it here (critic 7 #5, #6). Without
 * `by` (a cause the server could not tell) every one is said.
 * A number whose last period is empty while those before are not (`last`: `{period, grain,
 * partial}`) names that period. When nothing is named, the value's own conditions left nothing:
 * "No Items that Active Subcontracted Items counts", by the value's name (`title`), or "No Items".
 * `many` is the DocType's plural ("Sales Invoices"); `reached` is `[key, label, words, fixed]` of the
 * bar's filters that reached a card (`fixed`: the reader may pick no other value); `period` the
 * bar's period in words where it reaches; `own_period` and `own` the shape's own: `own` its
 * conditions in words, each `[fieldname, words]` (or words alone, said whatever `by` says);
 * `own_keys` `[key, label]` of the own filters a page can open; `limited`: the reader's
 * permissions narrow what they see. */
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
	// what the server named as the cause; null: it could not tell, so every one is said
	const by = Array.isArray(why?.by) ? new Set(why.by) : null;
	// a page's key is "<step>:<fieldname>"; none told alone (together): each is said
	const named = (key) => !by?.size || by.has(String(key).replace(/^\d+:/, ""));
	const only_period = by?.size === 1 && by.has("period");
	const change_period = [
		{ key: "period", label: __("Change the period"), icon: "lucide-calendar" },
	];
	// a filter the reader cannot change (their User Permissions pin it to its one value: `fixed`)
	// is named, but offers no button that would change nothing (critic 6 #11)
	const change_filters = (list) =>
		list
			.filter(([, , , fixed]) => !fixed)
			.map(([key, label]) => ({
				key: `filter:${key}`,
				label: __("Change {0}", [label]),
				icon: "lucide-filter",
			}));
	const filter_button = ([key, label]) => ({
		key: `filter:${key}`,
		label: __("Change {0}", [label]),
		icon: "lucide-filter",
	});
	const period_button = {
		key: "filter:period",
		label: __("Change the period"),
		icon: "lucide-calendar",
	};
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
	if (last?.period && (!by || only_period)) {
		// under the bar's period it reads that period: said in the bar's words, as its neighbours
		// say it ("No Sales Invoices this month", grammar U10)
		const message =
			!page && period_reaches && period
				? no(noun, in_period(period, __), __)
				: last.partial
				? __("No {0} yet this {1}", [noun, __(last.grain || "period")])
				: __("No {0} in {1}", [noun, last.period]);
		const actions = page
			? own_period
				? [period_button]
				: []
			: period_reaches
			? change_period
			: explore;
		return { message, actions };
	}
	// a value's own conditions left nothing whatever the filters: said, and nothing to press
	if (why?.value?.length) {
		const conditions = joined_conditions(
			why.value.flatMap((v) => v.conditions),
			__
		);
		const whose = why.value.map((v) => v.label).join(", ");
		return {
			message: __("No {0} where {1}: {2} counts only those", [noun, conditions, whose]),
			actions: [],
		};
	}
	// they left nothing together: each is said, none offered alone (it would change nothing)
	const together = Boolean(by) && !by.size;
	const own_range = own_period && !period_reaches ? own_period : "";
	const bar_cause = why?.cause === "bar" && !(only_period && own_range);
	if (!page && (bar_cause || (!why && !own.length && !own_range))) {
		const shown = reached.filter(([key]) => named(key));
		const parts = shown.map(([, , words]) => words).filter(Boolean);
		const when = period_reaches && period && named("period") ? in_period(period, __) : "";
		const names = parts.join(", ");
		const message = !parts.length
			? no(noun, when, __)
			: when
			? __("No {0} {1} for {2}", [noun, when, names])
			: __("No {0} for {1}", [noun, names]);
		return {
			message,
			actions: together ? [] : [...(when ? change_period : []), ...change_filters(shown)],
		};
	}
	// the shape's own: its period, its filters, or else the value's own conditions
	const keyed = own.map((o) => (Array.isArray(o) ? o : [null, o]));
	// words with no key are said whatever `by` says, unless others carry keys to tell them apart
	const told = keyed.some(([key]) => key !== null);
	const said_own = keyed
		.filter(([key]) => (key === null ? !told || !by : named(key)))
		.map(([, words]) => words);
	// the period named: the shape's own, or the bar's where the server says it emptied it
	const range = named("period")
		? own_range || (by?.has("period") && period_reaches ? period : "")
		: "";
	const conditions = joined_conditions(said_own, __);
	const when = in_period(range, __);
	let message;
	if (when && said_own.length) message = __("No {0} {1} where {2}", [noun, when, conditions]);
	else if (when) message = no(noun, when, __);
	else if (said_own.length) message = __("No {0} where {1}", [noun, conditions]);
	// a card names its value, or itself; a page with no cause told (a later step) names nothing
	// it does not know
	else if (!page) message = __("No {0} that {1} counts", [noun, title || __("this card")]);
	else if (title && why?.cause === "own") message = __("No {0} that {1} counts", [noun, title]);
	else message = __("No {0}", [noun]);
	// a card's own conditions are changed in Explore, always one step away (T3); a page opens
	// each one named where it is set, the panel's items
	if (!page) return { message, actions: explore };
	if (together) return { message, actions: [] };
	return {
		message,
		actions: [
			...(range ? [period_button] : []),
			...own_keys.filter(([key]) => named(key)).map(filter_button),
		],
	};
}

/** What an empty number says, wherever a number is drawn: a dashboard's card, Explore, a saved
 * chart, a metric's page and home's tile (critic 5 A-5). `result` is the engine's, `number` its
 * `number_figures`; its last period empty while those before are not, or a period to date with
 * nothing yet, or a period with nothing in it at all (`by: ["period"]`), is named ("No Sales
 * Invoices yet this month"); else `empty_words`' cause. A tile
 * with no room cuts these words, never says others. The rest is `empty_words`' own. */
export function number_empty({ result, number, ...rest }, __ = ID) {
	const r = result || {};
	let last = null;
	// the period it reads has nothing at all: that period is the cause, whatever else left nothing
	const only_period = r.empty?.by?.length === 1 && r.empty.by[0] === "period";
	// nothing yet, where the server told another cause (a filter), is that cause's
	const told = Array.isArray(r.empty?.by) && !only_period;
	if (
		number?.period &&
		((number.nothing_yet && !told) || only_period || has_values(r.columns || [], r.rows || []))
	) {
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
