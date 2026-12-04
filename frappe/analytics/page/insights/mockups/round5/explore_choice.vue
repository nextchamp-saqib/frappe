<script setup>
// Choice 25 (ticket 179): a Dataset as a thing to explore. Home and Explore's source picker offer
// it beside the DocTypes; Explore of it works as on a DocType (a Link column's fields are reached
// as a Link field's are), and differs in three things: its rows are read from its query each
// time, a row is not a document to open, and a reader is gated by its role list. The ideas:
//   A  a group of their own in the picker, as Metrics have; on home, among the DocTypes by use
//   B  no group anywhere: listed beside the DocType its query reads, told apart by its icon only
//   C  a place of their own: "Datasets…" at the end of the picker, a Datasets row on home
// Seen as Meera (Projects User, a reader), Ravi (without it) or a System Manager.
import { computed, ref, watch } from "vue";
import { Button, Popover, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import ResultState from "../../builder_shell/result_state.vue";
import Section from "../../builder_shell/section.vue";
import StepPicker from "../../builder_shell/step_picker.vue";
import { field_icon } from "../../builder_shell/use_field_picker.js";
import { refused_detail, refused_ways } from "../../explore_link.js";
import ListTable from "../../list_table.vue";
import Frame4 from "../round4/frame4.vue";
import Page5 from "./page5.vue";
import { DATASETS, cell } from "./sample5.js";

const props = defineProps({ idea: { type: String, required: true } });

const CASES = [
	{ value: "home", label: __("Home") },
	{ value: "picker", label: __("Explore's source picker") },
	{ value: "explore", label: __("Explore a Dataset") },
	{ value: "fails", label: __("Its query fails") },
];
const which = ref("home");
const VIEWERS = [
	{ value: "meera", label: __("Meera, a Projects User") },
	{ value: "ravi", label: __("Ravi, without it") },
	{ value: "admin", label: __("A System Manager") },
];
const viewer = ref("meera");
const reads = computed(() => viewer.value !== "ravi");
const NAME = __("Open Assignments");

// ---- home: the often explored, as home lists them; the Dataset is the third most used
const CARD =
	"flex min-w-0 items-center gap-3 rounded-4 border border-outline-gray-1 bg-surface-elevation-2 px-4 py-3 text-left transition-colors hover:border-outline-gray-3 focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4";
const OFTEN = [
	{ name: "Contact", rows: "1,000+ rows" },
	{ name: "ToDo", rows: "1,000+ rows" },
	{ dataset: true, name: NAME, rows: "1,284 rows" },
	{ name: "Event", rows: "412 rows" },
	{ name: "Note", rows: "96 rows" },
];
const home_cards = computed(() =>
	OFTEN.filter((c) => !c.dataset || (reads.value && props.idea !== "C")).map((c) => ({
		...c,
		sub: c.dataset && props.idea === "A" ? __("Dataset · {0}", [c.rows]) : c.rows,
	}))
);
const HOME_DATASETS = [
	{ name: NAME, sub: __("1,284 rows · reads ToDo, Comment"), mine: true },
	{ name: __("Sign Ins by Day"), sub: __("612 rows · reads Activity Log"), mine: false },
];
const home_datasets = computed(() =>
	HOME_DATASETS.filter((d) => viewer.value === "admin" || (reads.value && d.mine))
);

// ---- the source picker: DocTypes by module, the Dataset where the idea puts it
const MODULES = [
	{ module: "Contacts", doctypes: ["Address", "Contact"] },
	{ module: "Desk", doctypes: ["Event", "Note", "ToDo"] },
	{ module: "Core", doctypes: ["Activity Log", "Comment", "User"] },
];
const ds_row = (extra = {}) => ({
	key: `Dataset:${NAME}`,
	label: NAME,
	icon: "lucide-database",
	terms: "todo comment assignment",
	hint_always: true,
	...extra,
});
const dt_row = (d, extra = {}) => ({
	key: `DocType:${d}`,
	label: d,
	icon: "lucide-file-text",
	...extra,
});
const others = computed(() =>
	viewer.value === "admin"
		? [
				ds_row({
					key: "Dataset:Sign Ins by Day",
					label: __("Sign Ins by Day"),
					terms: "login activity",
				}),
		  ]
		: []
);
function source_root() {
	const often = [
		dt_row("Contact", { hint: __("Contacts") }),
		dt_row("ToDo", { hint: __("Desk") }),
	];
	const groups = [];
	if (props.idea === "A") {
		groups.push({ label: __("Often explored"), items: often });
		if (reads.value)
			groups.push({
				label: __("Datasets"),
				items: [ds_row({ hint: __("ToDo, Comment") }), ...others.value],
			});
		for (const m of MODULES)
			groups.push({ label: m.module, items: m.doctypes.map((d) => dt_row(d)) });
	} else if (props.idea === "B") {
		groups.push({
			label: __("Often explored"),
			items: reads.value ? [often[0], often[1], ds_row({ hint: __("Desk") })] : often,
		});
		for (const m of MODULES) {
			const items = [];
			for (const d of m.doctypes) {
				items.push(dt_row(d));
				if (d === "ToDo" && reads.value) items.push(ds_row({ hint: __("reads ToDo") }));
				if (d === "Activity Log" && viewer.value === "admin")
					items.push({ ...others.value[0], hint: __("reads Activity Log") });
			}
			groups.push({ label: m.module, items });
		}
	} else {
		groups.push({ label: __("Often explored"), items: often });
		for (const m of MODULES)
			groups.push({ label: m.module, items: m.doctypes.map((d) => dt_row(d)) });
		groups.push({
			label: "",
			items: [
				{
					key: "datasets",
					label: __("Datasets…"),
					icon: "lucide-database",
					hint: reads.value
						? __("{0} you can read", [1 + others.value.length])
						: __("none you can read"),
					disabled: !reads.value,
					next: () => ({
						title: __("Datasets"),
						placeholder: __("Search Datasets"),
						groups: [
							{
								label: "",
								items: [ds_row({ hint: __("ToDo, Comment") }), ...others.value],
							},
						],
					}),
				},
			],
		});
	}
	// searched, every DocType once, as Explore's search lists them; a Dataset is found by its name
	// from the top in every idea, in its own group (A, C) or among the DocTypes (B)
	const all = [...new Set(MODULES.flatMap((m) => m.doctypes))].sort().map((d) => dt_row(d));
	const datasets = reads.value ? [ds_row({ hint: __("ToDo, Comment") }), ...others.value] : [];
	const searched =
		props.idea === "B"
			? [
					{
						label: __("DocTypes"),
						items: [...all, ...datasets].sort((a, b) =>
							a.label.localeCompare(b.label)
						),
					},
			  ]
			: [
					{ label: __("DocTypes"), items: all },
					{ label: __("Datasets"), items: datasets },
			  ];
	return {
		title: __("Explore"),
		placeholder:
			props.idea === "B" ? __("Search DocTypes") : __("Search DocTypes and Datasets"),
		groups,
		searched,
	};
}
const picker_key = computed(() => `${props.idea}-${viewer.value}`);
function from_picker({ item }) {
	if (item?.key?.startsWith("Dataset:")) which.value = "explore";
}

// ---- Explore of the Dataset: grouped by a column, or a Link column's field
const ds = DATASETS.assignments;
const LINKED = {
	full_name: __("Full Name"),
	user_type: __("User Type"),
	language: __("Language"),
	time_zone: __("Time Zone"),
};
const COUNTS = {
	"assigned_to.full_name": [
		["Meera Iyer", 312],
		["Ravi Menon", 287],
		["Ana Costa", 251],
		["Jon Park", 236],
		["Li Wei", 198],
	],
	"assigned_to.user_type": [
		["System User", 1203],
		["Website User", 81],
	],
	"assigned_to.language": [
		["en", 941],
		["pt-BR", 251],
		["zh", 92],
	],
	"assigned_to.time_zone": [
		["Asia/Kolkata", 599],
		["America/Sao_Paulo", 251],
		["Asia/Shanghai", 434],
	],
	assigned_to: [
		["meera@example.com", 312],
		["ravi@example.com", 287],
		["ana@example.com", 251],
		["jon@example.com", 236],
		["li@example.com", 198],
	],
	status: [
		["Open", 963],
		["Closed", 321],
	],
	priority: [
		["Medium", 611],
		["High", 402],
		["Low", 271],
	],
	document_type: [
		["Contact", 488],
		["Event", 377],
		["Note", 260],
		["Web Page", 159],
	],
};
const group = ref("assigned_to.full_name");
const group_label = computed(() => {
	if (!group.value) return "";
	const [col, sub] = group.value.split(".");
	const c = ds.columns.find((x) => x.fieldname === col);
	return sub ? `${c.label} › ${LINKED[sub]}` : c.label;
});
const open = ref(null);
const tab = ref("Data");
function group_root() {
	const users = ds.columns.find((c) => c.fieldname === "assigned_to");
	return {
		title: __("Group by"),
		placeholder: __("Search columns"),
		hints: "always",
		groups: [
			{
				label: __("Columns"),
				items: ds.columns
					.filter((c) => c.fieldname !== "comments")
					.map((c) => ({
						key: c.fieldname,
						label: c.label,
						icon: field_icon(
							c.fieldname === "assigned_to" ? { fieldtype: "Link" } : c
						),
						into:
							c === users
								? () => ({
										title: __("Fields of {0}", [c.label]),
										placeholder: __("Search the fields of User"),
										groups: [
											{
												label: "",
												items: Object.entries(LINKED).map(
													([k, label]) => ({
														key: `assigned_to.${k}`,
														label: `${c.label} › ${label}`,
														icon: "lucide-type",
													})
												),
											},
										],
								  })
								: undefined,
					})),
			},
		],
	};
}
function open_group(el) {
	open.value = {
		anchor: el.closest("section")?.querySelector("[data-section-head]") || el,
		opener: el,
		root: group_root(),
		current: group.value
			? group.value.split(".").map((_, i, a) => a.slice(0, i + 1).join("."))
			: [],
	};
}
function open_add(e) {
	open.value = { anchor: e.anchor, opener: e.opener, root: group_root(), current: [] };
}
function picked({ item }) {
	if (item?.key && COUNTS[item.key]) group.value = item.key;
}
const grouped_rows = computed(() =>
	(COUNTS[group.value] || []).map(([g, n]) => ({ name: g, g, n }))
);
const row_columns = computed(() =>
	ds.columns.map((c) => ({
		key: c.fieldname,
		label: c.fieldname === "assigned_to" ? __("Assigned To") : c.label,
		align: c.fieldtype === "Int" ? "end" : undefined,
		format: (_, row) => cell(c, row),
	}))
);
const foot = computed(() => {
	const n = group.value ? grouped_rows.value.length : ds.total;
	const rows = n === 1 ? __("1 row") : __("{0} rows", [n.toLocaleString("en-IN")]);
	return props.idea === "A" ? __("{0} · read from its query now, in 0.21 s", [rows]) : rows;
});

// ---- its query fails: the System Manager is told why; a reader that it failed
const failed = computed(() =>
	viewer.value === "admin"
		? {
				detail: __(
					"Its query failed: Unknown column 't.allocated_to' in 'field list'. Open the Dataset to change it."
				),
				actions: [
					{ key: "open", label: __("Open the Dataset"), icon: "lucide-square-pen" },
					{ key: "retry", label: __("Retry"), icon: "lucide-rotate-cw" },
				],
		  }
		: {
				detail: __(
					"Its query could not be run. A System Manager sees why on the Dataset; the charts on it come back when it is fixed."
				),
				actions: [{ key: "retry", label: __("Retry"), icon: "lucide-rotate-cw" }],
		  }
);
watch(which, () => (open.value = null));
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-2">
			<div class="max-w-full self-start overflow-x-auto">
				<TabButtons v-model="which" :options="CASES" data-cases />
			</div>
			<div class="max-w-full self-start overflow-x-auto">
				<TabButtons v-model="viewer" :options="VIEWERS" data-viewer />
			</div>
		</div>

		<!-- home -->
		<Page5 v-if="which === 'home'" :title="__('Insights')" :height="440">
			<div class="flex min-w-0 flex-1 flex-col gap-8 overflow-auto p-4">
				<section class="flex flex-col gap-3">
					<div class="flex flex-col gap-1">
						<h2 class="text-lg font-semibold text-ink-gray-8">{{ __("Explore") }}</h2>
						<p class="text-p-base text-ink-gray-6">
							{{
								idea === "A"
									? __(
											"Open a DocType or a Dataset to see its rows, group them and make a chart."
									  )
									: __(
											"Open a DocType to see its rows, group them and make a chart."
									  )
							}}
						</p>
					</div>
					<div class="grid grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] gap-4">
						<button
							v-for="c in home_cards"
							:key="c.name"
							type="button"
							:class="CARD"
							:data-card="c.dataset ? 'dataset' : 'doctype'"
							@click="c.dataset && (which = 'explore')"
						>
							<span
								class="grid size-8 shrink-0 place-items-center rounded-4 bg-surface-gray-2"
								aria-hidden="true"
							>
								<span
									:class="c.dataset ? 'lucide-database' : 'lucide-table'"
									class="size-4 text-ink-gray-6"
								/>
							</span>
							<span class="flex min-w-0 flex-col gap-1">
								<span class="truncate text-base-medium text-ink-gray-8">{{
									c.name
								}}</span>
								<span class="truncate text-sm text-ink-gray-5">{{ c.sub }}</span>
							</span>
							<span
								class="lucide-chevron-right ml-auto size-4 shrink-0 text-ink-gray-4"
								aria-hidden="true"
							/>
						</button>
						<button type="button" :class="CARD" @click="which = 'picker'">
							<span
								class="grid size-8 shrink-0 place-items-center rounded-4 bg-surface-gray-2"
								aria-hidden="true"
							>
								<span class="lucide-plus size-4 text-ink-gray-6" />
							</span>
							<span class="flex min-w-0 flex-col gap-1">
								<span class="truncate text-base-medium text-ink-gray-8">{{
									idea === "C" ? __("Another DocType") : __("Something else")
								}}</span>
								<span class="truncate text-sm text-ink-gray-5">{{
									__("Pick from all you can read")
								}}</span>
							</span>
						</button>
					</div>
				</section>
				<section v-if="idea === 'C'" class="flex flex-col gap-3" data-home-datasets>
					<div class="flex flex-col gap-1">
						<h2 class="text-lg font-semibold text-ink-gray-8">{{ __("Datasets") }}</h2>
						<p class="text-p-base text-ink-gray-6">
							{{
								__(
									"Tables a System Manager made with a query, for rows no DocType holds."
								)
							}}
						</p>
					</div>
					<div
						v-if="home_datasets.length"
						class="grid grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] gap-4"
					>
						<button
							v-for="d in home_datasets"
							:key="d.name"
							type="button"
							:class="CARD"
							data-card="dataset"
							@click="which = 'explore'"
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
								<span class="truncate text-sm text-ink-gray-5">{{ d.sub }}</span>
							</span>
							<span
								class="lucide-chevron-right ml-auto size-4 shrink-0 text-ink-gray-4"
								aria-hidden="true"
							/>
						</button>
					</div>
					<p v-else class="text-p-base text-ink-gray-5">
						{{ __("None you can read.") }}
					</p>
				</section>
			</div>
		</Page5>

		<!-- Explore's source picker, as Explore with nothing chosen holds it -->
		<Page5 v-else-if="which === 'picker'" :title="__('Explore')" :height="560">
			<div class="flex min-w-0 flex-1 flex-col items-center overflow-auto px-4 py-8">
				<div class="w-full max-w-md">
					<ResultState
						kind="first"
						class="!h-auto !py-0"
						:message="__('What do you want to explore?')"
						:detail="
							__(
								'Pick a metric, or the records to count, sum or list. You can filter and group them next.'
							)
						"
					/>
					<div
						class="mt-4 rounded-5 border border-outline-gray-2 bg-surface-base shadow-sm"
					>
						<StepPicker
							:key="picker_key"
							:root="source_root()"
							:max_height="320"
							inline
							@pick="from_picker"
						/>
					</div>
				</div>
			</div>
		</Page5>

		<!-- Explore of the Dataset, or its lock, or its failed query -->
		<template v-else>
			<div
				v-if="idea === 'C' && reads && which === 'explore'"
				class="flex items-start gap-2 rounded-4 bg-surface-gray-2 px-3 py-2 text-p-sm text-ink-gray-7"
				data-dataset-line
			>
				<span
					class="lucide-database mt-0.5 size-4 shrink-0 text-ink-gray-5"
					aria-hidden="true"
				/>
				<span>{{
					__(
						"A Dataset: its rows are read from a query each time this opens, and they are not documents, so a row does not open one. Its writer chose who reads it."
					)
				}}</span>
			</div>
			<Frame4 v-model:tab="tab" :height="500">
				<template #result>
					<ResultState
						v-if="!reads"
						kind="refused"
						:message="__('You cannot read Dataset {0}', [NAME])"
						:detail="refused_detail(__)"
						:actions="refused_ways(__)"
					/>
					<ResultState
						v-else-if="which === 'fails'"
						kind="failed"
						:message="__('Could not read Dataset {0}', [NAME])"
						:detail="failed.detail"
						:actions="failed.actions"
					/>
					<div v-else class="flex h-full min-h-0 flex-col gap-2 p-3">
						<div class="flex items-center gap-2">
							<span class="min-w-0 truncate text-base font-medium text-ink-gray-8">{{
								group ? __("{0} by {1}", [NAME, group_label]) : NAME
							}}</span>
							<span class="flex-1" />
							<Popover v-if="idea === 'B'" side="bottom" align="end">
								<template #trigger>
									<Button
										variant="ghost"
										icon="lucide-info"
										:aria-label="__('About this source')"
										data-about
									/>
								</template>
								<template #default>
									<div class="flex w-72 flex-col gap-1.5 p-3 text-p-sm">
										<span class="text-base-medium text-ink-gray-8">{{
											NAME
										}}</span>
										<span class="text-ink-gray-6">{{
											__(
												"A Dataset: a table a System Manager made with a query, over ToDo and Comment. Its rows are read each time it opens, and a row is not a document."
											)
										}}</span>
										<span class="text-ink-gray-5">{{
											__("Read by Projects User.")
										}}</span>
									</div>
								</template>
							</Popover>
						</div>
						<ListTable
							v-if="group"
							class="min-h-0 flex-1"
							:columns="[
								{ key: 'g', label: group_label, width: 'minmax(10rem,2fr)' },
								{
									key: 'n',
									label: __('Count'),
									width: '7rem',
									align: 'end',
									format: (v) => v.toLocaleString('en-IN'),
								},
							]"
							:rows="grouped_rows"
						/>
						<ListTable
							v-else
							class="min-h-0 flex-1"
							:columns="row_columns"
							:rows="ds.rows"
							scroll
						/>
						<p class="text-sm text-ink-gray-5 tabular-nums" data-foot>{{ foot }}</p>
					</div>
				</template>
				<Section :title="__('Source')" :can_add="false" :count="1">
					<Item
						:icon="reads ? 'lucide-database' : null"
						:label="NAME"
						:value="reads ? (idea === 'C' ? __('Dataset') : __('1,284 rows')) : ''"
						:removable="false"
						:readonly="!reads"
						:note="reads ? '' : __('You cannot read Dataset {0}', [NAME])"
					/>
				</Section>
				<template v-if="reads && which === 'explore'">
					<Section
						:title="__('Filters')"
						:count="0"
						:empty="__('All rows')"
						:can_add="false"
					/>
					<Section
						:title="__('Group By')"
						:count="group ? 1 : 0"
						:empty="__('Every row')"
						:adding="Boolean(open) && !group"
						@add="open_add"
					>
						<Item
							v-if="group"
							:icon="group.includes('.') ? 'lucide-type' : 'lucide-list'"
							:label="group_label"
							:active="Boolean(open)"
							data-row="group"
							@open="open_group"
							@remove="group = ''"
						/>
					</Section>
					<Section :title="__('Values')" :can_add="false" :count="1">
						<Item icon="lucide-hash" :label="__('Count')" :removable="false" />
					</Section>
				</template>
			</Frame4>
		</template>

		<PickerPopover
			v-if="open"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="open.current"
			@pick="picked"
			@close="open = null"
		/>
	</div>
</template>
