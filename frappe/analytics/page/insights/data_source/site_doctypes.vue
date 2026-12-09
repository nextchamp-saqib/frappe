<script setup>
// A Frappe site Data Source's DocTypes (ticket 236, F1 and F2): its DocTypes by app and module in
// the island's one list (a Desk list's band), each with a tick, about how many rows it has, and the
// Dataset made of it. A module's tick picks its DocTypes that have none; a ticked DocType shows its
// child tables to tick under it; the DocTypes the ticked ones link to are offered in one line.
// "Make Datasets" makes them, readable by System Manager only until roles are granted.
import { computed, ref, watch } from "vue";
import { Button, Checkbox, TextInput, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import ListTable from "../list_table.vue";
import { error_text } from "../errors.js";
import { dataset_href, go } from "../explore_link.js";
import {
	key_of,
	list_rows,
	module_keys,
	module_state,
	offered_links,
	picks_of,
} from "./site_doctypes.js";

const props = defineProps({
	name: { type: String, required: true },
	// the last sync, so a sync reads the list again
	synced_on: { type: String, default: null },
});
const emit = defineEmits(["made"]);
const host = useHost();

const doctypes = ref(null);
const error = ref("");
const search = ref("");
const picked = ref(new Set());
const making = ref(false);

async function load(fresh = false) {
	error.value = "";
	try {
		const out = await call("frappe.analytics.page.insights.api.get_site_doctypes", {
			name: props.name,
			fresh: fresh ? 1 : 0,
		});
		doctypes.value = out.doctypes;
	} catch (e) {
		doctypes.value = doctypes.value || [];
		error.value = error_text(e, __);
	}
}
watch(
	() => [props.name, props.synced_on],
	() => load(),
	{ immediate: true }
);

const rows = computed(() =>
	list_rows(doctypes.value || [], { search: search.value, picked: picked.value })
);
const count = computed(() => (doctypes.value || []).length);
const picks = computed(() => picks_of(doctypes.value || [], picked.value));
const offered = computed(() => offered_links(doctypes.value || [], picked.value));

function toggle(key, on) {
	const next = new Set(picked.value);
	if (on) next.add(key);
	else next.delete(key);
	picked.value = next;
}
function toggle_module(row, on) {
	const next = new Set(picked.value);
	for (const k of module_keys(doctypes.value, row.module, row.app, search.value))
		on ? next.add(k) : next.delete(k);
	picked.value = next;
}
function pick_offered() {
	const next = new Set(picked.value);
	for (const n of offered.value) next.add(key_of(n));
	picked.value = next;
}

async function make() {
	if (!picks.value.length || making.value) return;
	making.value = true;
	try {
		const out = await call("frappe.analytics.page.insights.api.make_site_datasets", {
			name: props.name,
			picks: JSON.stringify(picks.value),
		});
		doctypes.value = out.doctypes;
		picked.value = new Set();
		host.notify?.(
			out.made.length === 1
				? __("Made Dataset {0}", [out.made[0]])
				: __("Made {0} Datasets", [out.made.length]),
			"green"
		);
		emit("made", out.made);
	} catch (e) {
		host.notify?.(error_text(e, __), "red");
	} finally {
		making.value = false;
	}
}

const number = (n) => (n == null ? null : Number(n).toLocaleString(host.locale || undefined));
const COLUMNS = [
	{ key: "pick", label: "", width: "2.25rem" },
	{ key: "name", label: __("DocType") },
	{ key: "rows", label: __("Rows"), figure: true, align: "end", width: "7rem" },
	{ key: "dataset", label: __("Dataset"), phone: false },
];
const make_label = computed(() =>
	picks.value.length > 1 ? __("Make {0} Datasets", [picks.value.length]) : __("Make Dataset")
);
</script>

<template>
	<section class="flex min-h-0 flex-col gap-3" data-data-source="doctypes">
		<div class="flex flex-wrap items-center gap-2">
			<h4 class="text-base font-semibold text-ink-gray-8">{{ __("DocTypes") }}</h4>
			<span v-if="doctypes" class="text-base text-ink-gray-5" data-doctypes="count">{{
				number(count)
			}}</span>
			<div class="flex-1" />
			<TextInput
				v-model="search"
				class="w-full sm:w-60"
				type="text"
				:placeholder="__('Search')"
				:aria-label="__('Search DocTypes')"
				data-doctypes="search"
			>
				<template #prefix>
					<span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" />
				</template>
			</TextInput>
			<Button
				variant="solid"
				:label="make_label"
				:disabled="!picks.length"
				:loading="making"
				data-doctypes="make"
				@click="make"
			/>
		</div>
		<p v-if="error" class="text-p-sm text-ink-red-7" data-doctypes="error">
			{{ error }}
			<button type="button" class="ml-1 underline" @click="load(true)">
				{{ __("Retry") }}
			</button>
		</p>
		<p
			v-if="offered.length"
			class="flex flex-wrap items-center gap-x-2 text-p-sm text-ink-gray-6"
			data-doctypes="offered"
		>
			<span v-if="offered.length <= 3">{{ __("Linked: {0}", [offered.join(", ")]) }}</span>
			<span v-else :title="offered.join(', ')">{{
				__("{0} linked DocTypes", [offered.length])
			}}</span>
			<button
				type="button"
				class="text-ink-gray-8 underline decoration-outline-gray-3 underline-offset-2"
				@click="pick_offered"
			>
				{{ __("Pick them too") }}
			</button>
		</p>
		<div class="h-[34rem] min-h-0">
			<ListTable
				:columns="COLUMNS"
				:rows="rows"
				row_key="key"
				:loading="!doctypes"
				:row_attrs="
					(r) => ({
						'data-doctype-row':
							r.kind === 'module'
								? `module:${r.module}`
								: r.kind === 'child'
								? `${r.parent}/${r.name}`
								: r.name,
					})
				"
				band
				scroll
			>
				<template #cell-pick="{ row }">
					<Checkbox
						v-if="row.kind === 'module'"
						size="sm"
						:model-value="
							module_state(doctypes, row.module, row.app, picked, search) === 'all'
						"
						:indeterminate="
							module_state(doctypes, row.module, row.app, picked, search) === 'some'
						"
						:disabled="
							module_state(doctypes, row.module, row.app, picked, search) === 'made'
						"
						:aria-label="__('Pick {0}', [row.module])"
						@update:model-value="(v) => toggle_module(row, v)"
					/>
					<span
						v-else-if="row.dataset"
						class="lucide-check size-4 text-ink-gray-5"
						:aria-label="__('Made')"
					/>
					<Checkbox
						v-else
						size="sm"
						:model-value="picked.has(row.key)"
						:aria-label="__('Pick {0}', [row.name])"
						@update:model-value="(v) => toggle(row.key, v)"
					/>
				</template>
				<template #cell-name="{ row, cut }">
					<span
						v-if="row.kind === 'module'"
						class="truncate font-medium text-ink-gray-8"
					>
						{{ row.module }}
						<span class="ml-1 font-normal text-ink-gray-5">{{ row.app }}</span>
					</span>
					<span
						v-else
						class="truncate"
						:class="row.kind === 'child' ? 'pl-5 text-ink-gray-7' : 'text-ink-gray-8'"
						:title="row.name"
						>{{ cut(row.name) }}</span
					>
				</template>
				<template #cell-rows="{ row }">
					<span v-if="row.kind === 'module'" />
					<span v-else-if="row.rows == null" class="text-ink-gray-4">—</span>
					<span v-else class="tabular-nums">{{ number(row.rows) }}</span>
				</template>
				<template #cell-dataset="{ row, cut }">
					<span v-if="row.kind === 'module'" />
					<a
						v-else-if="row.dataset"
						class="relative truncate text-ink-gray-8 underline decoration-outline-gray-3 underline-offset-2"
						:href="dataset_href(row.dataset)"
						:title="row.dataset"
						@click.prevent="go(host, dataset_href(row.dataset))"
						>{{ cut(row.dataset) }}</a
					>
					<span v-else class="text-ink-gray-4">—</span>
				</template>
			</ListTable>
		</div>
	</section>
</template>
