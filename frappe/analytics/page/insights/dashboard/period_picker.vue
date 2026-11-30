<script setup>
// The dashboard's period on its bar: each card's own (no pick), Any time, a preset every card
// reads its rows in on its own date field, or one of the list's own rows: Last…, Before…,
// After…, Between…. The one list of periods (grammar P6), the condition step Explore's period
// opens, opened on the period now (P1, A1): an own row is marked with its words and opens its step
// with them.
import { computed, reactive, ref } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import BarButton from "./bar_button.vue";
import {
	own_key,
	own_value,
	period_key,
	period_label,
	picker_groups,
	preset_of,
} from "./periods.js";

const model = defineModel({ type: String, default: null });
const host = useHost();

const EACH = "__each";
const bar = ref(null);
// an empty card's "Change the period" opens this picker
defineExpose({ open: () => bar.value?.open() });
const now = computed(() => period_key(model.value));
const label = computed(() => period_label(now.value, { __, locale: host.locale }));

// whether the site has a fiscal year (an app answers the hook): asked once a page load, before
// the picker opens, so its list does not change under the person
let fiscal = null;
const field = reactive({
	label: __("Period"),
	fieldtype: "Date",
	kind: "date",
	periods: groups(),
	// an own row says the period as the bar does: "1 Oct – 31 Oct 2026"
	words: (v) => period_label(own_key(v), { __, locale: host.locale }),
});
function groups() {
	return picker_groups({ fiscal: Boolean(fiscal) }, __).map((g) => ({
		...g,
		items: g.items.map((i) => ({ ...i, key: i.key ?? EACH })),
	}));
}
if (fiscal === null)
	call("frappe.analytics.api.get_sources")
		.then((s) => {
			fiscal = Boolean(s?.fiscal_year);
			field.periods = groups();
		})
		.catch(() => (fiscal = false));

// the period now as the step holds it: a preset's words, Any time, each card's, or an own value
const value = computed(() => {
	if (!now.value) return EACH;
	if (now.value === "any") return "Any time";
	return own_value(now.value) || preset_of(now.value);
});
const root = () => ({ kind: "condition", title: __("Period"), field, value: value.value });

function pick({ value: v }) {
	if (v === EACH) model.value = null;
	else if (v && typeof v === "object") model.value = own_key(v);
	else if (v) model.value = period_key(v);
}
</script>

<template>
	<BarButton
		ref="bar"
		:root="root"
		:width="248"
		icon="lucide-calendar"
		:label="label"
		:name="__('Period: {0}', [label])"
		data-filter="timespan"
		@pick="pick"
	/>
</template>
