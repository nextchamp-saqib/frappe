<script setup>
// Choice 48 (ticket 238): what a person sees after "Make Datasets". The Datasets are made, only a
// System Manager reads them, and the next thing is to grant roles or open one in Explore.
//   A  on the same page: the rows say their Dataset, one quiet line over the list says who reads
//      them, with Grant roles and Open in Explore
//   B  a small dialog: the Datasets made, who reads them with the roles to add there, and Open
//   C  the Datasets list, filtered to this source, the new ones ticked for a bulk Grant roles
import { computed, ref } from "vue";
import { Button, Checkbox } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Page6 from "../round6/page6.vue";
import ListTable from "../../list_table.vue";
import Doctypes9 from "./doctypes9.vue";
import { READERS, ROLES, SITES } from "./sample9.js";

defineProps({ idea: { type: String, required: true } });

const site = SITES.erp;
const MADE = ["Customer", "Sales Invoice", "Sales Order", "Company"];
const made_names = MADE.map((d) => `${d} (ERP)`);
const readers = ref([...READERS]);
const dialog = ref(true);
const adding = ref(false);
function add(role) {
	if (!readers.value.includes(role)) readers.value = [...readers.value, role];
	adding.value = false;
}
const readers_words = computed(() => readers.value.join(", "));
const picked = ref(new Set(made_names));
const ROWS = computed(() =>
	made_names.map((name) => ({
		name,
		source: site.title,
		readers: readers_words.value,
		rows: "—",
	}))
);
const COLUMNS = [
	{ key: "pick", label: "", width: "2.25rem" },
	{ key: "name", label: __("Dataset") },
	{ key: "source", label: __("Source") },
	{ key: "readers", label: __("Read by") },
];
</script>

<template>
	<div class="flex flex-col gap-2">
		<!-- A: on the same page -->
		<Page6
			v-if="idea === 'A'"
			:title="site.title"
			:parent="__('Data Sources')"
			nav="Data Sources"
			sources_item
			:height="560"
		>
			<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto p-4">
				<div
					class="flex items-center gap-2 rounded-4 bg-surface-gray-1 px-3 py-2 text-base"
					data-made-line
				>
					<span class="lucide-check size-4 text-ink-gray-6" />
					<span class="text-ink-gray-8">{{ __("{0} Datasets", [MADE.length]) }}</span>
					<span class="text-ink-gray-5">·</span>
					<span class="text-ink-gray-6">{{ __("Read by {0}", [readers_words]) }}</span>
					<span class="flex-1" />
					<Button :label="__('Grant roles')" @click="add('Sales Manager')" />
					<Button variant="solid" :label="__('Open in Explore')" />
				</div>
				<Doctypes9 :made="MADE" :height="400" />
			</div>
		</Page6>

		<!-- B: a small dialog over the page -->
		<div v-else-if="idea === 'B'" class="relative">
			<Page6
				:title="site.title"
				:parent="__('Data Sources')"
				nav="Data Sources"
				sources_item
				:height="560"
			>
				<template #actions>
					<Button :label="__('Show the dialog')" @click="dialog = true" />
				</template>
				<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto p-4 opacity-60">
					<Doctypes9 :made="MADE" :height="420" />
				</div>
			</Page6>
			<div
				v-if="dialog"
				class="absolute inset-0 z-20 grid place-items-center rounded-5 bg-black/10"
				data-made-dialog
			>
				<div
					class="flex w-[26rem] flex-col gap-3 rounded-5 bg-surface-elevation-2 p-5 shadow-xl"
				>
					<div class="flex items-center">
						<h3 class="flex-1 text-lg font-semibold text-ink-gray-9">
							{{ __("{0} Datasets made", [MADE.length]) }}
						</h3>
						<Button variant="ghost" @click="dialog = false" :aria-label="__('Close')"
							><template #icon><span class="lucide-x size-4" /></template
						></Button>
					</div>
					<ul class="flex flex-col gap-1 text-base text-ink-gray-7">
						<li v-for="m in made_names" :key="m" class="flex items-center gap-2">
							<span class="lucide-database size-4 text-ink-gray-5" />{{ m }}
						</li>
					</ul>
					<div class="flex flex-col gap-1.5">
						<span class="text-sm text-ink-gray-5">{{ __("Read by") }}</span>
						<div class="flex flex-wrap items-center gap-1.5">
							<span
								v-for="r in readers"
								:key="r"
								class="flex h-6 items-center rounded-full bg-surface-gray-2 px-2.5 text-sm text-ink-gray-7"
								>{{ r }}</span
							>
							<Button
								size="sm"
								variant="ghost"
								:aria-label="__('Add a role')"
								@click="adding = !adding"
							>
								<template #icon><span class="lucide-plus size-4" /></template>
							</Button>
						</div>
						<div
							v-if="adding"
							class="flex flex-col rounded-4 border border-outline-gray-2 p-1 shadow-sm"
						>
							<button
								v-for="r in ROLES.filter((x) => !readers.includes(x))"
								:key="r"
								type="button"
								class="flex h-7 items-center rounded-3 px-2 text-left text-base text-ink-gray-7 hover:bg-surface-gray-2"
								@click="add(r)"
							>
								{{ r }}
							</button>
						</div>
					</div>
					<div class="flex justify-end gap-2">
						<Button :label="__('Close')" @click="dialog = false" />
						<Button variant="solid" :label="__('Open in Explore')" />
					</div>
				</div>
			</div>
		</div>

		<!-- C: the Datasets list, filtered to this source -->
		<Page6 v-else :title="__('Datasets')" nav="Datasets" sources_item :height="560">
			<template #actions>
				<Button
					:label="__('Grant roles to {0}', [picked.size])"
					:disabled="!picked.size"
					@click="add('Sales Manager')"
				/>
			</template>
			<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto p-4">
				<div class="flex items-center gap-2">
					<span
						class="flex h-7 items-center gap-1 rounded-3 bg-surface-gray-2 px-2 text-base text-ink-gray-7"
						>{{ __("Source") }}: {{ site.title }}
						<span class="lucide-x size-3 text-ink-gray-5" />
					</span>
				</div>
				<ListTable :columns="COLUMNS" :rows="ROWS" band>
					<template #cell-pick="{ row }">
						<Checkbox
							size="sm"
							:model-value="picked.has(row.name)"
							@update:model-value="
								(v) => {
									const n = new Set(picked);
									v ? n.add(row.name) : n.delete(row.name);
									picked = n;
								}
							"
						/>
					</template>
				</ListTable>
			</div>
		</Page6>
	</div>
</template>
