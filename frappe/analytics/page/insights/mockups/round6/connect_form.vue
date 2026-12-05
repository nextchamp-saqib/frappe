<script setup>
// The fields of a Data Source (ticket 185), as every idea of choice 27 asks them: where the
// database is, the account, and the encryption. frappe-ui's FormControl and Password, as a Desk
// form lays them out. A saved password is never shown, not even as dots of its length: the field
// says it is kept, and Replace opens an empty one.
import { computed, nextTick, ref, watch } from "vue";
import { Button, FormControl, Password } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { default_port } from "./run6.js";
import { SSL_MODES, TYPES } from "./sample6.js";

const props = defineProps({
	// the source as the form holds it: its fields change in place
	source: { type: Object, required: true },
	// it was saved: its password is kept, not typed
	saved: { type: Boolean, default: false },
	// two columns on a page, one in a dialog or a narrow step
	wide: { type: Boolean, default: false },
	// a dialog and a step ask its name here; a page asks it on Save
	ask_title: { type: Boolean, default: false },
});
const password = defineModel("password", { type: String, default: "" });
const replacing = ref(false);
const box = ref(null);
watch(
	() => props.saved,
	() => (replacing.value = false)
);
async function replace() {
	replacing.value = true;
	await nextTick();
	box.value?.querySelector("[data-password] input")?.focus();
}
function keep() {
	replacing.value = false;
	password.value = "";
}

const s = computed(() => props.source);
const TYPE_OPTIONS = TYPES.map((t) => ({ label: t, value: t }));
// the port follows the type while it is the other type's own
watch(
	() => s.value.database_type,
	(t, was) => {
		if (!s.value.port || s.value.port === default_port(was)) s.value.port = default_port(t);
	}
);
const postgres = computed(() => s.value.database_type === "Postgres");
</script>

<template>
	<div ref="box" class="flex flex-col gap-6" data-connect-form>
		<div v-if="ask_title" class="grid gap-x-6" :class="wide ? 'grid-cols-2' : 'grid-cols-1'">
			<FormControl
				v-model="s.title"
				:label="__('Title')"
				:placeholder="__('Helpdesk')"
				:description="__('What Datasets and System Managers call it.')"
				required
				data-field="title"
			/>
		</div>
		<section class="flex flex-col gap-3">
			<h4 class="text-base font-semibold text-ink-gray-8">{{ __("Where it is") }}</h4>
			<div class="grid gap-x-6 gap-y-4" :class="wide ? 'grid-cols-2' : 'grid-cols-1'">
				<div class="flex flex-col gap-4">
					<FormControl
						v-model="s.database_type"
						type="select"
						:label="__('Database type')"
						:options="TYPE_OPTIONS"
						data-field="type"
					/>
					<FormControl
						v-if="postgres"
						v-model="s.schema"
						:label="__('Schema')"
						placeholder="public"
						:description="__('Empty: public')"
						data-field="schema"
					/>
				</div>
				<div class="flex flex-col gap-4">
					<FormControl
						v-model="s.host"
						:label="__('Host')"
						placeholder="db.example.com"
						required
						data-field="host"
					/>
					<div class="grid grid-cols-[7rem_1fr] gap-3">
						<FormControl
							v-model="s.port"
							:label="__('Port')"
							:placeholder="String(default_port(s.database_type))"
							data-field="port"
						/>
						<FormControl
							v-model="s.database_name"
							:label="__('Database')"
							placeholder="helpdesk"
							required
							data-field="database"
						/>
					</div>
				</div>
			</div>
		</section>
		<section class="flex flex-col gap-3">
			<div class="flex flex-col gap-0.5">
				<h4 class="text-base font-semibold text-ink-gray-8">{{ __("Account") }}</h4>
				<p class="text-p-sm text-ink-gray-5">
					{{
						__(
							"Best one that can only read. Every read runs read-only, for at most 15 seconds and 100,000 rows."
						)
					}}
				</p>
			</div>
			<div class="grid gap-x-6 gap-y-4" :class="wide ? 'grid-cols-2' : 'grid-cols-1'">
				<FormControl
					v-model="s.username"
					:label="__('User')"
					placeholder="reporting_ro"
					required
					data-field="user"
				/>
				<div v-if="saved && !replacing" class="flex flex-col gap-1.5" data-password-kept>
					<span class="text-xs text-ink-gray-5">{{ __("Password") }}</span>
					<div class="flex items-center gap-2">
						<div
							class="flex h-7 min-w-0 flex-1 items-center gap-2 rounded-3 bg-surface-gray-2 px-2 text-base text-ink-gray-6"
						>
							<span
								class="lucide-lock size-3.5 shrink-0 text-ink-gray-5"
								aria-hidden="true"
							/>
							<span class="truncate">{{ __("Kept, never shown") }}</span>
						</div>
						<Button :label="__('Replace')" data-replace @click="replace" />
					</div>
					<span class="text-p-xs text-ink-gray-5">{{
						__("Nobody can read it back, not even a System Manager.")
					}}</span>
				</div>
				<div v-else class="flex flex-col gap-1.5">
					<Password
						v-model="password"
						:label="__('Password')"
						:required="!saved"
						:placeholder="saved ? __('The new password') : ''"
						data-password
					/>
					<div class="flex flex-wrap items-center gap-x-2 text-p-xs text-ink-gray-5">
						<span>{{
							saved
								? __("It replaces the kept one when you save.")
								: __("Kept encrypted, and never shown again.")
						}}</span>
						<button
							v-if="saved"
							type="button"
							class="whitespace-nowrap text-ink-gray-7 underline decoration-outline-gray-3 underline-offset-2 hover:decoration-ink-gray-6"
							data-keep
							@click="keep"
						>
							{{ __("Keep the old one") }}
						</button>
					</div>
				</div>
			</div>
		</section>
		<section class="flex flex-col gap-3">
			<h4 class="text-base font-semibold text-ink-gray-8">{{ __("Encryption") }}</h4>
			<div class="grid gap-x-6 gap-y-4" :class="wide ? 'grid-cols-2' : 'grid-cols-1'">
				<FormControl
					v-model="s.ssl_mode"
					type="select"
					:label="__('SSL')"
					:options="SSL_MODES"
					:description="
						s.ssl_mode === 'Off'
							? __('Off: what is read crosses the network as plain text.')
							: __(
									'Required: the connection is encrypted; the server\'s certificate is not checked.'
							  )
					"
					data-field="ssl"
				/>
			</div>
		</section>
	</div>
</template>
