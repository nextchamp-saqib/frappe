<script setup>
// The rows behind a point: the result list (explore/result_view.vue) in a drawer on the right,
// headed by the card and the point, with every column frappe.analytics.rows gives: the ID, the
// title, the list view's fields, and the date and the field the metric sums, so the rows add up
// to the number. A row opens its form; Load More and "Open in list" as Explore has them. A formula lists its parts, each a step further; Back
// returns. frappe-ui has a Dialog and no side sheet, so the drawer is a fixed panel of our own;
// Escape and a click outside it close it.
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";
import { Button } from "frappe-ui";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

import { format_period } from "../chart/chart_config.js";
import { use_format } from "../chart/format.js";
import ResultView from "../explore/result_view.vue";
import ResultState from "./result_state.vue";

const props = defineProps({
	// the spec the chart ran, with the dashboard's filters and time range in it (spec v1)
	spec: { type: Object, required: true },
	// a dashboard card's filters on a record: `{dashboard, chart, record_filters}`, which the server
	// reads through the dashboard's map
	run: { type: Object, default: null },
	// as the chart emits it: {metric, time, group, value, others}; null for the whole chart
	point: { type: Object, default: null },
	// the result's columns, for the labels of the group values
	columns: { type: Array, default: () => [] },
	// the card's title and its period and filters, said in the head
	title: { type: String, default: "" },
	subtitle: { type: String, default: "" },
});
const emit = defineEmits(["close"]);
const host = useHost();
const format = use_format();

const levels = ref([{ point: props.point, metric: props.point?.metric || null }]);
const level = computed(() => levels.value[levels.value.length - 1]);

const answer = shallowRef(null);
const rows = ref([]);
const error = ref("");
const loading = ref(false);
const PAGE = 20;
let request = 0;

async function load(start = 0) {
	const id = ++request;
	const at = level.value;
	loading.value = true;
	if (!start) error.value = "";
	if (at.point?.others) {
		error.value = __("The rows behind Others are not listed. Pick one of the groups.");
		loading.value = false;
		return;
	}
	try {
		const r = await call("frappe.analytics.page.insights.api.get_point_rows", {
			spec: props.spec,
			point: at.point ? { time: at.point.time, group: at.point.group || {} } : null,
			metric: at.metric,
			start,
			limit: PAGE,
			...(props.run || {}),
		});
		if (id !== request) return;
		answer.value = r;
		rows.value = start ? [...rows.value, ...(r.rows || [])] : r.rows || [];
	} catch (e) {
		if (id !== request) return;
		error.value = error_text(e, __);
	} finally {
		if (id === request) loading.value = false;
	}
}
watch(level, () => load(0), { immediate: true });

// -- the head: the point, as "Posting Date Oct 2026"

const label_of = (name) => props.columns.find((c) => c.name === name)?.label || name;
const heading = computed(() => {
	const p = level.value.point;
	const parts = [];
	if (p?.time) {
		const time = props.columns.find((c) => c.kind === "time");
		parts.push({
			label: time?.label && time.label !== time.name ? time.label : __("Period"),
			// the spec's units are the grains a period prints by
			value: format_period(p.time, props.spec.time?.interval || "month", {
				locale: host.locale,
			}),
		});
	}
	for (const [name, value] of Object.entries(p?.group || {})) {
		parts.push({
			label: label_of(name),
			value: value === null || value === "" ? __("Not set") : value,
		});
	}
	if (!parts.length)
		parts.push({
			label: "",
			value: answer.value?.column?.label || level.value.label || __("Rows"),
		});
	return parts;
});

const kind = computed(() => answer.value?.kind);
// every column the rows have, but a field every row shares (the point's own group): it says
// nothing here
const table_columns = computed(() => {
	const all = (answer.value?.columns || []).filter((c) => c.name !== "_point");
	if (kind.value !== "doctype") return all;
	const same = new Set(Object.keys(level.value.point?.group || {}));
	const shown = all.filter((c) => !same.has(c.name));
	// the field the metric sums goes right after the ID and the title, so the number is in sight
	const value = shown.find((c) => c.name === answer.value?.value_field);
	if (!value) return shown;
	const lead = shown.slice(0, answer.value.title_field ? 2 : 1).filter((c) => c !== value);
	return [...lead, value, ...shown.filter((c) => c !== value && !lead.includes(c))];
});
const table_state = computed(() => {
	if (loading.value && !rows.value.length) return "loading";
	return rows.value.length ? "rows" : "empty";
});

// -- Open in list: Desk's list with the same filters, where it can show them

function open_in_list() {
	const lv = answer.value?.list_view;
	if (!lv) return;
	const params = new URLSearchParams();
	for (const f of lv.filters) {
		const [, field, op, value] = f;
		const condition =
			{ between: "Between", timespan: "Timespan" }[String(op).toLowerCase()] || op;
		params.set(field, condition === "=" ? value : JSON.stringify([condition, value]));
	}
	host.navigate?.(`/desk/List/${encodeURIComponent(lv.doctype)}/List?${params.toString()}`);
	emit("close");
}

function open_part(part) {
	levels.value = [
		...levels.value,
		{ point: level.value.point, metric: part.metric, label: part.label },
	];
}

// -- closing: Escape, or a press outside the drawer

const root = ref(null);
const top = ref(0);
function on_key(event) {
	if (event.key === "Escape") emit("close");
}
function on_press(event) {
	const path = event.composedPath();
	if (root.value && !path.includes(root.value)) emit("close");
}
onMounted(() => {
	// under Desk's page head: the drawer starts where the island does
	const host_el = root.value?.getRootNode?.()?.host;
	top.value = Math.max(0, host_el?.getBoundingClientRect?.().top || 0);
	document.addEventListener("keydown", on_key);
	setTimeout(() => document.addEventListener("pointerdown", on_press), 0);
});
onBeforeUnmount(() => {
	document.removeEventListener("keydown", on_key);
	document.removeEventListener("pointerdown", on_press);
});
</script>

<template>
	<aside
		ref="root"
		class="fixed bottom-0 right-0 z-40 flex w-[min(900px,100vw)] flex-col border-l border-outline-gray-2 bg-surface-base shadow-xl"
		:style="{ top: `${top}px` }"
		data-rows-drawer
	>
		<div class="flex h-14 shrink-0 items-center gap-2 px-4" data-rows-heading>
			<Button
				v-if="levels.length > 1"
				variant="ghost"
				size="sm"
				icon="lucide-arrow-left"
				:aria-label="__('Back')"
				:tooltip="__('Back')"
				@click="levels = levels.slice(0, -1)"
			/>
			<div class="flex min-w-0 flex-1 flex-col">
				<div v-if="title" class="truncate text-base font-medium text-ink-gray-8">
					{{ title }}
				</div>
				<div class="flex min-w-0 items-baseline gap-3 truncate text-sm">
					<span v-for="(p, k) in heading" :key="k" class="truncate">
						<span v-if="p.label" class="text-ink-gray-5">{{ p.label }}</span>
						<span class="ml-1 text-ink-gray-7">{{ p.value }}</span>
					</span>
					<span v-if="subtitle && !level.point" class="truncate text-ink-gray-5">{{
						subtitle
					}}</span>
				</div>
			</div>
			<Button
				v-if="answer?.list_view"
				variant="ghost"
				size="sm"
				icon="lucide-external-link"
				:aria-label="__('Open in list')"
				:tooltip="__('Open in list')"
				data-open-list
				@click="open_in_list"
			/>
			<Button
				variant="ghost"
				size="sm"
				icon="lucide-x"
				:aria-label="__('Close')"
				:tooltip="__('Close')"
				data-rows-close
				@click="emit('close')"
			/>
		</div>

		<div class="flex min-h-0 flex-1 flex-col px-4 pb-3">
			<ResultState
				v-if="error"
				:kind="
					level.point?.others
						? 'empty'
						: /permission|not permitted|access|^You cannot read /i.test(error)
						? 'refused'
						: 'failed'
				"
				:message="
					level.point?.others ||
					/permission|not permitted|access|^You cannot read /i.test(error)
						? __('No rows to show')
						: ''
				"
				:detail="error"
				:actions="level.point?.others ? [] : null"
				@action="(k) => k === 'retry' && load(0)"
			/>
			<!-- a formula: its parts, each a step further -->
			<div v-else-if="kind === 'formula'" class="flex flex-col gap-2" data-formula>
				<p class="text-p-sm text-ink-gray-6">
					{{ answer.formula_text || answer.formula }} ·
					{{ format(answer.value, answer.column || { fieldtype: "Float" }) }}
				</p>
				<Button
					v-for="part in answer.parts"
					:key="part.metric"
					class="justify-between"
					:label="part.label || part.metric"
					icon-right="lucide-chevron-right"
					@click="open_part(part)"
				/>
			</div>
			<ResultView
				v-else
				:columns="table_columns"
				:rows="rows"
				:state="table_state"
				:message="__('No rows')"
				:total="answer ? answer.total : null"
				:total_capped="!!answer?.total_capped"
				:doctype="kind === 'doctype' ? answer.doctype : null"
				:more_loading="loading && rows.length > 0"
				@more="load(rows.length)"
			/>
		</div>
	</aside>
</template>
