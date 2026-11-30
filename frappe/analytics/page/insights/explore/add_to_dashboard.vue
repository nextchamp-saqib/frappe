<script setup>
// Add to Dashboard: the dashboards the user may change, in the one picker (grammar P1, P3, P4:
// every row, searched as every list is), then New Dashboard. A pick puts the chart at the end of
// that dashboard and opens it, as its reader sees it.
import { computed, onMounted, ref } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

import HeadMenu from "../builder_shell/head_menu.vue";
import StepPicker from "../builder_shell/step_picker.vue";
import { add_chart } from "../charts.js";
import { dashboard_href, go } from "../explore_link.js";

const props = defineProps({
	anchor: { type: Object, default: null },
	// the saved charts to add: one, or one a number for a row of numbers
	charts: { type: Array, default: () => [] },
	// makes the charts to add, when there are none yet (a metric's page makes its Number chart)
	prepare: { type: Function, default: null },
});
const emit = defineEmits(["close", "new"]);

const host = useHost();
const dashboards = ref(null);
const can_create = ref(false);
const busy = ref(false);
const error = ref("");

onMounted(async () => {
	try {
		const out = await call("frappe.analytics.api.get_dashboards");
		dashboards.value = out?.dashboards || [];
		can_create.value = Boolean(out?.can_create);
	} catch (e) {
		dashboards.value = [];
		error.value = error_text(e, __);
	}
});

const level = computed(() => ({
	title: __("Add to Dashboard"),
	placeholder: __("Search dashboards"),
	noun: __("dashboard"),
	empty: __("No dashboard you can change"),
	loading: dashboards.value === null ? true : busy.value ? __("Adding…") : false,
	groups: [
		{
			label: "",
			items: (dashboards.value || []).map((d) => ({
				key: `dashboard:${d}`,
				label: d,
				icon: "lucide-layout-dashboard",
				dashboard: d,
			})),
		},
		// a user who may not make a dashboard is not offered one
		...(can_create.value
			? [
					{
						label: "",
						items: [{ key: "new", label: __("New Dashboard"), icon: "lucide-plus" }],
					},
			  ]
			: []),
	].filter((g) => g.items.length),
}));

async function pick({ item }) {
	if (busy.value) return;
	if (item.key === "new") {
		emit("new");
		emit("close");
		return;
	}
	busy.value = true;
	error.value = "";
	try {
		// a row of numbers goes on as narrow cards, side by side
		const charts =
			props.charts.length || !props.prepare ? props.charts : await props.prepare();
		const width = charts.length > 1 ? "Quarter" : "Half";
		for (const chart of charts) await add_chart(item.dashboard, chart, width);
		emit("close");
		host.notify?.(__("Added to {0}", [item.dashboard]), "green");
		go(host, dashboard_href(item.dashboard));
	} catch (e) {
		error.value = error_text(e, __);
	} finally {
		busy.value = false;
	}
}
</script>

<template>
	<HeadMenu :anchor="anchor" :width="260" @close="emit('close')">
		<div class="flex min-h-0 flex-col p-1" data-explore="add-to-dashboard-menu">
			<StepPicker :root="level" :max_height="240" @pick="pick" />
			<p v-if="error" class="px-2 py-1 text-sm text-ink-red-4">{{ error }}</p>
		</div>
	</HeadMenu>
</template>
