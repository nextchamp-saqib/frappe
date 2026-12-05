<script setup>
// Ship a site's Metric, Chart, Dataset or Dashboard with an app, in developer mode: the module it
// goes to, and the server makes it standard and writes its file (`make_standard`). A Chart takes
// its title as its name, so the page opens it again by that name.
import { computed, ref, watch } from "vue";
import { call, Dialog, ErrorMessage, FormControl } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "./errors.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	doctype: { type: String, required: true },
	name: { type: String, default: "" },
	title: { type: String, default: "" },
});
const emit = defineEmits(["update:open", "shipped"]);

const module = ref("");
const modules = ref(null);
const error = ref("");
const saving = ref(false);
watch(
	() => props.open,
	(open) => {
		if (!open) return;
		module.value = "";
		error.value = "";
		if (!modules.value) load_modules();
	},
	{ immediate: true }
);
// an app's modules, by app: a site's own module is written to no app's files
async function load_modules() {
	try {
		const rows = await call("frappe.client.get_list", {
			doctype: "Module Def",
			filters: { custom: 0 },
			fields: ["name", "app_name"],
			order_by: "app_name asc, name asc",
			limit_page_length: 0,
		});
		const groups = [];
		for (const r of rows || []) {
			let g = groups.find((x) => x.group === r.app_name);
			if (!g) groups.push((g = { group: r.app_name, options: [] }));
			g.options.push(r.name);
		}
		modules.value = groups;
	} catch (e) {
		error.value = error_text(e, __);
	}
}

const note = computed(() =>
	props.doctype === "Chart" && props.title && props.title !== props.name
		? __(
				"It is written to the module's folder and ships with its app. Its name becomes its title, {0}; dashboards that hold it follow.",
				[props.title]
		  )
		: __("It is written to the module's folder and ships with its app.")
);

async function ship() {
	if (!module.value || saving.value) return;
	saving.value = true;
	error.value = "";
	try {
		const out = await call("frappe.analytics.page.insights.api.make_standard", {
			doctype: props.doctype,
			name: props.name,
			module: module.value,
		});
		emit("shipped", out.name);
		emit("update:open", false);
	} catch (e) {
		error.value = error_text(e, __);
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<Dialog
		:open="open"
		size="md"
		:title="__('Ship with an app')"
		:actions="[
			{ label: __('Cancel'), variant: 'outline', onClick: ({ close }) => close() },
			{
				label: __('Ship'),
				variant: 'solid',
				loading: saving,
				disabled: !module,
				onClick: ship,
			},
		]"
		data-ship="dialog"
		@update:open="(v) => emit('update:open', v)"
	>
		<div class="flex flex-col gap-3">
			<FormControl
				v-model="module"
				type="combobox"
				:label="__('Module')"
				:options="modules || []"
				:placeholder="modules ? __('Pick a module') : __('Loading…')"
				data-ship="module"
			/>
			<p class="text-p-sm text-ink-gray-5">{{ note }}</p>
			<ErrorMessage v-if="error" :message="error" />
		</div>
	</Dialog>
</template>
