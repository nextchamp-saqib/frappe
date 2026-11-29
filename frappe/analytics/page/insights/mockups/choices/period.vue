<script setup>
// Choice 9: where the period lives on the panel (ticket 77: it comes back as a filter, so a
// dashboard adds to it instead of replacing it). A: the first filter, always there. B: a Period
// section. C: on the date grouping. The period opens the same periods list in each.
import { ref } from "vue";
import { translate as __ } from "@framework/ui/utils";

import { condition_level } from "../levels.js";
import { SALES_INVOICE_FIELDS } from "../sample.js";
import Frame from "../parts/frame.vue";
import ItemRow from "../parts/item_row.vue";
import PickerPopover from "../parts/picker_popover.vue";
import Section from "../parts/section.vue";

defineProps({ idea: { type: String, required: true } });

const date = SALES_INVOICE_FIELDS.find((f) => f.fieldname === "posting_date");
const period = ref("This year");
const anchor = ref(null);
const root = { title: __("Period"), groups: [], ...condition_level(date) };
</script>

<template>
	<Frame :height="560" :result_width="110">
		<Section :title="__('Source')" add="none">
			<ItemRow
				icon="lucide-file-text"
				:label="__('Sales Invoice')"
				:value="__('1,688 rows')"
				:removable="false"
			/>
		</Section>
		<Section v-if="idea === 'B'" :title="__('Period')" add="none">
			<ItemRow
				icon="lucide-calendar"
				:label="__('Posting Date')"
				:value="period"
				:removable="false"
				:active="!!anchor"
				@open="(el) => (anchor = el)"
			/>
			<p class="text-sm text-ink-gray-5">
				{{ __("On a dashboard, the dashboard's period takes its place.") }}
			</p>
		</Section>
		<Section :title="__('Filters')">
			<ItemRow
				v-if="idea === 'A'"
				icon="lucide-calendar"
				:label="__('Posting Date')"
				:value="period"
				:removable="false"
				:active="!!anchor"
				@open="(el) => (anchor = el)"
			/>
			<ItemRow icon="lucide-list" :label="__('Status')" :value="__('Unpaid, Overdue')" />
		</Section>
		<Section :title="__('Group By')">
			<ItemRow
				icon="lucide-calendar"
				:label="__('Posting Date')"
				:value="idea === 'C' ? __('Month · {0}', [period]) : __('Month')"
				:active="idea === 'C' && !!anchor"
				@open="(el) => idea === 'C' && (anchor = el)"
			/>
		</Section>
		<Section :title="__('Values')">
			<ItemRow icon="lucide-sigma" :label="__('Count')" />
		</Section>
		<PickerPopover
			v-if="anchor"
			:anchor="anchor"
			:root="root"
			:value="period"
			@pick="(e) => (period = e.value)"
			@close="anchor = null"
		/>
	</Frame>
</template>
