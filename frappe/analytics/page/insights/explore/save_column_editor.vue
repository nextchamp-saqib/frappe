<script setup>
// "Save on Workspaces" for a value of related records the chart made (decision 4 A): named first,
// as every chart on the source will list it by that name; then an Analytics Column of the source.
import { computed, inject, ref } from "vue";
import { TextInput, call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../builder_shell/editor_step.vue";
import { change_words } from "./saved_columns.js";

const props = defineProps({
	// the step's own column to save, by its key
	fieldname: { type: String, required: true },
	// the name it has in this chart
	label: { type: String, default: "" },
	done: { type: Function, required: true },
	pick_field: { type: Function, default: null },
});

const ex = inject("explore");
const step = computed(() => ex.step.value);
const source = computed(() => __(step.value?.source?.label || step.value?.source?.name || ""));
const name = ref(props.label);
const why = ref("");
// saved before, as a related value is changed where it is picked: what uses it changes too (R271)
const saved_name = ex.saved_of ? ex.saved_of(props.fieldname) : null;
const users_words = ref("");
if (saved_name)
	change_words(call, saved_name, source.value, __).then((w) => (users_words.value = w));
const saving = ref(false);
// a failed save is said beside the button, which stays to try again (E2)
const why_not = computed(() => (name.value.trim() ? "" : __("Give the column a name")));

async function save() {
	if (why_not.value || saving.value) return;
	saving.value = true;
	why.value = "";
	try {
		await ex.save_column(props.fieldname, name.value.trim(), { update: Boolean(saved_name) });
		props.done(null);
	} catch (e) {
		why.value = e?.messages?.[0] || e?.message || __("It could not be saved");
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<EditorStep
		:why_not="why_not"
		:failed="why"
		:apply_label="__('Save on {0}', [source])"
		@apply="save"
	>
		<label class="flex flex-col gap-1.5">
			<span class="text-xs text-ink-gray-5">{{ __("Name") }}</span>
			<TextInput
				v-model="name"
				size="sm"
				data-step-focus
				data-save-column-name
				@input="why = ''"
			/>
		</label>
		<p v-if="users_words" class="text-p-sm text-ink-gray-6" data-column-users>
			{{ users_words }}
		</p>
		<p v-else class="text-p-sm text-ink-gray-5">
			{{
				__("Every chart and Metric on {0} lists it under Columns of {0}, by this name.", [
					source,
				])
			}}
		</p>
	</EditorStep>
</template>
