<script setup>
// /desk/insights: where a user starts. Home asks "what do you want to look at?": one box that
// finds a DocType, a dashboard or a chart; then the DocTypes the user works with,
// each one click into Explore; their dashboards; recent charts; last the numbers the team tracks.
// Every list comes from frappe.analytics.page.insights.api.get_home, and a search's DocTypes from get_sources
// (Explore's own list); both leave out what the user may not read.
import { computed, onMounted, ref, watch } from "vue";
import { Button, call, ItemListRow, LoadingIndicator, Skeleton, TextInput } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import ResultState from "./builder_shell/result_state.vue";
import ListTable from "./list_table.vue";
import { CHART_ICONS, chart_type_word } from "./chart_kinds.js";
import { relative_time } from "./dates.js";
import { error_text } from "./errors.js";
import { metric_icon } from "./builder_shell/saved_metrics.js";
import { doctype_words, find_doctypes } from "./doctype_groups.js";
import { home_options, home_placeholder, home_start } from "./home_search.js";
import {
	chart_href,
	dashboard_door,
	explore_href,
	explore_intent,
	go,
	metric_href,
} from "./explore_link.js";
import MetricTile from "./metric_tile.vue";
import NewDashboardDialog from "./new_dashboard_dialog.vue";

const emit = defineEmits(["title", "actions"]);

const host = useHost();

const TILES_SHOWN = 4;

const home = ref(null);
const load_error = ref(null);
const text = ref("");
const searching = ref(false);
const denied = ref(new Set());

// below `sm` the box says the short form, as list_table.vue drops its columns there
const narrow = ref(false);
const placeholder = computed(() => home_placeholder(narrow.value, __));
onMounted(() => {
	emit("title", __("Insights"));
	load();
	const sm = window.matchMedia("(min-width: 640px)");
	narrow.value = !sm.matches;
	sm.addEventListener?.("change", () => (narrow.value = !sm.matches));
});

// the DocTypes a search finds, as Explore's lists find them: asked once, on the first search
let sources = null;
function load_sources() {
	sources ??= call("frappe.analytics.page.insights.api.get_sources").catch((e) => {
		sources = null;
		throw e;
	});
	return sources;
}

async function load(search = "") {
	try {
		const [answer, doctypes] = await Promise.all([
			call("frappe.analytics.page.insights.api.get_home", { text: search }),
			search ? load_sources() : null,
		]);
		if (doctypes) answer.sources = doctypes;
		if (search !== text.value.trim()) return; // a later search is on its way
		search_error.value = "";
		if (search) results.value = answer;
		else {
			home.value = answer;
			report_actions();
		}
		load_error.value = null;
	} catch (e) {
		// a failed search says so under the box; only the home's own lists failing takes the page
		if (search) {
			if (search === text.value.trim()) search_error.value = error_text(e, __);
			return;
		}
		load_error.value = error_text(e, __) || __("The server did not answer. Try again.");
	} finally {
		searching.value = false;
	}
}

// What the box finds as the user types; the home page's own lists stay as they were
const results = ref(null);
const search_error = ref("");
const active = ref(0);
let search_timer = null;
watch(text, (value) => {
	clearTimeout(search_timer);
	active.value = 0;
	if (!value.trim()) {
		results.value = null;
		searching.value = false;
		return;
	}
	searching.value = true;
	search_timer = setTimeout(() => load(value.trim()), 200);
});

// one list for the keyboard: DocTypes, metrics, dashboards and charts, in that order for every
// word, each ranked as a picker ranks (home_search.js)
const options = computed(() => {
	const r = text.value.trim() && results.value;
	if (!r) return [];
	return home_options(
		[
			{
				label: __("Explore"),
				shown: 5,
				// in find_doctypes' order: the ones the person works with first
				ranked: true,
				// a Dataset that holds the words leads: the few named tables, before the many DocTypes
				items: [
					...(r.sources?.datasets || [])
						.filter((d) =>
							d.name.toLowerCase().includes(text.value.trim().toLowerCase())
						)
						.map((d) => ({
							key: `dataset:${d.name}`,
							icon: "lucide-database",
							label: d.name,
							hint: __("Dataset"),
							href: explore_href({ dataset: d.name }),
							go: () => open_explore({ dataset: d.name }),
						})),
					...find_doctypes(r.sources, text.value).map((d) => ({
						key: `doctype:${d.name}`,
						icon: "lucide-table",
						label: d.label || __(d.name),
						hint: __("See its rows, group and chart them"),
						hint_searched: false,
						...doctype_words(d),
						href: explore_href({ doctype: d.name }),
						go: () => open_explore({ doctype: d.name }),
					})),
				],
			},
			{
				label: __("Metrics"),
				shown: 6,
				items: (r.metrics || []).map((m) => ({
					key: `metric:${m.name}`,
					icon: metric_icon(m),
					label: m.metric_name || m.name,
					hint: m.doctype
						? __("Metric of {0}", [__(m.doctype)])
						: m.dataset
						? __("Metric of {0}", [m.dataset])
						: __("Formula"),
					// the server finds a metric by its description too
					terms: m.description || "",
					href: metric_href(m.name),
					go: () => go(host, metric_href(m.name)),
				})),
			},
			{
				label: __("Dashboards"),
				items: r.dashboards.map((d) => ({
					key: `dashboard:${d.name}`,
					icon: d.desk_view ? "lucide-external-link" : "lucide-layout-dashboard",
					label: __(d.dashboard_name || d.name),
					hint: chart_count(d),
					hint_searched: false,
					href: dashboard_door(d),
					go: () => open_dashboard(d),
				})),
			},
			{
				label: __("Charts"),
				shown: 6,
				items: r.charts.map((c) => ({
					key: `chart:${c.name}`,
					icon: CHART_ICONS[c.chart_type] || "lucide-chart-column",
					label: c.title || c.name,
					hint: chart_type_word(c.chart_type),
					hint_searched: false,
					href: chart_href(c.name),
					go: () => open_chart(c),
				})),
			},
		],
		text.value
	);
});

// a new list starts on the name as typed, wherever its group sits
watch(options, (now) => (active.value = home_start(now, text.value)));

function on_key(event) {
	const count = options.value.length;
	if (event.key === "ArrowDown" && count) {
		event.preventDefault();
		active.value = (active.value + 1) % count;
	} else if (event.key === "ArrowUp" && count) {
		event.preventDefault();
		active.value = (active.value - 1 + count) % count;
	} else if (event.key === "Escape") {
		text.value = "";
	} else if (event.key === "Enter") {
		event.preventDefault();
		if (searching.value) return;
		options.value[active.value]?.go();
	}
}

function pick(event, option) {
	if (option.href) return follow(event, option.go);
	event.preventDefault();
	option.go();
}

function report_actions() {
	const actions = [];
	if (home.value?.can_create_dashboard)
		actions.push({ label: __("New Dashboard"), onClick: () => (creating.value = true) });
	actions.push({ label: __("Explore a DocType"), onClick: () => open_explore({}) });
	emit("actions", actions);
}

// home shows a few of each; "All …" opens the list of them all, with its search and order
const DASHBOARDS_SHOWN = 8;
const shown_dashboards = computed(() => (home.value?.dashboards || []).slice(0, DASHBOARDS_SHOWN));

const metrics = computed(() =>
	(home.value?.metrics || []).filter((m) => !denied.value.has(m.name))
);
const shown_metrics = computed(() => metrics.value.slice(0, TILES_SHOWN));

function deny(name) {
	denied.value = new Set([...denied.value, name]);
}

// home's cards are links: a plain click routes in place, Ctrl, Shift or middle click opens a tab
function follow(event, then) {
	event.stopPropagation();
	if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
	event.preventDefault();
	then();
}
const open_explore = (target) => {
	// a DocType picked here starts fresh, and Explore asked for here shows its sources: work left
	// unsaved is offered, not laid over them
	if (!target.filters && !target.metric)
		explore_intent(target.dataset ? `Dataset:${target.dataset}` : target.doctype || null, {
			fresh: true,
		});
	go(host, explore_href(target));
};
const open_dashboard = (dashboard) => go(host, dashboard_door(dashboard));
const open_chart = (chart) => go(host, chart_href(chart.name));
const CHARTS_LIST = "/desk/insights/charts";
const DASHBOARDS_LIST = "/desk/insights/dashboards";
const METRICS_LIST = "/desk/insights/metrics";

const creating = ref(false);

function retry() {
	load_error.value = null;
	home.value = null;
	load();
}

const when = (value) => relative_time(value, host.locale, host.timezone);
const number = (n) => (host.format ? host.format(n, { fieldtype: "Float", precision: 0 }) : n);
// a capped count is "at least": Desk's list view reads 1001 as "1,000+"
const rows = (count, capped) =>
	capped
		? __("{0}+ rows", [number(count - 1)])
		: count === 1
		? __("1 row")
		: __("{0} rows", [number(count)]);

// the charts the user can compute, and of how many when some are not theirs to see
// one drawn by Desk's own view says it opens there (critic 5 #11)
function chart_count({ charts, usable, desk_view }) {
	const count =
		usable < charts
			? __("{0} charts, {1} you can read", [charts, usable])
			: charts === 1
			? __("1 chart")
			: __("{0} charts", [charts]);
	return desk_view ? __("{0}, in Desk", [count]) : count;
}

const first_time = computed(() => home.value && !home.value.dashboards.length);

// the recent charts: the charts list's own table, its head and its columns' words, fitted to their
// values as that list's are (critic 5 #26: one look for every list)
const CHART_COLUMNS = [
	{ key: "title", label: __("Title") },
	{
		key: "type",
		label: __("Type"),
		phone: false,
		measure: (c) => chart_type_word(c.chart_type),
	},
	{
		key: "modified",
		label: __("Changed"),
		measure: (c) => changed(c),
	},
];
const changed = (c) => `${c.modified_by} · ${when(c.modified)}`;

const CARD =
	"flex min-w-0 items-center gap-3 rounded-4 border border-outline-gray-1 bg-surface-elevation-2 px-4 py-3 text-left transition-colors hover:border-outline-gray-3 focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4";
</script>

<template>
	<div class="h-full overflow-y-auto">
		<div class="mx-auto flex max-w-6xl flex-col gap-8 px-4 pb-12 pt-4">
			<!-- the one box: finds a DocType, a dashboard or a chart -->
			<div class="flex flex-col gap-2">
				<div class="flex items-center gap-2">
					<TextInput
						v-model="text"
						class="flex-1"
						size="lg"
						type="text"
						role="combobox"
						:aria-expanded="options.length > 0"
						aria-controls="insights-home-results"
						:placeholder="placeholder"
						:aria-label="__('Find a DocType, metric, dashboard or chart')"
						@keydown="on_key"
					>
						<template #prefix>
							<span
								class="lucide-search size-4 text-ink-gray-5"
								aria-hidden="true"
							/>
						</template>
						<template #suffix>
							<LoadingIndicator v-if="searching" class="size-4 text-ink-gray-4" />
						</template>
					</TextInput>
				</div>

				<ul
					v-if="options.length"
					id="insights-home-results"
					role="listbox"
					class="flex flex-col rounded-4 border border-outline-gray-1 bg-surface-elevation-2 p-1"
				>
					<template v-for="(option, i) in options" :key="option.key">
						<li
							v-if="i === 0 || options[i - 1].group !== option.group"
							role="presentation"
							class="flex h-7 items-center px-2 text-sm-medium leading-tighter text-ink-gray-4"
						>
							{{ option.group }}
						</li>
						<li role="option" :aria-selected="i === active">
							<ItemListRow
								as="a"
								:href="option.href || '#'"
								:active="i === active"
								@mouseenter="active = i"
								@click="pick($event, option)"
							>
								<template #prefix>
									<span
										:class="option.icon"
										class="size-4 text-ink-gray-5"
										aria-hidden="true"
									/>
								</template>
								<span class="block truncate">{{ option.label }}</span>
								<template
									v-if="option.key.startsWith('doctype:') ? i === active : true"
									#suffix
								>
									<span class="truncate text-sm text-ink-gray-5">{{
										option.hint
									}}</span>
								</template>
							</ItemListRow>
						</li>
					</template>
				</ul>
				<p
					v-else-if="text.trim() && search_error && !searching"
					class="px-1 text-p-sm text-ink-red-4"
					role="alert"
				>
					{{ search_error }}
				</p>
				<p
					v-else-if="text.trim() && results && !searching"
					class="px-1 text-p-sm text-ink-gray-5"
				>
					{{ __("Nothing matches “{0}”.", [text.trim()]) }}
				</p>
			</div>

			<ResultState
				v-if="load_error"
				kind="failed"
				:message="__('Insights could not load')"
				:detail="load_error"
				data-home="failed"
				@action="(k) => k === 'retry' && retry()"
			/>

			<template v-else-if="home">
				<section class="flex flex-col gap-3">
					<div class="flex flex-col gap-1">
						<h2 class="text-lg font-semibold text-ink-gray-8">{{ __("Explore") }}</h2>
						<p class="text-p-base text-ink-gray-6">
							{{
								first_time
									? __(
											"Start here: open something you work with, see its rows, group them and save a chart."
									  )
									: __(
											"Open a DocType to see its rows, group them and make a chart."
									  )
							}}
						</p>
					</div>
					<div class="grid grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] gap-4">
						<a
							v-for="doctype in home.doctypes"
							:key="doctype.name"
							:href="explore_href({ doctype: doctype.name })"
							:class="CARD"
							@click="follow($event, () => open_explore({ doctype: doctype.name }))"
						>
							<span
								class="grid size-8 shrink-0 place-items-center rounded-4 bg-surface-gray-2"
								aria-hidden="true"
							>
								<span class="lucide-table size-4 text-ink-gray-6" />
							</span>
							<span class="flex min-w-0 flex-col gap-1">
								<span class="truncate text-base-medium text-ink-gray-8">{{
									__(doctype.name)
								}}</span>
								<span class="truncate text-sm text-ink-gray-5">{{
									rows(doctype.count, doctype.capped)
								}}</span>
							</span>
							<span
								class="lucide-chevron-right ml-auto size-4 shrink-0 text-ink-gray-4"
								aria-hidden="true"
							/>
						</a>
						<a
							v-for="d in home.datasets || []"
							:key="`dataset:${d.name}`"
							:href="explore_href({ dataset: d.name })"
							:class="CARD"
							data-home="dataset"
							@click="follow($event, () => open_explore({ dataset: d.name }))"
						>
							<span
								class="grid size-8 shrink-0 place-items-center rounded-4 bg-surface-gray-2"
								aria-hidden="true"
							>
								<span class="lucide-database size-4 text-ink-gray-6" />
							</span>
							<span class="flex min-w-0 flex-col gap-1">
								<span class="truncate text-base-medium text-ink-gray-8">{{
									d.name
								}}</span>
								<span class="truncate text-sm text-ink-gray-5">{{
									__("Dataset")
								}}</span>
							</span>
							<span
								class="lucide-chevron-right ml-auto size-4 shrink-0 text-ink-gray-4"
								aria-hidden="true"
							/>
						</a>
						<a
							:href="explore_href({})"
							:class="CARD"
							@click="follow($event, () => open_explore({}))"
						>
							<span
								class="grid size-8 shrink-0 place-items-center rounded-4 bg-surface-gray-2"
								aria-hidden="true"
							>
								<span class="lucide-plus size-4 text-ink-gray-6" />
							</span>
							<span class="flex min-w-0 flex-col gap-1">
								<span class="truncate text-base-medium text-ink-gray-8">{{
									__("Another DocType")
								}}</span>
								<span class="truncate text-sm text-ink-gray-5">{{
									__("Pick from all you can read")
								}}</span>
							</span>
						</a>
					</div>
				</section>

				<section class="flex flex-col gap-3">
					<div class="flex h-7 items-center justify-between gap-2">
						<h2 class="text-lg font-semibold text-ink-gray-8">
							{{ __("Dashboards") }}
						</h2>
						<div class="flex items-center gap-2">
							<Button
								variant="ghost"
								:label="__('All dashboards')"
								icon-right="lucide-arrow-right"
								data-home="all-dashboards"
								@click="go(host, DASHBOARDS_LIST)"
							/>
							<Button
								v-if="home.can_create_dashboard"
								icon-left="lucide-plus"
								:label="__('New Dashboard')"
								@click="creating = true"
							/>
						</div>
					</div>
					<div
						v-if="home.dashboards.length"
						class="grid grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] gap-4"
					>
						<a
							v-for="dashboard in shown_dashboards"
							:key="dashboard.name"
							:href="dashboard_door(dashboard)"
							:class="CARD"
							@click="follow($event, () => open_dashboard(dashboard))"
						>
							<span
								class="grid size-8 shrink-0 place-items-center rounded-4 bg-surface-gray-2"
								aria-hidden="true"
							>
								<span
									:class="
										dashboard.desk_view
											? 'lucide-external-link'
											: 'lucide-layout-dashboard'
									"
									class="size-4 text-ink-gray-6"
								/>
							</span>
							<span class="flex min-w-0 flex-col gap-1">
								<span class="truncate text-base-medium text-ink-gray-8">
									{{ __(dashboard.dashboard_name || dashboard.name) }}
								</span>
								<span class="truncate text-sm text-ink-gray-5">
									{{ chart_count(dashboard) }} · {{ when(dashboard.modified) }}
								</span>
							</span>
						</a>
					</div>
					<!-- S3: an empty section says what that means, in one grey line -->
					<p v-else class="text-p-base text-ink-gray-5" data-home="no-dashboards">
						{{
							home.can_create_dashboard
								? __(
										"No dashboards yet. Make a chart in Explore and add it to a dashboard, or start one with New Dashboard."
								  )
								: __("No dashboards you can read yet.")
						}}
					</p>
				</section>

				<section v-if="home.charts.length" class="flex flex-col gap-3">
					<div class="flex h-7 items-center justify-between gap-2">
						<h2 class="text-lg font-semibold text-ink-gray-8">
							{{ __("Recent charts") }}
						</h2>
						<Button
							variant="ghost"
							:label="__('All charts')"
							icon-right="lucide-arrow-right"
							data-home="all-charts"
							@click="go(host, CHARTS_LIST)"
						/>
					</div>
					<ListTable
						:columns="CHART_COLUMNS"
						:rows="home.charts"
						:href="(c) => chart_href(c.name)"
						data-home="charts"
						@open="open_chart"
					>
						<template #cell-title="{ row }">
							<span
								:class="CHART_ICONS[row.chart_type] || 'lucide-chart-column'"
								class="size-4 shrink-0 text-ink-gray-5"
								aria-hidden="true"
							/>
							<span class="truncate">{{ row.title || row.name }}</span>
						</template>
						<template #cell-type="{ row }">{{
							chart_type_word(row.chart_type)
						}}</template>
						<template #cell-modified="{ row, cut }">
							<span class="truncate" :title="changed(row)">{{
								cut(changed(row))
							}}</span>
						</template>
					</ListTable>
				</section>

				<section v-if="metrics.length" class="flex flex-col gap-3">
					<div class="flex items-start justify-between gap-2">
						<div class="flex flex-col gap-1">
							<h2 class="text-lg font-semibold text-ink-gray-8">
								{{ __("Numbers your team tracks") }}
							</h2>
							<p class="text-p-base text-ink-gray-6">
								{{
									__(
										"Defined once and certified. Click one to open it, with its rows."
									)
								}}
							</p>
						</div>
						<Button
							variant="ghost"
							:label="__('All metrics')"
							icon-right="lucide-arrow-right"
							data-home="all-metrics"
							@click="go(host, METRICS_LIST)"
						/>
					</div>
					<div class="grid grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] gap-4">
						<MetricTile
							v-for="metric in shown_metrics"
							:key="metric.name"
							:metric="metric"
							@denied="deny"
							@open="(m) => go(host, metric_href(m.name))"
						/>
					</div>
				</section>
			</template>

			<div
				v-else
				class="grid grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] gap-4"
				aria-busy="true"
			>
				<Skeleton v-for="n in 8" :key="n" class="h-16 rounded-4" />
			</div>
		</div>
		<NewDashboardDialog v-model:open="creating" />
	</div>
</template>
