<script setup>
// Add Chart: one picker (grammar P1, P4) of what a card can be: a DocType they read (the ones they
// use most first), a Metric the user can compute (certified first), a saved chart (another
// person's says whose), then every other DocType by its module (`add_chart_groups`). It hangs from the page head's right end, under the button Desk
// draws there.
import { reactive } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import PickerPopover from "../builder_shell/picker_popover.vue";
import { source_level } from "../builder_shell/levels.js";
import { metric_icon } from "../builder_shell/saved_metrics.js";
import { add_chart_groups, chart_hint } from "./add_chart_groups.js";

const props = defineProps({
	// the element whose top right corner the menu hangs from
	corner: { type: Object, default: null },
	// the charts already on the dashboard, said beside their row
	on_dashboard: { type: Array, default: () => [] },
	// the app's cards a site hid on its dashboard, said beside their row: picked, one comes back
	hidden_charts: { type: Array, default: () => [] },
});
const emit = defineEmits(["pick", "close"]);
const host = useHost();

// the one width of a picker with no items to line up with (picker_popover.vue's, critic 6 #25)
const WIDTH = 272;
const ICONS = {
	Number: "lucide-hash",
	Line: "lucide-chart-line",
	Bar: "lucide-chart-column",
	Row: "lucide-chart-bar",
	Donut: "lucide-chart-pie",
	Funnel: "lucide-funnel",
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
	// whole in the one picker width, 272 (critic 6 #21, #25)
	placeholder: __("Add a chart, metric or DocType…"),
	noun: __("chart, metric or DocType"),
	hints: "always",
	loading: true,
	groups: [],
});
Promise.all([
	// the lists' call: each row names its maker (`owner_name`)
	call("frappe.analytics.page.insights.api.get_list", {
		doctype: "Chart",
		fields: ["name", "chart_name", "chart_type", "owner"],
		order_by: "modified desc",
		limit_page_length: 500,
	}).catch(() => []),
	call("frappe.analytics.page.insights.api.search_metrics", {}).catch(() => []),
	call("frappe.analytics.page.insights.api.get_sources").catch(() => ({ doctypes: [] })),
]).then(([all_charts, metrics, sources]) => {
	const here = new Set(props.on_dashboard);
	// a chart on a DocType the person cannot read would only refuse them (critic 6 #7)
	const charts = (all_charts || []).filter((c) => !c.locked);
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
			hint: chart_hint(
				c,
				{ here, hidden: new Set(props.hidden_charts), twins, user: host.user },
				__
			),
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
	// metrics before saved charts, browsed and searched (critic 6 #8, #27)
	const { groups, searched } = add_chart_groups(
		saved_charts,
		metric_group,
		doctypes,
		__("Often explored")
	);
	level.groups = groups;
	level.searched = searched;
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
	else if (kind === "metric") emit("pick", { metric: name, title: item.label });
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
