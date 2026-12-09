<script setup>
// Choice 51 (ticket 240): the page of a Data Source that is a Frappe site, as a whole, in three
// designs that differ in kind. Above each, the five states a person meets it in; the page's own
// buttons move between them too (Test and Save, Make, Done).
//   A  a Desk form: the primary action in the header, the settled facts in a side column
//   B  a catalog: one card to connect, then the Tree beside a pane of what it means now
//   C  a checklist to set up, then an overview of the Datasets
import { ref } from "vue";
import { TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import DesignA from "./design_a.vue";
import DesignB from "./design_b.vue";
import DesignC from "./design_c.vue";

const props = defineProps({ idea: { type: String, required: true } });
const DESIGNS = { A: DesignA, B: DesignB, C: DesignC };
const STATES = [
	{ label: __("New"), value: "new" },
	{ label: __("Connected"), value: "pick" },
	{ label: __("Made"), value: "made" },
	{ label: __("Sync changed"), value: "changed" },
	{ label: __("Cannot connect"), value: "failed" },
];
// ?state=made opens a state, for a screenshot
const first = new URLSearchParams(window.location.search).get("state");
const state = ref(STATES.some((s) => s.value === first) ? first : "new");
// a tab starts the state afresh, with its sample; the page's own buttons carry on from what is there
const seed = ref(0);
function to(v) {
	state.value = v;
	seed.value++;
}
</script>

<template>
	<div class="flex flex-col gap-2" :data-design="props.idea">
		<TabButtons
			:model-value="state"
			class="self-start"
			:options="STATES"
			data-states
			@update:model-value="to"
		/>
		<component :is="DESIGNS[props.idea]" :key="seed" v-model="state" />
	</div>
</template>
