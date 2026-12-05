<script setup>
// Add to Dashboard: the dashboards the user may change, in the one picker (grammar P1, P3, P4:
// every row, searched as every list is), and, for whoever may make one, 'Create "…"' last from
// the typed name. A pick puts the chart at the end of that dashboard; with `stay` the screen says
// where it went with a way there (`added`), else that dashboard opens, as its reader sees it.
import { computed, onMounted, ref } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

import HeadMenu from "../builder_shell/head_menu.vue";
import StepPicker from "../builder_shell/step_picker.vue";
import { add_chart, new_dashboard_with } from "../charts.js";
import { dashboard_href, go } from "../explore_link.js";

const props = defineProps({
	anchor: { type: Object, default: null },
	// the saved charts to add: one, or one a number for a row of numbers
	charts: { type: Array, default: () => [] },
	// makes the charts to add, when there are none yet (a metric's page makes its Number chart)
	prepare: { type: Function, default: null },
	// the screen stays and says where the chart went (`added`), instead of opening the dashboard
	stay: { type: Boolean, default: false },
	// the card's width, when the caller's chart has its own (a metric's card); else a row of
	// numbers goes on as narrow cards, side by side
	width: { type: String, default: "" },
});
const emit = defineEmits(["close", "added"]);

const host = useHost();
const dashboards = ref(null);
const can_create = ref(false);
const busy = ref(false);
const error = ref("");

onMounted(async () => {
	try {
		const out = await call("frappe.analytics.page.insights.api.get_dashboards");
		dashboards.value = out?.dashboards || [];
		can_create.value = Boolean(out?.can_create);
	} catch (e) {
		dashboards.value = [];
		error.value = error_text(e, __);
	}
});

const level = computed(() => ({
	title: __("Add to Dashboard"),
	placeholder: can_create.value
		? __("Search, or name a new dashboard")
		: __("Search dashboards"),
	noun: __("dashboard"),
	empty: can_create.value
		? __("No dashboard yet: type a name to make one")
		: __("No dashboard you can change"),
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
	].filter((g) => g.items.length),
	// a user who may not make a dashboard is not offered one
	create: can_create.value
		? (text) => ({
				key: "create",
				label: __('Create "{0}"', [text]),
				icon: "lucide-plus",
				create: text,
		  })
		: undefined,
}));

async function pick({ item }) {
	if (busy.value) return;
	busy.value = true;
	error.value = "";
	try {
		const charts =
			props.charts.length || !props.prepare ? props.charts : await props.prepare();
		const width = props.width || (charts.length > 1 ? "Quarter" : "Half");
		let dashboard = item.dashboard;
		let rest = charts;
		if (item.create) {
			dashboard = await new_dashboard_with(item.create, charts[0], width);
			rest = charts.slice(1);
		}
		for (const chart of rest) await add_chart(dashboard, chart, width);
		if (props.stay) {
			emit("added", dashboard);
			emit("close");
			return;
		}
		emit("close");
		host.notify?.(__("Added to {0}", [dashboard]), "green");
		go(host, dashboard_href(dashboard));
	} catch (e) {
		error.value = error_text(e, __);
	} finally {
		busy.value = false;
	}
}
</script>

<template>
	<!-- drawn as the panel's pickers are (no frame of its own), as wide as a picker that has no
	items to line up with (picker_popover.vue's 272). HeadMenu, not PickerPopover: a pick closes
	that, and this one stays open while it adds and to say why it could not -->
	<HeadMenu :anchor="anchor" :width="272" @close="emit('close')">
		<div class="flex min-h-0 flex-col" data-explore="add-to-dashboard-menu">
			<StepPicker :root="level" :max_height="240" @pick="pick" />
			<p v-if="error" class="px-3 py-1.5 text-sm text-ink-red-4">{{ error }}</p>
		</div>
	</HeadMenu>
</template>
