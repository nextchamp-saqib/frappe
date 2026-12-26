<template>
	<!-- What an agent asked for that only the user has: the values go to the command that waits,
	     not into this chat. Over the box, as the turn goes on while they wait -->
	<form
		v-for="ask in asks"
		:key="ask.name"
		class="mb-2 flex flex-col gap-2.5 rounded-7 border border-outline-gray-2 bg-surface-base px-3.5 py-3"
		autocomplete="off"
		@submit.prevent="give(ask)"
	>
		<p class="m-0 text-base text-ink-gray-8"><span class="font-medium">{{ ask.title }}.</span> {{ ask.reason }}</p>
		<div v-if="ask.link" class="flex flex-wrap items-center gap-2">
			<Button :label="ask.link_label || __('Open the page')" icon-right="lucide-arrow-up-right" @click="open(ask)" />
			<span class="break-all text-sm text-ink-gray-5">{{ ask.host }}</span>
		</div>
		<FormControl
			v-for="input in ask.inputs"
			:key="input.label"
			v-model="typed(ask)[input.label]"
			:type="input.secret ? 'password' : 'text'"
			:label="input.label"
			:disabled="busy === ask.name"
			autocomplete="off"
		/>
		<ErrorMessage :message="errors[ask.name]" />
		<div class="flex items-center justify-end gap-2">
			<span class="mr-auto text-sm text-ink-gray-5">{{ __("It goes to the command, not into the chat.") }}</span>
			<Button type="button" :label="__('Decline')" :disabled="busy === ask.name" @click="decline(ask)" />
			<Button type="submit" variant="solid" :label="__('Give')" :loading="busy === ask.name" :disabled="!whole(ask)" />
		</div>
	</form>
</template>

<script setup>
import { inject, onBeforeUnmount, reactive, ref, watch } from "vue";
import { Button, ErrorMessage, FormControl } from "frappe-ui";
import { __ } from "@flow/ui-core/translate.js";

const props = defineProps({ socket: { type: Object, required: true } });
const flow = inject("flow");
const asks = ref([]);
const values = reactive({});
const errors = reactive({});
const busy = ref("");
const typed = (ask) => (values[ask.name] ??= {});
const whole = (ask) => ask.inputs.every((input) => typed(ask)[input.label]?.trim());
const open = (ask) => window.open(ask.link, "_blank", "noopener,noreferrer");

async function load() {
	const sid = flow.state.sessionId;
	const found = sid ? await flow.client.privateAsks(sid).catch(() => []) : [];
	if (flow.state.sessionId !== sid) return;
	asks.value = found;
	for (const name of Object.keys(values)) if (!found.some((ask) => ask.name === name)) delete values[name];
}
watch(() => flow.state.sessionId, load, { immediate: true });
const changed = (message) => message?.session === flow.state.sessionId && load();
props.socket.on("flow:private_ask", changed);
onBeforeUnmount(() => props.socket.off("flow:private_ask", changed));

async function answer(ask, send) {
	if (busy.value) return;
	busy.value = ask.name;
	errors[ask.name] = "";
	try {
		await send();
		await load();
	} catch (e) {
		errors[ask.name] = e?.message || __("Not sent. Please try again.");
	} finally {
		busy.value = "";
	}
}
const give = (ask) => whole(ask) && answer(ask, () => flow.client.givePrivate(ask.name, { ...typed(ask) }));
const decline = (ask) => answer(ask, () => flow.client.declinePrivate(ask.name));
</script>
