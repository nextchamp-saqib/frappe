<script setup>
// A section of the panel (grammar S1 to S3): a heading that never folds, the + that adds to it
// at the heading's right, its items, and one grey line where the items would be when it has
// none. The + emits `add` with the heading row, which a picker opens under (on the items' left
// edge, as wide as the items), and the + itself, which takes the focus back.
// `readonly`: no +, and `readonly_note` says once why (I4).
import { computed } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	title: { type: String, required: true },
	// what the + adds, said in its tooltip ("Add a filter")
	add_label: { type: String, default: "" },
	// the picker it opened is showing
	adding: { type: Boolean, default: false },
	// no + at all (a section of one fixed item, say the source)
	can_add: { type: Boolean, default: true },
	// the + is there but cannot add now: the reason, in its tooltip and under the heading (N3)
	add_disabled: { type: String, default: "" },
	// the line said when there are no items: "All invoices"
	empty: { type: String, default: "" },
	count: { type: Number, default: 0 },
	readonly: { type: Boolean, default: false },
	readonly_note: { type: String, default: "" },
	divider: { type: Boolean, default: true },
});
const emit = defineEmits(["add"]);

const DEFAULT_ADD = {
	Filters: __("Add a filter"),
	"Group By": __("Add a grouping"),
	Values: __("Add a value"),
	Columns: __("Add a column"),
};
const label = computed(
	() => props.add_label || DEFAULT_ADD[props.title] || __("Add to {0}", [props.title])
);
const id = `sec${Math.random().toString(36).slice(2, 8)}`;

function add(e) {
	const btn = e.currentTarget;
	emit("add", { anchor: btn.closest("[data-section-head]"), opener: btn });
}
</script>

<template>
	<section
		class="flex flex-col gap-2 py-3"
		:class="divider ? 'border-b border-outline-gray-1 last:border-b-0' : ''"
		:aria-labelledby="id"
		:data-section="title"
	>
		<div class="flex h-6 items-center gap-1" data-section-head>
			<h3 :id="id" class="min-w-0 truncate text-sm font-semibold text-ink-gray-8">
				{{ title }}
			</h3>
			<span class="flex-1" />
			<slot name="actions" />
			<Button
				v-if="can_add && !readonly"
				variant="ghost"
				size="sm"
				icon="lucide-plus"
				:class="adding ? '!bg-surface-gray-3' : ''"
				:aria-label="add_disabled ? `${label}: ${add_disabled}` : label"
				:aria-expanded="adding"
				aria-haspopup="dialog"
				:tooltip="add_disabled || label"
				:disabled="!!add_disabled"
				data-add
				@click="add"
			/>
		</div>
		<p v-if="add_disabled" class="-mt-1 text-sm text-ink-gray-5">{{ add_disabled }}</p>
		<p
			v-if="readonly && readonly_note"
			class="-mt-1 text-sm text-ink-gray-5"
			data-readonly-note
		>
			{{ readonly_note }}
		</p>
		<div v-if="count" class="flex flex-col gap-1.5">
			<slot />
		</div>
		<!-- an empty section is one muted line, whole on hover (quiet screens, rule 6) -->
		<p
			v-else-if="empty"
			class="flex h-7 min-w-0 items-center text-sm text-ink-gray-4"
			:title="empty"
			data-section-empty
		>
			<span class="truncate">{{ empty }}</span>
		</p>
	</section>
</template>
