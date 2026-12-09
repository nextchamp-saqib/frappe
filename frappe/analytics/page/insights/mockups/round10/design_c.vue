<script setup>
// Design C (ticket 240): the source is set up once, then watched. A new source's page is a short
// checklist, Connect, Bring DocTypes, Readers, one step open at a time with its own button; done
// steps fold to one line each. Once set up, the page is the source's overview: its Datasets as a
// Desk list, with a line over them only when something is wrong. Picking more DocTypes later opens
// the same Tree in a dialog, so there is one place to pick. Round nine's 45 to 48 here: a module's
// tick takes its DocTypes; child tables are never listed, they come with their parent; the
// DocTypes a pick links to come along as chips, each with ×; after Make, the third step asks who
// reads them.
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

const step = ref(1);
const picked = ref(new Set());
const left_out = ref([]);
const made = ref([]);
const roles = ref([]);
const readers = ref(["System Manager", "Sales Manager"]);
const adding = ref(false);
const fixing = ref(false);

// a state as a person meets it, with what was made before it: set once, as the design opens on
// it; Make and Done carry on from there
if (state.value !== "new") step.value = 2;
if (["made", "changed", "failed"].includes(state.value)) made.value = [...MADE];
const setting_up = computed(() => ["new", "pick"].includes(state.value));

const along = computed(() =>
	linked_of(ERP, picked.value, new Set(made.value)).filter((l) => !left_out.value.includes(l))
);
const making = computed(() =>
	to_make(ERP, picked.value, { children: "with", linked: along.value })
);
// the child tables Make takes that the Tree does not show ticked: said once, by the chips
const tables = computed(() => making.value.filter((n) => !ERP.some((d) => d.name === n)));
function make() {
	made.value = [...new Set([...made.value, ...making.value])];
	picked.value = new Set();
	left_out.value = [];
	if (adding.value) adding.value = false;
	else step.value = 3;
}
function done() {
	readers.value = ["System Manager", ...roles.value];
	state.value = "made";
}
const STEPS = [
	{ n: 1, label: __("Connect") },
	{ n: 2, label: __("Bring DocTypes") },
	{ n: 3, label: __("Readers") },
];
const folded = (n) =>
	n === 1
		? __("Connected · {0}", [site.host])
		: n === 2
		? __("{0} Datasets made", [made.value.length])
		: "";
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
			<Badge v-if="state === 'failed'" :label="__('Cannot connect')" theme="red" />
			<Badge v-else-if="!setting_up" :label="__('Connected')" theme="green" />
		</template>
		<template #actions>
			<template v-if="!setting_up">
				<Button
					v-if="state !== 'failed'"
					variant="ghost"
					icon-left="lucide-plus"
					:label="__('DocTypes')"
					data-add-doctypes
					@click="adding = true"
				/>
				<Button
					v-if="state === 'made'"
					variant="solid"
					icon-left="lucide-compass"
					:label="__('Open in Explore')"
					data-primary
				/>
				<Button
					variant="ghost"
					icon="lucide-ellipsis"
					:aria-label="__('Connection and sync')"
				/>
			</template>
		</template>

		<!-- setting up: one step open at a time -->
		<div v-if="setting_up" class="flex flex-1 justify-center overflow-y-auto px-6 py-6">
			<ol class="flex w-full max-w-3xl flex-col gap-3" data-steps>
				<li
					v-for="s in STEPS"
					:key="s.n"
					class="flex flex-col gap-4 rounded-6 border px-5 py-4"
					:class="
						step === s.n
							? 'border-outline-gray-3 bg-surface-base shadow-sm'
							: 'border-outline-gray-1'
					"
					:data-step="s.n"
				>
					<div class="flex items-center gap-3">
						<span
							class="grid size-6 shrink-0 place-items-center rounded-full text-sm font-semibold"
							:class="
								step > s.n
									? 'bg-surface-green-2 text-ink-green-3'
									: step === s.n
									? 'bg-surface-gray-3 text-ink-gray-9'
									: 'bg-surface-gray-2 text-ink-gray-5'
							"
						>
							<span v-if="step > s.n" class="lucide-check size-3.5" />
							<template v-else>{{ s.n }}</template>
						</span>
						<span
							class="text-base font-semibold"
							:class="step >= s.n ? 'text-ink-gray-9' : 'text-ink-gray-5'"
							>{{ s.label }}</span
						>
						<span v-if="step > s.n" class="truncate text-base text-ink-gray-5">{{
							folded(s.n)
						}}</span>
					</div>

					<template v-if="step === s.n && s.n === 1">
						<Connect10 />
						<div class="flex justify-end">
							<Button
								variant="solid"
								:label="__('Test and Save')"
								data-primary
								@click="state = 'pick'"
							/>
						</div>
					</template>
					<template v-if="step === s.n && s.n === 2">
						<div class="flex h-[420px] flex-col">
							<Tree10
								v-model:picked="picked"
								:doctypes="ERP"
								:made="made"
								children="with"
							/>
						</div>
						<div class="flex items-center gap-3">
							<div
								class="flex min-w-0 flex-1 flex-wrap items-center gap-1.5 text-sm"
								data-along
							>
								<template v-if="along.length || tables.length">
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
								</template>
							</div>
							<Button
								variant="solid"
								:label="make_label(making.length, __)"
								:disabled="!making.length"
								data-primary
								@click="make"
							/>
						</div>
					</template>
					<template v-if="step === s.n && s.n === 3">
						<Readers10 v-model="roles" />
						<div class="flex items-center justify-end gap-2">
							<Button
								variant="solid"
								:label="__('Done')"
								data-primary
								@click="done"
							/>
						</div>
					</template>
				</li>
			</ol>
		</div>

		<!-- set up: the overview -->
		<div v-else class="flex min-w-0 flex-1 flex-col gap-4 overflow-y-auto px-6 py-5">
			<Alert
				v-if="state === 'changed'"
				theme="amber"
				class="!h-auto [&_[data-slot=title]]:whitespace-normal"
				:title="__('Customer Type is gone; {0} reads it.', [BROKEN_CHART])"
				:primary-action="{ label: __('Open {0}', [BROKEN_CHART]), variant: 'solid' }"
				data-alert
			/>
			<Alert
				v-if="state === 'failed'"
				theme="red"
				class="!h-auto [&_[data-slot=title]]:whitespace-normal"
				:title="
					__('Since {0} the site refuses the password. Charts show the data of {1}.', [
						FAILED_AT,
						SYNCED,
					])
				"
				:primary-action="{
					label: __('Fix connection'),
					variant: 'solid',
					onClick: () => (fixing = true),
				}"
				data-alert
			/>
			<div class="flex items-center gap-3 text-sm text-ink-gray-5">
				<span>{{ __("{0} Datasets", [made.length]) }}</span>
				<span>·</span>
				<span>{{ __("Read by {0}", [readers.join(", ")]) }}</span>
				<span>·</span>
				<span>{{ __("Synced today {0}, daily", [SYNCED]) }}</span>
			</div>
			<Datasets10 :names="made" :changes="state === 'changed'" :stale="state === 'failed'" />
		</div>
	</Page6>

	<Dialog v-model:open="adding" size="xl" :title="__('Bring DocTypes')" data-tree-dialog>
		<div class="flex h-[380px] flex-col">
			<Tree10 v-model:picked="picked" :doctypes="ERP" :made="made" children="with" />
		</div>
		<template #actions>
			<Button
				variant="solid"
				class="w-full"
				:label="make_label(making.length, __)"
				:disabled="!making.length"
				@click="make"
			/>
		</template>
	</Dialog>
	<Dialog v-model:open="fixing" size="lg" :title="__('Connection')" data-fix-dialog>
		<Connect10 filled refused />
		<template #actions>
			<Button
				variant="solid"
				class="w-full"
				:label="__('Test and Save')"
				@click="(fixing = false), (state = 'made')"
			/>
		</template>
	</Dialog>
</template>
