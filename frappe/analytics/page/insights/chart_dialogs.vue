<script setup>
// The two questions the chart menu asks (chart_actions.js): Rename, its one name; and Delete,
// which first says which dashboards hold the chart. A chart a dashboard holds is not deleted: the
// dashboard would lose a card in silence, so the dialog names them, with a way to each.
import { computed, ref } from "vue";
import { Button, call, Dialog, ErrorMessage, FormControl } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "./errors.js";

import { dashboards_holding } from "./chart_actions.js";
import { save_as_read } from "./charts.js";
import { dashboard_href, go } from "./explore_link.js";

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
	if (busy.value || holding.value?.length !== 0) return;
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
function open_dashboard(d) {
	removing.value = null;
	go(host, dashboard_href(d.name));
}

defineExpose({ rename, remove });
</script>

<template>
	<Dialog
		:open="Boolean(renaming)"
		size="sm"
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
				<Button :label="__('Cancel')" @click="renaming = null" />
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

	<Dialog
		:open="Boolean(removing)"
		size="sm"
		:title="__('Delete {0}?', [removing?.title || removing?.name || ''])"
		data-chart-dialog="delete"
		@update:open="(v) => !v && (removing = null)"
	>
		<div class="flex flex-col gap-3 text-p-base text-ink-gray-7">
			<p v-if="holding === null">{{ __("Looking for the dashboards that hold it…") }}</p>
			<template v-else-if="holding.length">
				<p>
					{{
						__(
							"It is a card on these dashboards. Take it off them first, so none loses a card without a word:"
						)
					}}
				</p>
				<ul class="flex flex-col gap-1" data-chart-held-by>
					<li v-for="d in holding" :key="d.name">
						<Button
							variant="ghost"
							icon-left="lucide-layout-dashboard"
							:label="d.dashboard_name || d.name"
							@click="open_dashboard(d)"
						/>
					</li>
				</ul>
			</template>
			<p v-else>{{ __("No dashboard holds it. This cannot be undone.") }}</p>
			<ErrorMessage v-if="error" :message="error" />
		</div>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button :label="__('Cancel')" @click="removing = null" />
				<Button
					variant="solid"
					theme="red"
					:label="__('Delete')"
					:loading="busy"
					:disabled="holding?.length !== 0"
					data-chart-delete-confirm
					@click="do_remove"
				/>
			</div>
		</template>
	</Dialog>
</template>
