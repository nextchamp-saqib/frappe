<script setup>
// About this chart: its description (its words, period and dates, filters, currency and rate, how
// fresh, and what is wrong now first: about_body.vue), who made it and when, what it is made from,
// and the dashboards it is on. Opens under the ⓘ by the page's title (choice 39 A). Explore's
// unsaved chart has no maker nor dashboards: its description and what it is made from.
import { computed, onMounted, ref } from "vue";
import { call, ItemListRow, Tooltip } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

import AboutBody from "../chart/about_body.vue";
import HeadMenu from "../builder_shell/head_menu.vue";
import { value_formats } from "../builder_shell/result_format.js";
import { dashboard_href, go } from "../explore_link.js";

const props = defineProps({
	anchor: { type: Object, default: null },
	// the saved chart; none in Explore before it is saved
	chart: { type: String, default: "" },
	description: { type: String, default: "" },
	// about_lines' parts (chart/about_lines.js)
	parts: { type: Object, default: () => ({}) },
	metric_names: { type: Array, default: () => [] },
	// lines of the caller's own after the description's (a card's: what the bar did not reach)
	more: { type: Array, default: () => [] },
	// [{label, kind, icon}]: the DocTypes and Metrics it reads
	made_from: { type: Array, default: () => [] },
});
const emit = defineEmits(["close"]);

const host = useHost();
const doc = ref(null);
const dashboards = ref(null);
const open_used = ref(false);
const error = ref("");

onMounted(async () => {
	if (!props.chart) return;
	try {
		const [d, used] = await Promise.all([
			// the lists' call: it names the maker as the lists do (`owner_name`), not by login
			call("frappe.analytics.page.insights.api.get_list", {
				doctype: "Chart",
				fields: ["name", "owner", "creation", "description"],
				filters: [["name", "=", props.chart]],
				limit_page_length: 1,
			}).then((rows) => rows?.[0]),
			call("frappe.client.get_list", {
				doctype: "Dashboard",
				fields: ["name", "dashboard_name"],
				filters: [["Dashboard Item", "chart", "=", props.chart]],
				order_by: "dashboard_name asc",
				limit_page_length: 0,
			}),
		]);
		doc.value = d || {};
		dashboards.value = used || [];
	} catch (e) {
		error.value = error_text(e, __);
	}
});

const created_by = computed(() => {
	const owner = doc.value?.owner;
	if (!owner) return "";
	return owner === host.user ? __("You") : doc.value.owner_name || "";
});

// who made it and when, as the description's last lines
const made = computed(() =>
	props.chart
		? [
				{ key: "by", label: __("Created By"), words: created_by.value || "—" },
				{
					key: "on",
					label: __("Created On"),
					words: doc.value?.creation ? value_formats(host).day(doc.value.creation) : "—",
				},
		  ]
		: []
);

function open_dashboard(d) {
	emit("close");
	go(host, dashboard_href(d.name));
}
</script>

<template>
	<HeadMenu :anchor="anchor" :width="360" @close="emit('close')">
		<div class="flex flex-col gap-3 overflow-y-auto p-3 text-base" data-explore="about">
			<div class="font-semibold text-ink-gray-8">{{ __("About this chart") }}</div>
			<AboutBody
				:description="doc?.description || description"
				:parts="parts"
				:metric_names="metric_names"
				:more="[...more, ...made]"
				data-explore="about-shows"
			/>
			<p v-if="error" class="text-sm text-ink-red-4">{{ error }}</p>

			<div class="flex flex-col gap-1">
				<div class="flex items-center gap-1 text-sm font-medium text-ink-gray-5">
					{{ __("Made from") }}
					<Tooltip
						:text="__('Counted with your permissions: only records you may read')"
					>
						<span
							class="lucide-info size-3.5"
							:aria-label="
								__('Counted with your permissions: only records you may read')
							"
						/>
					</Tooltip>
				</div>
				<ul class="flex flex-col gap-1">
					<li
						v-for="m in made_from"
						:key="m.kind + m.label"
						class="flex items-center gap-2 text-ink-gray-8"
					>
						<span :class="m.icon" class="size-4 shrink-0 text-ink-gray-5" />
						<span class="truncate">{{ m.label }}</span>
						<span class="ml-auto shrink-0 text-sm text-ink-gray-5">{{ m.kind }}</span>
					</li>
				</ul>
			</div>

			<div v-if="chart" class="flex flex-col gap-1">
				<div class="text-sm font-medium text-ink-gray-5">{{ __("Used in") }}</div>
				<ItemListRow
					as="button"
					type="button"
					class="text-left text-base"
					:disabled="!dashboards?.length"
					:aria-expanded="open_used"
					data-explore="used-in-dashboards"
					@click="open_used = !open_used"
				>
					<template #prefix>
						<span class="lucide-layout-dashboard size-4 text-ink-gray-5" />
					</template>
					<span>{{ __("Dashboards") }}</span>
					<template #suffix>
						<span class="text-sm text-ink-gray-5">{{
							dashboards?.length ?? "…"
						}}</span>
						<span
							v-if="dashboards?.length"
							class="size-4 text-ink-gray-5"
							:class="open_used ? 'lucide-chevron-down' : 'lucide-chevron-right'"
						/>
					</template>
				</ItemListRow>
				<ul v-if="open_used && dashboards?.length" class="flex flex-col pl-6">
					<li v-for="d in dashboards" :key="d.name">
						<a
							:href="dashboard_href(d.name)"
							class="block truncate rounded px-1.5 py-1 text-ink-gray-8 hover:bg-surface-gray-2"
							@click.prevent="open_dashboard(d)"
							>{{ d.dashboard_name || d.name }}</a
						>
					</li>
				</ul>
			</div>
		</div>
	</HeadMenu>
</template>
