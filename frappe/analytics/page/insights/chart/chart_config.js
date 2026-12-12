/**
 * An analytics query result, turned into the props of a frappe-ui chart.
 *
 *     chart_config(chart_type, columns, rows, options, env) → config
 *
 * Pure: no Vue, no DOM, no `frappe`, so the Flow chat (its own Vite project) imports this
 * same file. `columns` and `rows` are the result shape of the analytics query API: each
 * column is `{name, label, kind: "time" | "group" | "metric", fieldtype, format, precision}`
 * and each row an array in column order.
 *
 * Nothing needs configuring to draw a result: a time column becomes the x axis, a group
 * column the series or the categories, and several metrics several series.
 *
 * `options`, all optional, and only what a dashboard card needs:
 *
 *   stacked      true, or "percent": each category's stack to 100%. Bar, Row, and the areas of a
 *                Line. With no time and one group, the groups are one bar (Desk's Percentage).
 *   series       {value's key: {type: "bar" | "line" | "area", axis: "y" | "y2", color}}. Bar and
 *                Line: how each value is drawn, which value axis it reads against, and its colour,
 *                one of SERIES_COLORS (a split's series take the palette's, by place).
 *   area         Boolean. Line: every series as an area.
 *   reference_lines  [{value, label?}]. Bar, Row, Line: a rule across the plot at each value.
 *   axis_to_range_end  Boolean. Bar, Line: the time axis runs to the range's end
 *                (`env.range_end`), its periods past the last row drawn empty.
 *   shape        "full" | "half". Donut: a whole ring or a half one.
 *   totals       Boolean, default true. Table: the total row.
 *   color_scale  {value's key: "sequential" | "diverging"}. Table: each cell of the value tinted
 *                by its place between the column's least and most; "diverging", by its distance
 *                from zero, red below it and blue above, zero untinted.
 *   filter_row   Boolean. Table: a row of filters under its head; what a reader types there
 *                (`env.narrow`) is their own and narrows the rows, the total row adding up those.
 *   trend        [value's key]. Table read across a time (`across`): each value shows its figure
 *                at the last period, and each one named here a line of every period beside it.
 *   show_legend  Boolean, default true. Shows the legend when there is more than one series.
 *   show_values  Boolean. Prints each value on its mark (Bar, Row, Line) or each slice's
 *                share (Donut).
 *   color        A CSS color. The color of a one-series chart, or of Number's reading.
 *   palette      "sequential" | "categorical" | "diverging", or a list of CSS colors. The
 *                ramp series and slices take their colors from. frappe-ui's default when unset.
 *   max_series   Number. Donut: the slices shown before the rest are summed into "Others".
 *                Bar, Row, Line split by a group: the series shown before "Others".
 *   x_label      Title of the category or time axis.
 *   y_label      Title of the value axis.
 *   y_min        Number. Where the value axis starts; unset follows the data.
 *   sparkline    Boolean, default true. Number: the line of its periods under the reading. A
 *                card too short for it and the comparison line under it sets false.
 *
 * `env`, optional, is where the caller prints numbers. Desk passes its own formatters, so a
 * value reads as desk prints a field of its type; without them `Intl` prints it.
 *
 *   locale            "en", "en-IN", ...
 *   currency          The currency a Currency column is in when the column names none.
 *   format(value, column)          A full value, such as "₹ 12,345.67".
 *   format_compact(value, column)  A shortened one, such as "₹ 12.3 L", for axes and Number.
 *   __(text)          Translates a label.
 *
 * Amounts of several currencies are never one number: the result has a row per currency or per
 * record that says it (a company), its `currency_group` column says which, and the metric column
 * names it as `currency_field` (the currency itself) or `currency_by` (the record, with each one's
 * currency). Each currency is then a series, a reading or a row of its own, printed in its own
 * currency, and nothing adds them up: no total, no donut's hole. A currency is a unit: two
 * currencies take an axis each, several amounts a series each per group, and a value that is not
 * an amount is not drawn; a chart that cannot give each its own axis (a Row, a Donut, more than
 * two) is drawn as the table. A group that keeps currencies apart (`currency_apart`) and holds one value names
 * nothing: it is left out of the series' names.
 *
 * What a type cannot draw as set is said, not dropped in silence: `notes` lists it in words, for a
 * line under the chart (grammar H1, N3).
 *
 * A Funnel draws the values in order, each a stage (`mvp/remaining-gaps-design.md` part 3): no
 * group, two values or more, all of one unit. What it cannot draw it refuses in words
 * (`refused`), and a stage that counts more than the one before is drawn and said.
 *
 * The returned config is `{type, component_props, table, meta, notes}`. `type` is one of
 * number | line | bar | row | donut | funnel | table; `component_props` are the frappe-ui chart's
 * props; `table` is set for Table; `meta` is what `point_for_event` reads to tell a click.
 */

import { day_range, number_figures } from "../builder_shell/number_figures.js";
import { short_amount } from "./short_amount.js";
import { value_words } from "../field_words.js";
import { currency_group_label } from "../explore/result_columns.js";

export const CHART_TYPES = ["Number", "Line", "Bar", "Row", "Donut", "Funnel", "Table"];

// frappe-ui's key for the bucket `maxSlices` and `maxSeries` sum the tail into (its
// `OTHERS_KEY`, written out so this file imports nothing)
export const OTHERS_KEY = "__others__";

// the slices a ring draws before the rest are one "Others" when the person set no number:
// frappe-ui's own default, named here so the Chart tab says what is drawn
export const DEFAULT_SLICES = 8;

const SERIES_KEY = "__series";

/** A series' colours: frappe-ui's categorical ramp by name, in the order `dark_ramp.css` sets
 * it, so a picked colour is the one the value would take by its place, in light and dark. */
export const SERIES_COLORS = [
	"blue",
	"green",
	"violet",
	"amber",
	"red",
	"light_blue",
	"light_green",
	"light_violet",
	"light_amber",
	"light_red",
];

/** The CSS colour of a series colour's name, or null for a name it does not know. */
export function series_color(name) {
	const k = SERIES_COLORS.indexOf(name);
	return k < 0 ? null : `var(--chart-categorical-${k + 1})`;
}

/**
 * @param {string} chart_type  Number | Line | Bar | Row | Donut | Funnel | Table (any case)
 * @param {Array<Object>} columns
 * @param {Array<Array>} rows
 * @param {Object} [options]
 * @param {Object} [env]  also the result's `partial` and `limited_by`, when it has them
 */
export function chart_config(chart_type, columns = [], rows = [], options = {}, env = {}) {
	const config = drawn_config(chart_type, columns, rows, options, env);
	const added = [ranked_note(columns, rows, env), limited_note(env.limited_by, env)].filter(
		Boolean
	);
	return added.length ? { ...config, notes: [...config.notes, ...added] } : config;
}

/** "The first 10 in each currency…": a spec's first N (`env.limit`) over groups that keep
 * currencies apart are ranked in each currency, as amounts in two are not compared, so more than N
 * show; said, or a title that promises N reads as wrong (critic 4 #9). "" otherwise. */
export function ranked_note(columns, rows, env = {}) {
	if (!env.limit) return "";
	const index = (pick) => columns.map((c, i) => (pick(c) ? i : -1)).filter((i) => i >= 0);
	const apart = index((c) => c.kind === "group" && (c.currency_apart || c.currency_group));
	const groups = index((c) => c.kind === "group");
	const distinct = (at) => new Set(rows.map((r) => JSON.stringify(at.map((i) => r[i])))).size;
	if (!apart.length || distinct(apart) < 2 || distinct(groups) <= env.limit) return "";
	return translate(
		env,
		"The first {0} in each currency: amounts in different currencies are not ranked together.",
		[env.limit]
	);
}

/** "Shows only what you can read: Kaveri Traders": the records the reader's permissions limit a
 * result's numbers to (its `limited_by`), or "". One sentence for every shape and every cause: a
 * rule of the DocType (only one's own, a permission query) names no record, so the sentence ends
 * before the names (critic 4 F-41, critic 5 A-6). */
export function limited_note(limited_by, env = {}) {
	const limits = limited_by || [];
	if (!limits.length) return "";
	const values = limits.flatMap((l) => l.values || []);
	if (!values.length) return translate(env, "Shows only what you can read");
	// a result names the first few records of each DocType and counts them all
	const count = limits
		.filter((l) => !l.rule)
		.reduce((n, l) => n + (l.count ?? (l.values || []).length), 0);
	const shown =
		count > 3
			? translate(env, "{0} and {1} more", [values.slice(0, 3).join(", "), count - 3])
			: values.join(", ");
	return translate(env, "Shows only what you can read: {0}", [shown]);
}

/** The rows a number leaves out because its new column has no value there, two of its amounts
 * being in different currencies (the engine's `left_out`, critic 5 C-6): said beside what a
 * permission narrows, never left unsaid. */
export function left_out_note(left_out, env = {}) {
	const count = (n) => Number(n).toLocaleString(env.locale || undefined);
	// why: the two currencies differ, or an amount says none (`unset`), or some of each
	const words = (l) => {
		const unset = l.unset || 0;
		if (l.rows === 1)
			return unset
				? "{0} leaves out 1 row: an amount on it says no currency"
				: "{0} leaves out 1 row: its two currencies differ";
		if (!unset) return "{0} leaves out {1} rows: their two currencies differ";
		if (unset === l.rows) return "{0} leaves out {1} rows: an amount on each says no currency";
		return "{0} leaves out {1} rows: their two currencies differ, or an amount says none";
	};
	// the amount that says none and the field that would say it, so the person knows what to fill
	// in (critic 6 #2)
	const what = (l) =>
		(l.unset_by || [])
			.map((u) =>
				u.first
					? // the column is in its first amount's currency, so that one needs a currency even
					  // where it is 0: the other order is a way too (critic 6 #2)
					  translate(
							env,
							"{0} has no {1}, and the column is in the first amount's currency: put another amount first, fill {1} in, or filter those rows out.",
							[u.field, u.currency_field]
					  )
					: translate(env, "{0} has no {1}: fill it in, or filter those rows out.", [
							u.field,
							u.currency_field,
					  ])
			)
			.join(" ");
	return (left_out || [])
		.map((l) =>
			[translate(env, words(l), [l.label, count(l.rows)]), what(l)]
				.filter(Boolean)
				.join(". ")
		)
		.join(" · ");
}

const GRAIN_END = {
	day: "at each day's end",
	week: "at each week's end",
	month: "at each month's end",
	quarter: "at each quarter's end",
	year: "at each year's end",
};
// "at each quarter's last month": a period of a snapshot by the grain it reads
const GRAIN_LAST = {
	week: "at each week's last {0}",
	month: "at each month's last {0}",
	quarter: "at each quarter's last {0}",
	year: "at each year's last {0}",
};
const GRAIN_LAST_OF = { day: "day", week: "week", month: "month", quarter: "quarter" };
const GRAIN_PLURAL = {
	day: "days",
	week: "weeks",
	month: "months",
	quarter: "quarters",
	year: "years",
};
/** How a chart's periods read, said after its period: "Last 12 months · at each month's end" for
 * a level (30 C), ", beside the same months a year before" or ", against the same months a year
 * before" for a year before on the period (31 B). Empty for a chart of neither. */
export function reading_words(columns = [], env = {}) {
	const grain = columns.find((c) => c.kind === "time")?.interval || null;
	const metrics = columns.filter((c) => c.kind === "metric");
	const parts = [];
	const level = metrics.some((c) => c.over_time === "to_date");
	if (level && GRAIN_END[grain]) parts.push(` · ${translate(env, GRAIN_END[grain])}`);
	// a level stated for each month, read by a longer period: each period is its last month (223)
	const snapshot = metrics.find((c) => c.over_time === "snapshot" && c.grain !== grain);
	if (snapshot && !level && GRAIN_LAST[grain] && GRAIN_LAST_OF[snapshot.grain])
		parts.push(
			` · ${translate(env, GRAIN_LAST[grain], [
				translate(env, GRAIN_LAST_OF[snapshot.grain]),
			])}`
		);
	const plural = translate(env, GRAIN_PLURAL[grain] || "periods");
	const back = metrics.find((c) => c.offset?.periods)?.offset.periods;
	const against = metrics.find((c) => c.compare?.periods && c.show_as)?.compare.periods;
	if (metrics.some((c) => c.offset === "year"))
		parts.push(translate(env, ", beside the same {0} a year before", [plural]));
	else if (metrics.some((c) => c.compare === "year" && c.show_as))
		parts.push(translate(env, ", against the same {0} a year before", [plural]));
	else if (back)
		parts.push(translate(env, ", beside the same {0} {1} {0} before", [plural, back]));
	else if (against)
		parts.push(translate(env, ", against the same {0} {1} {0} before", [plural, against]));
	return parts.join("");
}

/** The period of a level by period that read the last grain (`{period, read}`: the quarter
 * "2026-10-01" read "2026-12-01"), the one its total over the periods is: null for a value that
 * adds up, or with no period. */
function level_last(m) {
	if (m.over_time !== "snapshot" || !m.at || typeof m.at !== "object") return null;
	let last = null;
	for (const [period, read] of Object.entries(m.at))
		if (!last || read > m.at[last]) last = period;
	return last ? { period: day_of(last), read: day_of(m.at[last]) } : null;
}
const day_of = (v) => (v == null ? null : String(v).slice(0, 10));

/** A table of levels by period: its Total is the range's last month with rows, which it says,
 * "Total, at Dec 2026" (223). Null when any value adds up. */
function level_total_label(metrics, env) {
	if (!metrics.length || !metrics.every((m) => m.over_time === "snapshot" && m.at)) return null;
	const read = metrics.flatMap((m) => (typeof m.at === "string" ? [m.at] : Object.values(m.at)));
	if (!read.length) return null;
	const last = read.sort().at(-1);
	return translate(env, "Total, at {0}", [format_period(last, metrics[0].grain, env)]);
}

/** Why a value asked in one currency (the engine's `convert`, ticket 210) is shown in each
 * currency instead: a row with no rate, rates the reader may not read. What it is in is said in
 * the card's own words (`convert_words`). */
export function convert_note(convert, env = {}) {
	const entries = convert || [];
	const why = [...new Set(entries.map((c) => c.not_converted).filter(Boolean))];
	if (!why.length) return "";
	return translate(env, "In each currency: {0}", [
		why.map((w) => String(w).replace(/<[^>]*>/g, "")).join("; "),
	]);
}

/** A converted value in the card's own words, after its period (M3): " · in USD, at each day's
 * rate", or " · in each currency" when it could not be converted (R6's words). A page that says
 * `convert_note` beside it (`why_said`) says only the first: the note begins "In each currency". */
export function convert_words(convert, env = {}, { why_said = false } = {}) {
	const entries = convert || [];
	if (!entries.length) return "";
	if (entries.some((c) => c.not_converted))
		return why_said ? "" : ` · ${translate(env, "in each currency")}`;
	const to = [...new Set(entries.map((c) => c.to))];
	return to.length === 1 ? ` · ${translate(env, "in {0}, at each day's rate", [to[0]])}` : "";
}

/** What a result says beside it: what a permission narrows, and the rows a number leaves out.
 * Rows left out that leave nothing to show are said once, by the empty result in their place
 * (`empty_words`, critic 7 #8). */
export function result_note(result, env = {}) {
	const said_in_place = result?.empty?.cause === "left_out";
	return [
		convert_note(result?.convert, env),
		limited_note(result?.limited_by, env),
		said_in_place ? "" : left_out_note(result?.left_out, env),
		// too many periods and groups to fill: a group's months with no rows show no value
		result?.empty_periods_not_filled
			? translate(env, "Too many points to fill: a period with no rows shows no value.")
			: "",
	]
		.filter(Boolean)
		.join(" · ");
}

function drawn_config(chart_type, columns, rows, options, env) {
	const type = String(chart_type || "Bar").toLowerCase();
	if (!CHART_TYPES.map((t) => t.toLowerCase()).includes(type)) {
		throw new Error(translate(env, "Unknown chart type {0}", [chart_type]));
	}
	options = options || {};
	const fmt = formatters(env);
	const read = read_shape(columns || [], rows || [], env, type);
	const shape = by_currency_alone(read, type);

	// amounts of several currencies that this chart would draw on one scale: the table instead
	const apart = one_scale_currencies(type, shape);
	if (apart.length) {
		const config = table_config(read, options, fmt, env);
		const why =
			type !== "line" && type !== "bar"
				? "These amounts are in {0}, and this chart has one scale: they show as a table."
				: shape.metrics.length > 1
				? "These amounts are in {0}, and a chart of more than one value draws them on one scale: they show as a table."
				: apart.length > 2
				? "These amounts are in {0}: a chart gives an axis to two currencies at most, so they show as a table."
				: "These amounts are in {0}: a chart gives each currency an axis when it is split by their currency, so they show as a table.";
		const note = translate(env, why, [signs_of(apart, env)]);
		return { ...config, type: "table", notes: [note, ...(config.notes || [])] };
	}
	// more categories than an axis can show: the table, which holds them all (ticket 211: 100,000
	// bars took a minute to draw, and showed none)
	const categories = axis_categories(type, shape);
	if (categories > MAX_CATEGORIES) {
		const config = table_config(read, options, fmt, env);
		const note = translate(env, "{0} groups are too many for a chart: they show as a table.", [
			categories.toLocaleString(env.locale || undefined),
		]);
		return { ...config, type: "table", notes: [note, ...(config.notes || [])] };
	}
	if (type === "number") return number_config(columns || [], rows || [], env);
	const build = { table: table_config, donut: donut_config, funnel: funnel_config }[type];
	const config = build
		? build(shape, options, fmt, env)
		: axis_config(type, shape, options, fmt, env);
	if (shape !== read) {
		// the one category is no group of the result: a click on it reads the value whole
		for (const k of Object.keys(config.meta.x_values)) config.meta.x_values[k] = {};
		config.meta.groups = config.meta.groups.filter((g) => g !== ONE_CATEGORY);
	}
	return { type, notes: [], ...config };
}

// the categories a Line, a Bar or a Row draws at most; past it the result shows as a table
export const MAX_CATEGORIES = 10000;

/** The categories an axis chart would draw: its periods, else its first group's values. */
function axis_categories(type, shape) {
	if (!["line", "bar", "row"].includes(type)) return 0;
	const x = shape.time || shape.groups[0];
	if (!x || shape.records.length <= MAX_CATEGORIES) return 0;
	return new Set(shape.records.map((r) => r[x.name])).size;
}

const ONE_CATEGORY = "__value";
/** A Bar or Line of values split only by the records whose currency they are (one number per
 * company): one category, each company's part on its currency's axis, as a chart over time draws
 * them, not a table under words that say it is not split (critic 8 FH5). */
function by_currency_alone(shape, type) {
	if (type !== "bar" && type !== "line") return shape;
	if (shape.time || !shape.groups.length || !shape.groups.every((g) => g.currency_group))
		return shape;
	const one = shape.metrics.length === 1 ? shape.metrics[0] : null;
	const label = one ? one.label || one.name : "";
	return {
		...shape,
		groups: [{ name: ONE_CATEGORY, kind: "group", label: "" }, ...shape.groups],
		records: shape.records.map((r) => ({ ...r, [ONE_CATEGORY]: label })),
	};
}

/**
 * What a click on a mark means, as `{metric, time, group, value}`: the metric's name, the
 * time column's value (or null), and each group column's value, as the result holds them.
 * The "Others" slice or series carries `others: true` and no group values.
 *
 * @param {Object} config  what `chart_config` returned
 * @param {Object} event   the frappe-ui chart's `select` event, or `{row}` for a Table row
 */
export function point_for_event(config, event) {
	const { meta } = config;
	if (!meta || !event) return null;
	const point = {
		metric: meta.metric || null,
		time: null,
		group: {},
		value: event.value ?? null,
	};

	if (config.type === "number") {
		point.time = meta.last_time ?? null;
		point.value = config.figures?.length === 1 ? config.figures[0].value : null;
		return point;
	}
	if (config.type === "table") {
		const row = event.row || {};
		// a table read across: a row's total holds no value of the grouping across, and reads all
		if (meta.time && meta.time in row) point.time = row[meta.time];
		for (const name of meta.groups) if (name in row) point.group[name] = row[name];
		point.metric = event.metric || meta.metric;
		point.value = point.metric in row ? row[point.metric] : null;
		return point;
	}
	if (config.type === "funnel")
		return { ...point, metric: meta.stage_metrics[event.name] || null };
	if (config.type === "donut") {
		if (event.name === OTHERS_KEY) return { ...point, others: true };
		Object.assign(point, meta.category_values[event.name] || {});
		point.group = { ...(point.group || {}) };
		return point;
	}

	// axis charts
	const row = event.row || {};
	const x = meta.x_values[row[meta.x]] || {};
	if (x.time !== undefined) point.time = x.time;
	Object.assign(point.group, x.group || {});
	if (meta.split) {
		if (event.name === OTHERS_KEY) return { ...point, others: true };
		Object.assign(point.group, meta.split_values[event.name] || {});
		if (meta.series_metric?.[event.name]) point.metric = meta.series_metric[event.name];
	} else if (meta.metrics.includes(event.name)) {
		point.metric = event.name;
	}
	return point;
}

/**
 * Rows of a Table config, sorted by one column. Nulls go last whichever way.
 *
 * @param {Array<Object>} rows
 * @param {string} by     column name
 * @param {"asc"|"desc"} order
 */
export function sort_rows(rows, by, order = "asc") {
	if (!by) return rows;
	const sign = order === "desc" ? -1 : 1;
	return [...rows].sort((a, b) => {
		const x = a[by];
		const y = b[by];
		if (x == null && y == null) return 0;
		if (x == null) return 1;
		if (y == null) return -1;
		if (typeof x === "number" && typeof y === "number") return (x - y) * sign;
		return String(x).localeCompare(String(y), undefined, { numeric: true }) * sign;
	});
}

// ---------------------------------------------------------------------------
// the result, read once

function read_shape(columns, rows, env, type) {
	// as the engine gave them: a grouping that keeps currencies apart is named by the values whose
	// currency it is (`currency_group_label`), which a column read in one currency no longer says
	const given = columns;
	let records = rows.map((row) =>
		Object.fromEntries(columns.map((column, i) => [column.name, row[i]]))
	);
	// a group that keeps currencies apart and holds one value here (a reader of one company)
	// is left out of names, a legend and labels, but not a table's columns, nor a chart it is
	// all the rows are told apart by; an amount whose rows are all in one currency is in it
	const one_value = (c) =>
		c.kind === "group" &&
		(c.currency_apart || c.currency_group) &&
		new Set(records.map((r) => r[c.name])).size <= 1;
	const dropped = new Set(
		type === "table" || !records.length ? [] : columns.filter(one_value).map((c) => c.name)
	);
	const others = columns.filter(
		(c) => (c.kind === "group" || c.kind === "time") && !dropped.has(c.name)
	);
	if (!others.length) dropped.clear();
	// beside an amount in two currencies, one whose rows hold one keeps its company: the chart
	// puts it on that currency's axis, not on none (critic 8 FH2)
	const spans = columns.some(
		(c) =>
			c.kind === "metric" &&
			!dropped.has(currency_column(c)) &&
			currencies_in(c, records).length > 1
	);
	columns = columns
		.filter((c) => !dropped.has(c.name))
		.map((c) => {
			if (c.kind !== "metric" || !currency_column(c)) return c;
			const currencies = currencies_in(c, records);
			return currencies.length > 1 || !records.length || (spans && type !== "table")
				? c
				: {
						...c,
						currency: currencies[0] || c.currency,
						// the column that said it, which a table need not draw: the amount prints in it
						currency_said_by: c.currency_field || null,
						currency_field: null,
						currency_by: null,
				  };
		});
	const time = columns.find((c) => c.kind === "time") || null;
	// a currency splits what the person grouped by, never takes the axis from it
	const groups = [
		...columns.filter((c) => c.kind === "group" && !c.currency_group),
		...columns.filter((c) => c.kind === "group" && c.currency_group),
	];
	const metrics = columns.filter((c) => c.kind === "metric");
	// a time axis and a period-over-period change both read oldest first
	if (time) {
		records = [...records].sort((a, b) =>
			String(a[time.name] ?? "").localeCompare(String(b[time.name] ?? ""))
		);
	}
	// the engine says its buckets' unit; a result without one is read from its dates' spacing
	const grain = time ? time.interval || time_grain(records.map((r) => r[time.name])) : null;
	return {
		columns,
		given,
		time,
		groups,
		metrics,
		records,
		grain,
		not_set: translate(env, "Not Set"),
	};
}

/** The column that says each row's currency: the currency itself (`currency_field`), or the
 * record whose currency it is (`currency_by`). */
function currency_column(metric) {
	return metric?.currency_field || metric?.currency_by?.field || null;
}

/** The currency of an amount in a row, or in a series' group values. */
function currency_of(metric, values) {
	if (!values) return null;
	if (metric?.currency_field) return values[metric.currency_field] ?? null;
	const by = metric?.currency_by;
	return by ? by.currencies?.[values[by.field]] ?? null : null;
}

/** A metric's column as it prints in one currency: the row's, for an amount whose rows each say
 * their own; a plain number where no one currency is right. */
function in_currency(metric, currency) {
	if (!currency_column(metric)) return metric;
	return currency
		? { ...metric, currency, currency_field: null, currency_by: null }
		: {
				...metric,
				format: "Number",
				fieldtype: "Float",
				currency: null,
				currency_field: null,
				currency_by: null,
		  };
}

/** The currencies an amount's rows are in, when each row says its own. */
function currencies_in(metric, records) {
	if (!currency_column(metric)) return [];
	return [...new Set(records.map((r) => currency_of(metric, r)).filter(Boolean))].sort();
}

// ---------------------------------------------------------------------------
// Line, Bar, Row

/** The values a chart over time draws of a year before on the period (31 B): beside it, each value
 * and its value a year before, the change on it only in the table; as the change, the change
 * alone. The others are read in the table under the chart. */
export function year_before_drawn(metrics) {
	const year = (m) => m.offset === "year" || Boolean(m.offset?.periods);
	const change = (m) =>
		(m.compare === "year" || Boolean(m.compare?.periods)) && Boolean(m.show_as);
	if (metrics.some(year)) return metrics.filter((m) => !change(m));
	if (metrics.some(change)) return metrics.filter((m) => change(m) || m.show_as || m.offset);
	return metrics;
}
// last year's line is grey and dashed; as bars, grey
const YEAR_BEFORE_GREY = "var(--ink-gray-4)";

function axis_config(type, shape, options, fmt, env) {
	shape = { ...shape, metrics: year_before_drawn(shape.metrics) };
	const { time, groups, records } = shape;
	// a split draws its first value only, and says so below; otherwise a value in a unit no axis
	// holds is left out, and said to be
	const split = (time ? groups : groups.slice(1)).length > 0;
	const one_axis = type === "row" || (!time && !groups.length);
	// a currency is a unit: amounts split by their currencies take an axis each, and a value
	// that is not an amount is a third unit
	const { currencies, two: two_axes, amounts } = currency_axes(type, shape);
	const axes = axes_of(shape.metrics, options, one_axis);
	const left_out = two_axes
		? shape.metrics.filter((m) => !amounts.includes(m))
		: split
		? []
		: shape.metrics.filter((m) => !axes.get(m.name));
	const metrics = shape.metrics.filter((m) => !left_out.includes(m));
	const metric = metrics[0];
	const meta = {
		metric: metric?.name || null,
		metrics: metrics.map((m) => m.name),
		time: time?.name || null,
		groups: groups.map((g) => g.name),
		x: null,
		x_values: {},
		split: null,
		split_values: {},
	};

	// no time, one group, stacked: the groups are one bar, each a part of it (DK16); not when its
	// amounts are in two currencies, which never add up
	if (
		!time &&
		groups.length === 1 &&
		metrics.length === 1 &&
		options.stacked &&
		type !== "line" &&
		currencies_in(metric, records).length < 2
	)
		return one_bar(type, shape, options, fmt, env, meta);

	// no time and no group: each metric is a bar of its own
	if (!time && !groups.length) {
		const x = "__metric";
		const data = metrics.map((m) => ({
			[x]: m.label || m.name,
			value: records[0]?.[m.name] ?? null,
		}));
		metrics.forEach((m) => (meta.x_values[m.label || m.name] = {}));
		meta.x = x;
		const props = {
			...axis_props(type, { ...options, stacked: false }, metric, fmt),
			data,
			x,
			y: "value",
			seriesConfig: { value: series_style(metric, options, fmt, env) },
			xAxis: { title: options.x_label || undefined },
		};
		const notes = options.stacked
			? [
					translate(
						env,
						"Not stacked: each value is a bar of its own. Group by a field to stack."
					),
			  ]
			: [];
		not_drawn_note(left_out, one_axis, notes, env);
		reference_lines(props, options, metric, fmt, notes, env);
		return { component_props: props, meta, notes };
	}

	// the x axis is the time column, else the first group; the groups left split the series
	const x_column = time || groups[0];
	const split_columns = time ? groups : groups.slice(1);
	const x = x_column.name;
	meta.x = x;

	let data = records.map((record) => {
		const row = { ...record };
		const x_raw = record[x];
		const x_key =
			x_raw == null
				? not_set(x_column, shape)
				: time
				? x_raw
				: group_text(x_column, x_raw, env);
		row[x] = x_key;
		meta.x_values[x_key] = time ? { time: x_raw } : { group: { [x]: x_raw } };
		if (split_columns.length) {
			const key = split_columns
				.map((c) =>
					record[c.name] == null ? not_set(c, shape) : group_text(c, record[c.name], env)
				)
				.join(" · ");
			row[SERIES_KEY] = key;
			meta.split_values[key] = Object.fromEntries(
				split_columns.map((c) => [c.name, record[c.name]])
			);
		}
		return row;
	});

	const padded = time && options.axis_to_range_end ? pad_to_range_end(data, x, shape, env) : 0;
	if (padded && split_columns.length) {
		const first = data.find((row) => row[SERIES_KEY] != null)?.[SERIES_KEY];
		for (const row of data.slice(-padded)) row[SERIES_KEY] = first;
	}

	// a split of more series than a chart can tell apart draws the largest and sums the rest into
	// Others, unless the person set how many: 10,000 series of 100,000 bars crashed the page
	// (ticket 211). Not over amounts of several currencies, which never add up
	const cut =
		split_columns.length && !options.max_series && currencies.length < 2 && metric
			? cut_series(data, x, metric.name, meta.split_values, adds_up(metric))
			: null;
	if (cut) data = cut.data;

	// two currencies take an axis each, in its own currency (grammar U1); one axis under more reads
	// plain numbers, and each mark says its own
	const several = currencies.length > 1;
	const axis_metric = several && !two_axes ? in_currency(metric) : metric;
	// stacked bars and an "Others" series would add one currency to another
	const props = {
		...axis_props(type, several ? { ...options, stacked: false } : options, axis_metric, fmt),
		data,
		x,
		xAxis: {
			title: options.x_label || undefined,
			// a category axis is laid out by frappe-ui's own rule: flat while the labels fit, then
			// shortened, tilted or thinned to the card's room (labels set by hand ran together)
			...(time
				? time_axis(
						shape,
						data.length,
						env,
						data.map((row) => row[x])
				  )
				: range_axis(
						data.map((row) => row[x]),
						fmt
				  )),
		},
	};

	if (split_columns.length) {
		meta.split = SERIES_KEY;
		props.y = metric?.name;
		props.splitBy = SERIES_KEY;
		// a split's series are unrelated groups (territories): one hue in shades cannot tell them
		// apart, so they take a hue each unless the chart names its own palette
		if (!options.palette) props.palette = "categorical";
		// a split whose rest the engine made one series, "Other", is not cut again
		const has_other = shape.groups.some((g) => g.other);
		if (options.max_series && !several && !has_other)
			props.maxSeries = Number(options.max_series) + 1;
		if (two_axes) two_currency_axes(props, meta, metrics, currencies, fmt);
		// a split series is the one metric, or with two currencies each value's own
		const metric_of = (key) =>
			metrics.find((m) => m.name === meta.series_metric?.[key]) || metric;
		props.seriesConfig = Object.fromEntries(
			[...Object.keys(meta.split_values), OTHERS_KEY].map((key) => [
				key,
				{
					format: value_format(
						in_currency(
							metric_of(key),
							currency_of(metric_of(key), meta.split_values[key])
						),
						options,
						fmt
					),
					...mark_style(type, metric_of(key), options),
				},
			])
		);
	} else {
		// a second unit reads on an axis of its own, as a line: on the counts' axis a -97.8 % bar
		// dwarfs a count of 1
		const second = metrics.filter((m) => axes.get(m.name) === "y2");
		// values are different things: a hue each, as a split's groups are
		if (metrics.length > 1 && !options.palette) props.palette = "categorical";
		const first = metrics.filter((m) => !second.includes(m));
		if (second.length && first.length) {
			props.y = first.map((m) => m.name);
			props.y2 = second.map((m) => m.name);
			props.y2Axis = { format: (value) => fmt.compact(value, second[0]) };
			// a percent beside counts: its ticks follow the counts' axis, which can run it past 100%
			// (ticket 220, L6); one whose values all lie between 0 and 100 ends at 100 when they come
			// near it (above 50): small shares (2% to 5%) keep an axis that shows them
			const shares = second.flatMap((m) => shape.records.map((r) => to_number(r[m.name])));
			const known = shares.filter((v) => v != null);
			if (
				second.every((m) => metric_format(m) === "Percent") &&
				known.every((v) => v >= 0 && v <= 100) &&
				Math.max(...known) > 50
			)
				Object.assign(props.y2Axis, { min: 0, max: 100 });
			props.yAxis.format = (value) => fmt.compact(value, first[0]);
		} else {
			props.y = metrics.map((m) => m.name);
		}
		// a value keeps its hue when it moves to the other axis; one the person picked is its own
		const hue = (m) => {
			const own = series_color(options.series?.[m.name]?.color);
			if (own) return { color: own };
			if (m.offset === "year" || m.offset?.periods)
				return { color: YEAR_BEFORE_GREY, ...(type === "line" ? { dashed: true } : {}) };
			return metrics.length > 1 && !options.palette
				? { color: `var(--chart-categorical-${(shape.metrics.indexOf(m) % 10) + 1})` }
				: {};
		};
		props.seriesConfig = Object.fromEntries(
			metrics.map((m) => [
				m.name,
				{
					// unsplit, an amount per currency has its currencies along the axis
					...series_style(in_currency(m), options, fmt, env, metrics.length === 1),
					...hue(m),
					// a line is frappe-ui's line wherever it is drawn: among bars as among lines, put
					// on the second axis or picked by the person (one mark style per kind, critic 5 A-11)
					...(props.y2?.includes(m.name) && !options.series?.[m.name]?.type
						? { type: "line" }
						: mark_style(type, m, options)),
				},
			])
		);
	}
	// a line of one period has no stroke to draw: its point shows (critic 8 FH4)
	if (new Set(props.data.map((row) => row[props.x])).size === 1)
		for (const c of Object.values(props.seriesConfig)) c.showDataPoints = true;
	const notes = [];
	// said as a value of a third unit is: what is not drawn, why, and where it is
	if (split_columns.length && metrics.length > 1 && !two_axes)
		notes.push(
			translate(
				env,
				metrics.length === 2
					? "{0} is not drawn: split by {1}, a chart draws one value, {2}. It is in the table."
					: "{0} are not drawn: split by {1}, a chart draws one value, {2}. They are in the table.",
				[
					metrics
						.slice(1)
						.map((m) => m.label || m.name)
						.join(", "),
					split_columns.map((c) => c.label || c.name).join(", "),
					metric.label || metric.name,
				]
			)
		);
	not_drawn_note(left_out, one_axis, notes, env);
	if (cut)
		notes.push(
			translate(
				env,
				cut.summed
					? "{0} groups: the largest {1} are drawn, the rest as Others."
					: "{0} groups: the largest {1} are drawn. The rest are in the table.",
				[Number(cut.series).toLocaleString(env.locale || undefined), MAX_SERIES]
			)
		);
	if (several && options.stacked)
		notes.push(
			translate(env, "Not stacked: its amounts are in {0}, which do not add up.", [
				currencies.join(", "),
			])
		);
	stack_notes(type, props, meta, metrics, options, notes, env);
	reference_lines(props, options, axis_metric, fmt, notes, env);
	return { component_props: props, meta, notes };
}

// the series a split draws before the rest are summed into Others, when the person set no number
export const MAX_SERIES = 50;

/** A split's long rows with its series past the largest MAX_SERIES (by the sum of their values'
 * size) summed into one Others row per x, or left out when the value does not add up (`summed`: an
 * average of the rest is no sum of their averages), and those series' keys gone from
 * `split_values`; null when it has no more. One pass over the rows: frappe-ui's own cap runs after
 * its pivot, which holds a row per x and a key per series, and its series list is searched for
 * every row. */
export function cut_series(data, x, y, split_values, summed = true) {
	const weight = new Map();
	for (const row of data) {
		const key = row[SERIES_KEY];
		weight.set(key, (weight.get(key) || 0) + Math.abs(Number(row[y]) || 0));
	}
	if (weight.size <= MAX_SERIES) return null;
	const kept = new Set(
		[...weight.keys()].sort((a, b) => weight.get(b) - weight.get(a)).slice(0, MAX_SERIES)
	);
	const out = [];
	const others = new Map();
	for (const row of data) {
		if (kept.has(row[SERIES_KEY])) {
			out.push(row);
			continue;
		}
		if (!summed) continue;
		const at = String(row[x]);
		let o = others.get(at);
		if (!o) {
			o = { [x]: row[x], [SERIES_KEY]: OTHERS_KEY, [y]: null };
			others.set(at, o);
			out.push(o);
		}
		const v = row[y];
		if (v !== null && v !== undefined && v !== "") o[y] = (o[y] ?? 0) + Number(v);
	}
	for (const key of weight.keys()) if (!kept.has(key)) delete split_values[key];
	return { data: out, series: weight.size, summed };
}

// a value is never drawn on an axis of another unit: one it has no axis for is named, and stays in
// the table
function not_drawn_note(left_out, one_axis, notes, env) {
	if (!left_out.length) return;
	const names = left_out.map((m) => m.label || m.name).join(", ");
	const one = left_out.length === 1;
	notes.push(
		translate(
			env,
			one_axis
				? one
					? "{0} is not drawn: this chart has one axis, so it shows one unit. It is in the table."
					: "{0} are not drawn: this chart has one axis, so it shows one unit. They are in the table."
				: one
				? "{0} is not drawn: a chart shows two units. It is in the table."
				: "{0} are not drawn: a chart shows two units. They are in the table.",
			[names]
		)
	);
}

/** What a series draws as, when it is not its chart's own mark: the person's pick, or a Line's
 * areas. A Row draws bars only. */
function mark_style(type, metric, options) {
	if (type === "row") return {};
	const own = type === "line" ? (options.area ? "area" : "line") : "bar";
	const mark = options.series?.[metric?.name]?.type || own;
	return mark === type ? {} : { type: mark };
}

// a stack needs two series that stack (bars or areas on the first axis); with fewer it says so
function stack_notes(type, props, meta, metrics, options, notes, env) {
	if (!options.stacked || !props.stacked) return;
	// a count stacked on an amount adds two units into one bar
	if (!meta.split && new Set(metrics.map(unit_of)).size > 1) {
		delete props.stacked;
		notes.push(
			translate(env, "Not stacked: {0} are in different units, which do not add up.", [
				metrics.map((m) => m.label || m.name).join(", "),
			])
		);
		return;
	}
	const marks = (name) => props.seriesConfig?.[name]?.type || (type === "line" ? "line" : "bar");
	const stacking = meta.split
		? Object.keys(meta.split_values).filter((k) => marks(k) !== "line")
		: (Array.isArray(props.y) ? props.y : [props.y]).filter((k) => k && marks(k) !== "line");
	if (stacking.length > 1) return;
	delete props.stacked;
	notes.push(
		translate(
			env,
			type === "line" && !options.area
				? "Not stacked: lines do not stack; draw them as areas to stack them."
				: "Not stacked: there is one series. Group by a second field, or add a value, to stack."
		)
	);
}

// a rule at each value on the value axis; a stack to 100% has shares there, not amounts, so a line
// at an amount is not drawn, and the note says which
function reference_lines(props, options, metric, fmt, notes, env) {
	const lines = (options.reference_lines || []).filter((l) => is_number(l?.value));
	if (!lines.length) return;
	const words = (l) =>
		[l.label, metric ? fmt.compact(l.value, metric) : String(l.value)]
			.filter(Boolean)
			.join(" ");
	if (props.stacked === "normalized") {
		notes.push(
			translate(
				env,
				"Not drawn at 100%: {0}. Each bar is a share of its whole, not an amount.",
				[lines.map(words).join(", ")]
			)
		);
		return;
	}
	props.referenceLines = lines.map((l) => ({ value: Number(l.value), label: words(l) }));
}

/** One bar of a group's parts: each group value a series of one category, stacked. */
function one_bar(type, shape, options, fmt, env, meta) {
	const { groups, metrics, records } = shape;
	const [group] = groups;
	const [metric] = metrics;
	const x = "__all";
	const row = { [x]: metric.label || metric.name };
	meta.x = x;
	meta.x_values[row[x]] = {};
	meta.split = "__part";
	const series = {};
	for (const record of records) {
		const key =
			record[group.name] == null
				? not_set(group, shape)
				: group_text(group, record[group.name], env);
		row[key] = (row[key] || 0) + (to_number(record[metric.name]) || 0);
		meta.split_values[key] = { [group.name]: record[group.name] };
		series[key] = { format: value_format(metric, options, fmt) };
	}
	const props = {
		...axis_props(type, options, metric, fmt),
		data: [row],
		x,
		y: Object.keys(series),
		seriesConfig: series,
		xAxis: { title: options.x_label || undefined },
	};
	if (!options.palette) props.palette = "categorical";
	const notes = [];
	reference_lines(props, options, metric, fmt, notes, env);
	return { component_props: props, meta, notes };
}

// the time axis to the range's end: a row of no values for each period past the last, so a target
// line or a plan reads against the whole range (spec part 6); the number of rows added
function pad_to_range_end(data, x, shape, env) {
	const end = String(env.range_end || "").slice(0, 10);
	// from the last period with a date; rows sorted newest first are not padded, nor a "Not set"
	const dates = data.map((row) => String(row[x] ?? "").slice(0, 10)).filter(is_ymd);
	const last = dates.length ? dates[dates.length - 1] : "";
	if (!end || !last || dates.some((d) => d > last) || !STEP[shape.grain]) return 0;
	let added = 0;
	for (let at = STEP[shape.grain](last); at <= end && added < 400; at = STEP[shape.grain](at)) {
		data.push({ [x]: at });
		added++;
	}
	return added;
}

const is_ymd = (v) => /^\d{4}-\d{2}-\d{2}$/.test(v);
const ymd = (d) =>
	`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
		d.getDate()
	).padStart(2, "0")}`;
const add_days = (n) => (iso) => {
	const d = to_date(iso);
	d.setDate(d.getDate() + n);
	return ymd(d);
};
const add_months = (n) => (iso) => {
	const d = to_date(iso);
	return ymd(new Date(d.getFullYear(), d.getMonth() + n, 1));
};
// the start of the period after one, by grain
const STEP = {
	day: add_days(1),
	week: add_days(7),
	month: add_months(1),
	quarter: add_months(3),
	year: add_months(12),
};

// two currencies of one amount take an axis each when they split its series; the x axis by
// currency, a row chart's one value axis, or two amounts keep one scale
/** The amounts a chart draws on an axis per currency (their names), or null when its values
 * take the axes by unit: each currency is a unit, and a value that is not an amount is not
 * drawn. */
export function currency_amounts(chart_type, columns = [], rows = []) {
	const type = String(chart_type || "Bar").toLowerCase();
	const { two, amounts } = currency_axes(type, read_shape(columns, rows, {}, type));
	return two ? amounts.map((m) => m.name) : null;
}

// several amounts too, on a Line or a Bar: each currency's series on its axis
function currency_axes(type, shape) {
	const { time, groups, metrics, records } = shape;
	const amounts = metrics.filter((m) => currency_column(m));
	const currencies = [...new Set(amounts.flatMap((m) => currencies_in(m, records)))].sort();
	const split = time ? groups : groups.slice(1);
	const two =
		currencies.length === 2 &&
		// a pie has no axis to give each: its slices would add the currencies
		type !== "row" &&
		type !== "donut" &&
		(metrics.length === 1 || type === "line" || type === "bar") &&
		amounts.every((m) => split.some((c) => c.name === currency_column(m)));
	return { currencies, two, amounts: two ? amounts : [] };
}

// currencies said by their signs, as a list: "₹ and $"
function signs_of(codes, env) {
	const locale = env.locale || undefined;
	const sign = (code) => {
		try {
			const parts = new Intl.NumberFormat(locale, {
				style: "currency",
				currency: code,
				currencyDisplay: "narrowSymbol",
			}).formatToParts(0);
			return parts.find((p) => p.type === "currency")?.value || code;
		} catch {
			return code;
		}
	};
	return new Intl.ListFormat(locale, { type: "conjunction" }).format(codes.map(sign));
}

/** The currencies a Line, Bar, Row or Donut of this result would draw on one scale, which it
 * never does; none when each currency has its own axis or there is one. */
function one_scale_currencies(type, shape) {
	if (!["line", "bar", "row", "donut", "funnel"].includes(type)) return [];
	if (currency_axes(type, shape).two) return [];
	const all = new Set(shape.metrics.flatMap((m) => currencies_in(m, shape.records)));
	return all.size > 1 ? [...all].sort() : [];
}

// frappe-ui splits only `y`, and only a column of its own is on `y2`: the series are made wide here,
// a column each, and each currency's columns go on its axis, which is titled and printed in it
// Several amounts are a series each per group: "Net Sales · Kaveri Traders"
function two_currency_axes(props, meta, amounts, currencies, fmt) {
	const metric = amounts[0];
	const label = (m) => m.label || m.name;
	const tag = (m) =>
		amounts.filter((a) => label(a) === label(m)).length > 1 ? m.name : label(m);
	// a series that is a currency is named as its amounts print it, where no two share a sign
	const signs = Object.fromEntries(currencies.map((c) => [c, fmt.symbol(c)]));
	const apart = new Set(Object.values(signs)).size === currencies.length;
	const sign = (k) =>
		apart
			? String(k)
					.split(" · ")
					.map((part) => signs[part] ?? part)
					.join(" · ")
			: k;
	const name = (m, k) => (amounts.length > 1 ? `${tag(m)} · ${sign(k)}` : sign(k));
	const wide = new Map();
	for (const row of props.data) {
		const at = row[props.x];
		if (!wide.has(at)) wide.set(at, { [props.x]: at });
		for (const m of amounts) wide.get(at)[name(m, row[SERIES_KEY])] = row[m.name];
	}
	const series = amounts.flatMap((m) =>
		Object.entries(meta.split_values).map(([k, group]) => ({
			key: name(m, k),
			metric: m.name,
			group,
			currency: currency_of(m, group),
		}))
	);
	meta.split_values = Object.fromEntries(series.map((s) => [s.key, s.group]));
	if (amounts.length > 1)
		meta.series_metric = Object.fromEntries(series.map((s) => [s.key, s.metric]));
	const on = (currency) => series.filter((s) => s.currency === currency).map((s) => s.key);
	const axis = (currency, base = {}) => ({
		...base,
		title: base.title ? `${base.title} (${sign(currency)})` : sign(currency),
		format: (value) => fmt.compact(value, in_currency(metric, currency)),
	});
	props.data = [...wide.values()];
	delete props.splitBy;
	props.y = on(currencies[0]);
	props.y2 = on(currencies[1]);
	props.yAxis = axis(currencies[0], props.yAxis);
	props.y2Axis = axis(currencies[1]);
}

// a time axis names its periods. Weeks are a category each, named by their first day: echarts'
// own ticks fall between them and read as bare day numbers
// A time axis is frappe-ui's, told its grain, so its ticks never go finer than the buckets: it
// thins them to the room it has, flat, as its chartcard-bar does (`format` reaches the tooltip).
// One bucket is a category named as that bucket ("Oct 2026"), not a timeline of days around it.
// Weeks stay categories, named by their first day: echarts' time ticks fall on month starts, not on
// the weeks (ticket 90); frappe-ui thins them too, and they are never turned.
function time_axis(shape, count, env, values = []) {
	const name = shape.grain === "week" ? week_label : null;
	const format = (value) => period_label(value, shape.grain, env, name);
	if (count === 1) return { type: "category", format };
	if (shape.grain === "day")
		return { type: "time", timeGrain: "day", format, ...day_ticks(env, values) };
	// a quarter is named as a quarter ("Q1 2026"): frappe-ui's time axis ticks it in months, which
	// put Q4 2025 under "Oct" and said "Oct" twice (critic 8 FH2)
	if (shape.grain !== "week" && shape.grain !== "quarter")
		return { type: "time", timeGrain: shape.grain, format };
	return { type: "category", format, echartOptions: { axisLabel: { rotate: 0 } } };
}

// a day's tick names its month ("Sep 17"): frappe-ui's names a month only on its first day, which
// echarts drops when it crowds the day after, so a span of months read "2 17 Oct 3 17 2 17"
// (critic 4 #13). A month's first day keeps frappe-ui's month header.
// A tick past the days the chart has (the axis' pad) says nothing, as frappe-ui's own.
export function day_ticks(env, values = []) {
	const day = new Intl.DateTimeFormat(env.locale || undefined, {
		day: "numeric",
		month: "short",
	});
	const month = new Intl.DateTimeFormat(env.locale || undefined, { month: "short" });
	const days = values.map((v) => to_date(v)?.getTime()).filter((t) => t != null);
	const [first, last] = days.length
		? [Math.min(...days), Math.max(...days)]
		: [-Infinity, Infinity];
	return {
		echartOptions: {
			axisLabel: {
				formatter: (value, _index, extra) => {
					const d = new Date(value);
					if (Number.isNaN(d.getTime())) return "";
					const at = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
					if (at < first || at > last) return "";
					return extra?.level > 0 ? `{primary|${month.format(d)}}` : day.format(d);
				},
			},
		},
	};
}

// a grouping in ranges ("2,00,000–3,00,000", "5,00,000 and more") is named on its axis in the one
// short form ("2 L–3 L"), as the value axis writes its numbers; its table and tooltip keep the
// whole: frappe-ui otherwise cuts a long label in its middle ("2,00,0…00,000", critic 7 #21)
const BIG_NUMBER = "\\d{1,3}(?:,\\d{2,3})+(?:\\.\\d+)?|\\d{5,}(?:\\.\\d+)?";
export function range_axis(labels, fmt) {
	const one = new RegExp(BIG_NUMBER);
	const every = () => new RegExp(BIG_NUMBER, "g");
	const texts = labels.filter((v) => v != null).map(String);
	// every label numbers and a few words ("Up to 0"), and some with a number to shorten
	const ranged = (t) =>
		/\d/.test(t) && t.replace(every(), "").replace(/[\d\s.,–—-]/g, "").length <= 12;
	if (!texts.some((t) => one.test(t)) || !texts.every(ranged)) return {};
	const short = (t) =>
		String(t).replace(every(), (n) => fmt.compact(Number(n.replace(/,/g, "")), {}) || n);
	return { format: short };
}

function week_label(value, env) {
	const d = to_date(value);
	if (!d) return String(value ?? "");
	return new Intl.DateTimeFormat(env.locale || undefined, {
		day: "numeric",
		month: "short",
	}).format(d);
}

/**
 * A period on a time axis, with a note when its bucket holds fewer days than the period: the
 * current one "to date", a first one the timespan cut "from 26 Aug".
 */
/** A value whose own "at least N days ago" ends inside its period, which the other values hold
 * whole (the engine's `partial.values`): the last day it counts, " (to Nov 8)" after it; "" for
 * every other cell (ticket 220, N4). */
export function value_cut(name, period, partial, env) {
	const cut = partial?.values?.[name];
	if (!cut || period == null || String(period).slice(0, 10) !== cut.period) return "";
	const to = to_date(cut.to);
	const day = new Intl.DateTimeFormat(env.locale || undefined, {
		day: "numeric",
		month: "short",
	});
	return to ? ` (${translate(env, "to {0}", [day.format(to)])})` : "";
}

/** A change in a period still running is against the same days of the period it is compared with
 * (the engine's column `against_days`, R491): " (vs 1–12 Nov)" after its figure in that period's
 * cell, " (vs 1–12 Dec 2025)" a year before; "" for every other cell. */
export function against_cut(column, period, env) {
	const a = column?.against_days;
	if (!a || period == null || String(period).slice(0, 10) !== String(a.period).slice(0, 10))
		return "";
	const days = day_range(a, env.locale || undefined, a.against !== "previous");
	return days ? ` (${translate(env, "vs {0}", [days])})` : "";
}

const UNITS = {
	day: ["day", "days"],
	week: ["week", "weeks"],
	month: ["month", "months"],
	quarter: ["quarter", "quarters"],
	year: ["year", "years"],
};
/** What a running period's changes are against, a line each for the ⓘ: "Dec 2026 to date: vs the
 * same days last month (1–12 Nov)". One line for the columns that say the same. */
export function against_notes(columns, env = {}) {
	const seen = new Map();
	for (const c of columns || [])
		if (c.against_days) seen.set(JSON.stringify(c.against_days), c.against_days);
	return [...seen.values()].map((a) => {
		const [one, many] = UNITS[a.interval] || UNITS.month;
		const which =
			a.against === "previous"
				? translate(env, `the same days last ${one}`)
				: a.against === "year"
				? translate(env, "the same days a year before")
				: translate(env, `the same days {0} ${many} before`, [a.against?.periods]);
		return translate(env, "{0} to date: vs {1} ({2})", [
			format_period(a.period, a.interval, env),
			which,
			day_range(a, env.locale || undefined, a.against !== "previous"),
		]);
	});
}

export function period_label(value, grain, env, name = null) {
	// a time axis may hand its ticks over as epoch milliseconds
	if (typeof value === "number") {
		const d = new Date(value);
		const pad = (n) => String(n).padStart(2, "0");
		value = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
		if (grain === "hour") value += ` ${pad(d.getHours())}:${pad(d.getMinutes())}:00`;
	}
	const label = name ? name(value, env) : format_period(value, grain, env);
	// a bucket is its day, or its day and hour: only the hour in progress is "to date"
	const cut = (v) =>
		String(v ?? "")
			.replace("T", " ")
			.slice(0, grain === "hour" ? 13 : 10);
	const iso = cut(value);
	const partial = env.partial || {};
	const days = new Intl.DateTimeFormat(env.locale || undefined, {
		day: "numeric",
		month: "short",
	});
	const day = (d) => (d ? days.format(d) : "");
	if (partial.last && iso === cut(partial.last.period)) {
		// a range that ended before today cut its last bucket on its last day, which is not "to date"
		const to = grain === "hour" ? null : to_date(partial.last.to);
		// `env.today` stands in for the clock in tests
		const today = to_date(env.today) || new Date();
		today.setHours(0, 0, 0, 0);
		if (to && to < today) {
			// a week reads as its days, short enough for its tick: "Sep 27 – 30"
			const start = to_date(value);
			if (name === week_label && start) return days.formatRange(start, to);
			return `${label} (${translate(env, "to {0}", [day(to)])})`;
		}
		// a week to date reads as its days too: "(to date)" is too long for a week's tick, and
		// a tick cut short reads "Nov 29 … date)"
		const start = to_date(value);
		if (name === week_label && start && start <= today) {
			return start.getTime() === today.getTime()
				? day(start)
				: days.formatRange(start, today);
		}
		return `${label} (${translate(env, "to date")})`;
	}
	if (partial.first && iso === cut(partial.first.period)) {
		const from = day(to_date(partial.first.from));
		// a week is named by its first day, which the range cut: it reads from the day it starts
		if (name === week_label) return translate(env, "from {0}", [from]);
		return `${label} (${translate(env, "from {0}", [from])})`;
	}
	return label;
}

function axis_props(type, options, metric, fmt) {
	const props = {
		yAxis: {
			title: options.y_label || undefined,
			format: metric ? (value) => fmt.compact(value, metric) : undefined,
		},
	};
	if (is_number(options.y_min)) props.yAxis.min = Number(options.y_min);
	// the same short measure clips the descenders of the bottom axis labels ("Aug" read "Aua")
	props.echartOptions = { grid: { bottom: 4 } };
	if (type === "row") {
		props.horizontal = true;
		// echarts sizes the label column a few pixels short of what the browser draws, which
		// clips the first letter of the longest name
		props.echartOptions = { grid: { left: 16, bottom: 4 } };
		// a value axis that runs across a card has room for few labels, and frappe-ui hides the
		// ones that touch: in a phone's card "₹ 2 Cr, ₹ 6 Cr, ₹ 12 Cr" with no ₹ 0 (critic 7 #29).
		// Three splits keep every tick's label, evenly, at any width a card has
		props.yAxis.echartOptions = { splitNumber: 3 };
	}
	if (options.stacked) props.stacked = options.stacked === "percent" ? "normalized" : true;
	if (options.show_values) props.showDataLabels = true;
	if (options.palette) props.palette = options.palette;
	return props;
}

function series_style(metric, options, fmt, env, only = true) {
	const style = {
		label: metric?.label || metric?.name,
		format: value_format(metric, options, fmt),
	};
	if (only && options.color) style.color = options.color;
	return style;
}

// values printed on the marks read shortened, the tooltip in full
function value_format(metric, options, fmt) {
	if (!metric) return undefined;
	return options.show_values
		? (value) => fmt.compact(value, metric)
		: (value) => fmt.full(value, metric);
}

// ---------------------------------------------------------------------------
// Donut

function donut_config(shape, options, fmt, env) {
	const { time, groups, metrics, records } = shape;
	const metric = metrics[0];
	const category_columns = groups.length ? groups : time ? [time] : [];
	const meta = {
		metric: metric?.name || null,
		metrics: metrics.map((m) => m.name),
		time: time?.name || null,
		groups: groups.map((g) => g.name),
		category_values: {},
	};

	let data;
	if (!category_columns.length) {
		// no category: each metric is a slice
		data = metrics.map((m) => ({
			category: m.label || m.name,
			value: records[0]?.[m.name] ?? null,
		}));
		metrics.forEach((m) => (meta.category_values[m.label || m.name] = { metric: m.name }));
	} else {
		// one slice per category; rows that share it (another group, another period) add up
		const totals = new Map();
		for (const record of records) {
			const label = category_columns
				.map((c) =>
					record[c.name] == null
						? not_set(c, shape)
						: c.kind === "time"
						? period_label(record[c.name], shape.grain, env)
						: group_text(c, record[c.name], env)
				)
				.join(" · ");
			if (!totals.has(label)) {
				totals.set(label, 0);
				const values = { group: {} };
				for (const c of category_columns) {
					if (c.kind === "time") values.time = record[c.name];
					else values.group[c.name] = record[c.name];
				}
				meta.category_values[label] = values;
			}
			const value = to_number(record[metric?.name]);
			if (value != null) totals.set(label, totals.get(label) + value);
		}
		data = [...totals].map(([category, value]) => ({ category, value }));
	}

	const props = {
		data,
		category: "category",
		value: "value",
		centerLabel: translate(env, "Total"),
		// the slices, the tooltip and the legend in full; the ring's hole is ring_readout.vue's,
		// whole while it fits (`center`, critic 7 #14)
		format: metric ? (value) => fmt.full(value, metric) : undefined,
		// the slices go round in the result's order, the Order section's, as the table lists them:
		// "Other" last, never first for being the biggest. frappe-ui still keeps the largest when
		// it folds the tail into "Others".
		order: "rows",
	};
	// the rest the engine made one row, "Other" (the step's Show), is a slice: none is folded again
	props.maxSlices = shape.groups.some((g) => g.other)
		? data.length + 1
		: Number(options.max_series || DEFAULT_SLICES) + 1;
	if (options.show_values) props.showDataLabels = true;
	if (options.palette) props.palette = options.palette;
	if (options.shape === "half") props.variant = "half";
	// a ring is the parts of one value: the others are left out, and said to be
	const notes =
		category_columns.length && metrics.length > 1
			? [
					translate(env, "A pie shows one value, {0}: {1} left out.", [
						metric.label || metric.name,
						metrics
							.slice(1)
							.map((m) => m.label || m.name)
							.join(", "),
					]),
			  ]
			: [];
	const center = metric
		? {
				whole: (value) => fmt.full(value, metric),
				short: (value) =>
					Math.abs(value) >= 1000 ? fmt.compact(value, metric) : fmt.full(value, metric),
		  }
		: null;
	return { component_props: props, meta, notes, center };
}

// ---------------------------------------------------------------------------
// Funnel

/** The values in order, each a stage, drawn by frappe-ui's FunnelChart, which says each stage's rate
 * against the first and the one before. A stage is its value's label and number. */
function funnel_config(shape, _options, fmt, env) {
	const { metrics, records } = shape;
	const label = (m) => m.label || m.name;
	const meta = {
		metric: metrics[0]?.name || null,
		metrics: metrics.map((m) => m.name),
		time: null,
		groups: [],
		stage_metrics: Object.fromEntries(metrics.map((m) => [label(m), m.name])),
	};
	const refused = funnel_refusal(shape, env);
	const data = refused
		? []
		: metrics.map((m) => ({ category: label(m), value: to_number(records[0]?.[m.name]) }));
	const props = {
		data,
		category: "category",
		value: "value",
		format: metrics[0] ? (value) => fmt.full(value, metrics[0]) : undefined,
	};
	// a stage that counts more than the one before is not within it: drawn, and said (decision 2)
	const notes = [];
	for (let i = 1; i < data.length; i++) {
		const [before, stage] = [data[i - 1].value, data[i].value];
		if (before != null && stage != null && stage > before)
			notes.push(
				translate(
					env,
					"{0} counts more than {1}: its condition is not within the stage before.",
					[data[i].category, data[i - 1].category]
				)
			);
	}
	// frappe-ui prints each stage's share of the first unlabelled: said once, under the funnel
	if (data.length > 1 && data[0].value)
		notes.push(
			translate(env, "The share under each stage is of {0} ({1}).", [
				data[0].category,
				fmt.full(data[0].value, metrics[0]),
			])
		);
	return { component_props: props, meta, notes, ...(refused ? { refused } : {}) };
}

/** Why these values are no funnel, in words, or "": a group, fewer than two values, or values of
 * more than one unit (an amount among counts). */
function funnel_refusal({ time, groups, metrics }, env) {
	if (groups.some((g) => g.currency_group))
		return translate(env, "These amounts are in more than one currency: a funnel draws one.");
	if (time || groups.length)
		return translate(
			env,
			"A funnel draws its values in order, one stage each: take out the Group By, or pick another type."
		);
	if (metrics.length < 2)
		return translate(
			env,
			"A funnel needs two values or more, one stage each: add a value, or use Then where… on this one."
		);
	// a count among counts; an average or a sum is a stage of another kind, even in one unit
	const kind = (m) => (["count", "count_distinct"].includes(m.aggregate) ? "count" : unit_of(m));
	const other = metrics.find((m) => kind(m) !== kind(metrics[0]));
	if (other)
		return translate(
			env,
			"A funnel's stages are of one unit: {0} is not in the unit of {1}.",
			[other.label || other.name, metrics[0].label || metrics[0].name]
		);
	return "";
}

// ---------------------------------------------------------------------------
// Number

// a number reads one value over every group: the rest is said, not dropped in silence
/** A Number as every screen draws it: the one number card's figures (number_figures.js), one per
 * currency, never one sum of two, nor of a value that does not add up over a grouping. */
function number_config(columns, rows, env) {
	const n = number_figures(columns, rows, {
		partial: env.partial,
		covers: env.covers,
		compare: env.compare,
		locale: env.locale,
		__: (text, args) => translate(env, text, args),
	});
	const metrics = columns.filter((c) => c.kind === "metric");
	return {
		type: "number",
		figures: n.figures,
		delta: n.delta,
		period: n.period,
		meta: {
			metric: metrics[0]?.name || null,
			metrics: metrics.map((m) => m.name),
			groups: [],
			last_time: n.bucket,
		},
		empty: !n.figures.length,
		empty_message: n.refused || "",
		notes: n.notes || [],
	};
}

// ---------------------------------------------------------------------------
// Table

function table_config(shape, options, fmt, env) {
	const { time, groups, metrics, records } = shape;
	// a column that only says an amount's currency is not drawn: the amount prints in it
	const printed = new Set(
		metrics.flatMap((m) => [m.currency_field, m.currency_said_by]).filter(Boolean)
	);
	// a reader of one currency: a group that keeps currencies apart holds that one, which every
	// amount prints in, so it says nothing more
	const signs = new Set(metrics.map((m) => m.currency).filter(Boolean));
	for (const c of shape.columns) {
		if (c.kind !== "group" || !(c.currency_apart || c.currency_group)) continue;
		const values = new Set(records.map((r) => r[c.name]));
		if (values.size === 1 && signs.has([...values][0])) printed.add(c.name);
	}
	// unless they are all that tells the rows apart: then they are drawn, by the name the table
	// under every other chart gives them, and the Total sits under them (critic 7 #10)
	const told = (c) => (c.kind === "group" || c.kind === "time") && !printed.has(c.name);
	if (records.length > 1 && !shape.columns.some(told))
		for (const c of shape.columns) if (c.kind === "group") printed.delete(c.name);
	// or when the rows the others leave read alike: a month per currency says its currency in a
	// column, the fewest that tell the rows apart (210's review)
	const alike = () => {
		const shown = shape.columns.filter(told);
		const keys = new Set(records.map((r) => JSON.stringify(shown.map((c) => r[c.name]))));
		return shown.length && keys.size < records.length;
	};
	for (const c of shape.columns) {
		if (records.length < 2 || !alike()) break;
		if (c.kind === "group" && printed.has(c.name)) printed.delete(c.name);
	}
	const __ = (text, args) => translate(env, text, args);
	const columns = shape.columns
		.filter((column) => !printed.has(column.name))
		.map((column) => ({
			name: column.name,
			label: currency_group_label(column, shape.given, __) || column.label || column.name,
			kind: column.kind,
			align: column.kind === "metric" ? "end" : "start",
			format:
				column.kind === "metric"
					? (value, row) =>
							value == null
								? ""
								: fmt.full(value, in_currency(column, currency_of(column, row))) +
								  value_cut(
										column.name,
										time && row ? row[time.name] : null,
										env.partial,
										env
								  ) +
								  against_cut(column, time && row ? row[time.name] : null, env)
					: column.kind === "time"
					? (value) =>
							value == null
								? not_set(column, shape)
								: period_label(value, shape.grain, env)
					: (value) =>
							value == null
								? not_set(column, shape)
								: group_text(column, value, env),
		}));

	const pivoted = options.across ? pivot_config(shape, columns, options, fmt, env) : null;
	if (pivoted) return pivoted;

	const rows = narrowed(records, columns, options, env);
	// the engine's totals (the spec run without its groups) are right for an average too; of
	// narrowed rows it has none, and a value that does not add up shows no total
	const given = rows === records ? env.totals || {} : {};
	const adding =
		rows.length > 1 && options.totals !== false
			? metrics.filter((m) => adds_up(m) && !(m.name in given))
			: [];
	const { totals, total_texts } = added_totals(adding, rows, fmt);
	if (rows.length > 1 && options.totals !== false)
		for (const m of metrics) {
			const total = given[m.name];
			if (total == null) continue;
			// the engine's one total per currency
			if (Array.isArray(total))
				total_texts[m.name] = total.map((t) =>
					fmt.full(t.value, in_currency(m, t.currency))
				);
			else totals[m.name] = total;
		}
	// shares of one total add up to the whole: 100%. Shares of each period's or currency's total
	// add up to no one figure, and say none.
	if (rows.length > 1 && options.totals !== false)
		for (const m of metrics) {
			if (m.show_as !== "share_of_total" || m.name in totals || m.name in total_texts)
				continue;
			if (Math.abs(sum_of(m, rows) - 100) < 1e-6) totals[m.name] = 100;
		}
	// a table of levels by period says its Total is the last period read ("Total, at Dec 2026"):
	// a value with no total of its own (its change, the level 3 months before) reads that row too
	const level_label = level_total_label(metrics, env);
	if (level_label && time && !groups.length && rows.length > 1 && options.totals !== false)
		for (const m of metrics) {
			if (m.name in totals || m.name in total_texts) continue;
			const last = level_last(m);
			const row = last && rows.find((r) => day_of(r[time.name]) === last.period);
			if (row && to_number(row[m.name]) != null) totals[m.name] = row[m.name];
		}
	// a "Total" row with no number under it is a blank answer: none when nothing adds up
	const has_totals = Object.keys(totals).length + Object.keys(total_texts).length > 0;
	const notes = [];
	const shade = color_scale(metrics, records, options, notes, env);

	return {
		component_props: {},
		table: {
			columns,
			rows,
			totals: has_totals ? totals : null,
			total_texts: has_totals ? total_texts : null,
			total_label: level_label || translate(env, "Total"),
			shade,
			filters: filters_of(columns, options),
			// the rows before a reader's filters
			read: records.length,
		},
		notes,
		meta: {
			metric: metrics[0]?.name || null,
			metrics: metrics.map((m) => m.name),
			time: time?.name || null,
			groups: groups.map((g) => g.name),
		},
		empty: !records.length,
	};
}

// counts and sums add up; an average, a distinct count, a formula or a percent does not
const adds_up = (m) =>
	"aggregate" in m ? ["count", "sum"].includes(m.aggregate) : metric_format(m) !== "Percent";
const sum_of = (m, rows) => rows.reduce((t, r) => t + (to_number(r[m.name]) || 0), 0);

// each column's total down its rows: amounts of several currencies total once per currency, never
// into one figure (U1); a currency of one row has nothing to add
function added_totals(adding, records, fmt) {
	const totals = {};
	const total_texts = {};
	for (const m of adding) {
		const currencies = currencies_in(m, records);
		if (currencies.length < 2) {
			totals[m.name] = sum_of(m, records);
			continue;
		}
		const of = currencies.map((c) => records.filter((r) => currency_of(m, r) === c));
		if (of.some((rows) => rows.length > 1))
			total_texts[m.name] = of.map((rows, k) =>
				fmt.full(sum_of(m, rows), in_currency(m, currencies[k]))
			);
	}
	return { totals, total_texts };
}

// the most cells a row of a table read across holds: past it, the last values across are not shown
export const MAX_ACROSS_CELLS = 24;

/** Whether a Table can read a result column across (choice 20 B): a grouping a person sees, never
 * one that keeps amounts' currencies apart or says an amount's currency, which a row's total would
 * add across (U1). The Chart tab offers these; the table draws any other plain. */
export function goes_across(column, columns = []) {
	if (!column || (column.kind !== "group" && column.kind !== "time")) return false;
	if (column.currency_group || column.currency_apart) return false;
	return !columns.some(
		(m) =>
			m.kind === "metric" &&
			[m.currency_field, m.currency_said_by, m.currency_by?.field].includes(column.name)
	);
}

/** A Table read across (`options.across`, choice 20 B): one grouping's values become columns, a
 * column for each value and each of its values, and the other groupings stay rows. Drawn from the
 * result's own rows, the engine's query is the same. A row of the result's other groups that are not
 * drawn (the currency of its amounts) stays a row of its own, so a row is of one currency. The
 * total row adds each column down; the total column (`total_column`) adds a row across, every value
 * of it, shown or not. A grouping across that the result no longer has or that may not go across
 * (`goes_across`), or with nothing left to read down, is the plain table. `env.all_across` draws
 * every value across, for an export. */
function pivot_config(shape, columns, options, fmt, env) {
	const source = shape.columns.find((c) => c.name === options.across);
	const across = goes_across(source, shape.columns)
		? columns.find((c) => c.name === options.across)
		: null;
	const down = columns.filter((c) => c !== across && c.kind !== "metric");
	if (!across || !down.length) return null;
	const { metrics, records } = shape;
	const __ = (text, args) => translate(env, text, args);
	// every grouping but the one across tells a row apart, drawn or not
	const keys = shape.columns.filter(
		(c) => (c.kind === "group" || c.kind === "time") && c.name !== across.name
	);
	const values = [];
	const seen = new Set();
	for (const r of records) {
		const k = JSON.stringify(r[across.name] ?? null);
		if (seen.has(k)) continue;
		seen.add(k);
		values.push(r[across.name] ?? null);
	}
	// a trend (`options.trend`): read across a time, a value's periods are one line in one cell a
	// row, in time's order, beside its figure at the last period; an export writes every period
	const trend =
		across.kind === "time" && !env.all_across
			? metrics.filter((m) => (options.trend || []).includes(m.name))
			: [];
	if (trend.length) values.sort(by_period);
	const room =
		env.all_across || trend.length
			? values.length
			: Math.max(1, Math.floor(MAX_ACROSS_CELLS / Math.max(metrics.length, 1)));
	const shown = values.slice(0, room);
	const notes = [];
	if (values.length > room)
		notes.push(
			__("{0} not shown.", [
				values.length - room === 1
					? across.format(values[room])
					: __("{0} and {1} more", [
							across.format(values[room]),
							values.length - room - 1,
					  ]),
			])
		);

	const cell = (m, j) => `${m.name}@${j}`;
	// a level by period (223) adds up across groups at one time, never across periods: its total
	// over the periods is the range's last one read, as a plain table's Total is
	const time = shape.time?.name || null;
	const last_read = Object.fromEntries(metrics.map((m) => [m.name, level_last(m)]));
	const at_last = (m, r) => day_of(r[time]) === last_read[m.name]?.period;
	const level_across = (m) => time === across.name && last_read[m.name];
	// a row's total, across: only of a value that adds up, of a row of one currency; it adds the
	// values not shown too, as its drill reads them
	const summed = options.total_column ? metrics.filter(adds_up) : [];
	// a reader's filters narrow the rows down; the values across stay every one read
	const kept = narrowed(records, down, options, env);
	const by_key = new Map();
	for (const r of kept) {
		const k = JSON.stringify(keys.map((c) => r[c.name] ?? null));
		if (!by_key.has(k))
			by_key.set(k, Object.fromEntries(keys.map((c) => [c.name, r[c.name]])));
		const row = by_key.get(k);
		for (const m of summed) {
			const x = to_number(r[m.name]);
			if (level_across(m) && !at_last(m, r)) continue;
			if (x != null) row[`${m.name}@total`] = (row[`${m.name}@total`] ?? 0) + x;
		}
		const j = shown.findIndex(
			(v) => JSON.stringify(v) === JSON.stringify(r[across.name] ?? null)
		);
		if (j >= 0) for (const m of metrics) row[cell(m, j)] = r[m.name];
	}
	const rows = [...by_key.values()];
	const several = metrics.length > 1;
	const name_of = (m) => m.label || m.name;
	const amount = (m) => (value, row) =>
		value == null ? "" : fmt.full(value, in_currency(m, currency_of(m, row)));
	// a cell is its value's, under one value across; it drills into both groupings. With a trend,
	// only the last period's cell is drawn, named as its value
	const last = shown.length - 1;
	const cells = shown.flatMap((v, j) =>
		trend.length && j !== last
			? []
			: metrics.map((m) => ({
					name: cell(m, j),
					label: trend.length
						? name_of(m)
						: several
						? `${across.format(v)} · ${name_of(m)}`
						: across.format(v),
					kind: "metric",
					align: "end",
					format: amount(m),
					metric: m.name,
					across: { name: across.name, value: v },
			  }))
	);
	const lines = trend_columns(trend, shown, across, shape, amount, several, name_of, env);
	for (const row of rows)
		for (const m of trend)
			row[`${m.name}@trend`] = shown.map((_, j) => to_number(row[cell(m, j)]));
	// each trend's column after its value's figure
	const drawn = cells.flatMap((c) => [c, ...lines.filter((l) => l.metric === c.metric)]);
	const total_word = (m) =>
		level_across(m)
			? __("Total, at {0}", [format_period(last_read[m.name].read, m.grain, env)])
			: __("Total");
	const row_totals = summed.map((m) => ({
		name: `${m.name}@total`,
		label: several ? `${total_word(m)} · ${name_of(m)}` : total_word(m),
		kind: "metric",
		align: "end",
		format: amount(m),
		metric: m.name,
	}));
	// each drawn column as a value of its own, for the total row and the colour scale
	const as_metric = (c) => ({
		...metrics.find((m) => m.name === c.metric),
		name: c.name,
		metric: c.metric,
	});
	const adding =
		rows.length > 1 && options.totals !== false
			? [...cells, ...row_totals].map(as_metric).filter(adds_up)
			: [];
	// read down a period, a level's total is the rows of the last period read
	const level_down = (c) => time && keys.some((k) => k.name === time) && last_read[c.metric];
	const { totals, total_texts } = added_totals(
		adding.filter((c) => !level_down(c)),
		rows,
		fmt
	);
	for (const c of adding.filter(level_down)) {
		const m = metrics.find((x) => x.name === c.metric);
		const last = added_totals(
			[c],
			rows.filter((r) => at_last(m, r)),
			fmt
		);
		Object.assign(totals, last.totals);
		Object.assign(total_texts, last.total_texts);
	}
	// a saved Metric's level the screen cannot add (its aggregate is the Metric's): the engine's
	// total, all rows at the last period read, is the total of that period's cell alone
	const given = kept === records ? env.totals || {} : {};
	if (rows.length > 1 && options.totals !== false)
		for (const m of metrics) {
			if (adds_up(m) || given[m.name] == null || !level_across(m)) continue;
			const j = shown.findIndex((v) => day_of(v) === last_read[m.name].period);
			if (j < 0 || (trend.length && j !== last)) continue;
			const total = given[m.name];
			if (Array.isArray(total))
				total_texts[cell(m, j)] = total.map((t) =>
					fmt.full(t.value, in_currency(m, t.currency))
				);
			else totals[cell(m, j)] = total;
		}
	const has_totals =
		Object.keys(totals).filter((k) => !k.endsWith("@trend")).length +
			Object.keys(total_texts).length >
		0;
	const levels_down = adding.length && adding.every(level_down);
	// a value's colour scale spans all its cells, so a darker cell is a larger one anywhere
	const shade = {};
	for (const [name, scale] of Object.entries(color_scale(metrics, records, options, notes, env)))
		for (const c of cells) if (c.metric === name) shade[c.name] = scale;
	// a trend in the total row only of a value that adds up, of one currency: each period added
	// down the rows shown
	if (rows.length > 1 && options.totals !== false)
		for (const m of trend) {
			if (!adds_up(m) || currencies_in(m, rows).length > 1) continue;
			totals[`${m.name}@trend`] = shown.map((_, j) =>
				rows.some((r) => to_number(r[cell(m, j)]) != null)
					? rows.reduce((t, r) => t + (to_number(r[cell(m, j)]) || 0), 0)
					: null
			);
		}

	return {
		component_props: {},
		table: {
			columns: [...down, ...drawn, ...row_totals],
			rows,
			totals: has_totals ? totals : null,
			total_texts: has_totals ? total_texts : null,
			total_label: levels_down
				? level_total_label(metrics, env) || __("Total")
				: __("Total"),
			shade,
			filters: filters_of(down, options),
			// the rows before a reader's filters: every grouping down
			read: new Set(records.map((r) => JSON.stringify(keys.map((c) => r[c.name] ?? null))))
				.size,
			across: across.name,
			// what tells two rows apart that the table does not draw (an amount's currency): an
			// export writes it, where no sign says it
			kept: keys
				.filter((k) => !down.some((d) => d.name === k.name))
				.map((k) => ({
					name: k.name,
					label: currency_group_label(k, shape.given, __) || k.label || k.name,
				})),
		},
		notes,
		meta: {
			metric: metrics[0]?.name || null,
			metrics: metrics.map((m) => m.name),
			time: shape.time?.name || null,
			groups: shape.groups.map((g) => g.name),
		},
		empty: !records.length,
	};
}

// periods in time's order, none last
function by_period(a, b) {
	if (a == null || b == null) return (a == null) - (b == null);
	return String(a).localeCompare(String(b));
}

// a period word, one and several, by the grain read across
const PERIOD_WORDS = {
	hour: ["{0} hour", "{0} hours"],
	day: ["{0} day", "{0} days"],
	week: ["{0} week", "{0} weeks"],
	month: ["{0} month", "{0} months"],
	quarter: ["{0} quarter", "{0} quarters"],
	year: ["{0} year", "{0} years"],
};

/** The trend columns of a Table read across a time: one a value named in `options.trend`, its
 * row's value an array of each period's figure (chart_config.js `pivot_config`), drawn by
 * trend_cell.vue. Each point says its period, a running one as the time axis says it ("Dec 2026
 * (to date)"), and its figure; the running one is a dot apart, so the column names the settled
 * periods. A row scales to its own least and most. */
function trend_columns(trend, shown, across, shape, amount, several, name_of, env) {
	if (!trend.length) return [];
	const running = day_of(env.partial?.last?.period);
	const points = shown.map((v) => ({
		label: across.format(v),
		partial: running != null && day_of(v) === running,
	}));
	// the span the line covers: the settled periods, as the range says them ("Last 12 months")
	const n = points.filter((p) => !p.partial).length;
	const words = PERIOD_WORDS[shape.grain] || ["{0}", "{0}"];
	const span = translate(env, words[n === 1 ? 0 : 1], [n]);
	return trend.map((m) => ({
		name: `${m.name}@trend`,
		label: several ? `${span} · ${name_of(m)}` : span,
		kind: "trend",
		align: "start",
		metric: m.name,
		format: () => "",
		trend: { points, text: amount(m) },
	}));
}

// the columns a Table's filter row filters (`options.filter_row`): those that tell rows apart, never
// a value's; null without the row
function filters_of(columns, options) {
	return options.filter_row
		? columns.filter((c) => c.kind !== "metric").map((c) => c.name)
		: null;
}

// the rows whose drawn text holds what the reader typed under each column (`env.narrow`), case
// aside; the same list when nothing narrows them
function narrowed(records, columns, options, env) {
	if (!options.filter_row) return records;
	const by = filters_of(columns, options)
		.map((name) => [columns.find((c) => c.name === name), env.narrow?.[name]])
		.map(([c, text]) => [
			c,
			String(text ?? "")
				.trim()
				.toLocaleLowerCase(),
		])
		.filter(([, text]) => text);
	if (!by.length) return records;
	return records.filter((r) =>
		by.every(([c, text]) =>
			String(c.format(r[c.name], r) ?? "")
				.toLocaleLowerCase()
				.includes(text)
		)
	);
}

// each scaled value's least and most, which tint its cells from none to the ramp's stop; amounts
// of several currencies are not one scale, and say so
function color_scale(metrics, records, options, notes, env) {
	const shade = {};
	for (const m of metrics) {
		const scale = options.color_scale?.[m.name];
		if (scale !== "sequential" && scale !== "diverging") continue;
		if (currencies_in(m, records).length > 1) {
			notes.push(
				translate(env, "No colour scale on {0}: its amounts are in {1}.", [
					m.label || m.name,
					currencies_in(m, records).join(", "),
				])
			);
			continue;
		}
		const xs = records.map((r) => to_number(r[m.name])).filter((v) => v != null);
		if (!xs.length) continue;
		shade[m.name] = { lo: Math.min(...xs), hi: Math.max(...xs) };
		if (scale === "diverging") shade[m.name].diverging = true;
	}
	return shade;
}

/** Where a value sits on its column's colour scale, 0 to 1; null when it has none. A scale
 * centred on zero gives -1 to 1: the value's distance from zero against the farthest one's. */
export function shade_of(scale, value) {
	const v = to_number(value);
	if (!scale || v == null) return null;
	if (scale.diverging) {
		const far = Math.max(Math.abs(scale.lo), Math.abs(scale.hi));
		return far ? v / far : 0;
	}
	return scale.hi === scale.lo ? 1 : (v - scale.lo) / (scale.hi - scale.lo);
}

// ---------------------------------------------------------------------------
// formatting

/** How a column's values read: its `format`, else what its fieldtype says. */
/** The axis each value reads on, by name: "y", "y2", or null when it is not drawn (spec part 11).
 * A chart has two axes, so two units: the first value's unit takes the left, the next unit the
 * right, and a value of a third is not drawn. No value is drawn on an axis of another unit. An
 * added percent (% change, share of total) comes after the values it is made from. A person's
 * pick of an axis moves its value's unit there, the other unit to the other axis; values of one
 * unit go where each is put. With `one_axis` (a Row, values side by side), one unit. */
export function axes_of(metrics, options = {}, one_axis = false) {
	const order = [...metrics.filter((m) => !m.show_as), ...metrics.filter((m) => m.show_as)];
	const units = [...new Set(order.map(unit_of))].slice(0, one_axis ? 1 : 2);
	const pick = (m) => (one_axis ? null : options.series?.[m.name]?.axis || null);
	const at = {};
	if (units.length === 2) {
		const first = order.find((m) => units.includes(unit_of(m)) && pick(m));
		const turned = first && (pick(first) === "y2") === (unit_of(first) === units[0]);
		at[units[0]] = turned ? "y2" : "y";
		at[units[1]] = turned ? "y" : "y2";
	}
	return new Map(
		metrics.map((m) => {
			const unit = unit_of(m);
			if (!units.includes(unit)) return [m.name, null];
			return [m.name, at[unit] || pick(m) || "y"];
		})
	);
}

/** What a value counts in: a count, an amount (in its currency field's), a percent. Two units
 * never stack and read on axes of their own. */
export function unit_of(metric) {
	const format = metric_format(metric);
	return format === "Currency" ? `Currency ${currency_column(metric) || ""}` : format;
}

export function metric_format(column) {
	if (column?.format) return column.format;
	if (column?.fieldtype === "Currency") return "Currency";
	if (column?.fieldtype === "Percent") return "Percent";
	return "Number";
}

function formatters(env) {
	const locale = env.locale || undefined;
	const currency_of = (column) => column?.currency || env.currency || null;
	const decimals = (column, fallback) => {
		if (column?.precision != null && column.precision !== "") return Number(column.precision);
		return column?.fieldtype === "Int" ? 0 : fallback;
	};

	function intl_full(value, column) {
		const n = to_number(value);
		if (n == null) return "";
		const kind = metric_format(column);
		if (kind === "Percent") return `${round(n, decimals(column, 1)).toLocaleString(locale)}%`;
		const digits = decimals(column, Number.isInteger(n) ? 0 : 2);
		const currency = kind === "Currency" ? currency_of(column) : null;
		try {
			return new Intl.NumberFormat(locale, {
				...(currency ? { style: "currency", currency } : {}),
				minimumFractionDigits: kind === "Currency" ? digits : 0,
				maximumFractionDigits: digits,
			}).format(n);
		} catch {
			return n.toLocaleString(locale);
		}
	}

	// with no host, the one short form in the browser's own words (short_amount.js)
	function intl_compact(value, column) {
		const n = to_number(value);
		if (n == null) return "";
		const kind = metric_format(column);
		if (kind === "Percent") return intl_full(n, column);
		return short_amount(n, {
			currency: kind === "Currency" ? currency_of(column) : null,
			locale,
		});
	}

	// a currency as its amounts print it: "₹", "$" (a legend and an axis say what the numbers say)
	const symbol = (currency) => {
		const zero = compact(0, { kind: "metric", format: "Currency", currency });
		return String(zero).replace(/[\d\s.,\u00a0]/g, "") || currency;
	};
	const compact = (value, column) =>
		to_number(value) == null
			? ""
			: metric_format(column) === "Percent"
			? env.format?.(value, column, null) ?? intl_full(value, column)
			: env.format_compact?.(
					value,
					column,
					metric_format(column) === "Currency" ? currency_of(column) : null
			  ) ?? intl_compact(value, column);

	return {
		symbol,
		compact,
		full: (value, column) =>
			to_number(value) == null
				? ""
				: env.format?.(value, column, currency_of(column)) ?? intl_full(value, column),
	};
}

/** The grain a list of ISO dates is spaced at, from the smallest gap between them. */
export function time_grain(values) {
	// an hourly bucket carries its hour (ticket 92: "14:00", not the day alone)
	if (values.some((v) => /[ T](?!00:00)\d{2}:\d{2}/.test(String(v ?? "")))) return "hour";
	const days = [...new Set(values.filter(Boolean).map(String))]
		.map((v) => to_date(v))
		.filter(Boolean)
		.map((d) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000)
		.sort((a, b) => a - b);
	if (days.length < 2) {
		// one period: a first of January reads as a year, a first of the month as a month
		const d = to_date(values.find(Boolean));
		if (!d) return "day";
		if (d.getDate() === 1 && d.getMonth() === 0) return "year";
		if (d.getDate() === 1) return "month";
		return "day";
	}
	let gap = Infinity;
	for (let i = 1; i < days.length; i++) gap = Math.min(gap, days[i] - days[i - 1]);
	if (gap >= 365) return "year";
	if (gap >= 89) return "quarter";
	if (gap >= 28) return "month";
	if (gap >= 7) return "week";
	return "day";
}

/** A period as a reader names it: "Nov 2026", "Q4 2026", "2026", "24 Nov 2026". */
export function format_period(value, grain, env = {}) {
	const d = to_date(value);
	if (!d) return value == null ? "" : String(value);
	const locale = env.locale || undefined;
	const date = (opts) => new Intl.DateTimeFormat(locale, opts).format(d);
	switch (grain) {
		case "year":
			return String(d.getFullYear());
		case "quarter":
			return `Q${Math.floor(d.getMonth() / 3) + 1} ${d.getFullYear()}`;
		case "month":
			return date({ month: "short", year: "numeric" });
		// a time of day on the 24-hour clock Desk's Time format writes by default, never "2:00 PM"
		// (critic 6 #29)
		case "hour":
			return date({
				day: "numeric",
				month: "short",
				hour: "2-digit",
				minute: "2-digit",
				hourCycle: "h23",
			});
		case "week":
			return translate(env, "Week of {0}", [
				date({ day: "numeric", month: "short", year: "numeric" }),
			]);
		default:
			return date({ day: "numeric", month: "short", year: "numeric" });
	}
}

/**
 * A spec's time range (spec v1) as a reader names it: "This year", "Last month", "Past 12 months",
 * "1 Jan 2026 – 30 Jun 2026", "All time".
 */
export function describe_range(range, env = {}) {
	if (!range) return translate(env, "All time");
	if (range.calendar) {
		const which = range.calendar === "current" ? "This" : "Last";
		if (range.unit === "day") return translate(env, which === "This" ? "Today" : "Yesterday");
		return translate(env, `${which} ${range.unit}`);
	}
	if (range.last) {
		const one = {
			week: "Past week",
			month: "Past month",
			quarter: "Past 3 months",
			year: "Past 12 months",
		};
		if (range.last === 1 && one[range.unit]) return translate(env, one[range.unit]);
		return translate(env, `Past ${range.last} ${range.unit}s`);
	}
	const day = (v) => (v ? format_period(v, "day", env) : "…");
	return `${day(range.from)} – ${day(range.to)}`;
}

// ---------------------------------------------------------------------------
// helpers

// a group's empty value: its column's own name for it ("Not assigned", "No tags"), else "Not Set"
// a document's status and a Check are said in words, by the one function every shape calls
// (field_words.js `value_words`; critic 6 #40, critic 7 #9)
function group_text(column, value, env) {
	return value_words(column, value, (text, args) => translate(env, text, args)) ?? String(value);
}

function not_set(column, shape) {
	return column?.empty_label || shape.not_set;
}

/** An ISO date or datetime, read in local time (its day, and its hour when it has one), so no zone moves it. */
function to_date(value) {
	if (value instanceof Date) return value;
	const match = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/.exec(String(value ?? ""));
	if (!match) return null;
	const [, y, m, d, h = 0, min = 0] = match;
	return new Date(Number(y), Number(m) - 1, Number(d), Number(h), Number(min));
}

function to_number(value) {
	if (value === null || value === undefined || value === "") return null;
	const n = Number(value);
	return Number.isNaN(n) ? null : n;
}

function round(value, digits) {
	const factor = 10 ** digits;
	return Math.round(value * factor) / factor;
}

function translate(env, text, args) {
	const translated = env.__ ? env.__(text, args) : text;
	if (env.__ || !args) return translated;
	return translated.replace(/\{(\d+)\}/g, (_, i) => args[i]);
}

// an empty input is no minimum, and zero is one
function is_number(value) {
	return value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value));
}
