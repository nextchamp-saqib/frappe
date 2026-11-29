<script setup>
// Add Chart: one picker (grammar P1, P4) of what a card can be: a saved chart, a Metric the user
// can compute (certified first), or a DocType they read (the ones they use most first, then
// every other). It hangs from the page head's right end, under the button Desk draws there.
import { reactive } from "vue";
import { call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import PickerPopover from "../builder_shell/picker_popover.vue";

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
// the framework's own DocTypes are not what a person puts on a dashboard first
const SYSTEM = new Set([
	"Core",
	"Desk",
	"Analytics",
	"Custom",
	"Website",
	"Integrations",
	"Automation",
	"Email",
	"Printing",
	"Social",
	"Contacts",
	"Geo",
	"Workflow",
]);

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
]).then(([charts, metrics, sources]) => {
	const here = new Set(props.on_dashboard);
	const doctypes = sources?.doctypes || [];
	const often = doctypes.filter((d) => d.visits && !SYSTEM.has(d.module)).slice(0, 8);
	const often_names = new Set(often.map((d) => d.name));
	const doctype_row = (d) => ({
		key: `doctype:${d.name}`,
		label: d.label || d.name,
		search: `${d.name} ${d.module || ""}`,
		icon: "lucide-table",
		hint: __("DocType"),
	});
	level.groups = [
		{
			label: __("Saved charts"),
			items: (charts || []).map((c) => ({
				key: `chart:${c.name}`,
				label: c.chart_name || c.name,
				icon: ICONS[c.chart_type] || "lucide-chart-column",
				hint: here.has(c.name) ? __("on this dashboard") : __(c.chart_type),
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
		{ label: __("Often used DocTypes"), items: often.map(doctype_row) },
		{
			label: __("Every DocType"),
			items: doctypes
				.filter((d) => !often_names.has(d.name))
				.sort((a, b) => (a.label || a.name).localeCompare(b.label || b.name))
				.map(doctype_row),
		},
	].filter((g) => g.items.length);
	level.loading = false;
});

function pick({ item }) {
	const [kind, ...rest] = item.key.split(":");
	const name = rest.join(":");
	if (kind === "chart") emit("pick", { chart: name, title: item.chart.chart_name });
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
