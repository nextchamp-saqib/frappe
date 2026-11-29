<script setup>
// A number of an earlier result grouped in ranges, as an editor step (grammar P8): one row a
// range, from and to (an empty end is open), and the name its group takes. Apply gives the list
// as state.js `ranges_column` takes it: [[from, to, label?], …].
import { computed, ref } from "vue";
import { Button, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "./editor_step.vue";
import { parse_number } from "./item_summary.js";

const props = defineProps({
	ranges: { type: Array, default: () => [] },
	done: { type: Function, required: true },
});

const rows = ref(
	(props.ranges.length
		? props.ranges
		: [
				[1, 5],
				[6, 20],
				[21, ""],
		  ]
	).map(([from, to, label]) => ({
		from: from ?? "",
		to: to ?? "",
		label: label || "",
	}))
);
const read = (v) => (String(v).trim() === "" ? "" : parse_number(v));
const why_not = computed(() => {
	if (!rows.value.length) return __("Add a range");
	for (const [k, r] of rows.value.entries()) {
		const from = read(r.from);
		const to = read(r.to);
		if (from === null || to === null) return __("Range {0}: type a number", [k + 1]);
		if (from === "" && to === "") return __("Range {0}: give it an end", [k + 1]);
		if (from !== "" && to !== "" && from > to)
			return __("Range {0}: the first number is larger", [k + 1]);
	}
	return "";
});
function apply() {
	if (why_not.value) return;
	props.done(
		rows.value.map((r) => {
			const out = [read(r.from), read(r.to)];
			if (r.label.trim()) out.push(r.label.trim());
			return out;
		})
	);
}
</script>

<template>
	<EditorStep :why_not="why_not" :apply_label="__('Apply')" @apply="apply">
		<div
			class="grid grid-cols-[1fr_1fr_1.4fr_1.75rem] items-center gap-1.5 text-xs text-ink-gray-5"
		>
			<span>{{ __("From") }}</span>
			<span>{{ __("To") }}</span>
			<span>{{ __("Named") }}</span>
			<span />
			<template v-for="(r, k) in rows" :key="k">
				<TextInput
					v-model="r.from"
					size="sm"
					inputmode="decimal"
					:aria-label="__('Range {0} from', [k + 1])"
					:data-step-focus="k === 0 ? '' : undefined"
				/>
				<TextInput
					v-model="r.to"
					size="sm"
					inputmode="decimal"
					:placeholder="__('and up')"
					:aria-label="__('Range {0} to', [k + 1])"
				/>
				<TextInput
					v-model="r.label"
					size="sm"
					:placeholder="__('Its ends')"
					:aria-label="__('Range {0} name', [k + 1])"
				/>
				<Button
					variant="ghost"
					size="sm"
					icon="lucide-x"
					:aria-label="__('Remove range {0}', [k + 1])"
					:tooltip="__('Remove this range')"
					@click="rows.splice(k, 1)"
				/>
			</template>
		</div>
		<Button
			class="self-start"
			size="sm"
			icon-left="lucide-plus"
			:label="__('Add a range')"
			@click="rows.push({ from: '', to: '', label: '' })"
		/>
	</EditorStep>
</template>
