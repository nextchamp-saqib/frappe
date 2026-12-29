<template>
	<!-- on an app's page the root is marked, so the launcher gives way and window.flow.open()
	     reaches this chat (as flow-open) -->
	<div
		class="h-full"
		:data-flow-embedded="embedded ? '' : null"
		@flow-open="openAsked($event.detail.session)"
	>
		<FlowPage v-if="boot" :boot="boot">
			<template #note><slot name="note" /></template>
			<template v-if="$slots.toolbar" #toolbar><slot name="toolbar" /></template>
			<template v-if="$slots.plus" #plus="scope"
				><slot name="plus" v-bind="scope"
			/></template>
			<template v-if="$slots.thread" #thread><slot name="thread" /></template>
		</FlowPage>
		<div
			v-else
			class="flex h-full items-center justify-center bg-surface-base px-6 text-center"
		>
			<p v-if="waiting" class="text-base text-ink-gray-6" role="status">
				{{ __("Not connected right now. Trying again.") }}
			</p>
			<div v-else-if="error" class="max-w-md">
				<div class="text-xl-medium text-ink-gray-9">{{ __("Flow could not start") }}</div>
				<div class="mt-2 text-base text-ink-gray-6">{{ error }}</div>
				<!-- in a panel or on an app's page, the app is already the page around it -->
				<div v-if="panel || embedded" class="mt-4 flex justify-center gap-2">
					<Button :label="__('Reload')" variant="solid" @click="reload" />
					<Button v-if="panel" :label="__('Close')" @click="emit('close')" />
				</div>
				<a
					v-else
					href="/desk"
					class="mt-4 inline-block text-base-medium text-ink-gray-8 underline"
					>{{ __("Open the Desk") }}</a
				>
			</div>
			<slot v-else name="opening"><LoadingIndicator class="h-5 w-5 text-ink-gray-5" /></slot>
		</div>
	</div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, provide, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { Button, LoadingIndicator } from "frappe-ui";
import { __ } from "@flow/ui-core/translate.js";

import { unreachable } from "./api/retry.js";
import { loadBoot } from "./boot.js";
import FlowPage from "./chat/FlowPage.vue";
import { hostMode } from "./panel.js";

// the island's props; see island.js
const props = defineProps({
	boot: { type: Object, default: null },
	panel: { type: String, default: null },
	embedded: { type: Boolean, default: false },
	path: { type: String, default: null },
	asked: { type: String, default: null },
});
const emit = defineEmits(["close", "navigate", "title", "actions"]);
// the chat asked for last: by the host's prop, or on an app's page by window.flow.open()
const asked = ref(props.asked);
watch(
	() => props.asked,
	(session) => (asked.value = session)
);
provide(
	"flowMode",
	hostMode({
		panel: props.panel,
		embedded: props.embedded,
		get asked() {
			return asked.value;
		},
	})
);
const router = useRouter();
function openAsked(session) {
	if (!session) return;
	asked.value = session;
	router.push(`/s/${session}`);
}
provide("flowHost", {
	close: () => emit("close"),
	title: (title) => emit("title", title),
	actions: (actions) => emit("actions", actions),
});

const boot = ref(null);
const reload = () => window.location.reload();
const error = ref("");

// on an app's page the chat comes back by itself once the server does
const waiting = ref(false);
const TRY_AGAIN = 3000;
let left = false;
onBeforeUnmount(() => (left = true));

async function start() {
	try {
		boot.value = await loadBoot(props.boot);
		waiting.value = false;
	} catch (err) {
		waiting.value = props.embedded && unreachable(err);
		if (waiting.value) setTimeout(() => left || start(), TRY_AGAIN);
		else error.value = err?.message ?? __("Could not load the page.");
	}
}

onMounted(() => {
	if (props.embedded) window.dispatchEvent(new CustomEvent("flow-embedded"));
	start();
});
</script>
