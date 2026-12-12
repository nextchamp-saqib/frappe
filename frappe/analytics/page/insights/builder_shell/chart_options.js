// The Chart tab's logic (grammar H1): which sections a type shows, what each option item says,
// and what a change of type keeps. Pure, so it is tested without a browser.
import { SERIES_COLORS, axes_of, unit_of } from "../chart/chart_config.js";

// The options each chart type draws: `options.<type>.<key>` of frappe/analytics/spec.py's
// KEY_VERSIONS, which test_spec.py checks this against. Between the markers: JSON.
// OPTION_KEYS:start
export const OPTION_KEYS = {
	"*": [
		"version",
		"explore",
		"title",
		"description",
		"x_label",
		"y_label",
		"y_min",
		"show_values",
		"show_legend",
		"show_period",
	],
	Bar: [
		"stacked",
		"color",
		"palette",
		"max_series",
		"series",
		"reference_lines",
		"axis_to_range_end",
		"drill_by",
	],
	Row: ["stacked", "color", "palette", "max_series", "series", "reference_lines", "drill_by"],
	Line: [
		"color",
		"palette",
		"max_series",
		"series",
		"area",
		"stacked",
		"reference_lines",
		"axis_to_range_end",
		"drill_by",
	],
	Donut: ["palette", "max_series", "shape", "drill_by"],
	Funnel: [],
	Number: ["color", "sparkline", "compare", "drill_by"],
	Table: ["totals", "color_scale", "across", "total_column", "filter_row", "trend", "drill_by"],
};
// OPTION_KEYS:end

const ID = (text, args) => (args ? text.replace(/\{(\d+)\}/g, (_, i) => args[i]) : text);

/** The keys a chart of this type keeps. */
export function keys_of(chart_type) {
	return [...OPTION_KEYS["*"], ...(OPTION_KEYS[chart_type] || [])];
}

// the types the tab offers: an Area is a Line whose series are areas (`options.area`)
export const TYPES = ["Bar", "Row", "Line", "Area", "Donut", "Number", "Table", "Funnel"];
// a chart type's icon, wherever a chart is named by its type
export const TYPE_ICONS = {
	Bar: "lucide-chart-column",
	Row: "lucide-chart-bar",
	Line: "lucide-chart-line",
	Area: "lucide-chart-area",
	Donut: "lucide-chart-pie",
	Funnel: "lucide-funnel",
	Number: "lucide-hash",
	Table: "lucide-table-2",
	List: "lucide-list",
};

/** The types a result of this mode can draw (`mode` of explore/state.js): a list of rows is a
 * table; values without a group are a Number, a Funnel (each value a stage) or a Table; grouped
 * values draw as any type but a Funnel. */
export function types_of(mode) {
	if (mode === "rows") return ["Table"];
	if (mode === "number") return ["Number", "Funnel", "Table"];
	return ["Bar", "Row", "Line", "Donut", "Number", "Table"];
}

/** Why a type the mode cannot draw is not offered, said on it: one sentence, or one a type. */
export function why_not_of(mode, __ = ID) {
	if (mode === "rows")
		return __("A list of rows is a table: add a value or a group to draw a chart");
	if (mode === "number")
		return __("Values without a group draw as a Number, a Funnel or a Table");
	return { Funnel: __("A funnel draws values without a group: take out the Group By") };
}

/** The tab's type of a chart: its chart type, or Area for a Line drawn as areas. */
export function tab_type(chart_type, options = {}) {
	return chart_type === "Line" && options.area ? "Area" : chart_type;
}

/** The chart type and options a pick in the type row gives, and what was dropped, in words. */
export function retype(chart_type, options = {}, picked, __ = ID) {
	const to = picked === "Area" ? "Line" : picked;
	const next = {};
	const dropped = [];
	const keep = new Set(keys_of(to));
	for (const [key, value] of Object.entries(options || {})) {
		if (keep.has(key)) next[key] = value;
		else if (said(key, value)) dropped.push(option_words(key, value, __));
	}
	if (picked === "Area") next.area = true;
	else delete next.area;
	// a Row draws each series as a bar on one axis: only its colour carries over
	if (to === "Row" && next.series) {
		const marks = Object.values(next.series).some(
			(s) => (s.type && s.type !== "bar") || (s.axis && s.axis !== "y")
		);
		if (marks) dropped.push(option_words("series", next.series, __));
		next.series = Object.fromEntries(
			Object.entries(next.series)
				.filter(([, s]) => s.color)
				.map(([key, s]) => [key, { color: s.color }])
		);
	}
	// a line chart's lines do not stack: a stack goes with them, and is said
	if (picked === "Line" && next.stacked && !has_areas(next)) {
		dropped.push(option_words("stacked", next.stacked, __));
		delete next.stacked;
	}
	return { chart_type: to, options: next, dropped: dropped.filter(Boolean) };
}

const has_areas = (options) =>
	Object.values(options.series || {}).some((s) => s.type === "area" || s.type === "bar");

// a key that holds nothing a person set is not worth a word
function said(key, value) {
	if (["version", "explore"].includes(key)) return false;
	// a total row is shown unless it is turned off
	if (key === "totals") return value === false;
	if (value === false || value === "" || value == null) return false;
	if (typeof value === "object" && !Object.keys(value).length) return false;
	return true;
}

/** An option as the note after a change of type names it: "the stack to 100%". */
export function option_words(key, value, __ = ID) {
	switch (key) {
		case "stacked":
			return value === "percent" ? __("the stack to 100%") : __("the stack");
		case "series":
			return __("each series' mark and axis");
		case "reference_lines":
			return value.length === 1
				? __("the reference line")
				: __("{0} reference lines", [value.length]);
		case "axis_to_range_end":
			return __("the time axis to the range's end");
		case "shape":
			return value === "half" ? __("the half ring") : "";
		case "totals":
			return value === false ? __("no total row") : "";
		case "color_scale":
			return __("the colour scale");
		case "across":
			return __("the grouping across");
		case "total_column":
			return __("the total column");
		case "filter_row":
			return __("the filter row");
		case "trend":
			return __("the trend");
		case "drill_by":
			return __("what a click opens");
		case "max_series":
			return __("the most series shown");
		case "color":
		case "palette":
			return __("the colours");
		case "sparkline":
			return __("the line under the number");
		case "compare":
			if (value?.periods)
				return __("the change against {0} periods before", [value.periods]);
			return value === "year" ? __("the change against a year before") : "";
		case "show_values":
			return __("data labels");
		case "x_label":
			return __("the X axis title");
		case "y_label":
			return __("the Y axis title");
		case "y_min":
			return __("where the Y axis starts");
		default:
			return "";
	}
}

/** "Dropped what a Pie does not draw: the stack, each series' mark and axis." */
export function dropped_words(picked, dropped, __ = ID) {
	if (!dropped.length) return "";
	const type = { Donut: __("Pie"), Row: __("Row chart") }[picked] || __(picked);
	return __("A {0} does not draw {1}: put aside, back when you pick a type that draws it.", [
		type,
		dropped.join(", "),
	]);
}

/** What the tab shows for a type: the sections, in order (H1). */
export function sections_of(type) {
	const axis = ["Bar", "Row", "Line", "Area"].includes(type);
	return {
		series: axis,
		stack: ["Bar", "Row", "Area"].includes(type) || type === "Line",
		reference_lines: axis,
		axes: axis,
		slices: type === "Donut",
		table: type === "Table",
		labels: axis || type === "Donut",
	};
}

/** The values a chart's series are, from the result's columns: [{key, label}]. `axis` is where
 * each reads with the chart's options, by chart_config's rule (null: not drawn, and `why`), and
 * `own_axis` where it reads when the person put none on an axis. */
export function values_of(columns = [], options = {}, { amounts = null, type = null } = {}) {
	const metrics = columns.filter((c) => c.kind === "metric");
	const has_time = columns.some((c) => c.kind === "time");
	const one_axis = type === "Row" || (!has_time && !columns.some((c) => c.kind === "group"));
	const split = !amounts && is_split(columns);
	const axes = amounts
		? new Map(metrics.map((c) => [c.name, amounts.includes(c.name) ? "currency" : null]))
		: split
		? new Map(metrics.map((c, i) => [c.name, i ? null : "y"]))
		: axes_of(metrics, options, one_axis);
	const own = split ? axes : axes_of(metrics, {}, one_axis);
	const units = new Set(metrics.filter((c) => axes.get(c.name)).map(unit_of));
	if (amounts) units.add("currency");
	const why = split ? "split" : one_axis ? "one_axis" : "unit";
	return metrics.map((c) => ({
		key: c.name,
		label: c.label || c.name,
		show_as: c.show_as,
		format: c.format,
		axis: axes.get(c.name),
		why: axes.get(c.name) ? null : why,
		own_axis: amounts ? axes.get(c.name) : own.get(c.name),
		unit: unit_of(c),
		two_units: !split && !amounts && units.size > 1,
		// its groups are the series, and take the palette's colours
		split,
	}));
}

/** The result splits its one value by a group, or by a second one beside its time: one series a
 * group value, so a mark and an axis are the value's, not the series'. */
export function is_split(columns = []) {
	const axes = columns.filter((c) => c.kind === "time" || c.kind === "group").length;
	return axes > 1;
}

/** A series' own mark: the person's pick, else the chart's own. */
export function mark_of(chart_type, options, value) {
	const key = typeof value === "string" ? value : value.key;
	if (options.series?.[key]?.type) return options.series[key].type;
	return own_mark(
		chart_type,
		options,
		typeof value === "string" ? "y" : axis_of(options, value)
	);
}

// a series' mark when the person picked none: its chart's, and a line on a Bar's right axis, as
// chart_config.js draws it
function own_mark(chart_type, options, axis) {
	if (chart_type === "Line") return options.area ? "area" : "line";
	return axis === "y2" && chart_type === "Bar" ? "line" : "bar";
}

/** A series' axis as the chart draws it (chart_config.js): "y", "y2", or null when it is not
 * drawn. */
export function axis_of(options, value) {
	if (value.axis !== undefined) return value.axis;
	return options.series?.[value.key]?.axis || value.own_axis || "y";
}

const MARKS = { bar: "Bar", line: "Line", area: "Area" };

// the palette's colours by the names a person knows them by (SERIES_COLORS' order)
const COLOR_WORDS = {
	blue: "Blue",
	green: "Green",
	violet: "Violet",
	amber: "Amber",
	red: "Red",
	light_blue: "Light blue",
	light_green: "Light green",
	light_violet: "Light violet",
	light_amber: "Light amber",
	light_red: "Light red",
};

/** The colours a series may take, as [{value, label}], SERIES_COLORS' order. */
export function series_colors(__ = ID) {
	return SERIES_COLORS.map((value) => ({ value, label: __(COLOR_WORDS[value]) }));
}

/** The colour a value takes by its place when none is picked, as chart_config.js draws it: one
 * value the chart's own colour (frappe-ui's first deep stop), several a hue each by their order;
 * null under a palette the chart names. */
export function place_color(options, values, value) {
	if (options.palette) return null;
	const k = values.findIndex((v) => v.key === value.key);
	if (values.length === 1) return options.color || "var(--chart-sequential-1)";
	return `var(--chart-categorical-${(k % 10) + 1})`;
}

/** A series' colour the person picked, or null: it takes the palette's by its place. */
export function color_of(options, value) {
	const key = typeof value === "string" ? value : value.key;
	const color = options.series?.[key]?.color;
	return SERIES_COLORS.includes(color) ? color : null;
}

/** "Bar · left axis", "Bar · left axis · Green", or why it is not drawn */
export function series_words(chart_type, options, value, __ = ID) {
	if (axis_of(options, value) === null)
		return (
			{
				split: __("Not drawn: split, one value"),
				one_axis: __("Not drawn: one axis"),
			}[value.why] || __("Not drawn: a third unit")
		);
	// a Row draws bars on one axis: its series differ by colour alone
	if (chart_type === "Row") {
		const color = value.split ? null : color_of(options, value);
		return color ? __(COLOR_WORDS[color]) : __("Automatic colour");
	}
	const mark = __(MARKS[mark_of(chart_type, options, value)]);
	const words =
		axis_of(options, value) === "currency"
			? __("{0} · per currency", [mark])
			: __("{0} · {1}", [
					mark,
					axis_of(options, value) === "y2" ? __("right axis") : __("left axis"),
			  ]);
	const color = value.split ? null : color_of(options, value);
	return color ? __("{0} · {1}", [words, __(COLOR_WORDS[color])]) : words;
}

/** Writes one series' mark, axis and colour; a choice that is the chart's own is not stored, and
 * a colour left out is kept (null is the palette's by place). In two units the axis is its unit's,
 * so a new axis drops the other values' picks of one. */
export function set_series(chart_type, options, value, { type, axis, color }) {
	const auto = value.own_axis || "y";
	const entry = {};
	if (axis && axis !== auto) entry.axis = axis;
	if (type && type !== own_mark(chart_type, options, axis || auto)) entry.type = type;
	const hue = color === undefined ? color_of(options, value) : color;
	if (SERIES_COLORS.includes(hue)) entry.color = hue;
	const series = { ...(options.series || {}) };
	if (value.two_units && axis && axis !== axis_of(options, value))
		for (const [key, { axis: _, ...rest }] of Object.entries(series)) {
			if (Object.keys(rest).length) series[key] = rest;
			else delete series[key];
		}
	if (Object.keys(entry).length) series[value.key] = entry;
	else delete series[value.key];
	return with_key(options, "series", Object.keys(series).length ? series : null);
}

/** Why a stack cannot be set now, or "": it needs two series that stack, or one value split by
 * a group (each group a series), or one group and no time (its groups make one bar, DK16). */
export function stack_why_not(
	type,
	options,
	values,
	{ split = false, one_bar = false, grouped = true } = {},
	__ = ID
) {
	const chart_type = type === "Area" ? "Line" : type;
	const stacks = (v) => mark_of(chart_type, options, v) !== "line";
	if (type === "Line" && !values.some(stacks))
		return __("Lines do not stack: pick Area to stack");
	if (!grouped) return __("Each value is a bar of its own: group by a field to stack");
	if (!split && new Set(values.map((v) => v.unit)).size > 1)
		return __("Values in different units do not add up");
	// one group, no time: a Bar or Row draws its groups as the parts of one bar; a Line does not
	if (split || (one_bar && chart_type !== "Line")) return "";
	if (values.filter((v) => stacks(v) && axis_of(options, v) === "y").length < 2)
		return __("One series: nothing to stack");
	return "";
}

export const STACKS = ["none", "stacked", "percent"];

export function stack_key(options) {
	return options.stacked === "percent" ? "percent" : options.stacked ? "stacked" : "none";
}

export function stack_words(key, __ = ID) {
	return { none: __("Side by side"), stacked: __("Stacked"), percent: __("To 100%") }[key];
}

/** The options with one key set, or gone when it holds nothing. */
export function with_key(options, key, value) {
	const next = { ...options };
	if (value === null || value === undefined || value === "" || value === false) delete next[key];
	else next[key] = value;
	return next;
}

/** A reference line as its item says it: "Target · 2.5 Cr", or "not drawn at 100%". */
export function line_words(line, options, format = (v) => String(v), __ = ID) {
	if (options.stacked === "percent") return __("not drawn at 100%");
	return format(line.value);
}

/** Reads a typed number, "2,50,00,000" or "2.5e7"; null when it is not one. */
export function read_number(text) {
	const t = String(text ?? "")
		.trim()
		.replace(/[,\s_]/g, "");
	if (!t) return null;
	const n = Number(t);
	return Number.isFinite(n) ? n : null;
}
