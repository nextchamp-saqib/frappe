<script setup>
// An editor step of the Chart tab (grammar P8): a text (a title, an axis's title), a number (where
// the axis starts, the slices before Others), a series' mark, axis and colour, or a reference
// line's label and value. Its parts are small labelled controls; the foot says why it cannot be
// applied yet, beside Apply. `done` gets the value: a text, a number or null, {type, axis, color},
// {label, value}.
import { computed, ref } from "vue";
import { TabButtons, TextInput, Textarea } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "./editor_step.vue";
import { series_color } from "../chart/chart_config.js";
import { read_number, series_colors } from "./chart_options.js";

const props = defineProps({
	// text | long_text | number | series | line
	kind: { type: String, required: true },
	title: { type: String, default: "" },
	value: { default: null },
	placeholder: { type: String, default: "" },
	// a number's least, and the words for no number ("Follows the data")
	least: { type: Number, default: null },
	most: { type: Number, default: null },
	// series: the marks it may take, and why it may not take the right axis ("" when it may)
	marks: { type: Array, default: () => ["bar", "line", "area"] },
	axis_why_not: { type: String, default: "" },
	// series: a chart of one axis (a Row) offers no axis to read against
	axes: { type: Boolean, default: true },
	// series: what a pick of the axis does beside it ("" for the general words)
	axis_note: { type: String, default: "" },
	// series: whether it takes a colour of its own (a split's series take the palette's), the
	// colour its place gives it (null under a named palette), and the other series' [{label, color}]
	colors: { type: Boolean, default: true },
	place_color: { type: String, default: null },
	others: { type: Array, default: () => [] },
	// a line: why it is not drawn as set ("" when it is)
	line_note: { type: String, default: "" },
	apply_label: { type: String, default: "" },
	done: { type: Function, required: true },
});

const text = ref(
	props.kind === "number"
		? props.value ?? ""
		: props.kind === "line"
		? props.value?.label || ""
		: props.value || ""
);
const at = ref(props.kind === "line" ? props.value?.value ?? "" : "");
const mark = ref(props.value?.type || props.marks[0]);
const axis = ref(props.value?.axis || "y");
// null: the palette's colour by the value's place
const color = ref(props.value?.color || null);
const color_options = computed(() => [
	{ value: null, label: __("By its place") },
	...series_colors(__),
]);
// a radio group: the arrows move the pick, as a radio group's do; up and down move between a hue
// and its light partner below it (the grid: By its place, five hues, then the five light ones)
function color_keys(e, k) {
	const n = color_options.value.length;
	const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
	const down = { ArrowDown: 5, ArrowUp: -5 }[e.key];
	if (!step && !down) return;
	e.preventDefault();
	let next = step ? (k + step + n) % n : k + down;
	if (down && (k === 0 || next < 1 || next >= n)) next = k;
	color.value = color_options.value[next].value;
	e.currentTarget.parentElement.querySelector(`[data-color-k="${next}"]`)?.focus();
}
// a colour another series has too: two series one colour read as one
const shared_with = computed(() => {
	const css = color.value ? series_color(color.value) : props.place_color;
	return css ? props.others.filter((o) => o.color === css).map((o) => o.label) : [];
});
const color_label = computed(
	() => color_options.value.find((c) => c.value === color.value)?.label || ""
);
const MARK = { bar: __("Bar"), line: __("Line"), area: __("Area") };
const mark_options = computed(() => props.marks.map((m) => ({ label: MARK[m], value: m })));
const axis_options = computed(() => [
	{ label: __("Left"), value: "y" },
	{ label: __("Right"), value: "y2", disabled: !!props.axis_why_not },
]);

const why_not = computed(() => {
	if (props.kind === "number" && String(text.value).trim() !== "") {
		const n = read_number(text.value);
		if (n === null) return __("Type a number, or leave it empty");
		if (props.least !== null && n < props.least) return __("At least {0}", [props.least]);
		if (props.most !== null && n > props.most) return __("At most {0}", [props.most]);
	}
	// as long as the saved options take (spec.py's reader)
	const longest = props.kind === "long_text" ? 1000 : 140;
	if (
		["text", "long_text", "line"].includes(props.kind) &&
		String(text.value).trim().length > longest
	)
		return __("At most {0} characters", [longest]);
	if (props.kind === "line" && read_number(at.value) === null)
		return String(at.value).trim()
			? __("Type a number for where it sits")
			: __("Type where it sits");
	return "";
});

function apply() {
	if (why_not.value) return;
	if (props.kind === "number")
		return props.done(String(text.value).trim() === "" ? null : read_number(text.value));
	if (props.kind === "series")
		return props.done({
			type: mark.value,
			axis: axis.value,
			...(props.colors ? { color: color.value } : {}),
		});
	if (props.kind === "line")
		return props.done({ label: String(text.value).trim(), value: read_number(at.value) });
	props.done(String(text.value).trim());
}
</script>

<template>
	<EditorStep
		:why_not="why_not"
		:apply_label="apply_label || __('Apply')"
		:data-option-editor="kind"
		@apply="apply"
	>
		<p v-if="title" class="text-sm font-medium text-ink-gray-8">{{ title }}</p>
		<TextInput
			v-if="kind === 'text'"
			v-model="text"
			size="sm"
			:placeholder="placeholder"
			data-step-focus
		/>
		<Textarea
			v-else-if="kind === 'long_text'"
			v-model="text"
			size="sm"
			:rows="3"
			:placeholder="placeholder"
			data-step-focus
		/>
		<TextInput
			v-else-if="kind === 'number'"
			v-model="text"
			size="sm"
			inputmode="decimal"
			:placeholder="placeholder"
			data-step-focus
		/>
		<template v-else-if="kind === 'series'">
			<div v-if="marks.length > 1" class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Drawn as") }}</span>
				<TabButtons v-model="mark" :options="mark_options" fluid data-step-focus />
			</div>
			<div v-if="axes" class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Read against") }}</span>
				<TabButtons v-model="axis" :options="axis_options" fluid />
				<p class="text-sm text-ink-gray-5">
					{{
						axis_why_not ||
						axis_note ||
						__(
							"A number of another unit (a count beside amounts) reads best on the right axis."
						)
					}}
				</p>
			</div>
			<div v-if="colors" class="flex flex-col gap-1.5" data-series-colors>
				<span class="flex justify-between text-xs text-ink-gray-5">
					{{ __("Colour") }}
					<span class="text-ink-gray-7">{{ color_label }}</span>
				</span>
				<!-- each hue above its light partner, the palette's own by place first -->
				<div
					class="analytics-ramp grid grid-cols-[repeat(6,1.5rem)] gap-2"
					role="radiogroup"
					:aria-label="__('Colour')"
				>
					<template v-for="(c, k) in color_options" :key="c.value || 'auto'">
						<span v-if="k === 6" aria-hidden="true" />
						<button
							type="button"
							role="radio"
							:aria-checked="color === c.value"
							:tabindex="color === c.value ? 0 : -1"
							:aria-label="c.label"
							:title="c.label"
							:data-color-k="k"
							class="flex size-6 items-center justify-center rounded-full outline-none transition-shadow"
							:class="
								color === c.value
									? 'ring-2 ring-outline-gray-5 ring-offset-1 ring-offset-surface-white focus-visible:ring-ink-gray-9'
									: 'hover:ring-2 hover:ring-outline-gray-3 focus-visible:ring-2 focus-visible:ring-outline-gray-5'
							"
							@click="color = c.value"
							@keydown="color_keys($event, k)"
						>
							<span
								v-if="c.value"
								class="size-5 rounded-full"
								:style="{ background: series_color(c.value) }"
								aria-hidden="true"
							/>
							<!-- by its place: the colour that gives now, or the palette's mark under a named one -->
							<span
								v-else-if="place_color"
								class="flex size-5 items-center justify-center rounded-full text-white"
								:style="{ background: place_color }"
								aria-hidden="true"
							>
								<span class="lucide-palette size-3" />
							</span>
							<span
								v-else
								class="flex size-5 items-center justify-center rounded-full border border-dashed border-outline-gray-3 text-ink-gray-5"
								aria-hidden="true"
							>
								<span class="lucide-palette size-3" />
							</span>
						</button>
					</template>
				</div>
				<p v-if="shared_with.length" class="text-sm text-ink-gray-5" data-colour-shared>
					{{
						shared_with.length === 1
							? __("{0} has this colour too", [shared_with[0]])
							: __("{0} have this colour too", [shared_with.join(", ")])
					}}
				</p>
			</div>
		</template>
		<template v-else-if="kind === 'line'">
			<label class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("At") }}</span>
				<TextInput
					v-model="at"
					size="sm"
					inputmode="decimal"
					:placeholder="__('A number on the value axis')"
					data-step-focus
				/>
			</label>
			<label class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Label") }}</span>
				<TextInput v-model="text" size="sm" :placeholder="__('Target')" />
			</label>
			<p v-if="line_note" class="text-sm text-ink-gray-5" data-line-note>{{ line_note }}</p>
		</template>
	</EditorStep>
</template>
