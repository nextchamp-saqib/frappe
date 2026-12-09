<script setup>
// Choice 43 (ticket 238): where the DocType list lives once a Frappe site is connected. Today it
// sits under the connection form, below the fold.
//   A  the form folds to one line once the site answers; the list is first
//   B  two tabs on the source's page: DocTypes and Connection
//   C  "Add a site" in three steps: connect, pick, done
import { ref } from "vue";
import { Button, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Page6 from "../round6/page6.vue";
import Connection9 from "./connection9.vue";
import Doctypes9 from "./doctypes9.vue";
import { SITES } from "./sample9.js";

defineProps({ idea: { type: String, required: true } });

const site = SITES.erp;
const folded = ref(true);
const tab = ref("doctypes");
const step = ref(2);
const STEPS = [
	{ n: 1, label: __("Connect") },
	{ n: 2, label: __("Pick") },
	{ n: 3, label: __("Done") },
];
const made = ref([]);
</script>

<template>
	<div class="flex flex-col gap-2">
		<!-- A: the form folded to one line -->
		<Page6
			v-if="idea === 'A'"
			:title="site.title"
			:parent="__('Data Sources')"
			nav="Data Sources"
			sources_item
			:height="600"
		>
			<template #actions><Button :label="__('Save')" disabled /></template>
			<div class="flex min-w-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
				<div
					v-if="folded"
					class="flex items-center gap-2 rounded-4 bg-surface-gray-1 px-3 py-2 text-base"
					data-folded
				>
					<span class="lucide-database size-4 text-ink-gray-5" />
					<span class="text-ink-gray-8">MariaDB · {{ site.host }}</span>
					<span class="rounded-full bg-surface-green-2 px-2 text-sm text-ink-green-3">{{
						__("Can only read")
					}}</span>
					<span class="flex-1" />
					<Button variant="ghost" :label="__('Edit')" @click="folded = false" />
				</div>
				<Connection9 v-else :host="site.host">
					<div class="col-span-2 flex justify-end">
						<Button :label="__('Done')" @click="folded = true" />
					</div>
				</Connection9>
				<Doctypes9 :height="380" :start="['Customer', 'Sales Invoice']" />
			</div>
		</Page6>

		<!-- B: tabs -->
		<Page6
			v-else-if="idea === 'B'"
			:title="site.title"
			:parent="__('Data Sources')"
			nav="Data Sources"
			sources_item
			:height="600"
		>
			<template #actions><Button :label="__('Save')" disabled /></template>
			<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto p-4">
				<TabButtons
					v-model="tab"
					class="self-start"
					:options="[
						{ label: __('DocTypes'), value: 'doctypes' },
						{ label: __('Connection'), value: 'connection' },
					]"
				/>
				<Doctypes9
					v-if="tab === 'doctypes'"
					:height="410"
					:start="['Customer', 'Sales Invoice']"
				/>
				<Connection9 v-else :host="site.host" />
			</div>
		</Page6>

		<!-- C: step by step -->
		<Page6
			v-else
			:title="__('Add a site')"
			:parent="__('Data Sources')"
			nav="Data Sources"
			sources_item
			:height="600"
		>
			<template #actions>
				<Button v-if="step > 1 && step < 3" :label="__('Back')" @click="step--" />
				<Button
					v-if="step < 3"
					variant="solid"
					:label="step === 2 ? __('Make {0} Datasets', [made.length]) : __('Next')"
					:disabled="step === 2 && !made.length"
					@click="step++"
				/>
			</template>
			<div class="flex min-w-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
				<ol class="flex items-center gap-2 text-base" data-steps>
					<li v-for="s in STEPS" :key="s.n" class="flex items-center gap-2">
						<span
							class="grid size-5 place-items-center rounded-full text-sm"
							:class="
								s.n < step
									? 'bg-surface-gray-7 text-ink-white'
									: s.n === step
									? 'bg-surface-gray-3 font-semibold text-ink-gray-9'
									: 'bg-surface-gray-2 text-ink-gray-5'
							"
						>
							<span v-if="s.n < step" class="lucide-check size-3" />
							<template v-else>{{ s.n }}</template>
						</span>
						<span :class="s.n === step ? 'text-ink-gray-9' : 'text-ink-gray-5'">{{
							s.label
						}}</span>
						<span v-if="s.n < 3" class="mx-1 h-px w-8 bg-outline-gray-2" />
					</li>
				</ol>
				<Connection9 v-if="step === 1" :host="site.host" />
				<Doctypes9
					v-else-if="step === 2"
					:height="400"
					:start="['Customer', 'Sales Invoice']"
					:make_button="false"
					@picked="(m) => (made = m)"
				/>
				<div v-else class="flex flex-col gap-2 text-base" data-done>
					<p class="text-ink-gray-8">{{ __("{0} Datasets made", [made.length]) }}</p>
					<ul class="flex flex-col gap-1 text-ink-gray-7">
						<li v-for="m in made" :key="m" class="flex items-center gap-2">
							<span class="lucide-database size-4 text-ink-gray-5" />{{ m }}
						</li>
					</ul>
					<div class="flex gap-2 pt-2">
						<Button :label="__('Grant roles')" />
						<Button variant="solid" :label="__('Open in Explore')" />
					</div>
				</div>
			</div>
		</Page6>
	</div>
</template>
