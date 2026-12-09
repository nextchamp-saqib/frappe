<script setup>
// A Data Source's fields (choice 27 A): where the database is, the account, and the encryption,
// two columns as a Desk form lays them out, of frappe-ui's FormControl and Password. A kept
// password is never shown, not even as dots of its length: the field says it is kept, and Replace
// opens an empty one.
import { computed, nextTick, ref, watch } from "vue";
import { Button, ErrorMessage, FileUploader, FormControl, Password } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { uploads_folder } from "../uploads.js";
import { default_port, file_name_of, kind_options, takes, TYPES } from "./words.js";

const props = defineProps({
	// the source as the page holds it: its fields change in place
	source: { type: Object, required: true },
	// a password is kept on the site: shown as kept, and only replaced
	kept: { type: Boolean, default: false },
	// the kinds the server knows (`api.get_source_kinds`); empty while they load
	kinds: { type: Array, default: () => [] },
	// the setting the last test's failure points at ("password", "host", "database_name",
	// "ssl_mode"): marked under its field, so the person knows what to change
	refused: { type: String, default: null },
});
const REFUSED = {
	password: __("Refused with this user and password"),
	host: __("Nothing answered here"),
	database_name: __("No such database"),
	ssl_mode: __("Refused with this setting"),
};
const refusal = (field) => (props.refused === field ? REFUSED[field] : "");
const password = defineModel("password", { type: String, default: "" });
const no_folder = __(
	"A file that a job on the server rewrites is read from the analytics folder: whoever runs the server names it in the site config, as {0}.",
	["analytics_duckdb_folder"]
);
const account_about = __(
	"Best one that can only read. Every read runs read-only, for at most 15 seconds and 100,000 rows."
);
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
const TYPE_OPTIONS = computed(() =>
	props.kinds.length ? kind_options(props.kinds) : TYPES.map((t) => ({ label: t, value: t }))
);
const kind = computed(() => props.kinds.find((k) => k.name === s.value.database_type));
const has = (field) => takes(kind.value, field);
const is_file = computed(() => s.value.database_type === "DuckDB");
// an upload goes to the analytics folder, where one never saved is removed after a day (R373)
const folder = ref(null);
watch(
	is_file,
	(file) => file && !folder.value && uploads_folder().then((f) => (folder.value = f)),
	{ immediate: true }
);
// an upload names the file; a name in the folder is the other way
function uploaded(file) {
	s.value.duckdb_file = file.file_url;
	s.value.file_name = "";
}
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
const postgres = computed(() => has("schema"));
</script>

<template>
	<div ref="box" class="flex max-w-3xl flex-col gap-6" data-source-form>
		<section class="flex flex-col gap-3">
			<h4 class="text-base font-semibold text-ink-gray-8">{{ __("Location") }}</h4>
			<div class="grid grid-cols-2 gap-x-6 gap-y-4">
				<div class="flex flex-col gap-4">
					<FormControl
						v-model="s.database_type"
						type="select"
						side="bottom"
						:label="__('Database type')"
						:options="TYPE_OPTIONS"
						data-field="database_type"
					/>
					<FormControl
						v-if="postgres"
						v-model="s.schema"
						:label="__('Schema')"
						placeholder="public"
						data-field="schema"
					/>
				</div>
				<div v-if="is_file" class="flex flex-col gap-4" data-duckdb-file>
					<div class="flex flex-col gap-1.5">
						<div class="flex items-center gap-1">
							<span class="text-xs text-ink-gray-5">{{ __("File") }}</span>
							<!-- where a file a job rewrites goes, on demand (quiet-screens rule 2) -->
							<Button
								v-if="!kind?.folder && !s.file_name"
								variant="ghost"
								size="sm"
								icon="lucide-info"
								:tooltip="no_folder"
								:aria-label="no_folder"
								data-no-folder
							/>
						</div>
						<FileUploader
							:file-types="['.duckdb', '.db']"
							:private="true"
							:folder="folder || undefined"
							@success="uploaded"
						>
							<template #default="{ openFileSelector, uploading, progress, error }">
								<div class="flex items-center gap-2">
									<div
										class="flex h-7 min-w-0 flex-1 items-center gap-2 rounded-3 bg-surface-gray-2 px-2 text-base"
										:class="
											s.duckdb_file ? 'text-ink-gray-8' : 'text-ink-gray-5'
										"
									>
										<span
											class="lucide-file size-3.5 shrink-0 text-ink-gray-5"
											aria-hidden="true"
										/>
										<span class="truncate" data-file-name>{{
											s.duckdb_file
												? file_name_of(s.duckdb_file)
												: __("No file uploaded")
										}}</span>
									</div>
									<Button
										:label="
											uploading
												? __('Uploading {0}%', [progress])
												: s.duckdb_file
												? __('Replace')
												: __('Upload')
										"
										:loading="uploading"
										data-upload
										@click="openFileSelector"
									/>
								</div>
								<ErrorMessage v-if="error" :message="error" class="mt-1" />
							</template>
						</FileUploader>
					</div>
					<FormControl
						v-if="kind?.folder || s.file_name"
						v-model="s.file_name"
						:label="__('Or a file in the analytics folder')"
						placeholder="billing.duckdb"
						data-field="file_name"
						@update:model-value="(v) => v && (s.duckdb_file = '')"
					/>
				</div>
				<div v-else class="flex flex-col gap-4">
					<FormControl
						v-model="s.host"
						:label="__('Host')"
						placeholder="db.example.com"
						required
						data-field="host"
					/>
					<ErrorMessage
						v-if="refusal('host')"
						:message="refusal('host')"
						class="-mt-2"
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
						<ErrorMessage
							v-if="refusal('database_name')"
							:message="refusal('database_name')"
							class="col-start-2 -mt-2"
						/>
					</div>
				</div>
			</div>
		</section>
		<section v-if="has('username')" class="flex flex-col gap-3">
			<!-- the advice on which account, on demand (quiet-screens rule 2) -->
			<div class="flex items-center gap-1">
				<h4 class="text-base font-semibold text-ink-gray-8">{{ __("Account") }}</h4>
				<Button
					variant="ghost"
					size="sm"
					icon="lucide-info"
					:tooltip="account_about"
					:aria-label="account_about"
					data-account-about
				/>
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
					<ErrorMessage
						v-if="refusal('password')"
						:message="refusal('password')"
						data-refused="password"
					/>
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
					<div
						v-if="kept"
						class="flex flex-wrap items-center gap-x-2 text-p-xs text-ink-gray-5"
					>
						<button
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
		<section v-if="has('ssl_mode')" class="flex flex-col gap-3">
			<h4 class="text-base font-semibold text-ink-gray-8">{{ __("Encryption") }}</h4>
			<div class="grid grid-cols-2 gap-x-6 gap-y-4">
				<FormControl
					v-model="s.ssl_mode"
					type="select"
					side="bottom"
					:label="__('SSL')"
					:options="SSL_OPTIONS"
					:description="
						s.ssl_mode === 'Off'
							? __('Off: what is read crosses the network as plain text.')
							: ''
					"
					data-field="ssl_mode"
				/>
				<ErrorMessage
					v-if="refusal('ssl_mode')"
					:message="refusal('ssl_mode')"
					class="col-start-1 -mt-2"
				/>
			</div>
		</section>
	</div>
</template>
