<script setup>
// Save as Metric: a value's ⋯ saves it as a Metric document under the name typed
// here. The host gives the document's fields; the server's validation and permission rules apply
// (a Metric is made by a System Manager).
import { ref, watch } from "vue";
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
watch(
	() => props.open,
	(open) => {
		if (!open) return;
		metric_name.value = props.name;
		error.value = "";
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
				? __("You may not create a Metric")
				: error_text(e, __) || __("Could not save the Metric");
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<Dialog
		:open="open"
		size="sm"
		:dismissible="false"
		:title="__('Save as Metric')"
		:actions="[
			{ label: __('Cancel'), onClick: ({ close }) => close() },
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
		<div class="flex flex-col gap-3">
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
