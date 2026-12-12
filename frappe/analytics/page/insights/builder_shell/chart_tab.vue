<script setup>
// The panel's Chart tab (grammar H1, choice 15 A): the type as a row of icons, then only the
// sections that type uses, each option an item (I1) that opens its few choices in the step
// picker (P1, P8). A change of type keeps what the new type draws and says what it left out,
// with Undo. What the chart cannot draw as set stays listed and says why (N3); the chart says it
// too, under itself (chart_config.js `notes`). The options are spec.py's `options.<type>`.
import { computed, inject, ref, watch } from "vue";
import { Button, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import {
	currency_amounts,
	DEFAULT_SLICES,
	goes_across,
	series_color,
} from "../chart/chart_config.js";
import ChartOptionEditor from "./chart_option_editor.vue";
import ChartTypes from "./chart_types.vue";
import Item from "./item.vue";
import { open_by_label, open_by_level, ROWS } from "./open_by.js";
import PickerPopover from "./picker_popover.vue";
import Section from "./section.vue";
import {
	axis_of,
	color_of,
	place_color,
	dropped_words,
	is_split,
	keys_of,
	line_words,
	mark_of,
	retype,
	sections_of,
	series_words,
	set_series,
	stack_key,
	stack_why_not,
	stack_words,
	STACKS,
	tab_type,
	types_of,
	values_of,
	with_key,
} from "./chart_options.js";

const props = defineProps({
	chart_type: { type: String, default: "Bar" },
	options: { type: Object, default: () => ({}) },
	// {words, open}: how many show is the step's own setting (Explore's Show): the slices say it
	slices: { type: Object, default: null },
	// the value axis's name when no title is given ("Count")
	y_placeholder: { type: String, default: "" },
	// the title's placeholder: the chart's own name, which it shows when no title is given
	title_placeholder: { type: String, default: "" },
	// types this result can draw
	types: { type: Array, default: () => types_of("grouped") },
	// why a type is not in `types`, said on it: one sentence, or one a type
	why_not: { type: [String, Object], default: "" },
	// the result splits its series (a second grouping)
	split: { type: Boolean, default: false },
});
const emit = defineEmits(["update:chart_type", "update:options"]);

const host = useHost();
// the result the chart draws, for its values and what it groups by
const ex = inject("explore", null);
// a later step that only filters draws its rows (`rows_chart`), not a result of its own
const columns = computed(
	() =>
		ex?.rows_chart?.value?.columns ||
		ex?.shown_result?.value?.columns ||
		ex?.result?.value?.columns ||
		[]
);
const values = computed(() =>
	values_of(columns.value, props.options || {}, {
		type: type.value,
		amounts: currency_amounts(
			type.value === "Area" ? "Line" : type.value,
			columns.value,
			ex?.rows_chart?.value?.rows ||
				ex?.shown_result?.value?.rows ||
				ex?.result?.value?.rows ||
				[]
		),
	})
);
const has_time = computed(() => columns.value.some((c) => c.kind === "time"));
const groups = computed(() => columns.value.filter((c) => c.kind === "group").length);
const split = computed(() => props.split || is_split(columns.value));
const one_bar = computed(() => !has_time.value && groups.value === 1 && values.value.length === 1);
// the range's last day, which the engine names when the range runs past the last row
const range_end = computed(() => ex?.result?.value?.covers?.end || null);

const type = computed(() => tab_type(props.chart_type, props.options));
const shows = computed(() => sections_of(type.value));
const o = computed(() => props.options || {});

function set(key, value) {
	emit("update:options", with_key(o.value, key, value));
}

// -- a change of type, and what it left out: put aside while the chart is open, and given back
// when a type that draws it is picked again (an area is the type itself, not put aside)
const left_out = ref(null); // { text, undo: {chart_type, options} }
const aside = ref({});
function pick_type(t) {
	const before = { chart_type: props.chart_type, options: o.value };
	const first = retype(props.chart_type, o.value, t, __);
	const gone = Object.entries(o.value).filter(([k]) => !(k in first.options) && k !== "area");
	const back = Object.entries(aside.value).filter(
		([k]) => keys_of(first.chart_type).includes(k) && !(k in first.options)
	);
	const next = back.length
		? {
				...retype(
					first.chart_type,
					{ ...Object.fromEntries(back), ...first.options },
					t,
					__
				),
				dropped: first.dropped,
		  }
		: first;
	aside.value = Object.fromEntries([
		...Object.entries(aside.value).filter(([k]) => !(k in next.options)),
		...gone,
	]);
	left_out.value = next.dropped.length
		? { text: dropped_words(t, next.dropped, __), undo: before }
		: null;
	emit("update:chart_type", next.chart_type);
	emit("update:options", next.options);
}
function undo() {
	const { chart_type, options } = left_out.value.undo;
	left_out.value = null;
	emit("update:chart_type", chart_type);
	emit("update:options", options);
}

// -- the picker each item opens
const open = ref(null); // { anchor, opener, item, root, current, set, editor? }
function show(el, item, spec) {
	if (open.value?.item === item) return (open.value = null);
	// under the item it opens (P2); a section's + opens under its heading (S2)
	const anchor = el?.matches?.("[data-add]") ? el.closest("[data-section-head]") : el;
	open.value = { anchor, opener: el, item, current: [], ...spec };
}
function choices(el, item, title, entries, current, on) {
	show(el, item, {
		full: 64 + 32 * entries.length,
		root: {
			title,
			placeholder: title,
			groups: [
				{
					label: "",
					items: entries.map(([key, label, extra]) => ({ key, label, ...extra })),
				},
			],
		},
		current: [current],
		on,
	});
}
// an editor is as tall as its fields
const EDITOR_HEIGHT = { text: 150, number: 150, long_text: 220, series: 370, line: 260 };
function editor(el, item, editor_props, on) {
	show(el, item, {
		root: { kind: "editor", title: editor_props.title },
		editor_props,
		on,
		full: EDITOR_HEIGHT[editor_props.kind] || 300,
	});
}
function picked({ item, value }) {
	const s = open.value;
	if (!s) return;
	if (s.editor_props) s.on(value);
	else s.on(item.key);
}
const is_open = (item) => open.value?.item === item;

// -- what a click on a row, a bar or a slice opens: its rows, or the figure by a column the maker
// names (R493); the reader can still pick another, or the rows
const OPENS = ["Bar", "Row", "Line", "Area", "Donut", "Number", "Table"];
const opens = computed(() => OPENS.includes(type.value) && Boolean(ex?.spec?.value));
const by_columns = ref(null);
const by_error = ref("");
let by_key = "";
let by_loading = null;
function load_by_columns() {
	const spec = ex?.spec?.value;
	const key = JSON.stringify(spec || null);
	if (!spec || key === by_key) return by_loading;
	by_key = key;
	by_columns.value = null;
	by_error.value = "";
	by_loading = call("frappe.analytics.page.insights.api.get_breakdown_columns", { spec })
		.then((list) => {
			if (key === by_key) by_columns.value = list || [];
		})
		.catch((e) => {
			if (key === by_key) by_error.value = e?.messages?.[0] || e?.message || String(e);
		});
	return by_loading;
}
watch(
	() => opens.value && o.value.drill_by,
	(v) => v && load_by_columns(),
	{ immediate: true }
);
async function open_opens(el) {
	if (is_open("drill_by")) return (open.value = null);
	await load_by_columns();
	show(el, "drill_by", {
		root: open_by_level(by_columns.value, { error: by_error.value, __ }),
		current: [o.value.drill_by || ROWS],
		on: (k) => set("drill_by", k === ROWS ? null : k),
	});
}

// -- what each item says
const number = (v) =>
	v == null || v === "" ? "" : Number(v).toLocaleString(host.locale || undefined);
const lines = computed(() => o.value.reference_lines || []);
const stack_reason = computed(() =>
	stack_why_not(
		type.value,
		o.value,
		values.value,
		{
			split: split.value,
			one_bar: one_bar.value,
			grouped: has_time.value || groups.value > 0,
		},
		__
	)
);
const axis_why_not = computed(() =>
	values.value.some((v) => v.axis === "currency")
		? __("Each currency has an axis of its own")
		: split.value
		? __("Each series is one group of the same value: they share one axis")
		: values.value.length < 2
		? __("One value: a second axis needs a second value")
		: ""
);
const chart_kind = computed(() => (type.value === "Area" ? "Line" : type.value));
// what the Stack item stacks: the type's own marks
const stack_label = computed(
	() => ({ Area: __("Areas"), Line: __("Lines") }[type.value] || __("Bars"))
);
const YES_NO = (yes, no) => [
	["yes", yes],
	["no", no],
];

// -- the items' actions
function open_title(el) {
	editor(
		el,
		"title",
		{
			kind: "text",
			title: __("Title"),
			value: o.value.title,
			placeholder: props.title_placeholder,
		},
		(v) => set("title", v)
	);
}
function open_description(el) {
	editor(
		el,
		"description",
		{
			kind: "long_text",
			title: __("Description"),
			value: o.value.description,
		},
		(v) => set("description", v)
	);
}
function open_series(el, v) {
	editor(
		el,
		"series:" + v.key,
		{
			kind: "series",
			title: v.label,
			// a Row draws bars on one axis: only its colour is picked
			...(chart_kind.value === "Row" ? { marks: ["bar"], axes: false } : {}),
			value: {
				type: mark_of(chart_kind.value, o.value, v),
				axis: axis_of(o.value, v),
				color: color_of(o.value, v),
			},
			axis_why_not: axis_why_not.value,
			colors: !v.split,
			place_color: place_color(o.value, values.value, v),
			// the other series' colours, so a colour two share is said
			others: values.value
				.filter((x) => x.key !== v.key && axis_of(o.value, x) !== null)
				.map((x) => ({
					label: x.label,
					color:
						series_color(color_of(o.value, x)) ||
						place_color(o.value, values.value, x),
				})),
			axis_note: v.two_units
				? __(
						"The values in its unit move with it, and the other unit takes the other axis."
				  )
				: "",
		},
		(how) => emit("update:options", set_series(chart_kind.value, o.value, v, how))
	);
}
function open_stack(el) {
	choices(
		el,
		"stack",
		__("Stack"),
		STACKS.map((k) => [k, stack_words(k, __)]),
		stack_key(o.value),
		(k) => set("stacked", k === "none" ? null : k === "percent" ? "percent" : true)
	);
}
function open_line(el, k = -1) {
	const line = k >= 0 ? lines.value[k] : null;
	editor(
		el,
		"line:" + k,
		{
			kind: "line",
			title: line ? line.label || __("Reference line") : __("New reference line"),
			value: line,
			apply_label: line ? __("Apply") : __("Add line"),
			line_note:
				o.value.stacked === "percent"
					? __(
							"To 100% each bar is a share, not an amount: the line is not drawn while the stack is to 100%."
					  )
					: "",
		},
		({ label, value }) => {
			const next = [...lines.value];
			const entry = label ? { value, label } : { value };
			if (k >= 0) next[k] = entry;
			else next.push(entry);
			set("reference_lines", next);
		}
	);
}
function remove_line(k) {
	const next = lines.value.filter((_, i) => i !== k);
	set("reference_lines", next.length ? next : null);
}
function move_line(k, d) {
	const to = k + d;
	if (to < 0 || to >= lines.value.length) return;
	const next = [...lines.value];
	[next[k], next[to]] = [next[to], next[k]];
	set("reference_lines", next);
}
function open_axis_title(el, key, title, placeholder) {
	editor(el, key, { kind: "text", title, value: o.value[key], placeholder }, (v) => set(key, v));
}
// a Row's values run left to right: its value axis is not the Y axis
const y_min_label = computed(() =>
	type.value === "Row" ? __("X axis starts at") : __("Y axis starts at")
);
function open_y_min(el) {
	editor(
		el,
		"y_min",
		{
			kind: "number",
			title: y_min_label.value,
			value: o.value.y_min,
			placeholder: __("Empty: it follows the data"),
		},
		(v) => set("y_min", v === null ? null : v)
	);
}
function open_range_end(el) {
	choices(
		el,
		"range_end",
		__("The time axis"),
		YES_NO(__("To the range's end"), __("To the last period with rows")),
		o.value.axis_to_range_end ? "yes" : "no",
		(k) => set("axis_to_range_end", k === "yes")
	);
}
function open_labels(el) {
	choices(
		el,
		"labels",
		__("Data labels"),
		YES_NO(__("Shown on each mark"), __("Not shown")),
		o.value.show_values ? "yes" : "no",
		(k) => set("show_values", k === "yes")
	);
}
function open_shape(el) {
	choices(
		el,
		"shape",
		__("Shape"),
		[
			["full", __("Ring")],
			["half", __("Half ring")],
		],
		o.value.shape === "half" ? "half" : "full",
		(k) => set("shape", k === "half" ? "half" : null)
	);
}
function open_slices(el) {
	editor(
		el,
		"max_series",
		{
			kind: "number",
			title: __("Slices before Others"),
			value: o.value.max_series,
			least: 1,
			most: 1000,
			placeholder: __("Empty: {0}, then Others", [DEFAULT_SLICES]),
		},
		(v) => set("max_series", v === null ? null : Math.round(v))
	);
}
function open_totals(el) {
	choices(
		el,
		"totals",
		__("Totals"),
		YES_NO(__("A total row"), __("No total row")),
		o.value.totals === false ? "no" : "yes",
		// the total row is shown unless it is turned off
		(k) => {
			const next = { ...o.value, totals: false };
			if (k === "yes") delete next.totals;
			emit("update:options", next);
		}
	);
}
// a table of two groupings or more can read one across (choice 20 B): the groupings
// chart_config.js lets go across
const across_offers = computed(() => columns.value.filter((c) => goes_across(c, columns.value)));
const across = computed(() => across_offers.value.find((c) => c.name === o.value.across) || null);
const label_of = (c) => c.label || c.name;
const across_words = computed(() => (across.value ? label_of(across.value) : __("Nothing")));
const totals_words = computed(
	() =>
		[
			o.value.totals !== false && __("Total row"),
			across.value && o.value.total_column && __("Total column"),
		]
			.filter(Boolean)
			.join(", ") || "—"
);
function open_across(el) {
	choices(
		el,
		"across",
		__("Across"),
		[
			...across_offers.value.map((c) => [
				c.name,
				label_of(c),
				{ icon: c.kind === "time" ? "lucide-calendar" : "lucide-columns-3" },
			]),
			[
				"none",
				__("Nothing: a row for each {0}", [
					across_offers.value.map(label_of).join(__(" and ")),
				]),
				{ icon: "lucide-rows-3" },
			],
		],
		across.value?.name || "none",
		(k) => set("across", k === "none" ? null : k)
	);
}
function open_layout_totals(el) {
	const entries = across.value
		? [
				["both", __("A total row and a total column")],
				["row", __("A total row")],
				["column", __("A total column")],
				["none", __("No totals")],
		  ]
		: [
				["row", __("A total row")],
				["none", __("No totals")],
		  ];
	const row = o.value.totals !== false;
	const column = Boolean(across.value && o.value.total_column);
	choices(
		el,
		"totals",
		__("Totals"),
		entries,
		row && column ? "both" : row ? "row" : column ? "column" : "none",
		(k) => {
			// the total row is shown unless it is turned off; a total column only when set
			const next = { ...o.value, totals: false, total_column: true };
			if (k === "both" || k === "row") delete next.totals;
			if (k === "row" || k === "none") delete next.total_column;
			emit("update:options", next);
		}
	);
}
// read across a time, a value can be drawn as a trend in one cell a row (chart_config.js
// `trend_columns`), its figure at the last period beside it
const trends = computed(() => (across.value?.kind === "time" ? values.value : []));
function open_trend(el, v) {
	choices(
		el,
		"trend:" + v.key,
		__("Trend of {0}", [v.label]),
		YES_NO(__("Shown"), __("Not shown")),
		(o.value.trend || []).includes(v.key) ? "yes" : "no",
		(k) => {
			const keys = (o.value.trend || []).filter((x) => x !== v.key);
			if (k === "yes") keys.push(v.key);
			set("trend", keys.length ? keys : null);
		}
	);
}
function open_filter_row(el) {
	choices(
		el,
		"filter_row",
		__("Filter row"),
		YES_NO(__("Shown"), __("Not shown")),
		o.value.filter_row ? "yes" : "no",
		(k) => set("filter_row", k === "yes")
	);
}
// a colour scale's words, by the value it stores
const SCALES = {
	sequential: __("Light to dark"),
	diverging: __("Red to blue"),
};
function open_scale(el, v) {
	choices(
		el,
		"scale:" + v.key,
		__("Colour scale of {0}", [v.label]),
		[["none", __("None")], ...Object.entries(SCALES)],
		o.value.color_scale?.[v.key] || "none",
		(k) => {
			const scale = { ...(o.value.color_scale || {}) };
			if (k === "none") delete scale[v.key];
			else scale[v.key] = k;
			set("color_scale", Object.keys(scale).length ? scale : null);
		}
	);
}
const MARK_ICON = {
	bar: "lucide-chart-column",
	line: "lucide-chart-line",
	area: "lucide-chart-area",
};
</script>

<template>
	<div class="flex flex-col" data-chart-tab>
		<Section :title="__('Type')" :can_add="false" :count="1" data-section-type>
			<ChartTypes :value="type" :types="types" :why_not="why_not" @pick="pick_type" />
			<p
				v-if="left_out"
				class="flex items-start gap-2 text-sm text-ink-gray-6"
				aria-live="polite"
				data-left-out
			>
				<span class="min-w-0 flex-1">{{ left_out.text }}</span>
				<Button size="sm" variant="ghost" :label="__('Undo')" data-undo @click="undo" />
			</p>
		</Section>

		<Section :title="__('Chart')" :can_add="false" :count="1">
			<Item
				icon="lucide-type"
				:label="__('Title')"
				:value="o.title || title_placeholder || __('None')"
				:removable="!!o.title"
				:active="is_open('title')"
				focus_key="chart:title"
				data-option="title"
				@open="open_title"
				@remove="set('title', null)"
			/>
			<Item
				icon="lucide-text"
				:label="__('Description')"
				:value="o.description || '—'"
				:removable="!!o.description"
				:active="is_open('description')"
				focus_key="chart:description"
				data-option="description"
				@open="open_description"
				@remove="set('description', null)"
			/>
		</Section>

		<!-- a Row's series differ by colour alone, which a split's groups take from the palette -->
		<Section
			v-if="shows.series && values.length && !(chart_kind === 'Row' && split)"
			:title="__('Series')"
			:can_add="false"
			:count="values.length"
		>
			<Item
				v-for="v in values"
				:key="v.key"
				:icon="MARK_ICON[mark_of(chart_kind, o, v)]"
				:label="v.label"
				:value="series_words(chart_kind, o, v, __)"
				:readonly="axis_of(o, v) === null"
				:removable="false"
				:active="is_open('series:' + v.key)"
				:focus_key="'chart:series:' + v.key"
				:data-option="'series:' + v.key"
				@open="(el) => open_series(el, v)"
			/>
		</Section>

		<Section v-if="shows.stack" :title="__('Stack')" :can_add="false" :count="1">
			<!-- the reason is a line under the item: in the item's value it was cut (N3) -->
			<template v-if="stack_reason">
				<Item
					icon="lucide-layers"
					:label="stack_label"
					:value="__('Not stacked')"
					readonly
					data-option="stacked"
				/>
				<p class="text-p-sm text-ink-gray-5" data-stack-why>{{ stack_reason }}</p>
			</template>
			<Item
				v-else
				icon="lucide-layers"
				:label="stack_label"
				:value="stack_words(stack_key(o), __)"
				:removable="false"
				:active="is_open('stack')"
				focus_key="chart:stack"
				data-option="stacked"
				@open="open_stack"
			/>
		</Section>

		<Section
			v-if="shows.reference_lines"
			:title="__('Reference lines')"
			:add_label="__('Add a reference line')"
			:add_disabled="lines.length >= 5 ? __('Five lines at most') : ''"
			:adding="is_open('line:-1')"
			:count="lines.length"
			:empty="__('None: a target or a threshold')"
			data-section-lines
			@add="({ opener }) => open_line(opener)"
		>
			<Item
				v-for="(line, k) in lines"
				:key="k"
				icon="lucide-minus"
				:label="line.label || __('Line')"
				:value="line_words(line, o, number, __)"
				:active="is_open('line:' + k)"
				:focus_key="'chart:line:' + k"
				:data-option="'line:' + k"
				@open="(el) => open_line(el, k)"
				@remove="remove_line(k)"
				@move="(d) => move_line(k, d)"
			/>
		</Section>

		<Section v-if="shows.slices" :title="__('Slices')" :can_add="false" :count="1">
			<Item
				icon="lucide-chart-pie"
				:label="__('Shape')"
				:value="o.shape === 'half' ? __('Half ring') : __('Ring')"
				:removable="false"
				:active="is_open('shape')"
				focus_key="chart:shape"
				data-option="shape"
				@open="open_shape"
			/>
			<!-- where the step says how many show (the Order section's Show), the slices are that one
				setting (grammar N7): the item says it and opens it -->
			<Item
				v-if="slices"
				icon="lucide-list-ordered"
				:label="__('Slices')"
				:value="slices.words"
				:removable="false"
				:active="slices.active"
				focus_key="chart:max_series"
				data-option="max_series"
				@open="slices.open"
			/>
			<Item
				v-else
				icon="lucide-list-ordered"
				:label="__('Slices before Others')"
				:value="
					o.max_series ? number(o.max_series) : __('{0}, then Others', [DEFAULT_SLICES])
				"
				:removable="!!o.max_series"
				:active="is_open('max_series')"
				focus_key="chart:max_series"
				data-option="max_series"
				@open="open_slices"
				@remove="set('max_series', null)"
			/>
		</Section>

		<!-- a list of rows has no values to total -->
		<template v-if="shows.table && values.length">
			<!-- a table of two groupings: what goes across, and its totals (choice 20 B) -->
			<Section
				v-if="across_offers.length > 1"
				:title="__('Layout')"
				:can_add="false"
				:count="2"
			>
				<Item
					icon="lucide-columns-3"
					:label="__('Across')"
					:value="across_words"
					:removable="false"
					:active="is_open('across')"
					focus_key="chart:across"
					data-option="across"
					@open="open_across"
				/>
				<Item
					icon="lucide-sigma"
					:label="__('Totals')"
					:value="totals_words"
					:removable="false"
					:active="is_open('totals')"
					focus_key="chart:totals"
					data-option="totals"
					@open="open_layout_totals"
				/>
			</Section>
			<Section
				v-if="trends.length"
				:title="__('Trend')"
				:can_add="false"
				:count="trends.length"
			>
				<Item
					v-for="v in trends"
					:key="v.key"
					icon="lucide-chart-spline"
					:label="v.label"
					:value="(o.trend || []).includes(v.key) ? __('Shown') : __('Not shown')"
					:removable="false"
					:active="is_open('trend:' + v.key)"
					:focus_key="'chart:trend:' + v.key"
					:data-option="'trend:' + v.key"
					@open="(el) => open_trend(el, v)"
				/>
			</Section>
			<Section
				v-if="!(across_offers.length > 1)"
				:title="__('Totals')"
				:can_add="false"
				:count="1"
			>
				<Item
					icon="lucide-sigma"
					:label="__('Total row')"
					:value="o.totals === false ? __('Not shown') : __('Shown')"
					:removable="false"
					:active="is_open('totals')"
					focus_key="chart:totals"
					data-option="totals"
					@open="open_totals"
				/>
			</Section>
			<Section :title="__('Colour scale')" :can_add="false" :count="values.length">
				<Item
					v-for="v in values"
					:key="v.key"
					icon="lucide-palette"
					:label="v.label"
					:value="SCALES[o.color_scale?.[v.key]] || __('None')"
					:removable="false"
					:active="is_open('scale:' + v.key)"
					:focus_key="'chart:scale:' + v.key"
					:data-option="'color_scale:' + v.key"
					@open="(el) => open_scale(el, v)"
				/>
			</Section>
			<Section :title="__('Filters')" :can_add="false" :count="1">
				<Item
					icon="lucide-list-filter"
					:label="__('Filter row')"
					:value="o.filter_row ? __('Shown') : __('Not shown')"
					:removable="false"
					:active="is_open('filter_row')"
					focus_key="chart:filter_row"
					data-option="filter_row"
					@open="open_filter_row"
				/>
			</Section>
		</template>

		<Section v-if="shows.axes" :title="__('Axes')" :can_add="false" :count="1">
			<Item
				icon="lucide-move-horizontal"
				:label="__('X axis title')"
				:value="o.x_label || '—'"
				:removable="!!o.x_label"
				:active="is_open('x_label')"
				focus_key="chart:x_label"
				data-option="x_label"
				@open="(el) => open_axis_title(el, 'x_label', __('X axis title'), '')"
				@remove="set('x_label', null)"
			/>
			<Item
				icon="lucide-move-vertical"
				:label="__('Y axis title')"
				:value="o.y_label || '—'"
				:removable="!!o.y_label"
				:active="is_open('y_label')"
				focus_key="chart:y_label"
				data-option="y_label"
				@open="(el) => open_axis_title(el, 'y_label', __('Y axis title'), y_placeholder)"
				@remove="set('y_label', null)"
			/>
			<Item
				icon="lucide-arrow-up-from-line"
				:label="y_min_label"
				:value="
					o.stacked === 'percent'
						? __('0%, to 100%')
						: o.y_min != null
						? number(o.y_min)
						: __('Follows the data')
				"
				:removable="o.y_min != null"
				:active="is_open('y_min')"
				focus_key="chart:y_min"
				data-option="y_min"
				@open="open_y_min"
				@remove="set('y_min', null)"
			/>
			<Item
				v-if="has_time && chart_kind !== 'Row' && range_end"
				icon="lucide-calendar-range"
				:label="__('Time axis')"
				:value="o.axis_to_range_end ? __('To the range\'s end') : __('To the last period')"
				:removable="false"
				:active="is_open('range_end')"
				focus_key="chart:range_end"
				data-option="axis_to_range_end"
				@open="open_range_end"
			/>
		</Section>

		<Section v-if="opens" :title="__('Click')" :can_add="false" :count="1">
			<Item
				icon="lucide-mouse-pointer-click"
				:label="__('Opens')"
				:value="open_by_label(by_columns, o.drill_by, __)"
				:removable="false"
				:active="is_open('drill_by')"
				focus_key="chart:drill_by"
				data-option="drill_by"
				@open="open_opens"
			/>
		</Section>

		<Section v-if="shows.labels" :title="__('Show')" :can_add="false" :count="1">
			<Item
				icon="lucide-tag"
				:label="__('Data labels')"
				:value="o.show_values ? __('Shown') : __('Not shown')"
				:removable="false"
				:active="is_open('labels')"
				focus_key="chart:labels"
				data-option="show_values"
				@open="open_labels"
			/>
		</Section>

		<PickerPopover
			v-if="open"
			:key="open.item"
			:anchor="open.anchor"
			:opener="open.opener"
			placement="below"
			width="anchor"
			:root="open.root"
			:current="open.current"
			:full="open.full"
			@pick="picked"
			@close="open = null"
		>
			<template #editor="{ done }">
				<ChartOptionEditor v-bind="open.editor_props" :done="done" />
			</template>
		</PickerPopover>
	</div>
</template>
