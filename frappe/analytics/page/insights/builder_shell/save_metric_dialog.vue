<script setup>
// Save as Metric: a value's ⋯ saves it as a Metric document under the name typed
// here. The host gives the document's fields; the server's validation and permission rules apply
// (a Metric is made by a System Manager).
import { nextTick, ref, watch } from "vue";
import { call, Dialog, ErrorMessage, FormControl } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	// the Metric's fields but its name: {type, document_type, aggregate, field, date_field, ...}
	doc: { type: Object, default: null },
	name: { type: String, default: "" },
});
const emit = defineEmits(["update:open", "saved"]);

const metric_name = ref("");
const error = ref("");
const saving = ref(false);
const field = ref(null);
watch(
	() => props.open,
	(open) => {
		if (!open) return;
		metric_name.value = props.doc?.metric_name || props.name;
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
		const doc = await call("frappe.client.insert", {
			doc: { doctype: "Metric", ...props.doc, metric_name: name },
		});
		emit("saved", doc.name);
		emit("update:open", false);
	} catch (e) {
		error.value =
			e?.exc_type === "PermissionError"
				? __("You cannot create metrics")
				: error_text(e, __) || __("Could not save the Metric");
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
		:title="__('Save as Metric')"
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
				:label="__('Metric Name')"
				data-explore="metric-name"
				@keydown.enter="save"
			/>
			<ErrorMessage v-if="error" :message="error" />
		</div>
	</Dialog>
</template>
