<script setup>
// One step's sections in the panel. The first step: Source, Filters, Group By, Values. A later
// step (the panel foot's +), under a line: the sections it was given, Filters
// on the result's rows, and Group By again with its Values. Each section reads its own step: this
// provides the explore state as that step sees it (use_explore `view`).
import { computed, inject, nextTick, onMounted, provide, ref, watch } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import FiltersSection from "./filters_section.vue";
import GroupBySection from "./group_by_section.vue";
import SourceSection from "./source_section.vue";
import ValuesSection from "./values_section.vue";
import { is_empty_step } from "./state.js";

const props = defineProps({
	index: { type: Number, required: true },
	// "filters" | "group": open that section's + once drawn (the step was just made for it)
	opening: { type: String, default: null },
});
const emit = defineEmits(["opened"]);

const ex = inject("explore");
const view = ex.view(props.index);
provide("explore", view);
const step = computed(() => view.step.value);
const shows = (kind) => (step.value?.shows || []).includes(kind);
const has_filters = computed(
	() => props.index === 0 || shows("filters") || step.value?.filters.length
);
const has_group = computed(
	() =>
		props.index === 0 ||
		shows("group") ||
		step.value?.group.length ||
		step.value?.numbers.length
);

// the last step, emptied of what it held, goes (a step before it is removed with its ×)
let filled = false;
watch(
	() => step.value && is_empty_step(step.value),
	(empty) => {
		if (props.index === 0 || empty === undefined) return;
		if (!empty) filled = true;
		else if (filled && props.index === ex.steps.value.length - 1) ex.remove_step(props.index);
	},
	{ immediate: true }
);

// a step made by + and left empty when its picker closes (Escape, a click outside)
function closed() {
	if (props.index > 0 && props.index === ex.steps.value.length - 1 && is_empty_step(step.value))
		ex.remove_step(props.index);
}

const root = ref(null);
async function open_section(kind) {
	await nextTick();
	const name = kind === "group" ? "group_by" : "filters";
	root.value?.querySelector(`[data-section-add="${name}"]`)?.click();
	emit("opened");
}
onMounted(() => props.opening && open_section(props.opening));
watch(
	() => props.opening,
	(kind) => kind && open_section(kind)
);
</script>

<template>
	<div ref="root" :data-step="index">
		<div
			v-if="index > 0"
			class="group/step -mx-1 flex h-4 items-center gap-1 pt-2"
			data-step-line
		>
			<div class="flex-1 border-t border-outline-gray-2" />
			<Button
				variant="ghost"
				size="sm"
				icon="lucide-x"
				class="!size-5 opacity-0 focus:opacity-100 group-hover/step:opacity-100"
				:aria-label="__('Remove this step')"
				:tooltip="
					index < ex.steps.value.length - 1
						? __('Remove this step and the steps after it')
						: __('Remove this step')
				"
				data-step-remove
				@click="ex.remove_step(index)"
			/>
		</div>
		<SourceSection v-if="index === 0" />
		<template v-if="step">
			<FiltersSection v-if="has_filters" @closed="closed" />
			<template v-if="has_group">
				<GroupBySection @closed="closed" />
				<ValuesSection />
			</template>
		</template>
	</div>
</template>
