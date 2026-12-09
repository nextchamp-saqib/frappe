<script setup>
// The picking page of ticket 79: every open choice of the builder's grammar, its ideas side by
// side, each a live mockup on fixed sample data. /desk/insights/mockups lists them all;
// /desk/insights/mockups/<choice> shows one. A route of developer mode only (insights.vue).
import { computed, defineAsyncComponent, onMounted } from "vue";
import { Button } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { CHOICES } from "./choices.js";
import { go } from "../explore_link.js";

const props = defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();

const VIEWS = {
	item: defineAsyncComponent(() => import("./choices/item.vue")),
	picker: defineAsyncComponent(() => import("./choices/picker.vue")),
	empty: defineAsyncComponent(() => import("./choices/empty.vue")),
	currency: defineAsyncComponent(() => import("./choices/currency.vue")),
	order: defineAsyncComponent(() => import("./choices/order.vue")),
	several: defineAsyncComponent(() => import("./choices/several.vue")),
	step: defineAsyncComponent(() => import("./choices/step.vue")),
	card: defineAsyncComponent(() => import("./choices/card.vue")),
	period: defineAsyncComponent(() => import("./choices/period.vue")),
	// the second round (ticket 84): what the spec's next parts ask of the screens
	column: defineAsyncComponent(() => import("./choices/column.vue")),
	any: defineAsyncComponent(() => import("./choices/any.vue")),
	list: defineAsyncComponent(() => import("./choices/list.vue")),
	formula: defineAsyncComponent(() => import("./choices/formula.vue")),
	bar: defineAsyncComponent(() => import("./choices/bar.vue")),
	chart_tab: defineAsyncComponent(() => import("./choices/chart_tab.vue")),
	// the third round (ticket 100): Saqib's picks asked for three drawings, on ticket 91's primitives
	group_editor: defineAsyncComponent(() => import("./round3/group_choice.vue")),
	columns: defineAsyncComponent(() => import("./round3/columns_choice.vue")),
	second_step: defineAsyncComponent(() => import("./round3/second_step_choice.vue")),
	// the fourth round (ticket 138): five things that wait for a drawing, on the screens' primitives
	currency_said: defineAsyncComponent(() => import("./round4/currency_choice.vue")),
	pivot: defineAsyncComponent(() => import("./round4/pivot_choice.vue")),
	compare_several: defineAsyncComponent(() => import("./round4/compare_choice.vue")),
	check_names: defineAsyncComponent(() => import("./round4/check_names_choice.vue")),
	my_order_long: defineAsyncComponent(() => import("./round4/my_order_choice.vue")),
	show_popovers: defineAsyncComponent(() => import("./round4/show_choice.vue")),
	// the fifth round (ticket 179): the Dataset screens
	dataset_write: defineAsyncComponent(() => import("./round5/write_choice.vue")),
	dataset_explore: defineAsyncComponent(() => import("./round5/explore_choice.vue")),
	dataset_readers: defineAsyncComponent(() => import("./round5/readers_choice.vue")),
	// the sixth round (ticket 185): the Data Source screens
	source_connect: defineAsyncComponent(() => import("./round6/connect_choice.vue")),
	source_dataset: defineAsyncComponent(() => import("./round6/dataset_choice.vue")),
	source_fails: defineAsyncComponent(() => import("./round6/fails_choice.vue")),
	// the seventh round (ticket 194): a number that is a level, and a year before
	balance_said: defineAsyncComponent(() => import("./round7/balance_choice.vue")),
	year_chart: defineAsyncComponent(() => import("./round7/year_chart_choice.vue")),
	year_number: defineAsyncComponent(() => import("./round7/year_number_choice.vue")),
	// the eighth round (ticket 229): what the quiet-screen rules leave open
	explore_cards: defineAsyncComponent(() => import("./round8/explore_cards_choice.vue")),
	see_all: defineAsyncComponent(() => import("./round8/see_all_choice.vue")),
	metric_card: defineAsyncComponent(() => import("./round8/metric_card_choice.vue")),
	reads: defineAsyncComponent(() => import("./round8/reads_choice.vue")),
	order_by: defineAsyncComponent(() => import("./round8/order_choice.vue")),
	show_rows: defineAsyncComponent(() => import("./round8/show_choice.vue")),
	chart_about: defineAsyncComponent(() => import("./round8/about_choice.vue")),
	section_empty: defineAsyncComponent(() => import("./round8/empty_choice.vue")),
	value_condition: defineAsyncComponent(() => import("./round8/condition_choice.vue")),
	number_period: defineAsyncComponent(() => import("./round8/number_period_choice.vue")),
	// ninth round (ticket 238): adding a Frappe site
	site_place: defineAsyncComponent(() => import("./round9/place_choice.vue")),
	site_pick_by: defineAsyncComponent(() => import("./round9/pick_by_choice.vue")),
	site_module_tick: defineAsyncComponent(() => import("./round9/module_tick_choice.vue")),
	site_linked: defineAsyncComponent(() => import("./round9/linked_choice.vue")),
	site_children: defineAsyncComponent(() => import("./round9/child_choice.vue")),
	site_after: defineAsyncComponent(() => import("./round9/after_choice.vue")),
	site_link: defineAsyncComponent(() => import("./round9/cross_link_choice.vue")),
	site_other_value: defineAsyncComponent(() => import("./round9/other_value_choice.vue")),
	// tenth round (ticket 240): the Frappe site's Data Source page, whole
	site_page: defineAsyncComponent(() => import("./round10/page_choice.vue")),
};

const one = computed(() => CHOICES.find((c) => c.id === props.route[0]) || null);
const shown = computed(() => (one.value ? [one.value] : CHOICES));
// ?idea=B shows one idea alone, for a screenshot
const only = computed(() => props.query?.idea || null);

onMounted(() => emit("title", one.value ? __("Mockups: {0}", [one.value.title]) : __("Mockups")));
// the second round (ticket 84) draws what the spec's next parts ask of the screens
const ROUNDS = [
	{
		n: 1,
		title: __("First round: the builder's grammar"),
		choices: CHOICES.filter((c) => !c.round),
	},
	{
		n: 2,
		title: __("Second round: what the spec's next parts add"),
		choices: CHOICES.filter((c) => c.round === 2),
	},
	{
		n: 3,
		title: __("Third round: what Saqib's picks asked to see drawn"),
		choices: CHOICES.filter((c) => c.round === 3),
	},
	{
		n: 4,
		title: __(
			"Fourth round: a currency said, a pivot, a compare on several values, small editors"
		),
		choices: CHOICES.filter((c) => c.round === 4),
	},
	{
		n: 5,
		title: __("Fifth round: the Dataset screens"),
		choices: CHOICES.filter((c) => c.round === 5),
	},
	{
		n: 6,
		title: __("Sixth round: the Data Source screens"),
		choices: CHOICES.filter((c) => c.round === 6),
	},
	{
		n: 7,
		title: __("Seventh round: a number that is a level, and a year before"),
		choices: CHOICES.filter((c) => c.round === 7),
	},
	{
		n: 8,
		title: __("Eighth round: quiet screens, what the rules leave open"),
		choices: CHOICES.filter((c) => c.round === 8),
	},
	{
		n: 9,
		title: __("Ninth round: adding a Frappe site"),
		choices: CHOICES.filter((c) => c.round === 9),
	},
	{
		n: 10,
		title: __("Tenth round: a Frappe site's Data Source page, whole"),
		choices: CHOICES.filter((c) => c.round === 10),
	},
];
// a choice's number on the page: its place, or its own ("22a") where one choice has parts
const number = (c) => c.number || String(CHOICES.indexOf(c) + 1);
const ROUND_NAMES = {
	2: __("Second round"),
	3: __("Third round"),
	4: __("Fourth round"),
	5: __("Fifth round"),
	6: __("Sixth round"),
	7: __("Seventh round"),
	8: __("Eighth round"),
	9: __("Ninth round"),
	10: __("Tenth round"),
};
const first_of_round_2 = CHOICES.find((c) => c.round === 2)?.id;
const first_of_round_3 = CHOICES.find((c) => c.round === 3)?.id;
const first_of_round_4 = CHOICES.find((c) => c.round === 4)?.id;
const first_of_round_5 = CHOICES.find((c) => c.round === 5)?.id;
const first_of_round_6 = CHOICES.find((c) => c.round === 6)?.id;
const first_of_round_7 = CHOICES.find((c) => c.round === 7)?.id;
const first_of_round_8 = CHOICES.find((c) => c.round === 8)?.id;
const first_of_round_9 = CHOICES.find((c) => c.round === 9)?.id;
const first_of_round_10 = CHOICES.find((c) => c.round === 10)?.id;
const href = (id) => "/desk/insights/mockups" + (id ? "/" + id : "");
</script>

<template>
	<div class="h-full overflow-y-auto bg-surface-base" data-mockups>
		<div class="mx-auto flex max-w-[1500px] flex-col gap-10 px-6 pb-16 pt-6">
			<header v-if="!one" class="flex max-w-3xl flex-col gap-3">
				<p class="text-p-base text-ink-gray-7">
					{{
						__(
							"Each choice below has two or three ideas, each a live mockup in frappe-ui on fixed sample data: click, type and use the keyboard. Nothing is saved. Pick one letter per choice. The designer's pick and its reason follow each choice's ideas. Wide ideas are stacked, the rest side by side."
						)
					}}
				</p>
				<div v-for="r in ROUNDS" :key="r.n" class="flex flex-col gap-1.5">
					<h2 class="text-base font-semibold text-ink-gray-8">{{ r.title }}</h2>
					<ol class="grid grid-cols-1 gap-x-8 gap-y-1 text-base sm:grid-cols-2">
						<li v-for="c in r.choices" :key="c.id">
							<button
								type="button"
								class="text-left text-ink-gray-8 underline decoration-outline-gray-3 underline-offset-4 hover:decoration-ink-gray-7"
								@click="go(host, href(c.id))"
							>
								{{ number(c) }}. {{ c.title }}
							</button>
						</li>
					</ol>
				</div>
			</header>
			<Button
				v-else
				class="self-start"
				variant="ghost"
				icon-left="lucide-arrow-left"
				:label="__('Every choice')"
				@click="go(host, href())"
			/>

			<section
				v-for="c in shown"
				:key="c.id"
				class="flex flex-col gap-4"
				:data-choice="c.id"
			>
				<div
					v-if="!one && c.id === first_of_round_2"
					class="flex max-w-4xl flex-col gap-1 border-t border-outline-gray-2 pt-8"
					data-round="2"
				>
					<span class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">{{
						__("Second round")
					}}</span>
					<p class="text-p-base text-ink-gray-7">
						{{
							__(
								"The screens the spec's next parts need (mvp/spec-next.md). They build on the first round's designer's picks: an item is one line, a picker is one popover with steps. A different pick there re-skins these, it does not redraw them."
							)
						}}
					</p>
				</div>
				<div
					v-if="!one && c.id === first_of_round_3"
					class="flex max-w-4xl flex-col gap-1 border-t border-outline-gray-2 pt-8"
					data-round="3"
				>
					<span class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">{{
						__("Third round")
					}}</span>
					<p class="text-p-base text-ink-gray-7">
						{{
							__(
								"Saqib picked among the fifteen choices on 29 Nov (mvp/grammar.md). Three of his answers asked for a drawing first: these. They are made of ticket 91's primitives (builder_shell), the parts the screens are built of now, so they look as the product will."
							)
						}}
					</p>
				</div>
				<div
					v-if="!one && c.id === first_of_round_4"
					class="flex max-w-4xl flex-col gap-1 border-t border-outline-gray-2 pt-8"
					data-round="4"
				>
					<span class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">{{
						__("Fourth round")
					}}</span>
					<p class="text-p-base text-ink-gray-7">
						{{
							__(
								"Five things wait for a drawing before they are built (ticket 138): where a number says its currency, a pivot, a compare on a card of several values, and three small editors. Made of the parts the screens are built of now (builder_shell, the island's one table, the number card, the currency refusal), so what is drawn is what would be built. Each idea says what building it touches and what the spec stores."
							)
						}}
					</p>
				</div>
				<div
					v-if="!one && c.id === first_of_round_5"
					class="flex max-w-4xl flex-col gap-1 border-t border-outline-gray-2 pt-8"
					data-round="5"
				>
					<span class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">{{
						__("Fifth round")
					}}</span>
					<p class="text-p-base text-ink-gray-7">
						{{
							__(
								"The Dataset screens (ticket 179). A Dataset's backend is built (ticket 178): a SQL query a System Manager writes, its typed columns and its readers. No screen knows one yet; the Desk form is the only way in. Three choices: where a Dataset is written, how a person meets one in Explore, and how its readers are told what they see. Each opens with what it is on any site; the samples are over framework DocTypes beside one over sales invoices."
							)
						}}
					</p>
				</div>
				<div
					v-if="!one && c.id === first_of_round_6"
					class="flex max-w-4xl flex-col gap-1 border-t border-outline-gray-2 pt-8"
					data-round="6"
				>
					<span class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">{{
						__("Sixth round")
					}}</span>
					<p class="text-p-base text-ink-gray-7">
						{{
							__(
								"The Data Source screens (ticket 185). A Data Source is another database a site reads, such as a support system's MariaDB or a web shop's Postgres; its backend is built (ticket 184) and only the Desk form shows it. Three choices: where Data Sources live and how one is connected, how a Dataset reads one, and what a person sees where a number is read when the source fails. The samples are a help desk's and a web shop's databases; every host and account is invented."
							)
						}}
					</p>
				</div>
				<div
					v-if="!one && c.id === first_of_round_7"
					class="flex max-w-4xl flex-col gap-1 border-t border-outline-gray-2 pt-8"
					data-round="7"
				>
					<span class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">{{
						__("Seventh round")
					}}</span>
					<p class="text-p-base text-ink-gray-7">
						{{
							__(
								"Two new ways to read a number over time. A level: stock on hand, members, open tickets, where each month carries on from the one before. And a year before: this month beside, or against, the same month last year. Three choices, each with three ideas; the examples come from a warehouse, a club and a help desk."
							)
						}}
					</p>
				</div>
				<div
					v-if="!one && c.id === first_of_round_8"
					class="flex max-w-4xl flex-col gap-1 border-t border-outline-gray-2 pt-8"
					data-round="8"
				>
					<span class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">{{
						__("Eighth round")
					}}</span>
					<p class="text-p-base text-ink-gray-7">
						{{
							__(
								"Every screen now follows six rules: short labels, explanation behind a click, nothing said twice, a dash for nothing, one look for each kind of thing, quiet until needed. Ten things the rules do not settle on their own, each drawn two or three ways. The examples come from a shop, a help desk and a club."
							)
						}}
					</p>
				</div>
				<div
					v-if="!one && c.id === first_of_round_9"
					class="flex max-w-4xl flex-col gap-1 border-t border-outline-gray-2 pt-8"
					data-round="9"
				>
					<span class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">{{
						__("Ninth round")
					}}</span>
					<p class="text-p-base text-ink-gray-7">
						{{
							__(
								"Adding a Frappe site as a source: where its DocTypes are picked, how, what comes along, what happens after, and how two sites meet. Eight choices; the examples are an invented company's ERP site and support site."
							)
						}}
					</p>
				</div>
				<div
					v-if="!one && c.id === first_of_round_10"
					class="flex max-w-4xl flex-col gap-1 border-t border-outline-gray-2 pt-8"
					data-round="10"
				>
					<span class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">{{
						__("Tenth round")
					}}</span>
					<p class="text-p-base text-ink-gray-7">
						{{
							__(
								"The ninth round drew small questions on a page that had no design of its own. This round draws the whole page three ways, each from a new source to a failed connection, with one main button in each state. The questions of 45 to 48 are answered inside each design. The example is the same invented company's ERP site."
							)
						}}
					</p>
				</div>
				<div class="flex max-w-4xl flex-col gap-1.5">
					<span
						v-if="one && c.round"
						class="text-sm font-medium uppercase tracking-wide text-ink-gray-5"
						>{{ ROUND_NAMES[c.round] }}</span
					>
					<h2 class="text-xl font-semibold text-ink-gray-9">
						{{ number(c) }}. {{ c.title }}
					</h2>
					<p class="text-p-base text-ink-gray-6">{{ c.ask }}</p>
					<p v-if="c.try" class="text-p-sm text-ink-gray-5">{{ c.try }}</p>
				</div>
				<div
					class="grid gap-5"
					:class="
						only
							? 'grid-cols-1'
							: c.wide
							? 'grid-cols-1'
							: 'grid-cols-[repeat(auto-fit,minmax(min(100%,430px),1fr))]'
					"
				>
					<article
						v-for="idea in c.ideas.filter((i) => !only || i.letter === only)"
						:key="idea.letter"
						class="flex min-w-0 flex-col gap-3"
						:data-idea="c.id + '-' + idea.letter"
					>
						<div class="flex items-center gap-2">
							<span
								class="grid size-6 place-items-center rounded-full bg-surface-gray-3 text-sm font-semibold text-ink-gray-8"
								>{{ idea.letter }}</span
							>
							<h3 class="text-lg font-medium text-ink-gray-8">{{ idea.name }}</h3>
						</div>
						<component :is="VIEWS[c.id]" :idea="idea.letter" />
						<dl class="grid grid-cols-[4.5rem_1fr] gap-x-2 gap-y-1 text-p-sm">
							<dt class="text-ink-gray-5">{{ __("For") }}</dt>
							<dd class="text-ink-gray-7">{{ idea.for }}</dd>
							<dt class="text-ink-gray-5">{{ __("Costs") }}</dt>
							<dd class="text-ink-gray-7">{{ idea.cost }}</dd>
						</dl>
					</article>
				</div>
				<div
					v-if="!only"
					class="flex max-w-4xl flex-col gap-1 rounded-4 bg-surface-gray-1 px-4 py-3 text-p-sm"
				>
					<div>
						<span class="font-medium text-ink-gray-8">{{
							__("Designer's pick: {0}.", [c.pick.letter])
						}}</span>
						<span class="text-ink-gray-7">{{ " " + c.pick.why }}</span>
					</div>
					<div v-if="c.touches" class="text-ink-gray-6">
						{{ __("Building it touches:") }} {{ c.touches }}
					</div>
				</div>
			</section>
		</div>
	</div>
</template>

<style>
/* echarts measures labels on a canvas, which has no letter-spacing; desk's body sets some, and a
   plot that inherits it clips the start of long axis labels (as chart/chart.vue does) */
[data-mockups] svg {
	letter-spacing: normal;
}
.analytics-mock-chart > * {
	height: 100%;
}
</style>
