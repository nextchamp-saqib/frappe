<script setup>
// The dashboard's period on its bar: each card's own (no pick), Any time, a preset every card
// reads its rows in on its own date field, or one of the list's own rows: Last…, Before…,
// After…, Between…. The one list of periods (grammar P6), in one picker opened on the period now
// (P1, A1); an own row goes on to its step, which opens on the period now when it is that kind.
import { computed, reactive, ref } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import BarButton from "./bar_button.vue";
import { OWN, own_step } from "../builder_shell/periods.js";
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
// the period now, when it is one of the list's own rows: what its step opens on
const own = computed(() => own_value(now.value));
const OWN_ICON = {
	"Last…": "lucide-history",
	"Before…": "lucide-arrow-left-to-line",
	"After…": "lucide-arrow-right-to-line",
	"Between…": "lucide-calendar-range",
};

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
				icon: i.key === null ? "lucide-layers" : OWN_ICON[i.key] || "lucide-calendar",
				next: OWN.includes(i.key)
					? () => ({
							kind: "condition",
							title: i.label.replace(/…$/, ""),
							field: {
								label: __("Period"),
								fieldtype: "Date",
								step: own_step(i.key),
							},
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
	if (own.value) return [OWN.find((k) => own_step(k) === own_step(own.value))];
	if (!now.value) return [EACH];
	return [now.value === "any" ? "Any time" : preset_of(now.value)];
});
const value = computed(() => own.value);
// a period of one's own opens on its step, as it is now (A1); Back is the list
const open_depth = computed(() => (own.value ? 1 : 0));

function pick({ item, value: v }) {
	const key = own_key(v);
	if (key) model.value = key;
	else if (item && !OWN.includes(item.key))
		model.value = item.key === EACH ? null : period_key(item.key);
}
</script>

<template>
	<BarButton
		ref="bar"
		:root="root"
		:current="current"
		:value="value"
		:open_depth="open_depth"
		:width="248"
		icon="lucide-calendar"
		:label="label"
		:name="__('Period: {0}', [label])"
		data-filter="timespan"
		@pick="pick"
	/>
</template>
