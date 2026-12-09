<script setup>
// Design A (ticket 240): the source is a document, as Desk draws one. The page's one primary
// action sits in its header and changes with the state; the body is the form's sections in the
// order the state needs them; the facts that are settled (connection, sync) sit in the form's
// side column. Round nine's 45 to 48 here: a module's tick takes its DocTypes and their child
// tables, which sit under each DocType in the Tree, closed until opened; the DocTypes a pick
// links to come along as chips, each with ×; after Make, the Datasets lead the same page and the
// next step is who reads them.
import { computed, ref } from "vue";
import { Alert, Badge, Button, Dialog } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Page6 from "../round6/page6.vue";
import Connect10 from "./connect10.vue";
import Datasets10 from "./datasets10.vue";
import Readers10 from "./readers10.vue";
import Tree10 from "./tree10.vue";
import { linked_of, make_label, to_make } from "./run10.js";
import { BROKEN_CHART, ERP, FAILED_AT, MADE, SITES, SYNCED } from "./sample10.js";

const state = defineModel({ type: String, default: "new" });
const site = SITES.erp;

const picked = ref(new Set());
const left_out = ref([]);
const made = ref([]);
const readers = ref(["System Manager"]);
const asking_readers = ref(false);
const roles = ref([]);
const adding = ref(false);

// a state as a person meets it, with what was made before it: set once, as the design opens on
// it; Make carries on from there
if (["made", "changed", "failed"].includes(state.value)) made.value = [...MADE];

const along = computed(() =>
	linked_of(ERP, picked.value, new Set(made.value)).filter((l) => !left_out.value.includes(l))
);
const making = computed(() =>
	to_make(ERP, picked.value, { children: "under", linked: along.value })
);
// the child tables Make takes that the Tree does not show ticked: said once, by the chips
const tables = computed(() => making.value.filter((n) => !ERP.some((d) => d.name === n)));
function make() {
	made.value = [...new Set([...made.value, ...making.value])];
	picked.value = new Set();
	left_out.value = [];
	adding.value = false;
	state.value = "made";
}
function give_readers() {
	readers.value = ["System Manager", ...roles.value];
	asking_readers.value = false;
}
const only_admin = computed(() => readers.value.length === 1);
const picking = computed(() => state.value === "pick" || adding.value);
</script>

<template>
	<Page6
		:title="state === 'new' ? __('New Data Source') : site.title"
		:parent="__('Data Sources')"
		nav="Data Sources"
		sources_item
		:height="640"
	>
		<template #badge>
			<Badge v-if="state === 'new'" :label="__('Not saved')" theme="gray" />
			<Badge v-else-if="state === 'failed'" :label="__('Cannot connect')" theme="red" />
			<Badge v-else :label="__('Connected')" theme="green" />
		</template>
		<template #actions>
			<!-- the one primary action of each state -->
			<Button
				v-if="state === 'new'"
				variant="solid"
				:label="__('Test and Save')"
				data-primary
				@click="state = 'pick'"
			/>
			<Button
				v-else-if="picking"
				variant="solid"
				:label="make_label(making.length, __)"
				:disabled="!making.length"
				data-primary
				@click="make"
			/>
			<Button
				v-if="adding"
				variant="ghost"
				:label="__('Cancel')"
				data-cancel
				@click="(adding = false), (picked = new Set())"
			/>
			<Button
				v-else-if="state === 'failed'"
				variant="solid"
				:label="__('Test and Save')"
				data-primary
				@click="state = 'made'"
			/>
			<template v-else-if="state === 'made'">
				<Button
					v-if="only_admin"
					variant="solid"
					:label="__('Add readers')"
					data-primary
					@click="asking_readers = true"
				/>
				<Button
					v-else
					variant="solid"
					:label="__('Open in Explore')"
					icon-left="lucide-compass"
					data-primary
				/>
			</template>
			<Button
				v-if="state !== 'new'"
				variant="ghost"
				icon="lucide-ellipsis"
				:aria-label="__('More')"
			/>
		</template>

		<div class="flex min-w-0 flex-1">
			<!-- the form's body -->
			<div class="flex min-w-0 flex-1 flex-col gap-6 overflow-y-auto px-6 py-5">
				<template v-if="state === 'new'">
					<section class="flex max-w-2xl flex-col gap-4">
						<h3 class="text-base font-semibold text-ink-gray-8">
							{{ __("Connection") }}
						</h3>
						<Connect10 />
					</section>
				</template>

				<template v-else-if="state === 'pick'">
					<section class="flex min-h-0 flex-1 flex-col gap-3">
						<h3 class="text-base font-semibold text-ink-gray-8">
							{{ __("DocTypes") }}
						</h3>
						<Tree10 v-model:picked="picked" :doctypes="ERP" :made="made" />
						<div
							v-if="along.length || tables.length"
							class="flex flex-wrap items-center gap-1.5 border-t border-outline-gray-1 pt-3 text-sm"
							data-along
						>
							<span class="text-ink-gray-5">{{ __("Also brings") }}</span>
							<span
								v-if="tables.length"
								class="text-ink-gray-7"
								:title="tables.join(', ')"
								data-tables
								>{{
									tables.length === 1
										? __("1 child table")
										: __("{0} child tables", [tables.length])
								}}</span
							>
							<span
								v-for="l in along"
								:key="l"
								class="flex h-6 items-center gap-1 rounded-full bg-surface-gray-2 pl-2.5 pr-1 text-ink-gray-8"
							>
								{{ l }}
								<button
									type="button"
									class="lucide-x size-3.5 text-ink-gray-5 hover:text-ink-gray-8"
									:aria-label="__('Leave {0} out', [l])"
									@click="left_out = [...left_out, l]"
								/>
							</span>
						</div>
					</section>
				</template>

				<template v-else>
					<Alert
						v-if="state === 'changed'"
						theme="amber"
						class="!h-auto [&_[data-slot=title]]:whitespace-normal"
						:title="__('Customer Type is gone; {0} reads it.', [BROKEN_CHART])"
						:primary-action="{
							label: __('Open {0}', [BROKEN_CHART]),
							variant: 'solid',
						}"
						data-alert
					/>
					<section v-if="state === 'failed'" class="flex max-w-2xl flex-col gap-4">
						<Alert
							theme="red"
							class="!h-auto [&_[data-slot=title]]:whitespace-normal"
							:title="
								__(
									'Since {0} the site refuses the password. Charts show the data of {1}.',
									[FAILED_AT, SYNCED]
								)
							"
							data-alert
						/>
						<h3 class="text-base font-semibold text-ink-gray-8">
							{{ __("Connection") }}
						</h3>
						<Connect10 filled refused />
					</section>
					<section v-if="!adding" class="flex flex-col gap-3">
						<div class="flex items-center gap-2">
							<h3 class="text-base font-semibold text-ink-gray-8">
								{{ __("Datasets") }}
							</h3>
							<span class="text-base text-ink-gray-5">{{ made.length }}</span>
							<span class="flex-1" />
							<Button
								v-if="!adding && state === 'made'"
								variant="ghost"
								icon-left="lucide-plus"
								:label="__('DocTypes')"
								data-add-doctypes
								@click="adding = true"
							/>
						</div>
						<Datasets10
							:names="made"
							:changes="state === 'changed'"
							:stale="state === 'failed'"
						/>
					</section>
					<section v-if="adding" class="flex min-h-0 flex-1 flex-col gap-3">
						<h3 class="text-base font-semibold text-ink-gray-8">
							{{ __("DocTypes") }}
						</h3>
						<Tree10 v-model:picked="picked" :doctypes="ERP" :made="made" />
					</section>
				</template>
			</div>

			<!-- the side column: what is settled, small -->
			<aside
				v-if="state !== 'new'"
				class="flex w-64 shrink-0 flex-col gap-5 border-l border-outline-gray-1 px-4 py-5 text-sm"
				data-side
			>
				<div v-if="state !== 'failed'" class="flex flex-col gap-2">
					<span class="font-medium text-ink-gray-7">{{ __("Connection") }}</span>
					<div class="grid grid-cols-[4.5rem_1fr] gap-y-1.5">
						<span class="text-ink-gray-5">{{ __("Host") }}</span>
						<span class="truncate text-ink-gray-8">{{ site.host }}</span>
						<span class="text-ink-gray-5">{{ __("Account") }}</span>
						<span class="text-ink-gray-8">{{ __("Can only read") }}</span>
					</div>
				</div>
				<div v-if="state !== 'pick'" class="flex flex-col gap-2" data-readers>
					<span class="font-medium text-ink-gray-7">{{ __("Readers") }}</span>
					<span class="text-ink-gray-8">{{ readers.join(", ") }}</span>
				</div>
				<div class="flex flex-col gap-2">
					<span class="font-medium text-ink-gray-7">{{ __("Sync") }}</span>
					<div class="grid grid-cols-[4.5rem_1fr] gap-y-1.5">
						<span class="text-ink-gray-5">{{ __("Last") }}</span>
						<span class="text-ink-gray-8">{{
							state === "pick" ? "—" : __("Today {0}", [SYNCED])
						}}</span>
						<span class="text-ink-gray-5">{{ __("Every") }}</span>
						<span class="text-ink-gray-8">{{ __("Day") }}</span>
					</div>
				</div>
			</aside>
		</div>
	</Page6>

	<Dialog
		v-model:open="asking_readers"
		size="sm"
		:title="__('Who reads the {0} Datasets?', [made.length])"
		data-readers-dialog
	>
		<Readers10 v-model="roles" />
		<template #actions>
			<Button
				variant="solid"
				class="w-full"
				:label="__('Add readers')"
				:disabled="!roles.length"
				@click="give_readers"
			/>
		</template>
	</Dialog>
</template>
