<script setup>
// Rename a Metric or a Dataset: its name is its title. The server moves every formula, metric and
// chart that names it (Metric.after_rename, Dataset.after_rename), so what uses it keeps working.
import { ref, watch } from "vue";
import { call, Dialog, ErrorMessage, FormControl } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	name: { type: String, default: "" },
	doctype: { type: String, default: "Metric" },
});
const WORDS = {
	Metric: {
		title: __("Rename Metric"),
		field: __("Metric Name"),
		note: __("Formulas and charts that use this metric change with it."),
		failed: __("Could not rename the metric"),
	},
	Dataset: {
		title: __("Rename Dataset"),
		field: __("Dataset Name"),
		note: __("Metrics and charts that read this Dataset change with it."),
		failed: __("Could not rename the dataset"),
	},
	"Data Source": {
		title: __("Rename Data Source"),
		field: __("Title"),
		note: __("Datasets that read it change with it."),
		failed: __("Could not rename the Data Source"),
	},
};
const words = WORDS[props.doctype];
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
			doctype: props.doctype,
			docname: props.name,
			name,
			title: name,
		});
		emit("renamed", done || name);
		emit("update:open", false);
	} catch (e) {
		error.value = error_text(e, __) || words.failed;
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<Dialog
		:open="open"
		size="md"
		:title="words.title"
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
				:label="words.field"
				autofocus
				data-metric="new-name"
				@keydown.enter="rename"
			/>
			<p class="text-p-sm text-ink-gray-5">
				{{ words.note }}
			</p>
			<ErrorMessage v-if="error" :message="error" />
		</div>
	</Dialog>
</template>
