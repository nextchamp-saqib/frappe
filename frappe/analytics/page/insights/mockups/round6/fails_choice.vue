<script setup>
// Choice 29 (ticket 185): when a Data Source fails, at the place a number is read. A dashboard with
// two cards on a Dataset of Helpdesk and one on this site's ToDo, a chart's page, and Explore of the
// Dataset; the source is down, slow (its query passes 15 s), or now refuses its login. A reader is
// told one neutral sentence; a System Manager the reason and one way to fix it. The ideas differ
// in where that is said and where Retry is:
//   A  in each card and result, as any failure is today: red, with Retry (and the way for a System
//      Manager) in it. A third-wide card has room for the headline and its buttons only: the
//      System Manager's detail would push them out of it
//   B  one note at the top of the page for every card that waits on the source, with Retry there;
//      the cards themselves say only that they could not be read
//   C  quiet in place, "Not available just now"; the reason opens from a "Why?" beside it, and
//      Retry is the card's Refresh in its ⋯ and the page's own refresh
import { computed, ref, watch } from "vue";
import { Alert, Button, Dropdown, TabButtons } from "frappe-ui";
import { ChartCard, ChartContainer, NumberCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import ResultState from "../../builder_shell/result_state.vue";
import Section from "../../builder_shell/section.vue";
import Page6 from "./page6.vue";
import WhySays from "./why_says.vue";
import { failure_words } from "./run6.js";
import { SOURCES } from "./sample6.js";

const props = defineProps({ idea: { type: String, required: true } });

const PLACES = [
	{ value: "dashboard", label: __("A dashboard") },
	{ value: "chart", label: __("A chart") },
	{ value: "explore", label: __("Explore") },
];
const REASONS = [
	{ value: "down", label: __("Down") },
	{ value: "slow", label: __("Slow, past 15 s") },
	{ value: "login", label: __("Login refused") },
];
const VIEWERS = [
	{ value: "reader", label: __("A reader") },
	{ value: "manager", label: __("A System Manager") },
];
const place = ref("dashboard");
const reason = ref("down");
const viewer = ref("reader");
const retrying = ref(false);
watch([place, reason, viewer], () => (retrying.value = false));

const SOURCE = "Helpdesk";
const words = (label) =>
	failure_words(
		reason.value,
		{ viewer: viewer.value, source: SOURCE, label, host: SOURCES[SOURCE].host },
		__
	);
const manager = computed(() => viewer.value === "manager");
// a System Manager's one way: to the source, or to the Dataset whose query is slow
const way = computed(() =>
	reason.value === "slow"
		? { key: "dataset", label: __("Open Dataset {0}", ["Tickets"]), icon: "lucide-database" }
		: { key: "source", label: __("Open {0}", [SOURCE]), icon: "lucide-database-zap" }
);
function retry() {
	retrying.value = true;
	setTimeout(() => (retrying.value = false), reason.value === "slow" ? 1400 : 800);
}
const RETRY = { key: "retry", label: __("Retry"), icon: "lucide-rotate-cw" };
const act = (k) => k === "retry" && retry();

// the cards that read Helpdesk, by title
const FAILING = ["Open Tickets", "Tickets by Status"];
const card_buttons = computed(() => (manager.value ? [RETRY, way.value] : [RETRY]));
const page_label = computed(() =>
	place.value === "chart" ? "Tickets by Status" : place.value === "explore" ? "Tickets" : ""
);

// B: the note at the top of the page
const note = computed(() => {
	const many = place.value === "dashboard";
	if (!manager.value)
		return {
			title: many
				? __("{0} cards could not be read just now", [FAILING.length])
				: __("{0} could not be read just now", [page_label.value]),
			description: __("A System Manager can see why."),
		};
	const w = words("");
	return {
		title: w.message,
		description: many
			? __("{0} and {1} read it. {2}", [FAILING[0], FAILING[1], w.detail])
			: w.detail,
	};
});

// C: what "Why?" says
const why = computed(() => {
	if (!manager.value)
		return {
			text: __(
				"Its rows come from another database, which could not be read just now. Try again in a while; a System Manager can see why."
			),
		};
	const w = words("");
	return { text: w.message, detail: w.detail };
});
const card_menu = [
	{ label: __("Refresh"), icon: "lucide-rotate-cw", onClick: retry },
	{ label: __("Explore"), icon: "lucide-compass" },
];

const fmt = (v) => Number(v).toLocaleString("en-US");
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="max-w-full self-start overflow-x-auto">
				<TabButtons v-model="place" :options="PLACES" data-cases />
			</div>
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Helpdesk is") }}</span>
				<TabButtons v-model="reason" :options="REASONS" data-reasons />
			</div>
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Seen by") }}</span>
				<TabButtons v-model="viewer" :options="VIEWERS" data-viewer />
			</div>
		</div>

		<Page6
			:title="
				place === 'dashboard'
					? 'Support'
					: place === 'chart'
					? 'Tickets by Status'
					: __('Explore')
			"
			:nav="place === 'dashboard' ? 'Dashboards' : place === 'chart' ? 'Charts' : 'Explore'"
			:height="place === 'dashboard' ? (idea === 'B' ? 660 : 580) : 580"
		>
			<template #actions>
				<Button
					icon="lucide-refresh-cw"
					:aria-label="__('Refresh')"
					:loading="retrying"
					data-refresh
					@click="retry"
				/>
				<Button
					v-if="place === 'dashboard'"
					icon="lucide-ellipsis"
					:aria-label="__('More')"
				/>
				<Button
					v-if="place === 'dashboard'"
					variant="solid"
					icon-left="lucide-pencil"
					:label="__('Edit')"
				/>
				<Button
					v-else
					variant="solid"
					icon-left="lucide-save"
					:label="__('Save')"
					disabled
				/>
			</template>

			<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<!-- B: one note for the page -->
				<Alert
					v-if="idea === 'B' && !retrying"
					:theme="manager ? 'red' : 'gray'"
					:title="note.title"
					:description="note.description"
					:primary-action="{ label: __('Retry'), onClick: retry }"
					:secondary-action="
						manager ? { label: way.label, onClick: () => {} } : undefined
					"
					data-note
				/>

				<!-- ======================= the dashboard ======================= -->
				<template v-if="place === 'dashboard'">
					<div class="flex items-center gap-2">
						<Button icon-left="lucide-calendar" :label="__('This month')" />
					</div>
					<div class="grid grid-cols-3 gap-3">
						<div v-for="t in FAILING.slice(0, 1)" :key="t" class="h-[168px]">
							<NumberCard v-if="retrying" :title="t" :value="0" loading />
							<ResultState
								v-else-if="idea === 'A'"
								shape="card"
								kind="failed"
								:title="t"
								:message="words(t).message"
								:detail="manager ? '' : words(t).detail"
								:actions="card_buttons"
								data-card-failed
								@action="act"
							/>
							<ResultState
								v-else-if="idea === 'B'"
								shape="card"
								kind="empty"
								:title="t"
								:message="__('Could not be read just now')"
								:actions="[]"
							/>
							<ChartCard v-else class="h-full" data-card-quiet>
								<ChartContainer :title="t" empty>
									<template #actions>
										<Dropdown :options="card_menu" align="end">
											<Button
												variant="ghost"
												icon="lucide-ellipsis"
												:aria-label="__('More')"
											/>
										</Dropdown>
									</template>
									<template #empty>
										<WhySays :why="why" :way="way" :manager="manager" />
									</template>
								</ChartContainer>
							</ChartCard>
						</div>
						<div class="h-[168px]">
							<NumberCard
								:title="__('Open ToDos')"
								:value="37"
								:format="fmt"
								:delta="-8"
								delta-suffix="%"
								:delta-caption="__('vs last month')"
							/>
						</div>
						<div class="h-[168px]">
							<NumberCard
								:title="__('New Comments')"
								:value="214"
								:format="fmt"
								:delta="12"
								delta-suffix="%"
								:delta-caption="__('vs last month')"
							/>
						</div>
						<div class="col-span-3 h-[250px]">
							<ChartCard v-if="retrying" class="h-full" loading />
							<ResultState
								v-else-if="idea === 'A'"
								shape="card"
								kind="failed"
								:title="FAILING[1]"
								:subtitle="__('This month')"
								:message="words(FAILING[1]).message"
								:detail="words(FAILING[1]).detail"
								:actions="card_buttons"
								data-card-failed
								@action="act"
							/>
							<ResultState
								v-else-if="idea === 'B'"
								shape="card"
								kind="empty"
								:title="FAILING[1]"
								:subtitle="__('This month')"
								:message="__('Could not be read just now')"
								:actions="[]"
							/>
							<ChartCard v-else class="h-full" data-card-quiet>
								<ChartContainer
									:title="FAILING[1]"
									:subtitle="__('This month')"
									empty
								>
									<template #actions>
										<Dropdown :options="card_menu" align="end">
											<Button
												variant="ghost"
												icon="lucide-ellipsis"
												:aria-label="__('More')"
											/>
										</Dropdown>
									</template>
									<template #empty>
										<WhySays :why="why" :way="way" :manager="manager" />
									</template>
								</ChartContainer>
							</ChartCard>
						</div>
					</div>
				</template>

				<!-- ================= a chart's page, and Explore: the result area ================= -->
				<template v-else>
					<p class="text-sm text-ink-gray-6">{{ __("This month") }}</p>
					<div
						class="flex min-h-[20rem] flex-1 flex-col rounded-4 border border-outline-gray-2"
					>
						<ResultState v-if="retrying" kind="loading" />
						<ResultState
							v-else-if="idea === 'A'"
							kind="failed"
							:message="words(page_label).message"
							:detail="words(page_label).detail"
							:actions="card_buttons"
							data-page-failed
							@action="act"
						/>
						<ResultState
							v-else-if="idea === 'B'"
							kind="empty"
							icon="lucide-database-zap"
							:message="__('Could not be read just now')"
							:actions="[]"
						/>
						<div
							v-else
							class="flex flex-1 items-center justify-center"
							data-page-quiet
						>
							<WhySays :why="why" :way="way" :manager="manager" page />
						</div>
					</div>
				</template>
			</div>

			<aside
				v-if="place !== 'dashboard'"
				class="flex w-[19rem] shrink-0 flex-col overflow-y-auto border-l border-outline-gray-1 px-4"
			>
				<Section :title="__('Source')" :can_add="false" :count="1">
					<Item icon="lucide-database" label="Tickets" :removable="false" />
				</Section>
				<Section :title="__('Filters')" :count="1">
					<Item
						icon="lucide-calendar"
						:label="__('Opened At')"
						:value="__('This month')"
					/>
				</Section>
				<Section
					:title="__('Group By')"
					:count="place === 'chart' ? 1 : 0"
					:empty="__('Not grouped: one row per row')"
				>
					<Item v-if="place === 'chart'" icon="lucide-type" :label="__('Status')" />
				</Section>
				<Section v-if="place === 'chart'" :title="__('Values')" :count="1">
					<Item icon="lucide-hash" :label="__('Tickets')" :value="__('Count')" />
				</Section>
			</aside>
		</Page6>
	</div>
</template>
