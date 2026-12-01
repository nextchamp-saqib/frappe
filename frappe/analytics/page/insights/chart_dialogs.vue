<script setup>
// The two questions the chart menu asks (chart_actions.js): Rename, its one name; and Delete,
// which first says which dashboards hold the chart. A chart a dashboard holds is not deleted: the
// dashboard would lose a card in silence, so the confirm names them, with a way to each, and offers
// no Delete (delete_dialog.vue, as a metric's).
import { computed, ref } from "vue";
import { Button, call, Dialog, ErrorMessage, FormControl } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "./errors.js";

import { dashboards_holding } from "./chart_actions.js";
import { save_as_read } from "./charts.js";
import DeleteDialog from "./delete_dialog.vue";
import { chart_holders, is_held } from "./in_use.js";

const emit = defineEmits(["renamed", "deleted"]);
const host = useHost();

// -- Rename: {name, title, modified} as read

const renaming = ref(null);
const new_title = ref("");
const busy = ref(false);
const error = ref("");
function rename(chart) {
	renaming.value = chart;
	new_title.value = chart.title || "";
	error.value = "";
}
const can_rename = computed(
	() => new_title.value.trim() && new_title.value.trim() !== renaming.value?.title
);
async function do_rename() {
	if (!can_rename.value || busy.value) return;
	busy.value = true;
	error.value = "";
	try {
		const c = renaming.value;
		const doc = await save_as_read(
			"Chart",
			c.name,
			{ chart_name: new_title.value.trim() },
			c.modified
		);
		renaming.value = null;
		emit("renamed", { name: c.name, title: doc.chart_name, modified: doc.modified });
	} catch (e) {
		error.value = error_text(e, __);
	} finally {
		busy.value = false;
	}
}

// -- Delete: {name, title}

const removing = ref(null);
const holding = ref(null); // the dashboards that hold it; null while asked
function remove(chart) {
	removing.value = chart;
	holding.value = null;
	error.value = "";
	dashboards_holding(chart.name)
		.then((d) => (holding.value = d || []))
		.catch((e) => {
			holding.value = [];
			error.value = error_text(e, __);
		});
}
async function do_remove() {
	if (busy.value || !holding.value || is_held(chart_holders(holding.value))) return;
	busy.value = true;
	error.value = "";
	try {
		const c = removing.value;
		await call("frappe.client.delete", { doctype: "Chart", name: c.name });
		removing.value = null;
		host.notify?.(__("Deleted {0}", [c.title || c.name]), "green");
		emit("deleted", c.name);
	} catch (e) {
		error.value = error_text(e, __);
	} finally {
		busy.value = false;
	}
}
const delete_words = {
	asking: __("Looking for the dashboards that hold it…"),
	held: __(
		"It is a card on these dashboards. Take it off them first, so none loses a card without a word:"
	),
	free: __("No dashboard holds it. This cannot be undone."),
};

defineExpose({ rename, remove });
</script>

<template>
	<Dialog
		:open="Boolean(renaming)"
		size="md"
		:title="__('Rename Chart')"
		data-chart-dialog="rename"
		@update:open="(v) => !v && (renaming = null)"
	>
		<form class="flex flex-col gap-3" @submit.prevent="do_rename">
			<FormControl v-model="new_title" :label="__('Chart Name')" autofocus />
			<ErrorMessage v-if="error" :message="error" />
		</form>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button variant="outline" :label="__('Cancel')" @click="renaming = null" />
				<Button
					variant="solid"
					:label="__('Rename')"
					:loading="busy"
					:disabled="!can_rename"
					@click="do_rename"
				/>
			</div>
		</template>
	</Dialog>

	<DeleteDialog
		:open="Boolean(removing)"
		:title="removing?.title || removing?.name || ''"
		:holders="chart_holders(holding)"
		:words="delete_words"
		:busy="busy"
		:error="error"
		data-chart-dialog="delete"
		@update:open="(v) => !v && (removing = null)"
		@delete="do_remove"
	/>
</template>
