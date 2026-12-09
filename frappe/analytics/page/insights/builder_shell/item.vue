<script setup>
// An item of a section (grammar I1 to I4): a filter, a group, a value, an order, a column, a
// source. One 28px row on frappe-ui's subtle input surface: the field's icon, its name, what it
// does now in grey at the right, and a × joined to it as its own segment, always shown.
//   a click, Enter or Space opens it on its current choice (A1); Delete or Backspace removes
//   it; Alt+↑ and Alt+↓ move it. Nothing shows only on hover (N1).
//   `broken`: it cannot be read as it stands; its value is the reason, in red (I3)
//   `readonly`: not a control at all: no hover, no ×, no focus (I4)
//   `note`: why a read-only item is not a control, on hover and spoken ("You cannot read this
//   field"), with a lock in place of its icon
//   `about`: what it holds beyond its name (a saved Metric's own filters), on hover and spoken,
//   never a line under it (quiet screens, rule 2)
// Where the name and the value do not both fit, a value that has a short form takes it first
// ("> 3,00,000" for "more than 3,00,000"); then the name gives way, down to its first word and an
// ellipsis, keeping as much as fits (a word cut keeps three letters or goes whole); then the value
// is cut. A cut text has its whole text on hover.
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { Tooltip } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { spoken } from "./item_summary.js";

const props = defineProps({
	icon: { type: String, default: null },
	label: { type: String, default: "" },
	// { text, more } from item_summary.js, or the text alone
	value: { type: [String, Object], default: "" },
	placeholder: { type: String, default: "" },
	// its picker is open
	active: { type: Boolean, default: false },
	removable: { type: Boolean, default: true },
	readonly: { type: Boolean, default: false },
	broken: { type: String, default: "" },
	note: { type: String, default: "" },
	about: { type: String, default: "" },
	// finds the item again when a change redraws it, so a closing picker gives it the focus back
	focus_key: { type: String, default: "" },
});
const emit = defineEmits(["open", "remove", "move"]);

const summary = computed(() =>
	typeof props.value === "string"
		? { text: props.value, more: 0 }
		: props.value || { text: "", more: 0 }
);
const shown = computed(() => (props.broken ? { text: props.broken, more: 0 } : summary.value));
const name = computed(() => spoken(props.label || props.placeholder, shown.value, __));
const button = ref(null);
// the name's first word stays whole; the rest gives way before the value does
const head = computed(() => String(props.label || props.placeholder).split(" ")[0]);
const rest = computed(() => {
	const words = String(props.label || props.placeholder).split(" ");
	return words.length > 1 ? ` ${words.slice(1).join(" ")}` : "";
});
// what fits of the rest of the name, whole words and "…", measured in the row's own font
const rest_el = ref(null);
const value_el = ref(null);
const rest_shown = ref("");
// the value shows its short form: the whole name did not fit beside its words
const compact = ref(false);
// a value with a `short` gives way to the name when the row is tight: its short form, or none
// ("", a hint the row's hover says, ticket 239)
const value_text = computed(() =>
	compact.value && shown.value.short != null ? shown.value.short : shown.value.text
);
let pen = null;
function width(el, text) {
	pen ||= document.createElement("canvas").getContext("2d");
	const css = getComputedStyle(el);
	pen.font = `${css.fontStyle} ${css.fontWeight} ${css.fontSize} ${css.fontFamily}`;
	// frappe-ui's text sizes are drawn a little apart: measured without it, a word too long fits
	pen.letterSpacing = css.letterSpacing === "normal" ? "0px" : css.letterSpacing;
	return pen.measureText(text).width;
}
// The room is read from the whole line, never from the rest's own cell: that cell is as wide as
// the last fit left it (the short value gives it more), and a fit made in a narrower moment (the
// panel drawn, the value long) then kept the name cut with room to spare (critic 4, F-18).
function fit() {
	const el = rest_el.value;
	const value = value_el.value;
	rest_shown.value = rest.value;
	const line = el?.parentElement;
	if (!el || !rest.value || !value || !line) return (compact.value = false);
	const [head_el, , tail] = line.children;
	const short = shown.value.short;
	// the line, less the first word, the value's margin and what stands beside its words (+N, a mark)
	const base =
		line.clientWidth -
		head_el.offsetWidth -
		parseFloat(getComputedStyle(tail).marginLeft || 0) -
		(tail.offsetWidth - value.offsetWidth);
	const need = width(el, rest.value);
	const words_w = width(value, shown.value.text);
	compact.value = short != null && need > base - words_w;
	const room = base - (compact.value ? (short ? width(value, short) : 0) : words_w);
	if (need <= room) return;
	// as much as fits; a word is cut where three of its letters stay ("Grand Total (Invo…" tells it
	// from Grand Total), else it goes whole, so no gap is left beside a cut name
	const r = rest.value;
	let i = r.length - 1;
	while (i > 1 && width(el, `${r.slice(0, i).trimEnd()}…`) > room) i--;
	const start = r.lastIndexOf(" ", i - 1) + 1;
	if (r[i] !== " " && i - start < 3) i = start;
	const text = r.slice(0, i).trimEnd();
	rest_shown.value = text ? `${text}…` : "…";
}
const watcher = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(fit);
watch(rest_el, (el, before) => {
	if (before) watcher?.unobserve(before.parentElement);
	if (el) watcher?.observe(el.parentElement);
	fit();
});
watch([rest, () => shown.value.text], () => nextTick(fit), { immediate: true });
onBeforeUnmount(() => watcher?.disconnect());
const LINE = {
	rest: "grid-cols-[fit-content(60%)_minmax(1.25em,1fr)_minmax(0,max-content)]",
	one: "grid-cols-[fit-content(60%)_minmax(0,1fr)_minmax(0,max-content)]",
};

function keys(e) {
	if (e.key === "Enter" || e.key === " ") {
		e.preventDefault();
		emit("open", e.currentTarget);
	} else if ((e.key === "Delete" || e.key === "Backspace") && props.removable) {
		e.preventDefault();
		remove();
	} else if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
		e.preventDefault();
		move(e.key === "ArrowUp" ? -1 : 1);
	}
}
// the focus goes with the item to its new place, so the keys go on acting on it (critic 5
// C-22): a section draws its rows by their place, so the row that had the focus now holds
// the item that took its place
function move(delta) {
	const btn = button.value;
	const section = btn?.closest("section");
	const rows = () => (section ? [...section.querySelectorAll("[data-item-open]")] : []);
	const k = rows().indexOf(btn);
	const was = btn?.textContent;
	emit("move", delta);
	nextTick(() => {
		const now = rows();
		const moved = k >= 0 && now[k] && now[k].textContent !== was;
		const to = moved ? now[k + delta] : btn;
		to?.focus({ preventScroll: true });
	});
}
// after a removal the focus goes where the keys can go on: the next item, the one before, or
// the section's add
function remove() {
	const btn = button.value;
	const section = btn?.closest("section");
	const items = section ? [...section.querySelectorAll("[data-item-open]")] : [];
	const k = items.indexOf(btn);
	emit("remove");
	nextTick(() => {
		if (btn?.isConnected) return;
		const left = items.filter((b) => b.isConnected);
		const to =
			items.slice(k + 1).find((b) => b.isConnected) ||
			left[left.length - 1] ||
			section?.querySelector("[data-add]");
		to?.focus({ preventScroll: true });
	});
}
defineExpose({ focus: () => button.value?.focus() });
</script>

<template>
	<!-- read-only: what it holds, as text; a note says why on hover -->
	<Tooltip v-if="readonly" :text="note" :disabled="!note">
		<div
			class="flex h-7 min-w-0 items-center gap-2 rounded-4 bg-surface-gray-1 pl-2 pr-2 text-base"
			:aria-label="note ? `${name}. ${note}` : name"
			data-item
			data-readonly
			:data-note="note || undefined"
		>
			<span
				v-if="icon || note"
				:class="note ? 'lucide-lock' : icon"
				class="size-4 shrink-0 text-ink-gray-4"
				aria-hidden="true"
			/>
			<span
				v-if="shown.text"
				class="grid min-w-0 flex-1 items-center"
				:class="rest ? LINE.rest : LINE.one"
			>
				<span class="truncate text-ink-gray-7" :title="label">{{ head }}</span>
				<span
					ref="rest_el"
					class="truncate whitespace-pre text-ink-gray-7"
					:title="label"
					>{{ rest_shown }}</span
				>
				<span class="ml-2 flex min-w-0 justify-end gap-1 text-sm text-ink-gray-5">
					<span ref="value_el" class="truncate" :title="shown.text">{{
						value_text
					}}</span>
					<span v-if="shown.more" class="shrink-0">+{{ shown.more }}</span>
				</span>
			</span>
			<span v-else class="min-w-0 flex-1 truncate text-ink-gray-7" :title="label">{{
				label
			}}</span>
		</div>
	</Tooltip>

	<div
		v-else
		class="flex h-7 min-w-0 items-stretch rounded-4 bg-surface-gray-2 text-base"
		:class="active ? 'ring-2 ring-outline-gray-3' : ''"
		data-item
		:data-broken="broken ? '' : undefined"
	>
		<Tooltip :text="about" :disabled="!about">
			<button
				ref="button"
				type="button"
				class="flex min-w-0 flex-1 items-center gap-2 pl-2 pr-1.5 text-left outline-none transition-colors hover:bg-surface-gray-3 focus-visible:ring-2 focus-visible:ring-outline-gray-3 active:bg-surface-gray-4"
				:class="removable ? 'rounded-l-4' : 'rounded-4'"
				:aria-label="name"
				:aria-description="about || undefined"
				:aria-expanded="active"
				aria-haspopup="dialog"
				:aria-keyshortcuts="
					removable ? 'Delete Alt+ArrowUp Alt+ArrowDown' : 'Alt+ArrowUp Alt+ArrowDown'
				"
				:data-focus-key="focus_key || undefined"
				data-item-open
				@click="emit('open', $event.currentTarget)"
				@keydown="keys"
			>
				<span
					v-if="icon"
					:class="icon"
					class="size-4 shrink-0 text-ink-gray-5"
					aria-hidden="true"
				/>
				<span
					v-if="shown.text"
					class="grid min-w-0 flex-1 items-center"
					:class="[
						rest ? LINE.rest : LINE.one,
						label ? 'text-ink-gray-8' : 'text-ink-gray-4',
					]"
				>
					<span class="truncate" :title="label">{{ head }}</span>
					<span ref="rest_el" class="truncate whitespace-pre" :title="label">{{
						rest_shown
					}}</span>
					<span
						class="ml-2 flex min-w-0 justify-end gap-1 text-sm"
						:class="broken ? 'text-ink-red-7' : 'text-ink-gray-5'"
					>
						<span
							v-if="broken"
							class="lucide-circle-alert size-3.5 shrink-0 self-center"
							aria-hidden="true"
						/>
						<span ref="value_el" class="truncate" :title="shown.text">{{
							value_text
						}}</span>
						<span v-if="shown.more" class="shrink-0 tabular-nums"
							>+{{ shown.more }}</span
						>
					</span>
				</span>
				<span
					v-else
					class="min-w-0 flex-1 truncate"
					:class="label ? 'text-ink-gray-8' : 'text-ink-gray-4'"
					:title="label"
					>{{ label || placeholder }}</span
				>
			</button>
		</Tooltip>
		<Tooltip v-if="removable" :text="__('Remove {0}', [label])">
			<button
				type="button"
				class="ml-px grid w-7 shrink-0 place-items-center rounded-r-4 text-ink-gray-5 outline-none transition-colors hover:bg-surface-gray-3 hover:text-ink-gray-8 focus-visible:ring-2 focus-visible:ring-outline-gray-3 active:bg-surface-gray-4"
				:aria-label="__('Remove {0}', [label])"
				data-item-remove
				@click="remove"
			>
				<span class="lucide-x size-3.5" aria-hidden="true" />
			</button>
		</Tooltip>
	</div>
</template>
