<script setup>
// Save as Dataset (`mvp/remaining-gaps-design.md` part 4, R3): a step's result saved as a Query
// Dataset defined in its steps. The dialog names it, says what it has a row for each of, and lists
// the columns it will have with their meanings (a Link's target, an amount's currency, the Metric
// whose value it is). It offers a key only when the result is grouped by one field. Live, read as
// each reader, for everyone; Stored, read as the system for the roles picked, only for a System
// Manager.
import { computed, ref, watch } from "vue";
import { Button, call, Dialog, ErrorMessage, FormControl, MultiSelect, Tooltip } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";
import { type_tag, type_words } from "./result_dataset.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	// the step's spec, as a chart of it would hold it
	spec: { type: Object, default: null },
	// a name to start from: what the result shows
	title: { type: String, default: "" },
});
const emit = defineEmits(["update:open", "saved"]);

const name = ref("");
const described = ref(null);
const describing = ref(false);
const keyed = ref(false);
const refresh = ref("Live");
const roles = ref([]);
const role_options = ref([]);
const saving = ref(false);
const error = ref("");
// Escape in the Readers picker closes the picker only: the dialog stays until the key is done
const roles_open = ref(false);
const picker_closing = ref(false);
watch(roles_open, (open) => {
	if (open) return;
	picker_closing.value = true;
	setTimeout(() => (picker_closing.value = false));
});

watch(
	() => props.open,
	async (open) => {
		if (!open) return;
		name.value = props.title;
		error.value = "";
		described.value = null;
		keyed.value = false;
		refresh.value = "Live";
		roles.value = [];
		describing.value = true;
		try {
			described.value = await call("frappe.analytics.page.insights.api.describe_result", {
				spec: JSON.stringify(props.spec),
			});
			if (described.value.can_store && !role_options.value.length) {
				const rows = await call("frappe.analytics.page.insights.api.get_reader_roles");
				role_options.value = (rows || []).map((r) => ({ label: r.name, value: r.name }));
			}
		} catch (e) {
			error.value = error_text(e, __);
		} finally {
			describing.value = false;
		}
	}
);

const key_label = computed(() => {
	const key = described.value?.key;
	return described.value?.columns.find((c) => c.fieldname === key)?.label || key;
});
// how each way reads, in its option on demand (quiet screens, rule 2); Stored's warning stays
// under it while picked: its readers read rows they could not read themselves
const read_options = computed(() => [
	{ label: __("Live"), value: "Live", description: __("Read as each reader, at each view") },
	{
		label: __("Stored"),
		value: "Stored",
		description: __("Read as the system, for the readers you pick"),
	},
]);
// what one row is, and why other Datasets cannot link to it, behind the info button by Columns
const rows_words = computed(() => {
	const d = described.value;
	if (!d) return [];
	const lines = [__("One row for each {0}.", [d.rows_for])];
	if (!d.key) {
		lines.push(__("Other Datasets cannot link to its rows: no one column names a row."));
		if (d.columns.some((c) => c.fieldtype === "Link"))
			lines.push(__("Its own Link columns still lead to other records."));
	}
	return lines;
});

async function save() {
	if (!name.value.trim() || saving.value || !described.value) return;
	saving.value = true;
	error.value = "";
	try {
		const out = await call("frappe.analytics.page.insights.api.save_as_dataset", {
			name: name.value.trim(),
			spec: JSON.stringify(props.spec),
			refresh: refresh.value,
			key_column: keyed.value ? described.value.key : null,
			roles: refresh.value === "Stored" ? JSON.stringify(roles.value) : null,
		});
		emit("update:open", false);
		emit("saved", out.name);
	} catch (e) {
		error.value = error_text(e, __);
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<Dialog
		size="lg"
		:open="open"
		:title="__('Save as Dataset')"
		:dismissible="!roles_open && !picker_closing"
		@update:open="(v) => emit('update:open', v)"
	>
		<form class="flex flex-col gap-4" data-save-dataset @submit.prevent="save">
			<FormControl
				v-model="name"
				:label="__('Dataset Name')"
				autofocus
				data-save-dataset="name"
			/>
			<p v-if="describing" class="text-p-sm text-ink-gray-5">
				{{ __("Reading its columns…") }}
			</p>
			<template v-else-if="described">
				<div class="flex flex-col gap-1.5">
					<div class="flex items-center gap-1">
						<p class="text-sm font-medium text-ink-gray-8">{{ __("Columns") }}</p>
						<Tooltip>
							<Button
								variant="ghost"
								size="sm"
								icon="lucide-info"
								:aria-label="rows_words.join(' ')"
								data-save-dataset="rows-for"
							/>
							<template #content>
								<div class="flex max-w-xs flex-col gap-1">
									<p v-for="line in rows_words" :key="line">{{ line }}</p>
								</div>
							</template>
						</Tooltip>
					</div>
					<ul
						class="flex flex-col divide-y divide-outline-gray-1 rounded border border-outline-gray-2"
						data-save-dataset="columns"
					>
						<li
							v-for="c in described.columns"
							:key="c.fieldname"
							class="flex items-baseline gap-3 px-3 py-1.5 text-sm"
							:data-column="c.fieldname"
							:title="c.description || undefined"
						>
							<span class="w-1/3 shrink-0 truncate text-ink-gray-8">{{
								c.label
							}}</span>
							<span
								class="min-w-0 flex-1 truncate text-ink-gray-5"
								:title="
									type_words(
										c,
										keyed ? described.key : null,
										__,
										null,
										described.columns
									)
								"
								data-save-dataset="kind"
							>
								{{ type_tag(c, keyed ? described.key : null, __) }}
							</span>
						</li>
					</ul>
				</div>
				<FormControl
					v-if="described.key"
					v-model="keyed"
					type="checkbox"
					:label="__('{0} is its key: other Datasets can link to its rows', [key_label])"
					data-save-dataset="key"
				/>
				<FormControl
					v-if="described.can_store"
					v-model="refresh"
					type="select"
					side="bottom"
					:label="__('Rows')"
					:options="read_options"
					data-save-dataset="refresh"
				/>
				<MultiSelect
					v-if="described.can_store && refresh === 'Stored'"
					v-model="roles"
					v-model:open="roles_open"
					:label="__('Readers')"
					:options="role_options"
					:placeholder="__('Pick roles')"
					data-save-dataset="roles"
				/>
				<p
					v-if="refresh === 'Stored'"
					class="text-p-sm text-ink-gray-6"
					data-save-dataset="read-words"
				>
					{{
						__(
							"Its steps run as the system at each refresh and every row is kept: the roles under Readers read all of them, also rows they could not read themselves."
						)
					}}
				</p>
			</template>
			<ErrorMessage v-if="error" :message="error" />
		</form>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button
					variant="outline"
					:label="__('Cancel')"
					@click="emit('update:open', false)"
				/>
				<Button
					variant="solid"
					:label="__('Save')"
					:loading="saving"
					:disabled="!name.trim() || !described"
					data-save-dataset="save"
					@click="save"
				/>
			</div>
		</template>
	</Dialog>
</template>
