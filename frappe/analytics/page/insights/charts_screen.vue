<script setup>
// The charts list, /desk/insights/charts: every chart the user may read, as frappe-ui's List draws
// one (grammar N2: the product's words, not Desk's raw list). Each row says its type, what it
// reads, who changed it and when, and the dashboards it is a card on; a click opens it; its ⋯ holds
// the chart page's own actions (chart_actions.js). Search asks the server; a column head sorts.
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { Alert, Button, call, Dropdown, TextInput } from "frappe-ui";
import { List, ListCell, ListHeader, ListHeaderCellSort, ListRow, ListRows } from "frappe-ui/list";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "./errors.js";

import {
	chart_menu,
	chart_permissions,
	dropdown_groups,
	duplicate_chart,
} from "./chart_actions.js";
import ChartDialogs from "./chart_dialogs.vue";
import { relative_time } from "./dates.js";
import { chart_href, dashboard_href, explore_href, go } from "./explore_link.js";
import AddToDashboard from "./explore/add_to_dashboard.vue";
import { made_from_spec } from "./explore/made_from.js";
import ResultState from "./builder_shell/result_state.vue";

defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();

// a page of the newest first; a search reads the server, so a chart past the page is found
const PAGE = 200;
const charts = ref(null);
const more = ref(false);
const error = ref("");
const search = ref("");
let asked = 0;

async function load() {
	const mine = ++asked;
	error.value = "";
	try {
		const q = search.value.trim();
		const rows = await call("frappe.client.get_list", {
			doctype: "Chart",
			fields: ["name", "chart_name", "chart_type", "spec", "modified", "modified_by"],
			filters: q ? [["chart_name", "like", `%${q}%`]] : [],
			order_by: "modified desc",
			limit_page_length: PAGE + 1,
		});
		const used = rows.length
			? await call("frappe.client.get_list", {
					doctype: "Dashboard",
					fields: ["name", "dashboard_name", "`tabDashboard Item`.chart as chart"],
					filters: [["Dashboard Item", "chart", "in", rows.map((r) => r.name)]],
					limit_page_length: 0,
			  })
			: [];
		if (mine !== asked) return;
		const on = new Map();
		for (const d of used || []) {
			const list = on.get(d.chart) || [];
			if (!list.some((x) => x.name === d.name)) list.push(d);
			on.set(d.chart, list);
		}
		more.value = rows.length > PAGE;
		charts.value = rows.slice(0, PAGE).map((r) => ({
			name: r.name,
			title: r.chart_name || r.name,
			chart_type: r.chart_type,
			source: source_of(r.spec),
			modified: r.modified,
			modified_by: host.full_name?.(r.modified_by) || r.modified_by,
			dashboards: on.get(r.name) || [],
		}));
	} catch (e) {
		if (mine !== asked) return;
		charts.value = charts.value || [];
		error.value = error_text(e, __);
	}
}
function source_of(spec) {
	try {
		return made_from_spec(JSON.parse(spec || "{}"), __)
			.map((m) => __(m.label))
			.join(", ");
	} catch {
		return "";
	}
}
let typed = null;
watch(search, () => {
	clearTimeout(typed);
	typed = setTimeout(load, 250);
});
onBeforeUnmount(() => clearTimeout(typed));
load();

// -- sorting, by a column head

const TYPE_WORDS = {
	Number: __("Number"),
	Line: __("Line"),
	Bar: __("Bar"),
	Row: __("Row"),
	Donut: __("Pie"),
	Table: __("Table"),
	List: __("List"),
};
const sort = ref({ by: "modified", order: "desc" });
const sort_value = {
	title: (c) => c.title.toLowerCase(),
	type: (c) => TYPE_WORDS[c.chart_type] || c.chart_type,
	source: (c) => c.source.toLowerCase(),
	modified: (c) => c.modified,
	used: (c) => c.dashboards.length,
};
const sorted = computed(() => {
	const rows = [...(charts.value || [])];
	const value = sort_value[sort.value.by];
	const sign = sort.value.order === "asc" ? 1 : -1;
	return rows.sort((a, b) => {
		const x = value(a);
		const y = value(b);
		return (x < y ? -1 : x > y ? 1 : 0) * sign;
	});
});
const dir = (by) => (sort.value.by === by ? sort.value.order : null);
function toggle_sort(by) {
	sort.value =
		sort.value.by === by
			? { by, order: sort.value.order === "asc" ? "desc" : "asc" }
			: { by, order: by === "modified" || by === "used" ? "desc" : "asc" };
}

// -- a row: open it, and its menu

const open_chart = (c) => go(host, chart_href(c.name));
const may = ref({}); // chart name -> chart_permissions' answer, asked when its menu opens
function menu_for(c) {
	return dropdown_groups(
		chart_menu(
			{
				may: may.value[c.name] || null,
				on: {
					rename: () => dialogs.value?.rename(c_with_modified(c)),
					duplicate: () => duplicate(c),
					add: () => (adding.value = { chart: c, anchor: anchors[c.name] || null }),
					copy_link: () => copy_link(c),
					remove: () => dialogs.value?.remove(c),
				},
			},
			__
		)
	);
}
const anchors = {};
function opened(c, open) {
	if (open && !may.value[c.name])
		chart_permissions(c.name)
			.then((p) => (may.value = { ...may.value, [c.name]: p }))
			.catch(() => null);
}
const c_with_modified = (c) => ({ name: c.name, title: c.title, modified: c.modified });

const dialogs = ref(null);
const adding = ref(null);
async function duplicate(c) {
	try {
		const name = await duplicate_chart(c.name, __);
		go(host, chart_href(name));
	} catch (e) {
		host.notify?.(error_text(e, __), "red");
	}
}
async function copy_link(c) {
	const link = `${host.base_url || window.location.origin}${chart_href(c.name)}`;
	try {
		await navigator.clipboard.writeText(link);
		host.notify?.(__("Link copied"), "green");
	} catch {
		host.notify?.(link, "blue");
	}
}
// where a chart went, with a way there
const note = ref(null);
function added(c, dashboard) {
	const on = c.dashboards || [];
	if (!on.some((d) => d.name === dashboard))
		c.dashboards = [...on, { name: dashboard, dashboard_name: dashboard }];
	note.value = {
		text: __("{0} is on {1}", [c.title, dashboard]),
		action: {
			label: __("Open {0}", [dashboard]),
			onClick: () => go(host, dashboard_href(dashboard)),
		},
	};
}
function renamed({ name, title, modified }) {
	const c = charts.value?.find((x) => x.name === name);
	if (c) Object.assign(c, { title, modified });
}
function deleted(name) {
	charts.value = (charts.value || []).filter((c) => c.name !== name);
}

// -- the page head

emit("title", __("Charts"));
emit("actions", [
	{
		label: __("New Chart"),
		icon: "plus",
		kind: "primary",
		onClick: () => go(host, explore_href({})),
	},
]);

const count_words = computed(() => {
	const n = charts.value?.length || 0;
	if (more.value) return __("The {0} changed last", [n]);
	return n === 1 ? __("1 chart") : __("{0} charts", [n]);
});
const used_words = (c) =>
	c.dashboards.length === 0
		? "–"
		: c.dashboards.length === 1
		? c.dashboards[0].dashboard_name || c.dashboards[0].name
		: __("{0} and {1} more", [
				c.dashboards[0].dashboard_name || c.dashboards[0].name,
				c.dashboards.length - 1,
		  ]);
const when = (value) => relative_time(value, host.locale, host.timezone);
const CHART_ICONS = {
	Number: "lucide-hash",
	Line: "lucide-chart-line",
	Bar: "lucide-chart-column",
	Row: "lucide-chart-bar",
	Donut: "lucide-chart-pie",
	Table: "lucide-table-2",
	List: "lucide-list",
};
</script>

<template>
	<div class="h-full overflow-y-auto bg-surface-base" data-charts="root">
		<div class="mx-auto flex max-w-5xl flex-col gap-4 px-4 py-6">
			<div class="flex flex-wrap items-center justify-between gap-3">
				<TextInput
					v-model="search"
					class="w-full sm:w-72"
					type="search"
					:placeholder="__('Search charts by name')"
					:aria-label="__('Search charts by name')"
					data-charts="search"
				>
					<template #prefix>
						<span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" />
					</template>
				</TextInput>
				<span v-if="charts" class="text-sm text-ink-gray-5" data-charts="count">
					{{ count_words }}
				</span>
			</div>

			<Alert
				v-if="note"
				theme="green"
				:title="note.text"
				:primary-action="note.action"
				dismissible
				data-charts="note"
				@dismiss="note = null"
			/>
			<ResultState
				v-if="error"
				kind="failed"
				:message="__('The charts could not be read')"
				:detail="error"
				:actions="[{ key: 'retry', label: __('Retry'), icon: 'lucide-rotate-cw' }]"
				@action="load"
			/>
			<p
				v-else-if="charts && !charts.length"
				class="text-p-base text-ink-gray-5"
				data-charts="empty"
			>
				{{
					search.trim()
						? __('No chart named "{0}"', [search.trim()])
						: __(
								"No charts yet. Explore a DocType and save what you build as a chart."
						  )
				}}
			</p>
			<div
				v-else-if="charts"
				class="overflow-x-auto rounded border border-outline-gray-1"
				data-charts="list"
			>
				<List
					class="w-full min-w-[44rem] list-row-px-3"
					:columns="[
						'minmax(0,1.6fr)',
						'6rem',
						'minmax(0,1fr)',
						'12rem',
						'minmax(0,1fr)',
						'2.5rem',
					]"
				>
					<ListHeader>
						<ListHeaderCellSort
							:direction="dir('title')"
							@click="toggle_sort('title')"
							>{{ __("Title") }}</ListHeaderCellSort
						>
						<ListHeaderCellSort
							:direction="dir('type')"
							@click="toggle_sort('type')"
							>{{ __("Type") }}</ListHeaderCellSort
						>
						<ListHeaderCellSort
							:direction="dir('source')"
							@click="toggle_sort('source')"
							>{{ __("Reads") }}</ListHeaderCellSort
						>
						<ListHeaderCellSort
							:direction="dir('modified')"
							@click="toggle_sort('modified')"
							>{{ __("Changed") }}</ListHeaderCellSort
						>
						<ListHeaderCellSort
							:direction="dir('used')"
							@click="toggle_sort('used')"
							>{{ __("On dashboards") }}</ListHeaderCellSort
						>
						<ListCell
							><span class="sr-only">{{ __("Actions") }}</span></ListCell
						>
					</ListHeader>
					<ListRows :items="sorted" :item-key="(c) => c.name" v-slot="{ item, value }">
						<ListRow
							:value="value"
							:data-chart-row="item.name"
							@click="open_chart(item)"
						>
							<ListCell class="gap-2">
								<span
									:class="CHART_ICONS[item.chart_type] || 'lucide-chart-column'"
									class="size-4 shrink-0 text-ink-gray-5"
									aria-hidden="true"
								/>
								<a
									:href="chart_href(item.name)"
									class="truncate text-ink-gray-8"
									:title="item.title"
									@click.prevent.stop="open_chart(item)"
									>{{ item.title }}</a
								>
							</ListCell>
							<ListCell class="text-ink-gray-6">{{
								TYPE_WORDS[item.chart_type] || item.chart_type
							}}</ListCell>
							<ListCell class="text-ink-gray-6">
								<span class="truncate" :title="item.source">{{
									item.source || "–"
								}}</span>
							</ListCell>
							<ListCell class="text-ink-gray-6">
								<span class="truncate"
									>{{ item.modified_by }} · {{ when(item.modified) }}</span
								>
							</ListCell>
							<ListCell class="text-ink-gray-6">
								<a
									v-if="item.dashboards.length === 1"
									:href="dashboard_href(item.dashboards[0].name)"
									class="truncate hover:underline"
									@click.prevent.stop="
										go(host, dashboard_href(item.dashboards[0].name))
									"
									>{{ used_words(item) }}</a
								>
								<span
									v-else
									class="truncate"
									:title="
										item.dashboards.length
											? item.dashboards
													.map((d) => d.dashboard_name || d.name)
													.join(', ')
											: __('On no dashboard you can read')
									"
									>{{ used_words(item) }}</span
								>
							</ListCell>
							<ListCell class="justify-end" @click.stop>
								<Dropdown
									:options="menu_for(item)"
									align="end"
									@update:open="(o) => opened(item, o)"
								>
									<template #default="{ ...attrs }">
										<Button
											v-bind="attrs"
											variant="ghost"
											icon="lucide-ellipsis"
											:aria-label="__('Actions for {0}', [item.title])"
											:ref="(b) => b && (anchors[item.name] = b.$el || b)"
										/>
									</template>
								</Dropdown>
							</ListCell>
						</ListRow>
					</ListRows>
				</List>
			</div>
		</div>
		<ChartDialogs ref="dialogs" @renamed="renamed" @deleted="deleted" />
		<AddToDashboard
			v-if="adding"
			:anchor="adding.anchor"
			:charts="[adding.chart.name]"
			stay
			@added="(d) => added(adding.chart, d)"
			@close="adding = null"
		/>
	</div>
</template>
