<script setup>
// A Frappe site's connection, as its form shows it, read only: the mockups only need its look.
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({ host: { type: String, required: true } });
const FIELDS = () => [
	[__("Database type"), "MariaDB"],
	[__("Host"), props.host],
	[__("Database"), "fernhill_erp"],
	[__("User"), "reader"],
];
</script>

<template>
	<div class="grid max-w-xl grid-cols-2 gap-3" data-connection>
		<label
			v-for="[label, value] in FIELDS()"
			:key="label"
			class="flex flex-col gap-1 text-sm text-ink-gray-5"
		>
			{{ label }}
			<span
				class="flex h-7 items-center rounded-3 bg-surface-gray-2 px-2 text-base text-ink-gray-8"
				>{{ value }}</span
			>
		</label>
		<slot />
	</div>
</template>
