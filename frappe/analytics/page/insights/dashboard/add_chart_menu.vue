<script setup>
// Add Chart: one picker (grammar P1, P4) of what a card can be: a saved chart, a Metric the user
// can compute (certified first), or a DocType they read (the ones they use most first, then
// every other). It hangs from the page head's right end, under the button Desk draws there.
import { reactive } from "vue";
import { call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import PickerPopover from "../builder_shell/picker_popover.vue";
import { doctype_groups } from "../doctype_groups.js";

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
	call("frappe.analytics.api.get_home").catch(() => null),
]).then(([charts, metrics, sources, home]) => {
	const here = new Set(props.on_dashboard);
	const seen = {};
	for (const c of charts || []) {
		const k = `${c.chart_name || c.name}|${c.chart_type}`;
		seen[k] = (seen[k] || 0) + 1;
	}
	const twins = new Set(Object.keys(seen).filter((k) => seen[k] > 1));
	level.groups = [
		{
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
		},
		{
			label: __("Metrics"),
			items: (metrics || []).map((m) => ({
				key: `metric:${m.name}`,
				label: m.metric_name || m.name,
				search: `${m.doctype || ""} ${m.description || ""}`,
				icon: m.certified ? "lucide-badge-check" : "lucide-sigma",
				hint: m.doctype ? __(m.doctype) : __("Formula"),
			})),
		},
		...doctype_groups(sources?.doctypes || [], {
			__,
			key: (d) => `doctype:${d.name}`,
			hint: __("DocType"),
			often: (home?.doctypes || []).map((d) => d.name),
		}),
	].filter((g) => g.items.length);
	level.loading = false;
});

function pick({ item }) {
	const [kind, ...rest] = item.key.split(":");
	const name = rest.join(":");
	if (kind === "chart")
		emit("pick", {
			chart: name,
			title: item.chart.chart_name,
			chart_type: item.chart.chart_type,
		});
	else emit("pick", kind === "metric" ? { metric: name } : { doctype: name });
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
