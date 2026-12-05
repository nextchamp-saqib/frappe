<script setup>
// What a connection test said (choice 27 A): the answer of the test just run, in frappe-ui's
// Alert, or, before one, what the last test kept on the source (`last_checked`, `last_error`,
// `account_can_write`). The account is said in three words with a Badge: can only read, can
// change data (a warning, not a refusal), not known (a quiet note).
import { computed } from "vue";
import { Alert, Badge } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { relative_time } from "../dates.js";
import { plain } from "../errors.js";
import { account_words, outcome_theme } from "./words.js";

const props = defineProps({
	// api.test_data_source's answer, or null before a test on this visit
	outcome: { type: Object, default: null },
	// the source as last read: its last test
	source: { type: Object, default: null },
	testing: { type: Boolean, default: false },
});
const host = useHost();
const last = computed(() => props.source || {});
const account = computed(() => {
	if (props.outcome) return props.outcome.ok ? account_words(props.outcome.can_write, __) : null;
	if (!last.value.last_checked || last.value.last_error) return null;
	return account_words(last.value.account_can_write ?? null, __);
});
// a test this minute reads "Just now", the same before and after the page is reopened
const this_minute = () =>
	new Intl.RelativeTimeFormat(host.locale || undefined, { numeric: "auto" }).format(0, "second");
const when = computed(() => {
	if (props.outcome) return __("Just now");
	if (!last.value.last_checked) return __("Not tested yet");
	const ago = relative_time(last.value.last_checked, host.locale, host.timezone);
	return ago === this_minute() ? __("Just now") : ago;
});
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
			:theme="outcome_theme(outcome)"
			:title="plain(outcome.title)"
			:description="plain(outcome.detail) || undefined"
			:data-outcome="outcome.ok ? 'ok' : 'failed'"
			class="[overflow-wrap:anywhere]"
		/>
		<dl v-if="!testing" class="grid grid-cols-[6.5rem_1fr] gap-x-3 gap-y-2 text-sm">
			<dt class="text-ink-gray-5">{{ __("Last test") }}</dt>
			<dd class="text-ink-gray-8" data-last-checked>{{ when }}</dd>
			<template v-if="!outcome && last.last_error">
				<dt class="text-ink-gray-5">{{ __("Last error") }}</dt>
				<dd class="text-ink-red-7 [overflow-wrap:anywhere]" data-last-error>
					{{ plain(last.last_error) }}
				</dd>
			</template>
			<template v-if="account">
				<dt class="text-ink-gray-5">{{ __("Account") }}</dt>
				<dd class="min-w-0">
					<Badge
						:theme="account.theme"
						:label="account.text"
						:title="account.title"
						data-account
					/>
				</dd>
			</template>
		</dl>
	</div>
</template>
