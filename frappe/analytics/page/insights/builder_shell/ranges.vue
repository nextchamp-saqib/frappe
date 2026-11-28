<script setup>
// The range editor: Group By a number in ranges. Each row is a range, from and to,
// both in; an empty end is open ("21 to" is more than 20). Every change is applied as it is typed.
import { ref, watch } from "vue";
import { Button, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import SideMenu from "./side_menu.vue";

const props = defineProps({
	anchor: { type: Object, default: null },
	// [[from, to], ...]
	ranges: { type: Array, default: () => [] },
	// the field's label: "Count"
	label: { type: String, default: "" },
});
const emit = defineEmits(["update", "close"]);

const rows = ref(props.ranges.map(([from, to]) => [from ?? "", to ?? ""]));
if (!rows.value.length) rows.value = [["", ""]];
watch(
	rows,
	(r) =>
		emit(
			"update",
			r.map(([from, to]) => [from, to])
		),
	{ deep: true }
);

function add() {
	const last = rows.value[rows.value.length - 1];
	const next = last?.[1] !== "" && last?.[1] !== undefined ? Number(last[1]) + 1 : "";
	rows.value = [...rows.value, [Number.isNaN(next) ? "" : next, ""]];
}
function remove(k) {
	rows.value = rows.value.filter((_, i) => i !== k);
}
</script>

<template>
	<SideMenu :anchor="anchor" :width="280" @close="emit('close')">
		<div class="flex min-h-0 flex-col gap-2 overflow-y-auto p-2" data-ranges>
			<span class="text-sm font-medium text-ink-gray-7">{{ __("Ranges") }}</span>
			<div
				v-for="(r, k) in rows"
				:key="k"
				class="group/range flex items-center gap-2"
				:data-range="k"
			>
				<TextInput
					v-model="r[0]"
					type="number"
					size="sm"
					class="min-w-0 flex-1"
					:aria-label="__('From')"
				/>
				<span class="text-sm text-ink-gray-5">{{ __("to") }}</span>
				<TextInput
					v-model="r[1]"
					type="number"
					size="sm"
					class="min-w-0 flex-1"
					:aria-label="__('To')"
				/>
				<Button
					variant="ghost"
					size="sm"
					icon="lucide-x"
					class="invisible group-hover/range:visible"
					:aria-label="__('Remove')"
					:tooltip="__('Remove')"
					@click="remove(k)"
				/>
			</div>
			<p class="text-p-sm text-ink-gray-5">
				{{ __("Each row of the result goes in the range its {0} falls in.", [label]) }}
			</p>
			<Button
				variant="ghost"
				icon-left="lucide-plus"
				:label="__('Add range')"
				class="self-start"
				data-ranges-add
				@click="add"
			/>
		</div>
	</SideMenu>
</template>
