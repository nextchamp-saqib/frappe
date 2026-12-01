<script setup>
// New Dashboard: one field, the name. With a `chart`, the dashboard is made with that chart on
// it (Add to Dashboard › New Dashboard); without, it opens empty, in Edit.
import { ref, watch } from "vue";
import { Button, call, Dialog, ErrorMessage, FormControl } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "./errors.js";

import { new_dashboard_with } from "./charts.js";
import { now_datetime } from "./dates.js";
import { dashboard_href, go } from "./explore_link.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	chart: { type: String, default: null },
});
const emit = defineEmits(["update:open", "created"]);

const host = useHost();
const name = ref("");
const busy = ref(false);
const error = ref("");

watch(
	() => props.open,
	(open) => {
		if (!open) return;
		name.value = "";
		error.value = "";
	}
);

// the dashboard island opens a dashboard in Edit when the session holds a draft for it
// (dashboard.vue's "New chart" round trip); an empty one starts there
const DASHBOARD_DRAFT = "frappe.analytics.dashboard.new_chart";

async function create() {
	const wanted = name.value.trim();
	if (!wanted) return;
	busy.value = true;
	error.value = "";
	try {
		if (props.chart) {
			const dashboard = await new_dashboard_with(wanted, props.chart);
			emit("update:open", false);
			emit("created", dashboard);
			return;
		}
		// nothing on it: its screen says it is empty, and none of the product's words are stored
		// as the person's content
		const doc = await call("frappe.client.insert", {
			doc: {
				doctype: "Dashboard",
				dashboard_name: wanted,
				module: "Analytics", // opens in the Insights sidebar, not the user's last one
			},
		});
		try {
			sessionStorage.setItem(
				DASHBOARD_DRAFT,
				JSON.stringify({
					dashboard: doc.name,
					since: now_datetime(host.timezone),
					draft: { title: doc.dashboard_name, items: [], filters: [] },
				})
			);
		} catch {
			// without storage it opens in view mode, with Edit one click away
		}
		emit("update:open", false);
		emit("created", doc.name);
		go(host, dashboard_href(doc.name));
	} catch (e) {
		error.value = error_text(e, __);
	} finally {
		busy.value = false;
	}
}
</script>

<template>
	<Dialog
		size="md"
		:open="open"
		:title="__('New Dashboard')"
		@update:open="(v) => emit('update:open', v)"
	>
		<form class="flex flex-col gap-4" @submit.prevent="create">
			<FormControl
				v-model="name"
				:label="__('Dashboard Name')"
				autofocus
				data-insights="dashboard-name"
			/>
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
					:label="__('Create')"
					:loading="busy"
					:disabled="!name.trim()"
					data-insights="create-dashboard"
					@click="create"
				/>
			</div>
		</template>
	</Dialog>
</template>
