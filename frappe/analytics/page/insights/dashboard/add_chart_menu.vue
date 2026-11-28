<script setup>
// Add Chart: the Metrics the user can compute and the DocTypes they
// read, five of each at rest, then "N more: type to search". It opens under the page head's right
// end, where Desk draws the button that opened it, as a frappe-ui Popover on that corner.
import { computed, onMounted, ref } from "vue";
import { call, Popover } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "../builder_shell/list_menu.vue";

const props = defineProps({
	// the element whose top right corner the menu hangs from
	corner: { type: Object, default: null },
});
const emit = defineEmits(["pick", "close"]);

const metrics = ref(null);
const doctypes = ref(null);
onMounted(async () => {
	const [m, s] = await Promise.all([
		call("frappe.analytics.api.search_metrics", {}).catch(() => []),
		call("frappe.analytics.api.get_sources").catch(() => ({ doctypes: [] })),
	]);
	metrics.value = m || [];
	doctypes.value = [...(s?.doctypes || [])].sort((a, b) => (b.visits || 0) - (a.visits || 0));
});

const groups = computed(() => [
	{
		label: __("Metrics"),
		items: (metrics.value || []).map((m) => ({
			key: `metric:${m.name}`,
			label: m.metric_name || m.name,
			search: `${m.document_type || ""} ${m.description || ""}`,
			icon: m.certified ? "lucide-badge-check" : "lucide-hash",
		})),
	},
	{
		label: __("DocTypes"),
		items: (doctypes.value || []).map((d) => ({
			key: `doctype:${d.name}`,
			label: d.label || d.name,
			search: `${d.name} ${d.module || ""}`,
			icon: "lucide-file-text",
		})),
	},
]);

const reference = computed(() => {
	const el = props.corner;
	if (!el?.getBoundingClientRect) return undefined;
	return {
		getBoundingClientRect() {
			const r = el.getBoundingClientRect();
			return new DOMRect(r.right - 16, r.top, 0, 0);
		},
		contextElement: el,
	};
});

function pick(item) {
	const [kind, ...rest] = item.key.split(":");
	emit("pick", kind === "metric" ? { metric: rest.join(":") } : { doctype: rest.join(":") });
}
</script>

<template>
	<Popover
		:open="true"
		trigger="manual"
		:reference="reference"
		side="bottom"
		align="end"
		:offset="4"
		@update:open="(v) => !v && emit('close')"
	>
		<div class="flex max-h-[360px] w-[280px] flex-col overflow-hidden p-1" data-add-chart>
			<ListMenu
				:groups="groups"
				:loading="metrics === null"
				:placeholder="__('Search')"
				@pick="pick"
			/>
		</div>
	</Popover>
</template>
