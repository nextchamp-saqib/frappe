<script setup>
// Design B (ticket 240): the source is a catalog, as a schema browser draws one. Before the site
// answers, the page is one card that asks for the connection and nothing else. After, the page
// is two panes: at the left, the site's DocTypes in frappe-ui's Tree while picking, else the
// Datasets (or the connection, when it fails); at the right, what to do now: the picks and their
// Make, Open in Explore, the broken chart. The connection is a line in the header's menu. Round nine's 45 to
// 48 here: a module's tick takes its DocTypes; child tables are never listed, they are made with
// their parent and said in the basket; the DocTypes a pick links to are listed in the basket, each
// with its own tick, off until ticked; Make asks who reads the Datasets before it makes them.
import { computed, ref } from "vue";
import { Badge, Button, Checkbox, Dialog, ErrorMessage } from "frappe-ui";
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
const linked_ticked = ref([]);
const made = ref([]);
const readers = ref(["System Manager"]);
const asking = ref(false);
// after setup the Tree opens on "+ DocTypes"
const adding = ref(false);
const roles = ref([]);

// a state as a person meets it, with what was made before it: set once, as the design opens on
// it; Make carries on from there
if (["made", "changed", "failed"].includes(state.value)) {
	made.value = [...MADE];
	readers.value = ["System Manager", "Sales Manager"];
}

const linked = computed(() => linked_of(ERP, picked.value, new Set(made.value)));
const linked_kept = computed(() => linked_ticked.value.filter((l) => linked.value.includes(l)));
const making = computed(() =>
	to_make(ERP, picked.value, { children: "with", linked: linked_kept.value })
);
const picks = computed(() => ERP.filter((d) => picked.value.has(`d:${d.name}`)));
const flip = (l) =>
	(linked_ticked.value = linked_ticked.value.includes(l)
		? linked_ticked.value.filter((x) => x !== l)
		: [...linked_ticked.value, l]);
function make() {
	made.value = [...new Set([...made.value, ...making.value])];
	readers.value = ["System Manager", ...roles.value];
	picked.value = new Set();
	linked_ticked.value = [];
	asking.value = false;
	adding.value = false;
	state.value = "made";
}
const fmt = (n) => Number(n).toLocaleString("en-US");
// what the right pane shows: the picks once any is ticked, else the state's own
const basket = computed(() => (state.value === "pick" || adding.value) && picked.value.size > 0);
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
			<Badge v-else-if="state !== 'new'" :label="__('Connected')" theme="green" />
		</template>
		<template #actions>
			<span v-if="state !== 'new'" class="text-sm text-ink-gray-5">{{ site.host }}</span>
			<Button
				v-if="state !== 'new'"
				variant="ghost"
				icon="lucide-ellipsis"
				:aria-label="__('Connection and sync')"
			/>
		</template>

		<!-- a new source: one card, one question -->
		<div
			v-if="state === 'new'"
			class="flex flex-1 items-start justify-center overflow-y-auto bg-surface-gray-1 px-6 py-10"
		>
			<div
				class="flex w-full max-w-md flex-col gap-5 rounded-6 bg-surface-base p-6 shadow-sm"
				data-connect-card
			>
				<h3 class="text-lg font-semibold text-ink-gray-9">
					{{ __("Connect a Frappe site") }}
				</h3>
				<Connect10 narrow />
				<Button
					variant="solid"
					class="w-full"
					:label="__('Test and Save')"
					data-primary
					@click="state = 'pick'"
				/>
			</div>
		</div>

		<div v-else class="flex min-w-0 flex-1">
			<!-- the catalog while picking; after setup, what is here, or what is wrong -->
			<div
				class="flex min-w-0 flex-[3] flex-col gap-3 border-r border-outline-gray-1 px-5 py-4"
			>
				<Tree10
					v-if="state === 'pick' || adding"
					v-model:picked="picked"
					:doctypes="ERP"
					:made="made"
					children="with"
				/>
				<template v-else-if="state === 'failed'">
					<ErrorMessage
						:message="
							__(
								'Since {0} the site refuses the password. Charts show the data of {1}.',
								[FAILED_AT, SYNCED]
							)
						"
					/>
					<h3 class="text-base font-semibold text-ink-gray-8">{{ __("Connection") }}</h3>
					<Connect10 filled refused />
					<Button
						variant="solid"
						class="self-start"
						:label="__('Test and Save')"
						data-primary
						@click="state = 'made'"
					/>
				</template>
				<template v-else>
					<div class="flex items-center gap-2">
						<h3 class="text-base font-semibold text-ink-gray-8">
							{{ __("Datasets") }}
						</h3>
						<span class="text-base text-ink-gray-5">{{ made.length }}</span>
						<span class="flex-1" />
						<Button
							variant="ghost"
							icon-left="lucide-plus"
							:label="__('DocTypes')"
							data-add-doctypes
							@click="adding = true"
						/>
					</div>
					<Datasets10 :names="made" :changes="state === 'changed'" />
				</template>
			</div>

			<!-- what to do now -->
			<aside
				class="flex w-[22rem] shrink-0 flex-col gap-4 overflow-y-auto px-5 py-4"
				data-pane
			>
				<template v-if="basket">
					<div class="flex items-center gap-2">
						<h3 class="text-base font-semibold text-ink-gray-8">{{ __("Picked") }}</h3>
						<span class="text-base text-ink-gray-5">{{ picks.length }}</span>
					</div>
					<ul class="flex flex-col gap-2 text-base">
						<li v-for="d in picks" :key="d.name" class="flex flex-col">
							<span class="flex justify-between text-ink-gray-8"
								>{{ d.name
								}}<span class="tabular-nums text-ink-gray-5">{{
									fmt(d.rows)
								}}</span></span
							>
							<span v-if="d.children.length" class="text-sm text-ink-gray-5">{{
								__("with {0}", [d.children.map(([c]) => c).join(", ")])
							}}</span>
						</li>
					</ul>
					<div
						v-if="linked.length"
						class="flex flex-col gap-1 border-t border-outline-gray-1 pt-3"
						data-linked
					>
						<span class="text-sm text-ink-gray-5">{{ __("Linked") }}</span>
						<Checkbox
							v-for="l in linked"
							:key="l"
							:label="l"
							padded
							:model-value="linked_kept.includes(l)"
							@update:model-value="flip(l)"
						/>
					</div>
					<span class="flex-1" />
					<Button
						v-if="adding"
						variant="ghost"
						class="w-full"
						:label="__('Cancel')"
						data-cancel
						@click="(adding = false), (picked = new Set())"
					/>
					<Button
						variant="solid"
						class="w-full"
						:label="make_label(making.length, __)"
						data-primary
						@click="asking = true"
					/>
				</template>

				<template v-else-if="state === 'pick' || adding">
					<h3 class="text-base font-semibold text-ink-gray-8">{{ __("Picked") }}</h3>
					<p class="text-base text-ink-gray-5">—</p>
					<span class="flex-1" />
					<Button
						v-if="adding"
						variant="ghost"
						class="w-full"
						:label="__('Cancel')"
						data-cancel
						@click="adding = false"
					/>
					<Button
						variant="solid"
						class="w-full"
						:label="make_label(0, __)"
						disabled
						data-primary
					/>
				</template>

				<template v-else-if="state === 'made'">
					<dl class="grid grid-cols-[5rem_1fr] gap-y-2 text-base">
						<dt class="text-ink-gray-5">{{ __("Readers") }}</dt>
						<dd class="text-ink-gray-8">{{ readers.join(", ") }}</dd>
						<dt class="text-ink-gray-5">{{ __("Synced") }}</dt>
						<dd class="text-ink-gray-8">{{ __("Today {0}", [SYNCED]) }}</dd>
					</dl>
					<span class="flex-1" />
					<Button
						variant="solid"
						class="w-full"
						icon-left="lucide-compass"
						:label="__('Open in Explore')"
						data-primary
					/>
				</template>

				<template v-else-if="state === 'changed'">
					<h3 class="text-base font-semibold text-ink-gray-8">
						{{ __("Synced at {0}", [SYNCED]) }}
					</h3>
					<p class="text-base text-ink-gray-8">
						{{ __("Customer Type is gone; {0} reads it.", [BROKEN_CHART]) }}
					</p>
					<span class="flex-1" />
					<Button
						variant="solid"
						class="w-full"
						:label="__('Open {0}', [BROKEN_CHART])"
						data-primary
					/>
				</template>

				<template v-else-if="state === 'failed'">
					<dl class="grid grid-cols-[5rem_1fr] gap-y-2 text-base">
						<dt class="text-ink-gray-5">{{ __("Readers") }}</dt>
						<dd class="text-ink-gray-8">{{ readers.join(", ") }}</dd>
						<dt class="text-ink-gray-5">{{ __("Synced") }}</dt>
						<dd class="text-ink-gray-8">{{ __("Today {0}", [SYNCED]) }}</dd>
					</dl>
				</template>
			</aside>
		</div>
	</Page6>

	<Dialog
		v-model:open="asking"
		size="sm"
		:title="__('Who reads the {0} Datasets?', [making.length])"
		data-readers-dialog
	>
		<Readers10 v-model="roles" />
		<template #actions>
			<Button variant="solid" class="w-full" :label="__('Make')" @click="make" />
		</template>
	</Dialog>
</template>
