<script setup>
// Save as Metric: a value's ⋯ saves it as a Metric document under the name typed
// here. The host gives the document's fields; the server's validation and permission rules apply
// (a Metric is made by a System Manager). A new Dataset is saved by the same dialog.
import { nextTick, ref, watch } from "vue";
import { call, Dialog, ErrorMessage, FormControl } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	// the Metric's values but its name: {spec, description, certified}
	doc: { type: Object, default: null },
	name: { type: String, default: "" },
	doctype: { type: String, default: "Metric" },
	// (name) => the saved name: a save of the caller's own, in place of inserting `doc`
	insert: { type: Function, default: null },
});
// what is typed is the document's name field, under each DocType's words
const WORDS = {
	Metric: {
		field_name: "metric_name",
		title: __("Save as Metric"),
		field: __("Metric Name"),
		refused: __("You cannot create metrics"),
		failed: __("Could not save the Metric"),
	},
	Dataset: {
		field_name: "dataset_name",
		title: __("Save Dataset"),
		field: __("Dataset Name"),
		refused: __("You cannot create datasets"),
		failed: __("Could not save the Dataset"),
	},
	"Data Source": {
		field_name: "title",
		title: __("Save Data Source"),
		field: __("Title"),
		refused: __("You cannot create Data Sources"),
		failed: __("Could not save the Data Source"),
	},
};
const words = WORDS[props.doctype];
const emit = defineEmits(["update:open", "saved"]);

const metric_name = ref("");
const error = ref("");
const saving = ref(false);
const field = ref(null);
watch(
	() => props.open,
	(open) => {
		if (!open) return;
		metric_name.value = props.doc?.[words.field_name] || props.name;
		error.value = "";
		// the name is a suggestion: selected, so typing replaces it (N5); the dialog gives the
		// focus to its first control once it opens
		nextTick(() =>
			setTimeout(() => {
				const input = field.value?.querySelector("input");
				input?.focus();
				input?.select();
			}, 50)
		);
	},
	{ immediate: true }
);

async function save() {
	const name = metric_name.value.trim();
	if (!name || saving.value) return;
	saving.value = true;
	error.value = "";
	try {
		const saved = props.insert
			? await props.insert(name)
			: (
					await call("frappe.client.insert", {
						doc: { doctype: props.doctype, ...props.doc, [words.field_name]: name },
					})
			  ).name;
		emit("saved", saved);
		emit("update:open", false);
	} catch (e) {
		error.value =
			e?.exc_type === "PermissionError" ? words.refused : error_text(e, __) || words.failed;
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<Dialog
		:open="open"
		size="md"
		:dismissible="false"
		:title="words.title"
		:actions="[
			{ label: __('Cancel'), variant: 'outline', onClick: ({ close }) => close() },
			{
				label: __('Save'),
				variant: 'solid',
				loading: saving,
				disabled: !metric_name.trim(),
				onClick: save,
			},
		]"
		data-explore="save-metric"
		@update:open="(v) => emit('update:open', v)"
	>
		<div ref="field" class="flex flex-col gap-3">
			<FormControl
				v-model="metric_name"
				:label="words.field"
				data-explore="metric-name"
				@keydown.enter="save"
			/>
			<ErrorMessage v-if="error" :message="error" />
		</div>
	</Dialog>
</template>
