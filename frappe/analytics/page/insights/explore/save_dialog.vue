<script setup>
// Save as Chart: one field, the Title.
import { ref, watch } from "vue";
import { Button, Dialog, ErrorMessage, FormControl } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	title: { type: String, default: "" },
	// saves and returns {charts: [names]}; throws with a message
	save: { type: Function, required: true },
	several: { type: Number, default: 1 },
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
	<Dialog :open="open" :title="__('Save as Chart')" @update:open="(v) => emit('update:open', v)">
		<form class="flex flex-col gap-3" @submit.prevent="do_save">
			<FormControl v-model="name" :label="__('Title')" autofocus data-explore="chart-name" />
			<p v-if="several > 1" class="text-p-sm text-ink-gray-5">
				{{ __("Each of the {0} numbers is saved as its own chart.", [several]) }}
			</p>
			<ErrorMessage v-if="error" :message="error" />
		</form>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button :label="__('Cancel')" @click="emit('update:open', false)" />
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
