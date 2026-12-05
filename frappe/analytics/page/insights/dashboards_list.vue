<script setup>
// The dashboards list, /desk/insights/dashboards: every dashboard the user may read, in the charts
// list's shape (record_list.vue). Each row says how many cards it holds and who changed it last;
// its ⋯ copies its link, or deletes it for whoever may. New Dashboard is the head's.
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { Button, call, Dialog, ErrorMessage } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "./errors.js";

import { relative_time } from "./dates.js";
import { delete_words } from "./dashboard/delete_words.js";
import { dashboard_door, dashboard_href, go } from "./explore_link.js";
import NewDashboardDialog from "./new_dashboard_dialog.vue";
import RecordList from "./record_list.vue";

defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();

const PAGE = 200;
const dashboards = ref(null);
const more = ref(false);
const error = ref("");
const search = ref("");
let asked = 0;

async function load() {
	const mine = ++asked;
	error.value = "";
	try {
		const q = search.value.trim();
		const rows = await call("frappe.analytics.page.insights.api.get_list", {
			doctype: "Dashboard",
			// what would refuse the reader is not offered; the page is full without it (critic 7 #3)
			leave_out_locked: 1,
			fields: ["name", "dashboard_name", "modified", "modified_by", "owner"],
			filters: q ? [["dashboard_name", "like", `%${q}%`]] : [],
			order_by: "modified desc",
			limit_page_length: PAGE + 1,
		});
		const names = rows.map((r) => r.name);
		// a card is an item of the dashboard's; one of Desk's own dashboards holds charts instead
		const [items, links] = names.length
			? await Promise.all(
					["Dashboard Item", "Dashboard Chart Link"].map((child) =>
						call("frappe.client.get_list", {
							doctype: "Dashboard",
							fields: ["name", `\`tab${child}\`.name as card`],
							filters: [["name", "in", names]],
							limit_page_length: 0,
						})
					)
			  )
			: [[], []];
		if (mine !== asked) return;
		const count = (list) => {
			const out = new Map();
			for (const r of list || []) if (r.card) out.set(r.name, (out.get(r.name) || 0) + 1);
			return out;
		};
		const own = count(items);
		const desk = count(links);
		more.value = rows.length > PAGE;
		dashboards.value = rows.slice(0, PAGE).map((r) => ({
			name: r.name,
			title: r.dashboard_name || r.name,
			cards: own.get(r.name) || desk.get(r.name) || 0,
			desk_view: Boolean(r.desk_view),
			modified: r.modified,
			modified_by: r.modified_by_name || r.modified_by,
			maker: r.owner === host.user ? "" : r.owner_name || r.owner,
		}));
	} catch (e) {
		if (mine !== asked) return;
		dashboards.value = dashboards.value || [];
		error.value = error_text(e, __);
	}
}
let typed = null;
watch(search, () => {
	clearTimeout(typed);
	typed = setTimeout(load, 250);
});
onBeforeUnmount(() => clearTimeout(typed));
load();

const COLUMNS = [
	{
		key: "title",
		label: __("Title"),
		sort: (d) => d.title.toLowerCase(),
	},
	{
		key: "cards",
		label: __("Cards"),
		align: "end",
		figure: true,
		first: "desc",
		measure: (d) => (d.desk_view ? __("Desk") : String(d.cards || "–")),
	},
	{ key: "modified", label: __("Changed"), first: "desc", measure: (d) => changed(d) },
];

// -- a row: open it, and its menu

const open = (d) => go(host, dashboard_door(d));
const may = ref({}); // dashboard name -> may delete, asked when its menu opens
function opened(d) {
	if (d.name in may.value) return;
	// as the server allows it: an app's is not deleted outside developer mode
	call("frappe.analytics.page.insights.api.get_permissions", {
		doctype: "Dashboard",
		name: d.name,
	})
		.then((r) => (may.value = { ...may.value, [d.name]: Boolean(r?.delete) }))
		.catch(() => null);
}
function menu_for(d) {
	return [
		{
			group: __("Share"),
			hideLabel: true,
			options: [
				{ label: __("Copy Link"), icon: "lucide-link", onClick: () => copy_link(d) },
			],
		},
		...(may.value[d.name]
			? [
					{
						group: "",
						hideLabel: true,
						options: [
							{
								label: __("Delete"),
								icon: "lucide-trash-2",
								theme: "red",
								onClick: () => (removing.value = d),
							},
						],
					},
			  ]
			: []),
	];
}
async function copy_link(d) {
	const link = `${host.base_url || window.location.origin}${dashboard_href(d.name)}`;
	try {
		await navigator.clipboard.writeText(link);
		host.notify?.(__("Link copied"), "green");
	} catch {
		host.notify?.(link, "blue");
	}
}

// -- Delete, asked first, as the dashboard's own page asks

const removing = ref(null);
const busy = ref(false);
const remove_error = ref("");
watch(removing, () => (remove_error.value = ""));
async function remove() {
	const d = removing.value;
	if (!d || busy.value) return;
	busy.value = true;
	try {
		await call("frappe.client.delete", { doctype: "Dashboard", name: d.name });
		removing.value = null;
		dashboards.value = dashboards.value.filter((x) => x.name !== d.name);
		host.notify?.(__("Deleted {0}", [d.title]), "green");
	} catch (e) {
		remove_error.value = error_text(e, __);
	} finally {
		busy.value = false;
	}
}

// -- the page head: New Dashboard, for whoever may make one

const creating = ref(false);
emit("title", __("Dashboards"));
call("frappe.client.has_permission", { doctype: "Dashboard", docname: "", perm_type: "create" })
	.then((r) =>
		emit(
			"actions",
			r?.has_permission
				? [
						{
							label: __("New Dashboard"),
							icon: "plus",
							kind: "primary",
							onClick: () => (creating.value = true),
						},
				  ]
				: []
		)
	)
	.catch(() => null);

const count_words = computed(() => {
	const n = dashboards.value?.length || 0;
	if (more.value) return __("The {0} changed last", [n]);
	return n === 1 ? __("1 dashboard") : __("{0} dashboards", [n]);
});
const empty_words = computed(() =>
	search.value.trim()
		? __('No dashboard named "{0}"', [search.value.trim()])
		: __("No dashboards yet. Make a chart in Explore and add it to a dashboard.")
);
const when = (value) => relative_time(value, host.locale, host.timezone);
const changed = (r) => `${r.modified_by} · ${when(r.modified)}`;
</script>

<template>
	<RecordList
		v-model:search="search"
		name="dashboards"
		:rows="dashboards"
		:columns="COLUMNS"
		:href="dashboard_door"
		:icon="(d) => (d.desk_view ? 'lucide-external-link' : 'lucide-layout-dashboard')"
		:menu="menu_for"
		:count_words="count_words"
		:empty_words="empty_words"
		:failed_words="__('The dashboards could not be read')"
		:error="error"
		:search_label="__('Search dashboards by name')"
		@open="open"
		@retry="load"
		@menu-open="opened"
	>
		<template #cell-cards="{ row }">
			<span
				v-if="row.desk_view"
				:title="
					__(
						'Opens on Desk\'s own dashboard page: Insights does not draw its charts yet'
					)
				"
				data-dashboards-desk
				>{{ __("Desk") }}</span
			>
			<span v-else>{{ row.cards || "–" }}</span>
		</template>
		<template #cell-modified="{ row, cut }">
			<span class="truncate" :title="changed(row)">{{ cut(changed(row)) }}</span>
		</template>
		<NewDashboardDialog v-model:open="creating" />
		<Dialog
			:open="Boolean(removing)"
			size="md"
			:title="__('Delete {0}?', [removing?.title || ''])"
			data-dashboards-dialog="delete"
			@update:open="(v) => !v && (removing = null)"
		>
			<div class="flex flex-col gap-3 text-p-base text-ink-gray-7">
				<p>{{ delete_words(removing?.maker || "", __) }}</p>
				<ErrorMessage v-if="remove_error" :message="remove_error" />
			</div>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button variant="outline" :label="__('Cancel')" @click="removing = null" />
					<Button
						variant="solid"
						theme="red"
						:label="__('Delete')"
						:loading="busy"
						@click="remove"
					/>
				</div>
			</template>
		</Dialog>
	</RecordList>
</template>
