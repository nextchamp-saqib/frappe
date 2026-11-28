<script setup>
// The dashboard's one date filter: each chart's own period (the
// default), Any time, or a preset every chart reads its rows in, on its own date field.
import { computed } from "vue";
import { Button, Dropdown } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { ANY_TIME, DATE_PRESETS } from "./use_dashboard.js";

const model = defineModel({ type: String, default: null });

const label_of = (p) => (!p ? __("Each chart's period") : p === ANY_TIME ? __("Any time") : __(p));
const options = computed(() =>
	[null, ANY_TIME, ...DATE_PRESETS].map((p) => ({
		label: label_of(p),
		icon: p === model.value ? "lucide-check" : undefined,
		onClick: () => (model.value = p),
	}))
);
</script>

<template>
	<Dropdown :options="options" align="start">
		<template #trigger>
			<Button
				variant="subtle"
				icon-left="lucide-calendar"
				icon-right="lucide-chevron-down"
				:label="label_of(model)"
				data-filter="timespan"
			/>
		</template>
	</Dropdown>
</template>
