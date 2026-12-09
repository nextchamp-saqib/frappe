// What a dashboard's filters reach. Pure, so it is tested with `node --test`.

import { ANY_TIME } from "./periods.js";
import { DATE_FILTER_PERIODS, UNDER, filter_words } from "../builder_shell/conditions.js";

const ID = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]);

/** A spec with what a run added to it (a dashboard's filter values, time range and interval), as a
 * spec of its own: what the rows behind a point and Open in Explore read. A filter the run skipped
 * for some metric is left out, as the run left it out; an interval reaches a chart that has one. A
 * filter on a record is in it as the filters it ran as on the chart's source (`record_as_filters`,
 * none when the spec cannot hold it). */
export function spec_as_run(
	spec,
	{ filters = [], time_range = null, interval = null, record_as_filters = {} } = {},
	skipped = []
) {
	const out = JSON.parse(JSON.stringify(spec));
	const left_out = new Set(skipped.map((s) => JSON.stringify(s.filter)));
	const kept = [
		...filters.filter((f) => !left_out.has(JSON.stringify(f))),
		...Object.values(record_as_filters || {}).flatMap((held) => held || []),
	];
	if (kept.length) out.filters = [...(out.filters || []), ...kept];
	if (
		time_range === ANY_TIME ||
		(time_range && left_out.has(JSON.stringify(["(date)", "range"])))
	) {
		if (time_range === ANY_TIME && out.time) delete out.time.range;
	} else if (time_range) out.time = { ...(out.time || {}), range: time_range };
	if (interval && out.time?.interval && !skipped.some((s) => s.interval))
		out.time.interval = interval;
	if (out.time && !Object.keys(out.time).length) delete out.time;
	return out;
}

/** A run's filters on a record that its spec cannot hold (`record_as_filters` names none for
 * them), as `[fieldname, operator, value]`: Explore says them, and the rows behind a point take them
 * by the dashboard's map. */
export function not_held_filters(run) {
	const held = run?.record_as_filters || {};
	return (run?.record_filters || []).filter(([k]) => held[k] === null);
}

// a filter as a dashboard keeps it, as `frappe.analytics.api.FILTER_KEYS` does; anything else is
// the editor's own state. `match` and `fields` make a filter on a record (spec-next part 9b);
// `columns` names a Dataset's own column, and `link_to` says a Link's values are a Dataset's keys;
// `values_of` and `values_column`, that a text column's are the values of that Dataset's column.
const FILTER_KEYS = [
	"label",
	"fieldname",
	"fieldtype",
	"options",
	"default",
	"note",
	"applies_to",
	"match",
	"fields",
	"columns",
	"link_to",
	"values_of",
	"values_column",
];
export function clean_filter(f) {
	return Object.fromEntries(
		FILTER_KEYS.filter((k) => f[k] !== undefined && f[k] !== null && f[k] !== "").map((k) => [
			k,
			f[k],
		])
	);
}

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

const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

/** Whether a spec's filters hold a condition on a date: a period of its own ("last month") or a
 * day ("2020-06-08"). */
export function has_day_filter(filters) {
	return (filters || []).some((f) =>
		f && !Array.isArray(f) && Array.isArray(f.any)
			? has_day_filter(f.any)
			: Array.isArray(f) &&
			  (f[1] === "timespan" ||
					[f[2]].flat().some((v) => typeof v === "string" && ISO_DAY.test(v)))
	);
}
/** A card's one condition on a date, read as its period where it has no range of its own: two
 * days ("Created On between 2020-06-08 and 2020-07-08") or a period ("Created On Last month"). A
 * card says a period one way, first, whether its range or a filter holds it (U4, I2, critic 6 #16):
 * `{index, range}` with `range` `{from, to}` for `range_label`, or `{words}` ("Last month"); null
 * when no such condition, or more than one, holds the card's days. */
export function own_period_filter(filters) {
	const dated = [];
	(filters || []).forEach((f, index) => {
		if (!Array.isArray(f) || f.length < 3) return;
		const op = String(f[1]).toLowerCase();
		if (op === "timespan") {
			const v = String(f[2] || "").toLowerCase();
			const words = DATE_FILTER_PERIODS.find((p) => p.toLowerCase() === v);
			dated.push(words ? { index, range: { words } } : null);
		} else if (op === "between" && Array.isArray(f[2]) && f[2].every((v) => ISO_DAY.test(v)))
			dated.push({ index, range: { from: f[2][0], to: f[2][1] } });
		else if ([f[2]].flat().some((v) => typeof v === "string" && ISO_DAY.test(v)))
			dated.push(null);
	});
	return dated.length === 1 ? dated[0] : null;
}

/** A chart's own filters as a card's subtitle says them, each in `condition_said`'s words, the one
 * way a condition is said (I2, U4, critic 5 A-4): "Territory is South India", "Created On Last
 * month", "Grand Total more than 3,00,000". `field_of` gives a field's meta (a Check's 1 reads
 * Yes), `label_of` names a field. Each condition is one entry; the conditions of an "any of" are
 * one entry joined by "or" (F2). */
export function describe_filters(
	filters,
	{
		__ = (s, a = []) => s.replace(/\{(\d)\}/g, (_, k) => a[k]),
		label_of = (f) => f,
		field_of = () => null,
		// a number and a day in the site's formats, as the panel's items say them (`value_formats`)
		fmt = String,
		day = String,
		// the fields the result compares in each row's own currency (`in_each_currency`, A-2)
		apart = [],
	} = {}
) {
	const out = [];
	for (const f of filters || []) {
		// any of several conditions: each said, joined by "or"
		if (f && !Array.isArray(f) && Array.isArray(f.any)) {
			const parts = describe_filters(f.any, { __, label_of, field_of, fmt, day, apart });
			if (parts.length) out.push(parts.join(` ${__("or")} `));
			continue;
		}
		if (!Array.isArray(f) || f.length < 3) continue;
		// a condition the chart holds twice is said once
		const words = filter_words(f, { label_of, field_of, fmt, day, __, apart });
		if (!out.includes(words)) out.push(words);
	}
	return out;
}

/** The conditions of a line over a result, joined as the panel joins its rows: "and" (F2); an "any
 * of" says its own "or". "·" only parts one part of the line from the next (U4, critic 5 A-4). */
export function joined_conditions(said, __ = ID) {
	return [...new Set(said.filter(Boolean))].join(` ${__("and")} `);
}

const WHY_INTERVAL = {
	no_interval: "{0} is a breakdown, not a trend: Show by does not change it.",
	days: "{0} counts by day: its date holds no time of day.",
};

/**
 * What the bar did not reach on a card (grammar U6), each as `{key, short, why}`: the subtitle
 * says `short` ("not by week", "every customer") and the info mark by the title says `why`.
 * `skipped` is the result's `skipped_filters`; `values` the bar's values the card was sent
 * (`{fieldname: value}`); `filters` the dashboard's; `left_out` the fieldnames of the filters with a
 * value whose `applies_to` leaves the card out (`left_out_for`); `interval` the bar's "Show by", said only on a card that draws a
 * series (`series`): a number or a list never reads by week. `metrics` are the card's values
 * (`{name, label}`): a filter that reached some of them says the others by name (`part`).
 */
export function skip_notes(
	{
		skipped = [],
		values = {},
		filters = [],
		left_out = [],
		interval = null,
		series = true,
		title = "",
		metrics = [],
	} = {},
	__ = ID
) {
	const out = [];
	const seen = new Set();
	const by_field = Object.fromEntries(filters.map((f) => [f.fieldname, f]));
	const label_of = (k) => __(by_field[k]?.label || k);
	// the card's values a filter did not reach, when it reached others: those are named, and the
	// filter's value still leads the subtitle (critic 8 FH1)
	const missed_values = (k) => {
		const missed = new Set(
			skipped.filter((s) => s.metric && s.filter?.[0] === k).map((s) => s.metric)
		);
		const named = metrics.filter((m) => missed.has(m.name));
		return named.length && named.length < metrics.length
			? named.map((m) => m.label || m.name)
			: null;
	};
	const every = (k, why) => {
		if (seen.has(k)) return;
		seen.add(k);
		const every_one = __("every {0}", [label_of(k).toLowerCase()]);
		const part = missed_values(k);
		out.push(
			part
				? { key: k, short: __("{0}: {1}", [part.join(", "), every_one]), why, part: true }
				: { key: k, short: every_one, why }
		);
	};
	for (const s of skipped) {
		if (s.interval) {
			if (!series || !interval || seen.has("(interval)")) continue;
			seen.add("(interval)");
			out.push({
				key: "(interval)",
				short: __("not by {0}", [__(s.interval)]),
				why: __(WHY_INTERVAL[s.reason] || "Show by does not reach {0}.", [
					title || __("this card"),
				]),
			});
			continue;
		}
		const k = s.filter?.[0];
		if (!k || !(k in values)) continue;
		const f = by_field[k];
		// a balance reads every row up to each period's end: a filter on its date would cut that
		if (s.reason === "balance")
			every(
				k,
				__(
					"A number read at each period's end counts every row up to it, so its date is not filtered: pick the period instead"
				)
			);
		// a value of another source than the chart's first: its column of that name is another's
		// (ticket 239)
		else if (s.reason === "other_source")
			every(
				k,
				__("{0} is not filtered by {1}: only {2} has it.", [
					(
						missed_values(k) || [
							metrics.find((m) => m.name === s.metric)?.label || s.metric,
						]
					).join(", "),
					label_of(k),
					s.of || "",
				])
			);
		else if (s.reason === "record" && s.dataset)
			every(
				k,
				__("{0} has no column that links to a {1}, so the {2} filter does not reach it.", [
					s.dataset,
					__(f?.options || label_of(k)),
					label_of(k),
				])
			);
		else if (s.reason === "record")
			every(
				k,
				__(
					"{0} is not set up for the {1} filter: no field of it is picked to match {2}.",
					[__(s.doctype || ""), label_of(k), __(f?.options || label_of(k))]
				)
			);
		else every(k, __("This card's data has no field {0}.", [label_of(k)]));
	}
	// left out by Applies to: the card is not sent that value (`values_for`), so it is not in `values`
	for (const k of left_out)
		every(
			k,
			__("The {0} filter leaves this card out: see its Where it applies.", [label_of(k)])
		);
	return out;
}

/** What the bar reached on a card, as its subtitle says it (U6): the words of each value that
 * reached it (`values`), led on a card that draws a series by the bar's Show by where it is not the
 * card's own and reached it ("By week"). One the card does not take is in `notes`, as
 * `skip_notes` says it ("not by week"). */
export function reached_words(
	{ values = [], interval = null, own_interval = null, series = true, notes = [] } = {},
	__ = ID
) {
	const by =
		series &&
		interval &&
		interval !== own_interval &&
		!notes.some((n) => n.key === "(interval)");
	return by ? [__("By {0}", [__(interval)]), ...values] : [...values];
}

/** A number over time under the bar's period reads its last period within it: "Nov 2026" under "Last
 * 30 days". Where that period starts after the bar's first day the card shows less than the bar
 * says, so it says so as the bar's other misses are said (U6): `{key, short, why}`, else null.
 * `bucket` is the figure's period's first day, `covers` the result's days, `grain` its interval. */
export function period_note(
	{ period = "", figure = "", bucket = null, covers = null, grain = "", title = "" },
	__ = ID
) {
	if (!period || !figure || !bucket || !covers?.from) return null;
	if (String(bucket).slice(0, 10) <= String(covers.from).slice(0, 10)) return null;
	return {
		key: "(period)",
		short: __("not {0}", [period.charAt(0).toLowerCase() + period.slice(1)]),
		why: __("{0} reads by {1}: it shows {2}, the last {1} of the dashboard's period.", [
			title || __("This card"),
			__(grain || "period"),
			figure,
		]),
	};
}

/** The period a card's subtitle names. A number over time is the figure of its last period, which
 * its figures name (`figure`); until they are read, as while it loads, fails or is refused for
 * adding several currencies, it names none: its range is not its figure's period. Any other card names its
 * range. */
export function card_period({ figure = "", range = "", of_last = false, read = true }) {
	if (figure) return figure;
	return of_last && !read ? "" : range;
}

/** A card's subtitle (grammar U4, choice 8): what the bar did not reach, then its description,
 * its period, what the bar reached and its own filters. A filter is always said: a filtered card never reads as unfiltered. What the bar did not
 * reach leads, so a long description cut short does not hide it (std 4). */
export function card_subtitle({
	description = "",
	period = "",
	reached = [],
	own = [],
	notes = [],
	// the period is "Any time" while a filter of its own reads a date ("Created On Last month"):
	// the two would read against each other, so the filter says the time alone (critic 4 F-23)
	any_time_beside_a_day = false,
	__ = ID,
}) {
	const said_period = any_time_beside_a_day ? "" : period;
	const missed = notes
		.filter((n) => !n.part)
		.map((n) => n.short)
		.join(" · ");
	// a filter that reached some of the values: the values it reached first, then the others
	const missed_part = notes
		.filter((n) => n.part)
		.map((n) => n.short)
		.join(" · ");
	// the period leads, after the person's own description (U4), so a subtitle cut on one line
	// never cuts it; what the bar did not reach comes next (critic 6 #16, #19). The card's own
	// conditions are one part, joined as the panel joins them (critic 5 A-4)
	const parts = [
		String(description || "").trim(),
		said_period,
		missed,
		...reached,
		missed_part,
		joined_conditions(own, __),
	].filter(Boolean);
	const said = parts.join(" · ");
	return said && said[0].toUpperCase() + said.slice(1);
}

// whether the bar's filter `key` adds nothing to the card's own filters, so the subtitle says it
// once (critic 4 #11, critic 5 #12): the server found a filter on a record implied
// (`record_as_filters` holds none for it), or the card's own "=", "in", or "or under it" on the
// field keeps only the bar's values. `bar_op` is the operator the bar's filter ran with: on a tree
// the server reads it as "or under it", so a card's own "or under it" is implied only then.
export function implied_by_own(
	key,
	values,
	own_filters = [],
	record_as_filters = {},
	bar_op = "="
) {
	const held = record_as_filters?.[key];
	if (Array.isArray(held) && !held.length) return true;
	const bar = new Set(values);
	return own_filters.some((f) => {
		if (!Array.isArray(f) || f[0] !== key) return false;
		const op = String(f[1]).toLowerCase();
		if (!["=", "in"].includes(op) && !(op === UNDER && bar_op === UNDER)) return false;
		const own = Array.isArray(f[2]) ? f[2] : [f[2]];
		return own.length > 0 && own.every((v) => bar.has(v));
	});
}
