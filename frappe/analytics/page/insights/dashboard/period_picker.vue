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
	periods_back,
	picker_groups,
	preset_of,
} from "./periods.js";

const model = defineModel({ type: String, default: null });
// what every number card's change is against (32 B): "year", "previous", or null for each card's own
const compare = defineModel("compare", { type: String, default: null });
const props = defineProps({
	// the dashboard holds a number card: its period offers what their changes are against
	numbers: { type: Boolean, default: false },
});
const host = useHost();

const EACH = "__each";
const bar = ref(null);
// an empty card's "Change the period" opens this picker
defineExpose({ open: () => bar.value?.open() });
const now = computed(() => period_key(model.value));
// Any time has no period before it: the cards show no change, and the button says none
const compares = computed(() => props.numbers && now.value !== "any");
const label = computed(() => {
	const period = period_label(now.value, { __, locale: host.locale });
	if (!compares.value) return period;
	if (compare.value === "year") return __("{0} · vs a year before", [period]);
	if (compare.value === "previous") return __("{0} · vs the period before", [period]);
	const n = periods_back(compare.value);
	if (n) return __("{0} · vs {1} periods before", [period, n]);
	return period;
});
// each card's own first, as "Each card's period" and "Show by: each card's own" are
const COMPARE_ROWS = [
	{ key: "compare:own", label: "Each card's own", icon: "lucide-layers" },
	{ key: "compare:previous", label: "The period before", icon: "lucide-arrow-left" },
	{ key: "compare:year", label: "The same days a year before", icon: "lucide-calendar-sync" },
	// N periods of each card's interval before: N is the next step's (2 to 24)
	{ key: "compare:periods", label: "Periods before…", icon: "lucide-history" },
];

// whether the site has a fiscal year (an app answers the hook): asked once a page load, before
// the picker opens, so its list does not change under the person
let fiscal = null;
const field = reactive({
	label: __("Period"),
	fieldtype: "Date",
	kind: "date",
	get periods() {
		return [...periods.value, ...compare_groups()];
	},
	get also_current() {
		if (!props.numbers) return null;
		return periods_back(compare.value)
			? "compare:periods"
			: `compare:${compare.value || "own"}`;
	},
	// an own row says the period as the bar does: "1 Oct – 31 Oct 2026"
	words: (v) => period_label(own_key(v), { __, locale: host.locale }),
});
const periods = ref(groups());
function compare_groups() {
	if (!props.numbers) return [];
	return [
		{
			label: __("Each card's change is against"),
			items: COMPARE_ROWS.map((r) => ({
				key: r.key,
				label: __(r.label),
				icon: r.icon,
				...(r.key === "compare:periods"
					? {
							back: {
								title: __("How many periods before"),
								of: { compare_periods: true },
								n: periods_back(compare.value),
								words: (n) =>
									n
										? __("Each card's change against {0} periods before", [n])
										: "",
							},
					  }
					: { value: { compare: r.key === "compare:own" ? null : r.key.slice(8) } }),
				// the list's rows are read when it opens, so the period it opens on decides
				disabled: now.value === "any" && r.key !== "compare:own",
				title:
					now.value === "any" && r.key !== "compare:own"
						? __("Pick a period first: Any time has nothing to compare")
						: "",
			})),
		},
	];
}
function groups() {
	return picker_groups({ fiscal: Boolean(fiscal) }, __).map((g) => ({
		...g,
		items: g.items.map((i) => ({ ...i, key: i.key ?? EACH })),
	}));
}
if (fiscal === null)
	call("frappe.analytics.page.insights.api.get_sources")
		.then((s) => {
			fiscal = Boolean(s?.fiscal_year);
			periods.value = groups();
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
	if (v && typeof v === "object" && v.compare_periods) compare.value = `periods:${v.back}`;
	else if (v && typeof v === "object" && "compare" in v) compare.value = v.compare;
	else if (v === EACH) model.value = null;
	else if (v && typeof v === "object") model.value = own_key(v);
	else if (v) model.value = period_key(v);
}
</script>

<template>
	<BarButton
		ref="bar"
		:root="root"
		icon="lucide-calendar"
		:label="label"
		:name="__('Period: {0}', [label])"
		data-filter="timespan"
		@pick="pick"
	/>
</template>
