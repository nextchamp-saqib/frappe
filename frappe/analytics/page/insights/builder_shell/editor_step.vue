<script setup>
// An editor step of the step picker (grammar P8): a step that takes several parts (a new
// column, a formula, a series' mark and axis). Its parts are small labelled controls (the
// default slot); a grey line shows what it gives on a few rows; the foot says, in words, why it
// cannot be applied yet, beside one solid button. A field it needs is picked as a step of its
// own in the same popover (step_picker's `pick_field`), never a second surface.
import { onMounted, ref } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	// what it gives on a few rows: ["12 days", "3 days", …]
	preview: { type: Array, default: () => [] },
	preview_label: { type: String, default: "" },
	// why a row of the preview has no value, when one has none: said, not left as "not set"
	preview_note: { type: String, default: "" },
	// why it cannot be applied yet; empty when it can
	why_not: { type: String, default: "" },
	// why the last try failed (the site did not answer): said, while Apply and Save stay to try
	// again (ticket 220, E2)
	failed: { type: String, default: "" },
	apply_label: { type: String, default: "" },
	// a second action beside Apply, in its foot: a new column's "Save on Workspaces"
	secondary_label: { type: String, default: "" },
	secondary_busy: { type: Boolean, default: false },
});
const emit = defineEmits(["apply", "secondary"]);

// opened under what opened it near the screen's foot, its parts scroll and its foot stays in view
const body = ref(null);
const max_height = ref(null);
onMounted(() => {
	const el = body.value;
	const popover = el?.closest("[data-picker-popover]");
	if (!popover || popover.dataset.side === "top") return;
	const room = window.innerHeight - el.getBoundingClientRect().top - 96;
	max_height.value = `${Math.max(160, room)}px`;
});

// Enter in a typed part applies; on a button it opens what the button opens. The applied Enter
// is spent: applying returns the focus to what opened the step, which Enter would click again.
function enter(e) {
	if (!e.target.matches?.("input") || props.why_not) return;
	e.preventDefault();
	emit("apply");
}
</script>

<template>
	<div
		class="flex min-h-0 min-w-0 flex-1 flex-col"
		data-editor-step
		@keydown.enter.exact="enter"
	>
		<div
			ref="body"
			class="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-3"
			:style="{ maxHeight: max_height }"
		>
			<slot />
		</div>
		<div
			v-if="preview.length"
			class="border-t border-outline-gray-1 px-3 py-2 text-sm text-ink-gray-5"
			data-editor-preview
		>
			<span v-if="preview_label">{{ preview_label }}: </span>
			<span class="tabular-nums">{{ preview.join(" · ") }}</span>
			<p v-if="preview_note" class="mt-1 text-p-sm" data-editor-preview-note>
				{{ preview_note }}
			</p>
		</div>
		<div class="flex items-center gap-2 border-t border-outline-gray-1 p-1.5" data-step-foot>
			<span
				class="line-clamp-3 min-w-0 flex-1 px-1 text-sm text-ink-gray-5"
				aria-live="polite"
				:class="{ 'text-ink-red-4': !why_not && failed }"
				:title="why_not || failed"
				>{{ why_not || failed }}</span
			>
			<Button
				v-if="secondary_label"
				size="sm"
				variant="subtle"
				:label="secondary_label"
				:loading="secondary_busy"
				data-step-secondary
				@click="emit('secondary')"
			/>
			<Button
				size="sm"
				variant="solid"
				:label="apply_label || __('Apply')"
				:disabled="!!why_not"
				@click="emit('apply')"
			/>
		</div>
	</div>
</template>
