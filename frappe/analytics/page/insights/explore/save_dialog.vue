<script setup>
// Save as Chart, or Save as list for a list of rows (grammar L1): one field, the Title.
import { ref, watch } from "vue";
import { Button, Dialog, ErrorMessage, FormControl } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	title: { type: String, default: "" },
	// what it saves as: "Save as Chart", "Save as list"
	heading: { type: String, default: "" },
	// saves and returns {charts: [names]}; throws with a message
	save: { type: Function, required: true },
});
const emit = defineEmits(["update:open", "saved"]);

const name = ref("");
const saving = ref(false);
const error = ref("");

watch(
	() => props.open,
	(open) => {
		if (!open) return;
		name.value = props.title;
		error.value = "";
	}
);

async function do_save() {
	if (!name.value.trim() || saving.value) return;
	saving.value = true;
	error.value = "";
	try {
		const saved = await props.save({ title: name.value.trim(), chart: null });
		emit("update:open", false);
		emit("saved", saved);
	} catch (e) {
		error.value = error_text(e, __);
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<Dialog
		size="md"
		:open="open"
		:title="heading || __('Save as Chart')"
		@update:open="(v) => emit('update:open', v)"
	>
		<form class="flex flex-col gap-3" @submit.prevent="do_save">
			<FormControl v-model="name" :label="__('Title')" autofocus data-explore="chart-name" />
			<ErrorMessage v-if="error" :message="error" />
		</form>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button
					variant="outline"
					:label="__('Cancel')"
					@click="emit('update:open', false)"
				/>
				<Button
					variant="solid"
					:label="__('Save')"
					:loading="saving"
					:disabled="!name.trim()"
					data-explore="save-chart"
					@click="do_save"
				/>
			</div>
		</template>
	</Dialog>
</template>
