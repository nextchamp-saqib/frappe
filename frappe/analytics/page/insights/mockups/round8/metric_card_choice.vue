<script setup>
// Choice 35 (ticket 229): what one Metric card on the home page shows. Today a card can hold two
// numbers (one per currency), a grey "Dec 2026 (to date)" and a sentence where there is no value.
// In every idea: the section says "This month" once; a number in two currencies is one figure in
// the site's currency, its parts on hover; no value is a dash. The ideas differ in the change:
//   A  the number alone; its change on hover
//   B  the number and its signed change beside it, green or red as better or worse
//   C  the number and a small line of its twelve months; the change on hover
import { computed, ref } from "vue";
import { TabButtons, Tooltip } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Home8 from "./home8.vue";
import { HOMES, HOME_TABS } from "./sample8.js";

const props = defineProps({ idea: { type: String, required: true } });

const site = ref("shop");
const H = computed(() => HOMES[site.value]);

const figure = (m) =>
	m.value == null
		? "—"
		: (m.currency ? m.currency + " " : "") +
		  Number(m.value).toLocaleString(m.currency === "₹" ? "en-IN" : "en-US");
const change_text = (m) =>
	m.change == null
		? ""
		: `${m.change > 0 ? "+" : m.change < 0 ? "−" : ""}${Math.abs(m.change)}%`;
const tone = (m) =>
	m.change == null || !m.better
		? "text-ink-gray-5"
		: m.change > 0 === (m.better === "Higher")
		? "text-ink-green-7"
		: "text-ink-red-7";
// what hover says: the parts of a number in two currencies, the change and its days
function hover(m) {
	const lines = [];
	if (m.parts) lines.push(m.parts.map(([v, c]) => `${c}: ${v}`).join(" · "));
	if (m.value == null) lines.push(__("Nothing yet this month"));
	else if (m.change != null && props.idea !== "B")
		lines.push(__("{0} on {1}", [change_text(m), m.level ? __("8 Nov") : __("1–8 Nov")]));
	else if (m.change != null) lines.push(__("vs {0}", [m.level ? __("8 Nov") : __("1–8 Nov")]));
	return lines.join(" · ");
}
// the twelve months as a line: its points scaled to the box, a gap where a month has nothing
function spark(m) {
	const vals = m.spark.filter((v) => v != null);
	const lo = Math.min(...vals);
	const hi = Math.max(...vals);
	const pts = m.spark
		.map((v, i) =>
			v == null ? null : [(i / 11) * 100, 26 - ((v - lo) / (hi - lo || 1)) * 22]
		)
		.filter(Boolean);
	// the month still running is a light dashed end, never a point that looks final (rule 4);
	// with nothing in it yet, the line stops at the last whole month
	const run = m.spark[11] != null;
	const done = run ? pts.slice(0, -1) : pts;
	const line = (ps) => ps.map((p) => p.join(",")).join(" ");
	return { line: line(done), running: run ? line(pts.slice(-2)) : "" };
}
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="site" :options="HOME_TABS" data-cases />
			</div>
			<span class="text-sm text-ink-gray-5">{{
				__("8 Dec 2026. Hover a card for what it leaves out.")
			}}</span>
		</div>
		<Home8 :height="330">
			<section class="flex flex-col gap-3" data-home-section="metrics">
				<div class="flex h-7 items-center gap-2">
					<h2 class="text-lg font-semibold text-ink-gray-8">{{ __("Metrics") }}</h2>
					<span class="text-base text-ink-gray-5">{{ __("This month") }}</span>
				</div>
				<div class="grid grid-cols-4 gap-3">
					<Tooltip v-for="m in H.metrics" :key="m.title" :text="hover(m)">
						<button
							type="button"
							class="flex min-w-0 flex-col gap-1.5 rounded-4 border border-outline-gray-1 bg-surface-elevation-2 px-4 py-3 text-left transition-colors hover:border-outline-gray-3"
							data-card
						>
							<span class="truncate text-sm text-ink-gray-6">{{ m.title }}</span>
							<span class="flex items-baseline gap-2">
								<span
									class="truncate text-2xl font-semibold tabular-nums"
									:class="
										m.value == null ? 'text-ink-gray-4' : 'text-ink-gray-9'
									"
									data-figure
									>{{ figure(m) }}</span
								>
								<span
									v-if="idea === 'B' && m.value != null && m.change != null"
									class="shrink-0 text-sm font-medium tabular-nums"
									:class="tone(m)"
									data-change
									>{{ change_text(m) }}</span
								>
							</span>
							<svg
								v-if="idea === 'C'"
								class="h-7 w-full overflow-visible text-ink-gray-4"
								viewBox="0 0 100 28"
								preserveAspectRatio="none"
								aria-hidden="true"
								data-spark
							>
								<polyline
									:points="spark(m).line"
									fill="none"
									stroke="currentColor"
									stroke-width="1.5"
									vector-effect="non-scaling-stroke"
								/>
								<polyline
									v-if="spark(m).running"
									:points="spark(m).running"
									fill="none"
									stroke="currentColor"
									stroke-width="1.5"
									stroke-dasharray="2 3"
									opacity="0.6"
									vector-effect="non-scaling-stroke"
								/>
							</svg>
						</button>
					</Tooltip>
				</div>
			</section>
		</Home8>
	</div>
</template>
