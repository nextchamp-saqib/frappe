<script setup>
// A section of the panel: its heading, and the control that adds to it. `add` places that
// control: "head" puts a + at the right of the heading (it adds to the section it heads);
// "foot" puts a full-width "Add …" under the last item (it adds after it). Sections never fold.
import { computed, getCurrentInstance } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	title: { type: String, required: true },
	add: { type: String, default: "head" }, // head | foot | none
	add_label: { type: String, default: "" },
	adding: { type: Boolean, default: false },
	// a second line under the heading, for a step: what it works on
	note: { type: String, default: "" },
	divider: { type: Boolean, default: true },
});
const emit = defineEmits(["add"]);

// what the + adds, said once per section kind, so the same section reads the same everywhere
const DEFAULT_ADD = {
	Filters: __("Add a filter"),
	"Group By": __("Add a grouping"),
	Values: __("Add a value"),
};
const label = computed(() => props.add_label || DEFAULT_ADD[props.title] || __("Add"));
// a mockup that does not draw adding to this section gets a + that says so, not a dead one (N3)
const can_add = !!getCurrentInstance()?.vnode.props?.onAdd;
const tip = computed(() =>
	can_add ? label.value : __("{0}: not part of this mockup", [label.value])
);
</script>

<template>
	<section
		class="flex flex-col gap-2 py-3"
		:class="divider ? 'border-b border-outline-gray-1 last:border-b-0' : ''"
	>
		<div class="flex h-6 items-center gap-1">
			<h3 class="truncate text-sm font-semibold text-ink-gray-8">{{ title }}</h3>
			<span class="flex-1" />
			<slot name="actions" />
			<Button
				v-if="add === 'head'"
				variant="ghost"
				size="sm"
				icon="lucide-plus"
				:class="adding ? '!bg-surface-gray-3' : ''"
				:aria-label="tip"
				:tooltip="tip"
				:disabled="!can_add"
				data-add
				@click="emit('add', $event.currentTarget)"
			/>
		</div>
		<p v-if="note" class="-mt-1 text-sm text-ink-gray-5">{{ note }}</p>
		<div v-if="$slots.default" class="flex flex-col gap-1.5">
			<slot />
		</div>
		<button
			v-if="add === 'foot'"
			type="button"
			class="flex h-7 items-center gap-1.5 rounded-4 px-2 text-base text-ink-gray-5 outline-none hover:bg-surface-gray-2 hover:text-ink-gray-8 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
			:class="adding ? 'bg-surface-gray-2 text-ink-gray-8' : ''"
			data-add-row
			@click="emit('add', $event.currentTarget)"
		>
			<span class="lucide-plus size-4" />
			{{ label }}
		</button>
	</section>
</template>
