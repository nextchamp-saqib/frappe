<script setup>
// A number on a card, as compact as frappe-ui's NumberCard and built on its ChartCard: the title
// with the period under it, where a chart card says it (grammar U4, which NumberCard has no line
// for), then the figure. A sum over
// two currencies is one figure per currency, never one added figure (U1), each written as Desk
// writes it when the site's formats are given. Several values give way in one order (critic 7 #14,
// second round): all on one line whole, a size down and another; then the values wrap to rows,
// names and figures whole; then a value's own figures one under another; only a value that alone
// does not fit its row has its figures shortened ("₹ 36.68 Cr", one precision on the card); a
// value's name, which tells two figures apart, is cut last, after a word. A cut or short text is
// whole on hover. No value, a load and a failure are NumberCard's own
// three states, with Retry on a failure; no rows is said as the chart card says it, with what left
// nothing. A refusal is not a failure: it is said in plain ink with
// a lock, as the page and the chart card say it (T6). Several values are figures side by side, each
// labelled; one with nothing to show is a dash, never left out.
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { Button, Skeleton, Tooltip } from "frappe-ui";
import { ChartCard } from "frappe-ui/charts";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { figure_text } from "./number_figures.js";
import { cut_at_word } from "../list_fit.js";
import { refusal_parts, refused_go } from "../explore_link.js";
import { short_amount, short_decimals } from "../chart/short_amount.js";

const props = defineProps({
	title: { type: String, required: true },
	// the period the figure covers, and any filter of the card's own
	subtitle: { type: String, default: "" },
	// [{ value, currency?, label? }]: one per currency, or one per company or value labelled by it
	figures: { type: Array, default: () => [] },
	loading: { type: Boolean, default: false },
	// what failed, in the person's words
	error: { type: String, default: "" },
	retry: { type: Boolean, default: true },
	// what the person may not read ("You cannot read Sales Invoice")
	refused: { type: String, default: "" },
	locale: { type: String, default: undefined },
	// the site's number formats, as the result table takes them
	formats: { type: Object, default: null },
	// one figure's change against the period before: { value, unit, tone, caption, figure? }, in
	// the figure's own unit when `figure` ({ currency, type }) is given. Several values carry their
	// changes on their figures (`figure.delta`), and this is only what they are compared with,
	// { value: null, caption }.
	delta: { type: Object, default: null },
	// the figure opens what is behind it (the rows), by a click or Enter
	opens: { type: Boolean, default: false },
	// no rows: a count of 0 or a sum of nothing is said as a chart says it (T3, N7), with what
	// left nothing and the buttons that open it, [{ key, label, icon? }]
	empty: { type: Boolean, default: false },
	empty_message: { type: String, default: "" },
	empty_actions: { type: Array, default: () => [] },
	// a failed state's way out, beside or in place of Retry: [{ key, label, icon }]
	error_actions: { type: Array, default: () => [] },
	// its red line, when the failure has words of its own ("Data Source Warehouse did not answer")
	error_message: { type: String, default: "" },
});
const emit = defineEmits(["retry", "open", "action"]);

const present = (v) => v !== null && v !== undefined && !Number.isNaN(v);
// a labelled figure with no value is one of several: it stays, as a dash
const shown = computed(() =>
	props.figures.some((f) => present(f.value))
		? props.figures.filter((f) => present(f.value) || f.label || f.group)
		: []
);
const text = (f) =>
	present(f.value) ? figure_text(f, { locale: props.locale, formats: props.formats }) : "—";
// shortened as the chart's axis writes it: the one short form (short_amount.js)
const host = useHost();
const refusal = refusal_parts({}, __);
const shortens = (f) => f.type !== "percent" && present(f.value);
const short_opts = (f) => ({ currency: f.currency || null, host: host || {} });
// one precision for the short figures of one card ("$ 534.80 K" beside "$ 10.84 M"), and a
// figure under a thousand, which has no unit, written whole ("$ 0.00", "66"; critic 7 #14)
const short_places = computed(() =>
	Math.max(
		0,
		...shown.value
			.filter((f, k) => gains(f) && short.value.includes(group_of.value[k]))
			.map((f) => short_decimals(f.value, short_opts(f)).decimals)
	)
);
// a figure is shortened only where its short form is shorter: "1,400", never "1.40 K"
const gains = (f) =>
	shortens(f) &&
	Boolean(short_decimals(f.value, short_opts(f))?.unit) &&
	short_amount(f.value, { ...short_opts(f), locale: props.locale, __ }).length < text(f).length;
function short_text(f) {
	if (!gains(f)) return text(f);
	return short_amount(f.value, {
		...short_opts(f),
		locale: props.locale,
		decimals: short_places.value,
		__,
	});
}

// the figure's fit, measured: one figure starts at NumberCard's size, several a size down
const SIZES = ["text-3xl-semibold", "text-2xl-semibold", "text-xl-semibold"];
const step = ref(0);
// the values wrap to rows, each whole (as at 390)
const wrapped = ref(false);
// a value's own figures wrap too, one under another, each whole with its label
const parted = ref(false);
// the values (their groups' indices) that alone do not fit a row: their figures turn short
const short = ref([]);
// last, a value's name wider than a row is cut after a word: { [group]: its cut text }
const names_cut = ref({});
const shortened = computed(() => short.value.length > 0);
const first = computed(() => (shown.value.length > 1 ? 1 : 0));
const size = computed(() => SIZES[Math.max(step.value, first.value)]);
// each figure's value, by the index of its group (`groups`)
const group_of = computed(() => {
	let j = -1;
	return shown.value.map((f, k) => {
		if (!(k && f.group && shown.value[k - 1].group === f.group)) j++;
		return j;
	});
});
const texts = computed(() =>
	shown.value.map((f, k) => {
		const whole = text(f);
		return {
			...f,
			k,
			whole,
			text: short.value.includes(group_of.value[k]) ? short_text(f) : whole,
		};
	})
);
// several values, one of several figures: the value's name once over its figures, each figure
// under what tells it apart (its currency); a value's figures stay on one line, and values that do
// not fit go a value per line (critic 6 #15). A figure with no `group` is a group of its own.
const groups = computed(() =>
	texts.value.reduce((out, t) => {
		const last = out[out.length - 1];
		if (t.group && last?.name === t.group) last.items.push(t);
		else out.push({ name: t.group || "", items: [t] });
		return out;
	}, [])
);
// a text cut to one line has its whole on hover, in frappe-ui's Tooltip, and only when it is cut
// (grammar I2, critic 6 #18, #19, #31): each `[data-cut]` measured when the card's size or its
// words change
const head = ref(null);
const cut = ref({});
async function measure_cut() {
	await nextTick();
	const box = head.value;
	if (!box) return;
	cut.value = Object.fromEntries(
		[...box.querySelectorAll("[data-cut]")].map((el) => [
			el.dataset.cut,
			el.scrollWidth > el.clientWidth + 1,
		])
	);
}
const head_observer = new ResizeObserver(() => measure_cut());
watch(head, (now, before) => {
	if (before) head_observer.unobserve(before);
	if (now) head_observer.observe(now);
});
onBeforeUnmount(() => head_observer.disconnect());
watch(
	() => [
		props.title,
		props.subtitle,
		props.delta?.caption,
		texts.value.map((t) => `${t.group || ""}:${t.label || ""}`).join("|"),
	],
	measure_cut
);

const figure = ref(null);
// the figures' own widths, measured: a figure keeps its whole width and its label is cut to it,
// so the card turns short only when the figures themselves do not fit, never for a label's length
// (critic 6 #6)
const widths = ref([]);
const group_widths = ref([]);
const text_width = (el) => {
	const range = document.createRange();
	range.selectNodeContents(el);
	return range.getBoundingClientRect().width;
};
const GAP = 12; // gap-x-3
const pen = document.createElement("canvas").getContext("2d");
// where the card stands: whether all fit on one line, the values whose figures alone are wider than
// a row, and those whose name is
function state() {
	const box = el_of(figure.value);
	if (!box) return null;
	// a figure is as wide as its number or its label, whichever is wider: the label that tells two
	// figures apart is never the part cut (critic 6 #15)
	const each = [...box.querySelectorAll("[data-figure-item]")].map((item) =>
		Math.max(
			...[
				...item.querySelectorAll(
					"[data-figure], [data-figure-label], [data-figure-change]"
				),
			].map(text_width)
		)
	);
	widths.value = each;
	// in fractions of a pixel: a figure a part of a pixel too wide drew its "…" (critic 5 B-5)
	const room = box.getBoundingClientRect().width + 0.01;
	const line = (ws) => ws.reduce((a, w) => a + w, 0) + GAP * Math.max(ws.length - 1, 0);
	const name_els = [...box.querySelectorAll("[data-group]")].map((el) =>
		el.querySelector("[data-figure-value]")
	);
	const names = groups.value.map((g) => (g.name ? measure_text(g.name, name_els) : 0));
	const own = (g) => g.items.map((t) => each[t.k] || 0);
	// a value's figures: one line, or one under another once parted
	const figs = (g) => (parted.value ? Math.max(...own(g)) : line(own(g)));
	// a value is as wide as its name or its figures, whichever is wider, until its name is cut
	group_widths.value = groups.value.map((g, j) =>
		Math.min(room, Math.max(j in names_cut.value ? 0 : names[j], figs(g)))
	);
	const full = groups.value.map((g, j) => Math.max(names[j], figs(g)));
	return {
		room,
		name_els,
		one_line: line(full) <= room,
		figures_over: groups.value.map((g, j) => j).filter((j) => figs(groups.value[j]) > room),
		names_over: groups.value.map((g, j) => j).filter((j) => names[j] > room),
	};
}
// the canvas's font as the element draws: the `font` shorthand reads "" under tabular-nums
function pen_for(el) {
	const cs = getComputedStyle(el);
	pen.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
	return (x) => pen.measureText(x).width;
}
function measure_text(text, els) {
	const el = els.find(Boolean);
	return el ? pen_for(el)(text) : 0;
}
let fitting = 0;
async function fit() {
	const run = ++fitting;
	step.value = 0;
	wrapped.value = false;
	parted.value = false;
	short.value = [];
	names_cut.value = {};
	widths.value = [];
	group_widths.value = [];
	await nextTick();
	while (run === fitting) {
		const now = state();
		if (!now) break;
		if (!wrapped.value) {
			if (now.one_line) break;
			if (Math.max(step.value, first.value) < SIZES.length - 1)
				step.value = Math.max(step.value, first.value) + 1;
			else wrapped.value = true;
		} else if (now.figures_over.length) {
			const more = now.figures_over.filter(
				(j) => !short.value.includes(j) && groups.value[j].items.some(gains)
			);
			if (!parted.value && now.figures_over.some((j) => groups.value[j].items.length > 1))
				parted.value = true;
			else if (more.length) short.value = [...short.value, ...more];
			else break;
		} else {
			// last, a name wider than its row, cut after a word (whole on hover)
			const cut_names = Object.fromEntries(
				now.names_over
					.filter((j) => !(j in names_cut.value))
					.map((j) => {
						const el = now.name_els[j];
						const w = el ? pen_for(el) : (x) => pen.measureText(x).width;
						return [j, cut_at_word(groups.value[j].name, now.room, w)];
					})
			);
			if (!Object.keys(cut_names).length) break;
			names_cut.value = { ...names_cut.value, ...cut_names };
		}
		await nextTick();
	}
	if (run === fitting) measure_cut();
}
// fitted again when the card's width changes, not when the figure's own size does
let width = 0;
const observer = new ResizeObserver(([entry]) => {
	const now = Math.round(entry.contentRect.width);
	if (now === width) return;
	width = now;
	fit();
});
const el_of = (r) => r?.$el || r;
watch(figure, (now) => {
	observer.disconnect();
	width = 0;
	if (el_of(now)) observer.observe(el_of(now));
});
onBeforeUnmount(() => observer.disconnect());
watch(() => shown.value.map(text).join("|"), fit);
// a figure measured before the page's font came is measured again
document.fonts?.ready.then(() => fit());
// the change as it is written, to one decimal: its arrow and tone follow what is written, so
// "0%" never has an arrow
const rounded_of = (d) => (d?.value == null ? null : Math.round(d.value * 10) / 10);
function change_text(d) {
	const r = rounded_of(d);
	if (r === null) return "";
	// a change said as an amount carries its sign, so it never reads as the figure of the period
	// it is compared with ("+₹ 4,78,376.50 vs 1 Nov", critic 8 FH4)
	if (d.figure)
		return `${d.value < 0 ? "−" : d.value > 0 ? "+" : ""}${text({
			...d.figure,
			value: Math.abs(d.value),
		})}`;
	return `${Math.abs(r).toLocaleString(props.locale)}${d.unit || "%"}`;
}
const TONE = { good: "text-ink-green-7", bad: "text-ink-red-7", neutral: "text-ink-gray-6" };
const tone_of = (d) => (rounded_of(d) ? TONE[d.tone] : null) || TONE.neutral;
const arrow_of = (d) => (rounded_of(d) > 0 ? "lucide-arrow-up-right" : "lucide-arrow-down-right");
const rounded = computed(() => rounded_of(props.delta));
const delta_text = computed(() => change_text(props.delta));
const tone = computed(() => tone_of(props.delta));
// several values' changes are against one period, said once in the card's head
const compared = computed(() =>
	props.delta && props.delta.value == null && texts.value.some((t) => t.delta)
		? props.delta.caption || ""
		: ""
);
// figures kept apart (a currency each) open their own rows: each figure is its own button
const each_opens = computed(
	() => props.opens && shown.value.length > 1 && shown.value.every((f) => f.point)
);
const spoken_of = (t) =>
	[t.group, t.label, t.whole, t.delta && change_text(t.delta)].filter(Boolean).join(" ");
const spoken = computed(
	() =>
		texts.value
			.map((t) =>
				[t.group, t.label, t.whole, t.delta && change_text(t.delta)]
					.filter(Boolean)
					.join(" ")
			)
			.join(__(" and ")) + (compared.value ? `, ${compared.value}` : "")
);
</script>

<template>
	<ChartCard
		data-number-card
		:data-state="
			refused
				? 'refused'
				: error
				? 'error'
				: loading
				? 'loading'
				: shown.length && !empty
				? 'ready'
				: 'empty'
		"
	>
		<div ref="head" class="relative flex min-w-0 flex-col gap-1.5">
			<div class="flex min-w-0 items-start justify-between gap-3" data-slot="chart-header">
				<div class="min-w-0">
					<div class="flex min-w-0 items-center gap-1.5 text-sm text-ink-gray-5">
						<Tooltip :text="title" :disabled="!cut.title">
							<span class="min-w-0 truncate" data-cut="title">{{ title }}</span>
						</Tooltip>
						<span
							v-if="$slots['title-suffix']"
							class="flex h-0 shrink-0 items-center gap-1.5"
						>
							<slot name="title-suffix" />
						</span>
					</div>
					<!-- one line, as a chart card's subtitle: the period leads, so a cut never cuts it -->
					<div
						v-if="subtitle && !refused && !loading"
						class="text-p-xs text-ink-gray-5"
						data-number-subtitle
					>
						<Tooltip :text="subtitle" :disabled="!cut.subtitle">
							<div class="truncate" data-cut="subtitle">{{ subtitle }}</div>
						</Tooltip>
					</div>
				</div>
				<!-- one title line high, as NumberCard's: a button here does not push the figure down -->
				<div v-if="$slots.actions" class="flex h-5 shrink-0 items-center justify-end">
					<slot name="actions" />
				</div>
			</div>

			<!-- in place of the figure: a refusal of currencies with its ways (a metric tile) -->
			<slot v-if="$slots.body" name="body" />
			<!-- the one refusal (result_state.vue, critic 6 #9): what is refused, what to do, and the
			ways out, as a chart card, a page and a dashboard say it -->
			<template v-else-if="refused">
				<div class="text-sm-medium text-ink-gray-8" role="alert" data-refused>
					{{ refused }}
				</div>
				<div class="text-p-sm text-ink-gray-5">{{ refusal.detail }}</div>
				<div class="mt-1 flex gap-2">
					<Button
						v-for="b in refusal.actions"
						:key="b.key"
						size="sm"
						variant="subtle"
						:icon-left="b.icon"
						:label="b.label"
						@click="refused_go(host, b.key)"
					/>
				</div>
			</template>

			<!-- the one failed state (result_state.vue, critic 6 #28): what could not be shown in red,
			what failed in grey, and the one Retry under it -->
			<template v-else-if="error">
				<div class="text-sm-medium text-ink-red-7" role="alert">
					{{ error_message || __("Could not show the result") }}
				</div>
				<!-- a long reason is cut, whole on hover: the buttons stay in the card -->
				<div class="line-clamp-2 text-p-sm text-ink-gray-5" :title="error">
					{{ error }}
				</div>
				<div v-if="retry || error_actions.length" class="mt-1 flex flex-wrap gap-2">
					<Button
						v-if="retry"
						size="sm"
						variant="subtle"
						icon-left="lucide-rotate-cw"
						:label="__('Retry')"
						@click="emit('retry')"
					/>
					<Button
						v-for="b in error_actions"
						:key="b.key"
						size="sm"
						variant="subtle"
						:icon-left="b.icon"
						:label="b.label"
						@click.stop.prevent="emit('action', b.key)"
					/>
				</div>
			</template>

			<template v-else-if="loading">
				<div
					class="relative truncate text-3xl-semibold tabular-nums"
					role="status"
					:aria-label="__('Loading')"
				>
					<Skeleton class="absolute inset-y-1 start-0 w-28 rounded-4" />
					<span class="invisible">0</span>
				</div>
				<Skeleton class="my-0.5 h-4 w-32 rounded-4" />
			</template>

			<!-- nothing to show and nothing to do: a dash in the figure's place, the reason on hover
			(quiet screens, rule 4); with a way out, the reason is said beside it -->
			<template v-else-if="(empty || !shown.length) && !empty_actions.length">
				<Tooltip :text="empty_message" :disabled="!empty_message">
					<div
						class="truncate text-3xl-semibold text-ink-gray-4"
						role="status"
						:aria-label="empty_message || __('No value')"
						data-number-empty
					>
						—
					</div>
				</Tooltip>
			</template>
			<template v-else-if="empty || !shown.length">
				<div
					class="flex min-w-0 flex-col items-start gap-1.5 py-1"
					role="status"
					data-number-empty
				>
					<span class="text-p-sm text-ink-gray-7">{{ empty_message }}</span>
					<div v-if="empty_actions.length" class="flex flex-wrap gap-2">
						<Button
							v-for="b in empty_actions"
							:key="b.key"
							size="sm"
							variant="subtle"
							:icon-left="b.icon"
							:label="b.label"
							@click.stop.prevent="emit('action', b.key)"
						/>
					</div>
				</div>
			</template>

			<template v-else>
				<component
					:is="opens && !each_opens ? 'button' : 'div'"
					ref="figure"
					:type="opens && !each_opens ? 'button' : undefined"
					class="flex min-w-0 items-baseline gap-x-3 gap-y-0.5 rounded-2 text-left tabular-nums text-ink-gray-9"
					:class="[
						size,
						wrapped ? 'flex-wrap' : 'flex-nowrap',
						opens && !each_opens
							? 'cursor-pointer outline-none hover:text-ink-gray-7 focus-visible:ring-2 focus-visible:ring-outline-gray-3'
							: '',
					]"
					:aria-label="
						opens && !each_opens ? __('{0}: see the rows behind it', [spoken]) : spoken
					"
					:title="
						opens && !each_opens && !shortened
							? __('See the rows behind this number')
							: undefined
					"
					data-number-open
					:data-fit="shortened ? 'short' : size"
					@click="opens && !each_opens && emit('open')"
				>
					<span
						v-for="(g, j) in groups"
						:key="g.name || `figure${j}`"
						class="flex min-w-0 max-w-full flex-col"
						:data-figure-group="g.name || undefined"
						:data-group="j"
						:style="
							group_widths[j]
								? { minWidth: `min(${group_widths[j]}px, 100%)` }
								: undefined
						"
					>
						<!-- the value's name, once over its figures -->
						<Tooltip
							v-if="g.name"
							:text="g.name"
							:disabled="!cut[`group${j}`] && !names_cut[j]"
						>
							<span
								class="truncate text-sm font-normal text-ink-gray-5"
								data-figure-value
								:data-cut="`group${j}`"
								>{{ names_cut[j] || g.name }}</span
							>
						</Tooltip>
						<span
							class="flex min-w-0 max-w-full items-baseline gap-x-3 gap-y-0.5"
							:class="parted ? 'flex-wrap' : 'flex-nowrap'"
						>
							<component
								:is="each_opens ? 'button' : 'span'"
								v-for="t in g.items"
								:key="t.label || t.currency || t.k"
								:type="each_opens ? 'button' : undefined"
								class="flex min-w-0 max-w-full flex-col text-left"
								:class="
									each_opens
										? 'cursor-pointer rounded-2 outline-none hover:text-ink-gray-7 focus-visible:ring-2 focus-visible:ring-outline-gray-3'
										: ''
								"
								:aria-label="
									each_opens
										? __('{0}: see the rows behind it', [spoken_of(t)])
										: undefined
								"
								:title="
									each_opens && !shortened
										? __('See the rows behind this number')
										: undefined
								"
								:data-figure-open="each_opens ? '' : undefined"
								data-figure-item
								@click="each_opens && emit('open', t.point)"
								:style="
									widths[t.k]
										? { minWidth: `min(${widths[t.k]}px, 100%)` }
										: undefined
								"
							>
								<!-- a figure of one company or currency among several says whose it is -->
								<Tooltip
									v-if="t.label"
									:text="t.label"
									:disabled="!cut[`label${t.k}`]"
								>
									<span
										class="truncate font-normal text-ink-gray-5"
										:class="g.name ? 'text-xs' : 'text-sm'"
										data-figure-label
										:data-cut="`label${t.k}`"
										>{{ t.label }}</span
									>
								</Tooltip>
								<Tooltip
									:text="t.whole"
									:disabled="!t.whole || t.whole === t.text"
								>
									<span class="max-w-full truncate" data-figure>{{
										t.text
									}}</span>
								</Tooltip>
								<!-- this value's change against the period before (choice 21 A) -->
								<span
									v-if="t.delta && change_text(t.delta)"
									class="flex items-center gap-1 whitespace-nowrap text-sm-medium"
									:class="tone_of(t.delta)"
									:title="compared || undefined"
									data-figure-change
								>
									<span
										v-if="rounded_of(t.delta) !== 0"
										class="size-4 shrink-0"
										:class="arrow_of(t.delta)"
										aria-hidden="true"
									/>
									<span class="tabular-nums" data-number-delta>{{
										change_text(t.delta)
									}}</span>
								</span>
							</component>
						</span>
					</span>
				</component>
				<!-- the signed change, then what it is compared with, as text a pointer need not find (210's review; S4 had it in the title alone) -->
				<div
					v-if="delta_text"
					class="flex min-w-0 items-center gap-1 text-sm text-ink-gray-5"
					:title="delta.caption || undefined"
					:aria-label="
						[
							rounded > 0 ? __('Up') : rounded < 0 ? __('Down') : '',
							delta_text,
							delta.caption,
						]
							.filter(Boolean)
							.join(' ')
					"
					role="group"
					data-number-change
				>
					<span
						v-if="rounded !== 0"
						class="size-4 shrink-0"
						:class="[tone, arrow_of(delta)]"
						aria-hidden="true"
					/>
					<span
						class="shrink-0 whitespace-nowrap text-sm-medium tabular-nums"
						:class="tone"
						data-number-delta
						>{{ delta_text }}</span
					>
					<span
						v-if="delta.caption"
						class="min-w-0 truncate"
						aria-hidden="true"
						data-number-caption
						>{{ delta.caption }}</span
					>
				</div>
			</template>
		</div>
	</ChartCard>
</template>
