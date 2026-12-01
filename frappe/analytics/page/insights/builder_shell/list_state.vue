<script setup>
// The one loading row and the one failing row of every picker's list (grammar P7, critic 6 #16):
// frappe-ui Combobox's loading row, a spinner and "Loading…", and what failed in words with Retry
// under it. The step picker's lists and a filter's checklist of values draw them.
import { Button, Spinner } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

defineProps({
	// true, or the words to say while it loads
	loading: { type: [Boolean, String], default: false },
	error: { type: String, default: "" },
	retry: { type: Function, default: null },
});
</script>

<template>
	<div
		v-if="loading"
		class="flex items-center gap-2 px-3 py-2 text-base text-ink-gray-5"
		role="status"
		data-slot="loading"
	>
		<Spinner class="size-4" />
		<span>{{ loading === true ? __("Loading…") : loading }}</span>
	</div>
	<div v-else-if="error" class="flex flex-col gap-2 px-3 py-2.5" role="alert" data-slot="error">
		<span class="text-p-sm text-ink-gray-7">{{ error }}</span>
		<Button
			v-if="retry"
			class="self-start"
			size="sm"
			icon-left="lucide-rotate-cw"
			:label="__('Retry')"
			@click="retry()"
		/>
	</div>
</template>
