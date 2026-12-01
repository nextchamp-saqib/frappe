<script setup>
// Add Chart: one picker (grammar P1, P4) of what a card can be: a saved chart, a Metric the user
// can compute (certified first), or a DocType they read (the ones they use most first, then
// every other by its module). It hangs from the page head's right end, under the button Desk
// draws there.
import { reactive } from "vue";
import { call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import PickerPopover from "../builder_shell/picker_popover.vue";
import { source_level } from "../builder_shell/levels.js";
import { metric_icon } from "../builder_shell/saved_metrics.js";

const props = defineProps({
	// the element whose top right corner the menu hangs from
	corner: { type: Object, default: null },
	// the charts already on the dashboard, said beside their row
	on_dashboard: { type: Array, default: () => [] },
});
const emit = defineEmits(["pick", "close"]);

const WIDTH = 320;
const ICONS = {
	Number: "lucide-hash",
	Line: "lucide-chart-line",
	Bar: "lucide-chart-column",
	Row: "lucide-chart-bar",
	Donut: "lucide-chart-pie",
	Table: "lucide-table",
};
const anchor = {
	getBoundingClientRect() {
		const r = props.corner?.getBoundingClientRect?.() || new DOMRect(WIDTH, 0, 0, 0);
		return new DOMRect(r.right - 16 - WIDTH, r.top, WIDTH, 0);
	},
};

const level = reactive({
	fixed: true,
	title: __("Add Chart"),
	placeholder: __("Add a chart, a metric or a DocType…"),
	noun: __("chart, metric or DocType"),
	hints: "always",
	loading: true,
	groups: [],
});
Promise.all([
	call("frappe.client.get_list", {
		doctype: "Chart",
		fields: ["name", "chart_name", "chart_type"],
		order_by: "modified desc",
		limit_page_length: 500,
	}).catch(() => []),
	call("frappe.analytics.api.search_metrics", {}).catch(() => []),
	call("frappe.analytics.api.get_sources").catch(() => ({ doctypes: [] })),
]).then(([charts, metrics, sources]) => {
	const here = new Set(props.on_dashboard);
	const seen = {};
	for (const c of charts || []) {
		const k = `${c.chart_name || c.name}|${c.chart_type}`;
		seen[k] = (seen[k] || 0) + 1;
	}
	const twins = new Set(Object.keys(seen).filter((k) => seen[k] > 1));
	const saved_charts = {
		label: __("Saved charts"),
		items: (charts || []).map((c) => ({
			key: `chart:${c.name}`,
			label: c.chart_name || c.name,
			icon: ICONS[c.chart_type] || "lucide-chart-column",
			hint: here.has(c.name)
				? __("on this dashboard")
				: twins.has(`${c.chart_name || c.name}|${c.chart_type}`)
				? // two charts of one name and type: told apart by the ID, as Desk's Link search
				  // shows a title with its name (P3)
				  `${__(c.chart_type)} · ${c.name}`
				: __(c.chart_type),
			chart: c,
		})),
	};
	const metric_group = {
		label: __("Metrics"),
		items: (metrics || []).map((m) => ({
			key: `metric:${m.name}`,
			label: m.metric_name || m.name,
			terms: `${m.doctype || ""} ${m.description || ""}`,
			icon: metric_icon(m),
			hint: m.doctype ? __(m.doctype) : __("Formula"),
		})),
	};
	const doctypes = source_level(sources?.doctypes ? sources : null);
	level.groups = [
		saved_charts,
		// Explore's list of DocTypes, its metrics after the often explored, as on its landing
		// (grammar T1, P4: metrics sit in one place in every list of what to explore)
		...with_metrics(doctypes.groups || [], metric_group),
	].filter((g) => g.items.length);
	// searched, its DocTypes are one list in home's order, as in every list of them (critic 6 #13)
	level.searched = [saved_charts, ...(doctypes.searched || []), metric_group];
	level.loading = false;
});

function with_metrics(groups, metrics) {
	const at = groups.findIndex((g) => g.label === __("Often explored")) + 1;
	return [...groups.slice(0, at), metrics, ...groups.slice(at)];
}

function pick({ item }) {
	const [kind, ...rest] = item.key.split(":");
	const name = rest.join(":");
	if (kind === "chart")
		emit("pick", {
			chart: name,
			title: item.chart.chart_name,
			chart_type: item.chart.chart_type,
		});
	else if (kind === "metric") emit("pick", { metric: name });
	else if (item.source) emit("pick", { doctype: item.source.name });
}
</script>

<template>
	<PickerPopover
		:anchor="anchor"
		:root="level"
		:width="WIDTH"
		data-add-chart
		@pick="pick"
		@close="emit('close')"
	/>
</template>
