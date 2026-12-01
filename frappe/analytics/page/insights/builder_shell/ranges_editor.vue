<script setup>
// A number of an earlier result grouped in ranges, as an editor step (grammar P8): one row a
// range, from and to (an empty end is open), and under them the name its group takes. Apply gives
// the list as state.js `ranges_column` takes it: [[from, to, label?], …]. A Check's Yes and No are
// two names only (critic 5 C-5). Numbers are written as the site writes them, and a name left
// empty shows the range's ends as its placeholder, never as the person's words (N5, critic 5 C-19).
// New ranges are proposed from the field's own lowest and highest values (critic 6 #20), and a
// number typed is written as the site writes it once the input is left.
import { computed, onMounted, ref } from "vue";
import { Button, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "./editor_step.vue";
import { parse_number } from "./item_summary.js";
import { proposed_ranges, ranges_overlap } from "../explore/ranges.js";

const props = defineProps({
	ranges: { type: Array, default: () => [] },
	// a Check's Yes and No, named: the two names, not ranges
	check: { type: Boolean, default: false },
	// a number as the site writes it: "5,00,000"
	num: { type: Function, default: (n) => Number(n).toLocaleString() },
	// the field's lowest and highest values, asked of the engine: () => Promise<{ lo, hi } | null>
	spread: { type: Function, default: null },
	done: { type: Function, required: true },
});

const read = (v) => (String(v ?? "").trim() === "" ? "" : parse_number(v));
const shown = (v) => (read(v) === "" || read(v) === null ? String(v ?? "") : props.num(read(v)));
// what a range is called when the person names it nothing: its ends, as the site writes them
function ends(from, to) {
	const a = read(from);
	const b = read(to);
	if (a === null || b === null) return "";
	if (a !== "" && b !== "") return `${props.num(a)}–${props.num(b)}`;
	if (a !== "") return __("{0} and more", [props.num(a)]);
	if (b !== "") return __("Up to {0}", [props.num(b)]);
	return "";
}
const as_rows = (ranges) =>
	ranges.map(([from, to, label]) => ({
		from: shown(from),
		to: shown(to),
		// a name the product wrote (its ends) is a placeholder again, not the person's
		label: label && label !== ends(from, to) ? label : "",
	}));
const blank = () => [0, 1, 2].map(() => ({ from: "", to: "", label: "" }));
const rows = ref(props.ranges.length ? as_rows(props.ranges) : blank());
// new ranges wait for the field's values, then are proposed from them, unless typed in first
const reading = ref(!props.ranges.length && !props.check && Boolean(props.spread));
const untouched = JSON.stringify(rows.value);
onMounted(async () => {
	if (!reading.value) return;
	const s = await Promise.resolve(props.spread()).catch(() => null);
	reading.value = false;
	const proposed = s && proposed_ranges(s.lo, s.hi);
	if (proposed && JSON.stringify(rows.value) === untouched) rows.value = as_rows(proposed);
});
// a number typed is written as the site writes it when the input is left: "500000" is "5,00,000"
const tidy = (r, end) => (r[end] = shown(r[end]));
// a Check: No and Yes, the two names
const names = ref(
	props.check
		? [0, 1].map((v) => {
				const r = props.ranges.find((x) => Number(x[0]) === v);
				const own = v ? __("Yes") : __("No");
				return r?.[2] && r[2] !== own ? r[2] : "";
		  })
		: []
);
const why_not = computed(() => {
	if (props.check) return "";
	if (reading.value) return __("Reading the values…");
	if (!rows.value.length) return __("Add a range");
	for (const [k, r] of rows.value.entries()) {
		const from = read(r.from);
		const to = read(r.to);
		if (from === null || to === null) return __("Range {0}: type a number", [k + 1]);
		if (from === "" && to === "") return __("Range {0}: give it an end", [k + 1]);
		if (from !== "" && to !== "" && from > to)
			return __("Range {0}: the first number is larger", [k + 1]);
	}
	// a value in two ranges is counted in the first only: the second's group would be short
	const both = ranges_overlap(rows.value.map((r) => [read(r.from), read(r.to)]));
	if (both) {
		const [i, j] = both.map((k) => rows.value[k]);
		const at = [read(i.from), read(j.from)].filter((v) => v !== "");
		const held = at.length ? Math.max(...at) : Math.min(read(i.to), read(j.to));
		return __("Ranges {0} and {1} both hold {2}: a value can be in one range only", [
			both[0] + 1,
			both[1] + 1,
			props.num(held),
		]);
	}
	return "";
});
function apply() {
	if (why_not.value) return;
	if (props.check)
		return props.done(
			[0, 1].map((v) => [v, v, names.value[v].trim() || (v ? __("Yes") : __("No"))])
		);
	props.done(
		rows.value.map((r) => [read(r.from), read(r.to), r.label.trim() || ends(r.from, r.to)])
	);
}
</script>

<template>
	<EditorStep :why_not="why_not" :apply_label="__('Apply')" @apply="apply">
		<div v-if="check" class="flex flex-col gap-2" data-check-names>
			<label v-for="v in [1, 0]" :key="v" class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{
					v ? __("Yes is called") : __("No is called")
				}}</span>
				<TextInput
					v-model="names[v]"
					size="sm"
					:placeholder="v ? __('Yes') : __('No')"
					:data-step-focus="v ? '' : undefined"
				/>
			</label>
		</div>
		<template v-else>
			<div
				class="grid grid-cols-[1fr_1fr_1.75rem] items-center gap-x-1.5 gap-y-1 text-xs text-ink-gray-5"
			>
				<span>{{ __("From") }}</span>
				<span>{{ __("To") }}</span>
				<span />
				<template v-for="(r, k) in rows" :key="k">
					<TextInput
						v-model="r.from"
						size="sm"
						inputmode="decimal"
						@blur="tidy(r, 'from')"
						:class="k ? 'mt-1.5' : ''"
						:aria-label="__('Range {0} from', [k + 1])"
						:data-step-focus="k === 0 ? '' : undefined"
					/>
					<TextInput
						v-model="r.to"
						size="sm"
						inputmode="decimal"
						@blur="tidy(r, 'to')"
						:class="k ? 'mt-1.5' : ''"
						:placeholder="__('and up')"
						:aria-label="__('Range {0} to', [k + 1])"
					/>
					<Button
						variant="ghost"
						size="sm"
						icon="lucide-x"
						:class="k ? 'mt-1.5' : ''"
						:aria-label="__('Remove range {0}', [k + 1])"
						:tooltip="__('Remove this range')"
						@click="rows.splice(k, 1)"
					/>
					<TextInput
						v-model="r.label"
						size="sm"
						class="col-span-2"
						:placeholder="ends(r.from, r.to) || __('Its name')"
						:aria-label="__('Range {0} name', [k + 1])"
					/>
					<span />
				</template>
			</div>
			<Button
				class="self-start"
				size="sm"
				icon-left="lucide-plus"
				:label="__('Add a range')"
				@click="rows.push({ from: '', to: '', label: '' })"
			/>
		</template>
	</EditorStep>
</template>
