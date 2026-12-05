<script setup>
// A Data Source's fields (choice 27 A): where the database is, the account, and the encryption,
// two columns as a Desk form lays them out, of frappe-ui's FormControl and Password. A kept
// password is never shown, not even as dots of its length: the field says it is kept, and Replace
// opens an empty one.
import { computed, nextTick, ref, watch } from "vue";
import { Button, FormControl, Password } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { default_port, TYPES } from "./words.js";

const props = defineProps({
	// the source as the page holds it: its fields change in place
	source: { type: Object, required: true },
	// a password is kept on the site: shown as kept, and only replaced
	kept: { type: Boolean, default: false },
});
const password = defineModel("password", { type: String, default: "" });
const replacing = ref(false);
const box = ref(null);
watch(
	() => props.kept,
	() => (replacing.value = false)
);
// a page that dropped its typed password (a save) shows it kept again
watch(password, (now) => {
	if (!now && props.kept && !box.value?.contains(document.activeElement))
		replacing.value = false;
});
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
const SSL_OPTIONS = [
	{ label: __("Off"), value: "Off" },
	{ label: __("Required"), value: "Required" },
];
// the port follows the type while it is the other type's own
watch(
	() => s.value.database_type,
	(t, was) => {
		if (!s.value.port || Number(s.value.port) === default_port(was))
			s.value.port = default_port(t);
	}
);
const postgres = computed(() => s.value.database_type === "Postgres");
</script>

<template>
	<div ref="box" class="flex max-w-3xl flex-col gap-6" data-source-form>
		<section class="flex flex-col gap-3">
			<h4 class="text-base font-semibold text-ink-gray-8">{{ __("Where it is") }}</h4>
			<div class="grid grid-cols-2 gap-x-6 gap-y-4">
				<div class="flex flex-col gap-4">
					<FormControl
						v-model="s.database_type"
						type="select"
						:label="__('Database type')"
						:options="TYPE_OPTIONS"
						data-field="database_type"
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
							inputmode="numeric"
							:placeholder="String(default_port(s.database_type))"
							data-field="port"
						/>
						<FormControl
							v-model="s.database_name"
							:label="__('Database')"
							required
							data-field="database_name"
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
			<div class="grid grid-cols-2 gap-x-6 gap-y-4">
				<FormControl
					v-model="s.username"
					:label="__('User')"
					required
					autocomplete="off"
					data-field="username"
				/>
				<div v-if="kept && !replacing" class="flex flex-col gap-1.5" data-password-kept>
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
						:required="!kept"
						:placeholder="kept ? __('The new password') : ''"
						autocomplete="new-password"
						data-password
					/>
					<div class="flex flex-wrap items-center gap-x-2 text-p-xs text-ink-gray-5">
						<span>{{
							kept
								? __("It replaces the kept one when you save.")
								: __("Kept encrypted, and never shown again.")
						}}</span>
						<button
							v-if="kept"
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
			<div class="grid grid-cols-2 gap-x-6 gap-y-4">
				<FormControl
					v-model="s.ssl_mode"
					type="select"
					:label="__('SSL')"
					:options="SSL_OPTIONS"
					:description="
						s.ssl_mode === 'Off'
							? __('Off: what is read crosses the network as plain text.')
							: __(
									'Required: the connection is encrypted; the server\'s certificate is not checked.'
							  )
					"
					data-field="ssl_mode"
				/>
			</div>
		</section>
	</div>
</template>
