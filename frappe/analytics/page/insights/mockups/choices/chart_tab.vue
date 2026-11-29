<script setup>
// Choice 15: the Chart tab (spec part 11). Paid and unpaid each month, and the count of invoices:
// a series as bar, line or area and on the right axis (RP-C4), stacked or to 100% (RP-E3), a
// target line (UR36), a pie (DK16), a table's totals and colour scale (UR11, UR38). The chart is
// frappe-ui's own, redrawn from the options as they change.
//   A  the type, then only the sections that type uses; each option an item that opens its editor
//   B  on the chart itself: a series' chip, "+ Reference line" and the stack over the plot
//   C  named shapes first; a short Adjust list under them
import { computed, reactive, ref } from "vue";
import { Button, TabButtons, TextInput } from "frappe-ui";
import { AreaChart, BarChart, ChartCard, DonutChart, LineChart } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { PAID_UNPAID } from "../sample_next.js";
import { inr } from "../sample.js";
import Frame from "../kit/frame.vue";
import ItemRow from "../kit/item_row.vue";
import PickerPopover from "../kit/picker_popover.vue";
import ResultTable from "../kit/result_table.vue";
import Section from "../kit/section.vue";

const props = defineProps({ idea: { type: String, required: true } });

const VALUES = [
	{ key: "paid", label: __("Paid"), unit: "inr" },
	{ key: "unpaid", label: __("Unpaid"), unit: "inr" },
	{ key: "invoices", label: __("Invoices"), unit: "count" },
];
const o = reactive({
	type: "bar",
	series: {
		paid: { mark: "bar", axis: "y" },
		unpaid: { mark: "bar", axis: "y" },
		invoices: { mark: "line", axis: "y2" },
	},
	stack: "stacked",
	refs: [{ id: 1, label: __("Target"), value: "25000000", axis: "y" }],
	// frappe-ui's DonutChart draws a ring, whole or half; it has no pie without a hole
	half: false,
	totals: true,
	scale: { paid: "sequential", unpaid: "none", invoices: "none" },
});
const tab = ref("Chart");

const TYPES = [
	{ value: "bar", label: __("Bar"), icon: "lucide-chart-column" },
	{ value: "line", label: __("Line"), icon: "lucide-chart-line" },
	{ value: "area", label: __("Area"), icon: "lucide-chart-area" },
	{ value: "pie", label: __("Pie"), icon: "lucide-chart-pie" },
	{ value: "table", label: __("Table"), icon: "lucide-table-2" },
];
const MARK_ICON = {
	bar: "lucide-chart-column",
	line: "lucide-chart-line",
	area: "lucide-chart-area",
};
const MARK = { bar: __("Bar"), line: __("Line"), area: __("Area") };
const STACK = { none: __("Side by side"), stacked: __("Stacked"), percent: __("To 100%") };
const SCALE = {
	none: __("None"),
	sequential: __("Light to dark"),
	diverging: __("Below and above the middle"),
};
const axis_word = (a) => (a === "y2" ? __("right axis") : __("left axis"));
const series_text = (v) => `${MARK[o.series[v.key].mark]} · ${axis_word(o.series[v.key].axis)}`;
const axis_type = computed(() => ["bar", "line", "area"].includes(o.type));
const stacks = computed(
	() =>
		o.type !== "line" &&
		VALUES.some((v) => o.series[v.key].mark !== "line" && o.series[v.key].axis === "y")
);

// a new type sets each series' mark to it, keeping a line a line on a bar chart (a combo)
function set_type(t) {
	if (["line", "area"].includes(t)) for (const v of VALUES) o.series[v.key].mark = t;
	if (t === "bar")
		for (const v of VALUES) o.series[v.key].mark = v.key === "invoices" ? "line" : "bar";
	o.type = t;
}

// ---- the chart
const ys = computed(() => VALUES.filter((v) => o.series[v.key].axis === "y").map((v) => v.key));
const y2s = computed(() => VALUES.filter((v) => o.series[v.key].axis === "y2").map((v) => v.key));
const config = computed(() =>
	Object.fromEntries(
		VALUES.map((v, k) => [
			v.key,
			{
				label: v.label,
				type: o.series[v.key].mark,
				color: [
					"var(--chart-categorical-1)",
					"var(--chart-categorical-2)",
					"var(--chart-categorical-7)",
				][k],
			},
		])
	)
);
const CHART = { bar: BarChart, line: LineChart, area: AreaChart };
// a stack to 100% has no amounts on its left axis, so a line drawn there cannot show (N6: say so)
const to_100 = computed(() => ["bar", "area"].includes(o.type) && o.stack === "percent");
const hidden_ref = (r) => to_100.value && r.axis !== "y2";
const hidden_refs = computed(() => o.refs.filter(hidden_ref));
const reference_lines = computed(() =>
	o.refs
		.filter((r) => r.value !== "" && !isNaN(r.value) && !hidden_ref(r))
		.map((r) => ({
			value: Number(r.value),
			label: r.label ? `${r.label} ${inr(Number(r.value))}` : undefined,
			axis: r.axis,
		}))
);
const pie = computed(() => [
	{ part: __("Paid"), v: PAID_UNPAID.reduce((n, r) => n + r.paid, 0) },
	{ part: __("Unpaid"), v: PAID_UNPAID.reduce((n, r) => n + r.unpaid, 0) },
]);
const table_cols = [
	{ key: "month", label: __("Month") },
	{ key: "paid", label: __("Paid"), align: "right", fmt: (v) => inr(v) },
	{ key: "unpaid", label: __("Unpaid"), align: "right", fmt: (v) => inr(v) },
	{ key: "invoices", label: __("Invoices"), align: "right" },
];
const totals = computed(() =>
	o.totals
		? {
				month: __("Total"),
				paid: inr(PAID_UNPAID.reduce((n, r) => n + r.paid, 0)),
				unpaid: inr(PAID_UNPAID.reduce((n, r) => n + r.unpaid, 0)),
				invoices: PAID_UNPAID.reduce((n, r) => n + r.invoices, 0).toLocaleString("en-IN"),
		  }
		: null
);
// a colour scale: the cell's place between the column's least and most, as a tint of the ramp
const shade = computed(() =>
	Object.fromEntries(
		VALUES.filter((v) => o.scale[v.key] !== "none").map((v) => {
			const xs = PAID_UNPAID.map((r) => r[v.key]);
			const lo = Math.min(...xs);
			const hi = Math.max(...xs);
			const mid = (lo + hi) / 2;
			return [
				v.key,
				(x) => {
					if (o.scale[v.key] === "sequential")
						return `color-mix(in srgb, var(--chart-sequential-3) ${Math.round(
							((x - lo) / (hi - lo || 1)) * 45
						)}%, transparent)`;
					const d = (x - mid) / ((hi - lo) / 2 || 1);
					return `color-mix(in srgb, var(${
						d < 0 ? "--chart-diverging-2" : "--chart-diverging-7"
					}) ${Math.round(Math.abs(d) * 45)}%, transparent)`;
				},
			];
		})
	)
);

// ---- the editors: a list of choices (applies on pick) or an editor step
const open = ref(null); // { anchor, item, root, current }
// the series and reference line editors' drafts, filled when one opens
const draft = reactive({ mark: "bar", axis: "y", label: "", value: "", raxis: "y" });
const list = (title, entries, current, set) => ({
	root: {
		title,
		placeholder: title + "…",
		groups: [
			{ label: "", items: Object.entries(entries).map(([key, label]) => ({ key, label })) },
		],
	},
	current: [current],
	set,
});
function show(anchor, item, spec) {
	if (open.value?.anchor === anchor) return (open.value = null);
	open.value = { anchor, item, ...spec };
}
const open_stack = (el) =>
	show(
		el,
		"stack",
		list(__("Stack"), STACK, o.stack, (k) => (o.stack = k))
	);
const open_hole = (el) =>
	show(
		el,
		"hole",
		list(
			__("Pie"),
			{ full: __("Ring"), half: __("Half ring") },
			o.half ? "half" : "full",
			(k) => (o.half = k === "half")
		)
	);
const open_totals = (el) =>
	show(
		el,
		"totals",
		list(
			__("Totals"),
			{ yes: __("A total row"), no: __("No total row") },
			o.totals ? "yes" : "no",
			(k) => (o.totals = k === "yes")
		)
	);
const open_scale = (v, el) =>
	show(
		el,
		"scale:" + v.key,
		list(
			__("Colour scale of {0}", [v.label]),
			SCALE,
			o.scale[v.key],
			(k) => (o.scale[v.key] = k)
		)
	);
const open_series = (v, el) =>
	(Object.assign(draft, o.series[v.key]), 0) ||
	show(el, "series:" + v.key, {
		root: { title: v.label, editor: "series", key: v.key },
		current: [],
	});
const open_ref = (r, el) =>
	(Object.assign(draft, { label: r?.label || "", value: r?.value || "", raxis: r?.axis || "y" }),
	0) ||
	show(el, r ? "ref:" + r.id : "ref:new", {
		root: {
			title: r ? r.label || __("Reference line") : __("New reference line"),
			editor: "ref",
			ref: r,
		},
		current: [],
	});
function on_pick({ item, value }) {
	const s = open.value;
	if (s.set) return s.set(item.key);
	if (value?.ref) {
		const r = s.root.ref;
		if (r) Object.assign(r, value.ref);
		else o.refs.push({ id: Date.now(), ...value.ref });
	}
	if (value?.series) Object.assign(o.series[s.root.key], value.series);
}
const MARKS = [
	{ label: __("Bar"), value: "bar" },
	{ label: __("Line"), value: "line" },
	{ label: __("Area"), value: "area" },
];
const AXES = [
	{ label: __("Left"), value: "y" },
	{ label: __("Right"), value: "y2" },
];

// C: named shapes
const SHAPES = [
	{
		key: "bars",
		label: __("Bars"),
		icon: "lucide-chart-column",
		set: () => (
			set_type("bar"), (o.stack = "none"), (o.series.invoices = { mark: "bar", axis: "y2" })
		),
	},
	{
		key: "stacked",
		label: __("Stacked bars and a line"),
		icon: "lucide-chart-column-stacked",
		set: () => (set_type("bar"), (o.stack = "stacked")),
	},
	{
		key: "percent",
		label: __("Bars to 100%"),
		icon: "lucide-chart-bar-stacked",
		set: () => (set_type("bar"), (o.stack = "percent")),
	},
	{
		key: "area",
		label: __("Stacked area"),
		icon: "lucide-chart-area",
		set: () => (set_type("area"), (o.stack = "stacked"), (o.series.invoices.axis = "y2")),
	},
	{
		key: "pie",
		label: __("Pie of the period"),
		icon: "lucide-chart-pie",
		set: () => set_type("pie"),
	},
	{
		key: "table",
		label: __("Table with totals"),
		icon: "lucide-table-2",
		set: () => (set_type("table"), (o.totals = true)),
	},
];
const shape_now = computed(() => {
	if (o.type === "pie") return "pie";
	if (o.type === "table") return "table";
	if (o.type === "area") return "area";
	if (o.type === "bar")
		return o.stack === "percent" ? "percent" : o.stack === "stacked" ? "stacked" : "bars";
	return null;
});
</script>

<template>
	<Frame v-model:tab="tab" :height="620" :result_width="520">
		<template #result>
			<div class="flex h-full flex-col gap-2 p-3">
				<!-- B: the chart's own controls, over the plot -->
				<div
					v-if="idea === 'B' && axis_type"
					class="flex flex-wrap items-center gap-1.5"
					data-on-chart
				>
					<Button
						v-for="v in VALUES"
						:key="v.key"
						size="sm"
						:icon-left="MARK_ICON[o.series[v.key].mark]"
						:label="
							o.series[v.key].axis === 'y2' ? __('{0} · right', [v.label]) : v.label
						"
						:class="open?.item === 'series:' + v.key ? '!bg-surface-gray-3' : ''"
						@click="(e) => open_series(v, e.currentTarget)"
					/>
					<Button
						size="sm"
						variant="ghost"
						icon-left="lucide-plus"
						:label="__('Reference line')"
						@click="(e) => open_ref(null, e.currentTarget)"
					/>
					<span class="flex-1" />
					<TabButtons
						v-if="stacks"
						v-model="o.stack"
						:options="
							Object.entries(STACK).map(([value, label]) => ({ value, label }))
						"
					/>
				</div>
				<ChartCard class="analytics-mock-chart min-h-0 flex-1">
					<component
						:is="CHART[o.type]"
						v-if="axis_type"
						:key="o.type"
						class="h-full"
						:title="__('Paid and unpaid, each month')"
						:subtitle="__('Last 12 months · Kaveri Traders')"
						:data="PAID_UNPAID"
						x="month"
						:y="ys"
						:y2="y2s.length ? y2s : undefined"
						:series-config="config"
						:stacked="
							stacks && o.stack !== 'none'
								? o.stack === 'percent'
									? 'normalized'
									: true
								: false
						"
						:reference-lines="reference_lines"
						:y-axis="{ format: (v) => inr(v) }"
						:y2-axis="{ format: (v) => String(v) }"
					/>
					<DonutChart
						v-else-if="o.type === 'pie'"
						class="h-full"
						:title="__('Paid and unpaid')"
						:subtitle="__('Last 12 months · Kaveri Traders')"
						:data="pie"
						category="part"
						:center-label="__('Billed')"
						value="v"
						:format="(v) => inr(v)"
						:variant="o.half ? 'half' : 'full'"
					/>
					<div v-else class="flex h-full min-h-0 flex-col">
						<div class="px-4 pt-3 text-base font-medium text-ink-gray-8">
							{{ __("Paid and unpaid, each month") }}
						</div>
						<ResultTable
							class="min-h-0 flex-1"
							:columns="table_cols"
							:rows="PAID_UNPAID"
							:total="totals"
							:shade="shade"
						/>
						<div
							v-if="idea === 'B'"
							class="flex gap-2 border-t border-outline-gray-1 p-2"
						>
							<Button
								size="sm"
								variant="ghost"
								:icon-left="o.totals ? 'lucide-minus' : 'lucide-plus'"
								:label="
									o.totals ? __('Remove the total row') : __('Add a total row')
								"
								@click="o.totals = !o.totals"
							/>
							<Button
								v-for="v in VALUES"
								:key="v.key"
								size="sm"
								variant="ghost"
								icon-left="lucide-palette"
								:label="__('Colours of {0}', [v.label])"
								@click="(e) => open_scale(v, e.currentTarget)"
							/>
						</div>
					</div>
				</ChartCard>
				<p v-if="hidden_refs.length" class="text-sm text-ink-gray-5" data-ref-note>
					{{
						__(
							"Not drawn: {0}. To 100% the left axis is a share, not an amount; the line shows again when the bars are not to 100%.",
							[
								hidden_refs
									.map(
										(r) => (r.label || __("Line")) + " " + inr(Number(r.value))
									)
									.join(", "),
							]
						)
					}}
				</p>
				<p v-if="o.type === 'pie'" class="text-sm text-ink-gray-5">
					{{
						__(
							"A pie shows the values' totals over the period: Invoices, a count, is left out."
						)
					}}
				</p>
			</div>
		</template>

		<template #default>
			<Section :title="__('Source')" add="none">
				<ItemRow
					icon="lucide-file-text"
					:label="__('Sales Invoice')"
					:value="__('1,688 rows')"
					:removable="false"
				/>
			</Section>
			<p class="py-2 text-sm text-ink-gray-5">
				{{
					__(
						"Group By Month; Values Paid, Unpaid and Invoices. The Chart tab is the one drawn here."
					)
				}}
			</p>
		</template>

		<template #panel_extra>
			<PickerPopover
				v-if="open"
				:key="open.item"
				:anchor="open.anchor"
				:root="open.root"
				:current="open.current"
				@pick="on_pick"
				@close="open = null"
			>
				<template #editor="{ level, done }">
					<div
						v-if="level.editor === 'series'"
						class="flex flex-col gap-3 p-3"
						data-series-editor
					>
						<div class="flex flex-col gap-1.5">
							<span class="text-xs text-ink-gray-5">{{ __("Drawn as") }}</span>
							<TabButtons v-model="draft.mark" :options="MARKS" fluid />
						</div>
						<div class="flex flex-col gap-1.5">
							<span class="text-xs text-ink-gray-5">{{ __("Read against") }}</span>
							<TabButtons v-model="draft.axis" :options="AXES" fluid />
						</div>
						<p class="text-sm text-ink-gray-5">
							{{
								__(
									"A number of another unit (a count beside amounts) reads best on the right axis."
								)
							}}
						</p>
						<div class="flex justify-end">
							<Button
								size="sm"
								variant="solid"
								:label="__('Apply')"
								@click="done({ series: { mark: draft.mark, axis: draft.axis } })"
							/>
						</div>
					</div>
					<div v-else class="flex flex-col gap-3 p-3" data-ref-editor>
						<label class="flex flex-col gap-1.5">
							<span class="text-xs text-ink-gray-5">{{ __("Label") }}</span>
							<TextInput
								v-model="draft.label"
								size="sm"
								:placeholder="__('e.g. Target')"
							/>
						</label>
						<label class="flex flex-col gap-1.5">
							<span class="text-xs text-ink-gray-5">{{ __("At") }}</span>
							<TextInput
								v-model="draft.value"
								size="sm"
								type="number"
								:placeholder="__('A number on the axis')"
								@keydown.enter.prevent="
									draft.value &&
										done({
											ref: {
												label: draft.label,
												value: draft.value,
												axis: draft.raxis,
											},
										})
								"
							/>
						</label>
						<div class="flex flex-col gap-1.5">
							<span class="text-xs text-ink-gray-5">{{ __("On") }}</span>
							<TabButtons v-model="draft.raxis" :options="AXES" fluid />
						</div>
						<div class="flex justify-end">
							<Button
								size="sm"
								variant="solid"
								:label="level.ref ? __('Apply') : __('Add line')"
								:disabled="!draft.value"
								@click="
									done({
										ref: {
											label: draft.label,
											value: draft.value,
											axis: draft.raxis,
										},
									})
								"
							/>
						</div>
					</div>
				</template>
			</PickerPopover>
		</template>

		<template #chart_tab>
			<!-- C: shapes first -->
			<Section v-if="idea === 'C'" :title="__('Shape')" add="none">
				<div class="grid grid-cols-2 gap-1.5" data-shapes>
					<button
						v-for="s in SHAPES"
						:key="s.key"
						type="button"
						class="flex h-16 flex-col items-start justify-between rounded-4 p-2 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
						:class="
							shape_now === s.key
								? 'bg-surface-gray-3 text-ink-gray-9'
								: 'bg-surface-gray-1 text-ink-gray-7 hover:bg-surface-gray-2'
						"
						:aria-pressed="shape_now === s.key"
						@click="s.set()"
					>
						<span :class="s.icon" class="size-5 text-ink-gray-6" />
						<span class="leading-tight">{{ s.label }}</span>
					</button>
				</div>
			</Section>

			<Section v-else :title="__('Type')" add="none">
				<div class="grid grid-cols-5 gap-1" data-types>
					<button
						v-for="t in TYPES"
						:key="t.value"
						type="button"
						class="flex h-14 flex-col items-center justify-center gap-1 rounded-4 text-xs outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
						:class="
							o.type === t.value
								? 'bg-surface-gray-3 text-ink-gray-9'
								: 'bg-surface-gray-1 text-ink-gray-6 hover:bg-surface-gray-2'
						"
						:aria-pressed="o.type === t.value"
						@click="set_type(t.value)"
					>
						<span :class="t.icon" class="size-4" />{{ t.label }}
					</button>
				</div>
			</Section>

			<template v-if="idea === 'B'">
				<p class="py-3 text-sm text-ink-gray-5">
					{{
						__(
							"Everything else is set on the chart: a series' button over the plot, + Reference line, the stack at its right; on a table, under it."
						)
					}}
				</p>
			</template>

			<!-- A, and C's Adjust: the sections the type uses -->
			<template v-else>
				<div
					v-if="idea === 'C'"
					class="border-t border-outline-gray-1 pt-3 text-sm font-medium text-ink-gray-5"
				>
					{{ __("Adjust") }}
				</div>
				<template v-if="axis_type">
					<Section :title="__('Series')" add="none">
						<ItemRow
							v-for="v in VALUES"
							:key="v.key"
							:icon="MARK_ICON[o.series[v.key].mark]"
							:label="v.label"
							:value="series_text(v)"
							:removable="false"
							:active="open?.item === 'series:' + v.key"
							@open="(el) => open_series(v, el)"
						/>
					</Section>
					<Section v-if="stacks" :title="__('Stack')" add="none">
						<ItemRow
							icon="lucide-layers"
							:label="__('Bars')"
							:value="STACK[o.stack]"
							:removable="false"
							:active="open?.item === 'stack'"
							@open="open_stack"
						/>
					</Section>
					<Section
						:title="__('Reference lines')"
						:add_label="__('Add a reference line')"
						:adding="open?.item === 'ref:new'"
						@add="(el) => open_ref(null, el)"
					>
						<ItemRow
							v-for="r in o.refs"
							:key="r.id"
							icon="lucide-minus"
							:label="r.label || __('Line')"
							:value="
								hidden_ref(r)
									? __('not drawn at 100%')
									: inr(Number(r.value)) +
									  (r.axis === 'y2' ? __(' · right') : '')
							"
							:active="open?.item === 'ref:' + r.id"
							@open="(el) => open_ref(r, el)"
							@remove="o.refs.splice(o.refs.indexOf(r), 1)"
						/>
						<p v-if="!o.refs.length" class="text-sm text-ink-gray-5">
							{{ __("None: a target or a threshold") }}
						</p>
					</Section>
				</template>
				<Section v-else-if="o.type === 'pie'" :title="__('Slices')" add="none">
					<ItemRow
						icon="lucide-chart-pie"
						:label="__('Shape')"
						:value="o.half ? __('Half ring') : __('Ring')"
						:removable="false"
						:active="open?.item === 'hole'"
						@open="open_hole"
					/>
				</Section>
				<template v-else>
					<Section :title="__('Totals')" add="none">
						<ItemRow
							icon="lucide-sigma"
							:label="__('Total row')"
							:value="o.totals ? __('Shown') : __('Not shown')"
							:removable="false"
							:active="open?.item === 'totals'"
							@open="open_totals"
						/>
					</Section>
					<Section :title="__('Colour scale')" add="none">
						<ItemRow
							v-for="v in VALUES"
							:key="v.key"
							icon="lucide-palette"
							:label="v.label"
							:value="SCALE[o.scale[v.key]]"
							:removable="false"
							:active="open?.item === 'scale:' + v.key"
							@open="(el) => open_scale(v, el)"
						/>
					</Section>
				</template>
			</template>
		</template>
	</Frame>
</template>
