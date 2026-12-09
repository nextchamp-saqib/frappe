<script setup>
// The Data Source's page with its DocType list first (as 43 A draws it), for the choices that
// change one rule of the list (44 to 47): every other rule is today's.
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Page6 from "../round6/page6.vue";
import Doctypes9 from "./doctypes9.vue";
import { SITES } from "./sample9.js";

defineProps({ list: { type: Object, default: () => ({}) } });
const site = SITES.erp;
</script>

<template>
	<Page6
		:title="site.title"
		:parent="__('Data Sources')"
		nav="Data Sources"
		sources_item
		:height="560"
	>
		<template #actions><Button :label="__('Save')" disabled /></template>
		<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto p-4">
			<Doctypes9 v-bind="list" :height="list.height || 420" />
		</div>
	</Page6>
</template>
