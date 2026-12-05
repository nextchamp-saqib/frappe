<script setup>
// What a connection test said (ticket 185): the answer of the test just run, in frappe-ui's Alert,
// or, before one, what the last test said, kept on the source (`last_checked`, `last_error`,
// `account_can_write`). The three states of the account are a line each: can only read, can change
// data (a warning, not a refusal), not known.
import { computed } from "vue";
import { Alert, Badge } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { account_words } from "./run6.js";

const props = defineProps({
	// test_outcome()'s answer, or null before a test in this visit
	outcome: { type: Object, default: null },
	source: { type: Object, required: true },
	testing: { type: Boolean, default: false },
	// a panel says the last test as rows; a dialog only the answer
	rows: { type: Boolean, default: true },
});
const account = computed(() =>
	props.outcome
		? props.outcome.ok
			? account_words(props.outcome.can_write, __)
			: null
		: props.source.account_can_write === undefined || props.source.last_error
		? null
		: account_words(props.source.account_can_write, __)
);
const BADGE = { green: "green", amber: "amber", gray: "gray" };
</script>

<template>
	<div class="flex flex-col gap-3" data-test-said>
		<div
			v-if="testing"
			class="flex items-center gap-2 rounded-4 bg-surface-gray-1 px-3 py-2.5 text-sm text-ink-gray-6"
			role="status"
		>
			<span class="lucide-loader-circle size-4 animate-spin" aria-hidden="true" />
			{{ __("Connecting…") }}
		</div>
		<Alert
			v-else-if="outcome"
			:theme="outcome.theme"
			:title="outcome.title"
			:description="outcome.detail || undefined"
			:data-outcome="outcome.ok ? 'ok' : 'failed'"
		/>
		<dl v-if="rows && !testing" class="grid grid-cols-[6.5rem_1fr] gap-x-3 gap-y-2 text-sm">
			<dt class="text-ink-gray-5">{{ __("Last test") }}</dt>
			<dd class="text-ink-gray-8" data-last-checked>
				{{ outcome ? __("Just now") : source.last_checked || __("Not tested yet") }}
			</dd>
			<template v-if="!outcome && source.last_error">
				<dt class="text-ink-gray-5">{{ __("Last error") }}</dt>
				<dd class="text-ink-red-7" data-last-error>{{ source.last_error }}</dd>
			</template>
			<template v-if="account">
				<dt class="text-ink-gray-5">{{ __("Account") }}</dt>
				<dd>
					<Badge :theme="BADGE[account.theme]" :label="account.text" data-account />
				</dd>
			</template>
		</dl>
	</div>
</template>
