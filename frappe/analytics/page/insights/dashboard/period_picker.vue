<script setup>
// The dashboard's period on its bar: each card's own (no pick), Any time, a preset every card
// reads its rows in on its own date field, or Between two days. The one list of periods
// (grammar P6), in one picker opened on the period now (P1, A1).
import { computed, reactive, ref } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import BarButton from "./bar_button.vue";
import {
	BETWEEN,
	between_key,
	period_key,
	period_label,
	picker_groups,
	preset_of,
	range_of,
} from "./periods.js";

const model = defineModel({ type: String, default: null });
const host = useHost();

const EACH = "__each";
const bar = ref(null);
// an empty card's "Change the period" opens this picker
defineExpose({ open: () => bar.value?.open() });
const now = computed(() => period_key(model.value));
const label = computed(() => period_label(now.value, { __, locale: host.locale }));
const between = computed(() => {
	const r = range_of(now.value);
	return r?.from ? [r.from, r.to] : null;
});

// whether the site has a fiscal year (an app answers the hook): asked once a page load
let fiscal = null;
function root() {
	const level = reactive({
		title: __("Period"),
		placeholder: __("Period…"),
		noun: __("period"),
		groups: [],
	});
	const fill = () => {
		level.groups = picker_groups({ fiscal: Boolean(fiscal) }, __).map((g) => ({
			...g,
			items: g.items.map((i) => ({
				...i,
				key: i.key ?? EACH,
				icon:
					i.key === null
						? "lucide-layers"
						: i.key === BETWEEN
						? "lucide-calendar-range"
						: "lucide-calendar",
				next:
					i.key === BETWEEN
						? () => ({
								kind: "condition",
								title: __("Between two days"),
								field: { label: __("Period"), fieldtype: "Date" },
						  })
						: undefined,
			})),
		}));
	};
	fill();
	if (fiscal === null)
		call("frappe.analytics.api.get_sources")
			.then((s) => {
				fiscal = Boolean(s?.fiscal_year);
				fill();
			})
			.catch(() => (fiscal = false));
	return level;
}
const current = computed(() => {
	if (between.value) return [BETWEEN];
	if (!now.value) return [EACH];
	return [now.value === "any" ? "Any time" : preset_of(now.value)];
});
const value = computed(() => ({ between: between.value || ["", ""] }));

function pick({ item, value: v }) {
	if (v?.between) model.value = between_key(v.between[0], v.between[1]);
	else if (item && item.key !== BETWEEN)
		model.value = item.key === EACH ? null : period_key(item.key);
}
</script>

<template>
	<BarButton
		ref="bar"
		:root="root"
		:current="current"
		:value="value"
		:width="248"
		icon="lucide-calendar"
		:label="label"
		:name="__('Period: {0}', [label])"
		data-filter="timespan"
		@pick="pick"
	/>
</template>
