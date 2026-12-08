<script setup>
// One step's sections in the panel. The first step: Source, Columns (a list's columns, or the new
// columns of a grouped result), Filters, Group By, Values, Order, and Show while it groups. A later step (grammar S5, choice 7 pick A) is told from the
// first by a line that names it and what it works on ("Then, of the result by Customer, Month"),
// with a × that removes it, always shown (N1); its sections are headed as the first's. Each
// section reads its own step: this provides the explore state as that step sees it.
import { computed, inject, nextTick, onMounted, provide, ref, watch } from "vue";
import { Button, Dialog } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import ColumnsSection from "./columns_section.vue";
import FiltersSection from "./filters_section.vue";
import GroupBySection from "./group_by_section.vue";
import OrderSection from "./order_section.vue";
import SourceSection from "./source_section.vue";
import ValuesSection from "./values_section.vue";
import { INTERVALS, after_close, is_empty_step, steps_after_gone } from "./state.js";
import { hold_focus } from "../builder_shell/focus_back.js";
import ListState from "../builder_shell/list_state.vue";
import { hidden_step } from "./value_conditions.js";

const props = defineProps({
	index: { type: Number, required: true },
	// "filters" | "group": open that section's + once drawn (the step was just made for it)
	opening: { type: String, default: null },
});
const emit = defineEmits(["opened"]);

const ex = inject("explore");
// Save as Dataset on a step (R3): the result before this step, as a second chart would read it
const save_dataset = inject("save_dataset", null);
const view = ex.view(props.index);
provide("explore", view);
const step = computed(() => view.step.value);
const source_name = computed(() =>
	step.value?.source.type === "DocType" || step.value?.source.type === "Dataset"
		? __(step.value.source.label || step.value.source.name)
		: __("the result before")
);
// a step that only keeps the groups of the step before by conditions on its values is drawn on
// those values ("> 1,00,000"), not as a step of its own (choice 41 B)
const before_view = props.index > 0 ? ex.view(props.index - 1) : null;
const hidden = computed(() =>
	before_view ? hidden_step(ex.steps.value, props.index, before_view.value_keys.value) : false
);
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
// the first step's Columns, after Source (grammar S7): a list's columns, or the new columns of a
// grouped result; a new column is made on a DocType's or a Dataset's rows, and on a later step's
const has_columns = computed(() =>
	props.index === 0
		? ["DocType", "Dataset"].includes(step.value?.source.type)
		: Boolean(step.value?.group.length || step.value?.calculated.length)
);
const before = computed(() => {
	if (props.index < 1) return "";
	const prev = ex.steps.value[props.index - 1];
	if (!prev?.group.length) return "";
	// a date grouped by month is named by its grain, as the result's column is
	const name = (g) => {
		const grain = g.interval && INTERVALS.find((i) => i.value === g.interval);
		return grain ? __(grain.label) : ex.group_label(props.index - 1, g.field);
	};
	return __("by {0}", [prev.group.map(name).join(", ")]);
});
// what the step works on; what it does is said by its own sections below
const line = computed(() => __("Then, of the result {0}", [before.value || __("before")]));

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
// a step made by the foot's row and closed before anything was picked (Escape, a click outside)
function closed(kind) {
	const out = after_close(ex.steps.value, props.index, kind);
	if (out.length < ex.steps.value.length) ex.remove_step(props.index);
}

// removing a step the steps after it read asks first, naming what they lose (A4, critic 6 #9)
const asking = ref(null); // the words of what goes
function remove() {
	const gone = steps_after_gone(ex.steps.value, props.index, { label_of: ex.label_of, __ });
	if (gone.length) return (asking.value = __("Remove this step and {0}?", [gone.join(", ")]));
	remove_now();
}
function confirm_remove() {
	asking.value = null;
	remove_now();
}
// the step goes with its ×: the focus goes to the step before's Values +, the way to a step after
// it, not to the page (critic 6 #9)
function remove_now() {
	const panel = root.value?.parentElement;
	const before = props.index - 1;
	ex.remove_step(props.index);
	hold_focus(() =>
		panel?.querySelector(`[data-step="${before}"] [data-section-values] [data-add]`)
	);
}

const root = ref(null);
async function open_section(kind) {
	await nextTick();
	const name = kind === "group" ? "[data-section-group]" : "[data-section-filters]";
	const add = root.value?.querySelector(`${name} [data-add]`);
	// the picker that made this step closes first, and the + is in view, so the new picker opens
	// under it, not where the panel was (P2)
	add?.scrollIntoView({ block: "center" });
	await new Promise((done) => setTimeout(done, 150));
	add?.click();
	emit("opened");
}
onMounted(() => props.opening && open_section(props.opening));
watch(
	() => props.opening,
	(kind) => kind && open_section(kind)
);
</script>

<template>
	<div v-if="!hidden" ref="root" :data-step="index">
		<div
			v-if="index > 0"
			class="flex min-h-7 items-center gap-1 border-t border-outline-gray-2 pt-3"
			data-step-line
		>
			<span
				class="lucide-corner-down-right size-4 shrink-0 text-ink-gray-5"
				aria-hidden="true"
			/>
			<h3 class="min-w-0 flex-1 text-sm font-semibold text-ink-gray-8">{{ line }}</h3>
			<Button
				v-if="save_dataset"
				variant="ghost"
				size="sm"
				icon="lucide-database"
				:aria-label="__('Save the result before as a Dataset')"
				:tooltip="__('Save the result before as a Dataset')"
				data-step-save-dataset
				@click="save_dataset(index - 1)"
			/>
			<Button
				variant="ghost"
				size="sm"
				icon="lucide-x"
				:aria-label="
					index < ex.steps.value.length - 1
						? __('Remove this step and the steps after it')
						: __('Remove this step')
				"
				:tooltip="
					index < ex.steps.value.length - 1
						? __('Remove this step and the steps after it')
						: __('Remove this step')
				"
				data-step-remove
				@click="remove"
			/>
		</div>
		<Dialog
			size="md"
			:open="Boolean(asking)"
			:title="__('Remove a step in use')"
			@update:open="(v) => v || (asking = null)"
		>
			<p class="text-p-base text-ink-gray-7" data-ask-remove>{{ asking }}</p>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button variant="outline" :label="__('Cancel')" @click="asking = null" />
					<Button
						variant="solid"
						theme="red"
						:label="__('Remove')"
						data-confirm-remove
						@click="confirm_remove"
					/>
				</div>
			</template>
		</Dialog>
		<SourceSection v-if="index === 0" />
		<!-- while the source's fields are not known the panel says so, with the result's own Retry,
		     not sections of no fields (critic 7 #18) -->
		<ListState
			v-if="step && view.fields_state.value"
			class="!px-0"
			:loading="view.fields_state.value === 'loading'"
			:error="
				view.fields_state.value === 'failed'
					? __('Could not load the fields of {0}. The site did not answer.', [
							source_name,
					  ])
					: ''
			"
			:retry="() => ex.refresh()"
			data-fields-state
		/>
		<template v-else-if="step">
			<ColumnsSection v-if="has_columns" />
			<FiltersSection
				v-if="has_filters"
				joins
				compare
				:values_before="index > 0"
				@closed="closed('filters')"
			/>
			<template v-if="has_group">
				<GroupBySection @closed="closed('group')" />
				<ValuesSection />
				<OrderSection />
			</template>
		</template>
	</div>
</template>
