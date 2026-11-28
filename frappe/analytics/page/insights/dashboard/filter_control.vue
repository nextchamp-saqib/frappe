<script setup>
// A dashboard filter on the bar: "Company  Kaveri Traders". A reader's
// click lists the values; in Edit it opens under the control with Value, Applies to (the cards it
// reaches; none ticked off means every chart whose source has the field) and Remove.
import { computed, ref } from "vue";
import { Button, Checkbox, Popover, Tooltip } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import FilterValues from "./filter_values.vue";

const props = defineProps({
	filter: { type: Object, required: true },
	value: { type: String, default: null },
	editing: { type: Boolean, default: false },
	// the dashboard's chart cards: [{chart, title}]
	cards: { type: Array, default: () => [] },
});
const emit = defineEmits(["value", "applies_to", "remove"]);

const open = ref(false);
const choosing = ref(false);

const applies = computed(() => {
	const named = props.filter.applies_to;
	return new Set(Array.isArray(named) ? named : props.cards.map((c) => c.chart));
});
function toggle(chart, on) {
	const next = new Set(applies.value);
	if (on) next.add(chart);
	else next.delete(chart);
	// every card ticked is the same as no list: a card added later is reached too
	const all = props.cards.every((c) => next.has(c.chart));
	emit("applies_to", all ? null : props.cards.map((c) => c.chart).filter((c) => next.has(c)));
}

function pick(value) {
	emit("value", value);
	choosing.value = false;
	if (!props.editing) open.value = false;
}
function set_open(v) {
	open.value = v;
	choosing.value = v && !props.editing;
}
</script>

<template>
	<Popover :open="open" side="bottom" align="start" @update:open="set_open">
		<template #trigger>
			<Button variant="subtle" icon-left="lucide-filter" :data-filter="filter.fieldname">
				<span class="text-ink-gray-5">{{ __(filter.label) }}</span>
				<span v-if="value" class="ml-1.5 text-ink-gray-8">{{ value }}</span>
			</Button>
		</template>
		<div class="flex max-h-[360px] w-72 flex-col gap-2 p-3" data-filter-menu>
			<template v-if="choosing">
				<FilterValues :filter="filter" :value="value" @pick="pick" />
			</template>
			<template v-else>
				<div class="flex flex-col gap-1">
					<span class="text-xs text-ink-gray-5">{{ __("Value") }}</span>
					<Button
						class="w-full justify-between"
						icon-right="lucide-chevron-down"
						:label="value || __('Any {0}', [__(filter.label)])"
						data-filter-value
						@click="choosing = true"
					/>
				</div>
				<div v-if="cards.length" class="flex min-h-0 flex-col gap-1">
					<div class="flex items-center gap-1 text-xs text-ink-gray-5">
						{{ __("Applies to") }}
						<Tooltip
							:text="
								__('A card whose source has no {0} field is not filtered.', [
									__(filter.label),
								])
							"
						>
							<span class="lucide-info size-3" />
						</Tooltip>
					</div>
					<div
						class="flex min-h-0 flex-col gap-1.5 overflow-y-auto py-1"
						data-applies-to
					>
						<Checkbox
							v-for="c in cards"
							:key="c.chart"
							:label="c.title"
							:model-value="applies.has(c.chart)"
							@update:model-value="(on) => toggle(c.chart, on)"
						/>
					</div>
				</div>
				<div class="flex justify-end">
					<Button
						variant="ghost"
						icon-left="lucide-trash-2"
						:label="__('Remove')"
						data-filter-remove
						@click="emit('remove')"
					/>
				</div>
			</template>
		</div>
	</Popover>
</template>
