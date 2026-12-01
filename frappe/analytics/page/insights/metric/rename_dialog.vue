<script setup>
// Rename a Metric: its name is its title. The server moves every formula and chart that names it
// (Metric.after_rename), so what uses it keeps working.
import { ref, watch } from "vue";
import { call, Dialog, ErrorMessage, FormControl } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	name: { type: String, default: "" },
});
const emit = defineEmits(["update:open", "renamed"]);

const new_name = ref("");
const error = ref("");
const saving = ref(false);
watch(
	() => props.open,
	(open) => {
		if (!open) return;
		new_name.value = props.name;
		error.value = "";
	},
	{ immediate: true }
);

async function rename() {
	const name = new_name.value.trim();
	if (!name || name === props.name || saving.value) return;
	saving.value = true;
	error.value = "";
	try {
		const done = await call("frappe.model.rename_doc.update_document_title", {
			doctype: "Metric",
			docname: props.name,
			name,
			title: name,
		});
		emit("renamed", done || name);
		emit("update:open", false);
	} catch (e) {
		error.value = error_text(e, __) || __("Could not rename the metric");
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<Dialog
		:open="open"
		size="md"
		:title="__('Rename Metric')"
		:actions="[
			{ label: __('Cancel'), variant: 'outline', onClick: ({ close }) => close() },
			{
				label: __('Rename'),
				variant: 'solid',
				loading: saving,
				disabled: !new_name.trim() || new_name.trim() === name,
				onClick: rename,
			},
		]"
		data-metric="rename"
		@update:open="(v) => emit('update:open', v)"
	>
		<div class="flex flex-col gap-3">
			<FormControl
				v-model="new_name"
				:label="__('Metric Name')"
				data-metric="new-name"
				@keydown.enter="rename"
			/>
			<p class="text-p-sm text-ink-gray-5">
				{{ __("Formulas and charts that use this metric change with it.") }}
			</p>
			<ErrorMessage v-if="error" :message="error" />
		</div>
	</Dialog>
</template>
