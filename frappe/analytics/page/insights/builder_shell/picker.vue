<script setup>
// The field picker: a capped menu beside the panel. Search on top, five rows at rest,
// "N more: type to search", search across levels with the path. A Link row's chevron opens its
// record's fields one menu further left, and on from there. Related records sit at the foot, and
// the search finds their values too ("Minimum of Posting Date", Customer › Sales Invoice).
// Picks a field: `pick` gets it as the step names it (`customer.territory`, "Customer ›
// Territory"); a value from related records comes with the new column that makes it.
import { computed, onMounted, ref } from "vue";
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "./list_menu.vue";
import RelatedMenu from "./related_menu.vue";
import SideMenu from "./side_menu.vue";
import {
	level_rows,
	linked_level,
	related_field,
	related_rows,
	related_values,
} from "./use_field_picker.js";
import { related_cut } from "../explore/state.js";
import Picker from "./picker.vue";

const props = defineProps({
	anchor: { type: Object, default: null },
	// this level's fields, when the host has them (the step's own); else `doctype` is described
	own: { type: Array, default: null },
	deeper: { type: Array, default: () => [] },
	related: { type: Array, default: () => [] },
	self: { type: String, default: null },
	// a linked level: the DocType, and the path to it
	doctype: { type: String, default: null },
	prefix: { type: String, default: "" },
	prefix_labels: { type: Array, default: () => [] },
	accept: { type: Function, default: () => true },
	links: { type: Boolean, default: true },
	// offer Related records at the foot
	with_related: { type: Boolean, default: false },
	placeholder: { type: String, default: "" },
	// fieldnames listed first at rest: the date the step reads
	lead: { type: Array, default: () => [] },
});
const emit = defineEmits(["pick", "close"]);

const loaded = ref(null);
const error = ref(null);
onMounted(async () => {
	if (props.own) return;
	try {
		loaded.value = await linked_level(props.doctype, props.prefix, props.prefix_labels);
	} catch {
		error.value = __("You cannot read {0}.", [props.doctype]);
		loaded.value = { own: [], deeper: [], related: [] };
	}
});

const level = computed(() =>
	props.own
		? { own: props.own, deeper: props.deeper, related: props.related, self: props.self }
		: loaded.value
		? { ...loaded.value, self: props.doctype }
		: null
);
const rows = computed(() =>
	level.value
		? level_rows({
				own: level.value.own,
				deeper: level.value.deeper,
				self: level.value.self,
				accept: props.accept,
				links: props.links,
				lead: props.lead,
		  })
		: { field_rows: [], search_rows: [] }
);
const foot = computed(() => {
	const related = level.value?.related || [];
	if (!props.with_related || !related.length) return [];
	return [
		{
			key: "related",
			label: __("Related records"),
			icon: "lucide-git-branch",
			hint: String(related.length),
			info: __("Tables of {0}, and records with a Link field to it", [level.value.self]),
			into: true,
		},
	];
});

// the search across related records: the values of the form's own lists (its tables and
// Connections, at most a dozen), asked once when the person first types
const RELATED_SEARCHED = 12;
const related_found = ref([]);
let related_asked = false;
async function search_related(text) {
	const related = level.value?.related || [];
	if (related_asked || !props.with_related || !related.length || text.trim().length < 2) return;
	related_asked = true;
	// the Connections come first in related_rows; the tables after them
	const lists = related_rows(related).slice(0, Math.min(related_cut(related), RELATED_SEARCHED));
	const owner = props.prefix_labels.join(" › ") || level.value.self;
	const found = await Promise.all(
		lists.map(async (list) => {
			try {
				const v = await related_values(
					list.entry,
					props.prefix || null,
					props.prefix_labels.join(" › ") || null
				);
				return [...v.rows, ...v.search].map((r) => ({ list, r }));
			} catch {
				return [];
			}
		})
	);
	const seen = new Set();
	related_found.value = found
		.flat()
		.map(({ list, r }) => ({ list, r, field: related_field(r.make()) }))
		.filter(({ list, r, field }) => {
			const key = `${list.key}:${r.key}`;
			if (seen.has(key) || !props.accept(field)) return false;
			seen.add(key);
			return true;
		})
		.map(({ list, r, field }) => ({
			key: `related:${list.key}:${r.key}`,
			label: r.label,
			description: `${owner} › ${list.label}`,
			search: list.label,
			icon: r.icon,
			group: __("Related records"),
			field,
			pick: true,
		}));
}

const sub = ref(null); // {kind: "link" | "related", row, anchor}
function into(row, anchor) {
	sub.value =
		row.key === "related" ? { kind: "related", anchor } : { kind: "link", row, anchor };
}
function pick(row) {
	if (row.key === "related") return;
	emit("pick", row.field);
}
</script>

<template>
	<SideMenu :anchor="anchor" @close="emit('close')">
		<ListMenu
			:groups="[{ items: rows.field_rows }]"
			:search_only="[...rows.search_rows, ...related_found]"
			:found_label="related_found.length ? __('Fields') : ''"
			:found_empty="__('No field of {0}', [level?.self || doctype || ''])"
			:foot="foot"
			:loading="!level"
			:empty="error || ''"
			:placeholder="
				placeholder || (doctype ? __('Search {0} fields', [doctype]) : __('Search fields'))
			"
			:open_key="sub?.kind === 'related' ? 'related' : sub?.row?.key || null"
			data-picker
			@search="search_related"
			@pick="pick"
			@into="into"
		/>
	</SideMenu>
	<Picker
		v-if="sub?.kind === 'link'"
		:key="sub.row.key"
		:anchor="sub.anchor"
		:doctype="sub.row.field.options"
		:prefix="sub.row.field.fieldname"
		:prefix_labels="[...prefix_labels, sub.row.field.label.split(' › ').pop()]"
		:accept="accept"
		:links="links"
		@pick="(f) => emit('pick', f)"
		@close="sub = null"
	/>
	<RelatedMenu
		v-if="sub?.kind === 'related'"
		:anchor="sub.anchor"
		:rows="related_rows(level.related)"
		:via="prefix || null"
		:via_label="prefix_labels.join(' › ') || null"
		:accept="accept"
		@pick="(f) => emit('pick', f)"
		@close="sub = null"
	/>
</template>
