<script setup>
// An item in a section of the panel (a filter, a group, a value, an order), in one of three
// shapes, so the picking page can put them side by side:
//   line      one 28px row: icon, the field, its current value in grey, and a × joined to it
//   stacked   the field as a small label over a 28px control that holds the value and the ×
//   sentence  the item read as words, its parts as chips that each open their own step
// A click (or Enter) on the item opens it as it is now; Delete or Backspace on it removes it;
// Alt+↑ and Alt+↓ move it. Nothing shows only on hover.
import { nextTick } from "vue";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	shape: { type: String, default: "line" },
	icon: { type: String, default: null },
	label: { type: String, default: "" },
	value: { type: String, default: "" },
	// sentence: [{ text, chip?: true, part?: key }]
	words: { type: Array, default: () => [] },
	placeholder: { type: String, default: "" },
	active: { type: Boolean, default: false },
	removable: { type: Boolean, default: true },
	// a value that cannot be read as it stands (a field that left the source): drawn in red
	broken: { type: String, default: "" },
});
const emit = defineEmits(["open", "remove", "move"]);

function keys(e, part) {
	if (e.key === "Enter" || e.key === " ") {
		e.preventDefault();
		emit("open", e.currentTarget, part);
	} else if ((e.key === "Delete" || e.key === "Backspace") && props.removable) {
		e.preventDefault();
		remove_from_keys(e.currentTarget);
	} else if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
		e.preventDefault();
		const btn = e.currentTarget;
		emit("move", e.key === "ArrowUp" ? -1 : 1);
		// moving the row in the DOM drops its focus; the keys go on acting on the same item
		nextTick(() => btn.isConnected && btn.focus({ preventScroll: true }));
	}
}
// After Delete, focus goes where the keys can go on: to the question the removal asked (A4), or
// to the next item, the one before, or the section's add
function remove_from_keys(btn) {
	const section = btn.closest("section");
	const items = section ? [...section.querySelectorAll("[data-item] > button:first-child")] : [];
	const k = items.indexOf(btn);
	emit("remove");
	nextTick(() => {
		if (btn.isConnected) {
			const asking = btn.closest("[data-item]")?.nextElementSibling;
			return asking?.matches("[data-asking]") && asking.querySelector("button")?.focus();
		}
		const left = items.filter((b) => b.isConnected);
		const to =
			items.slice(k + 1).find((b) => b.isConnected) ||
			left[left.length - 1] ||
			section?.querySelector("[data-add], [data-add-row]");
		to?.focus({ preventScroll: true });
	});
}
</script>

<template>
	<!-- line -->
	<div
		v-if="shape === 'line'"
		class="flex h-7 min-w-0 items-stretch rounded-4 bg-surface-gray-2 text-base"
		:class="active ? 'ring-2 ring-outline-gray-3' : ''"
		data-item
	>
		<button
			type="button"
			class="flex min-w-0 flex-1 items-center gap-2 pl-2 pr-1.5 text-left outline-none hover:bg-surface-gray-3 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
			:class="removable ? 'rounded-l-4' : 'rounded-4'"
			:aria-label="label + (value ? ': ' + value : '')"
			@click="emit('open', $event.currentTarget)"
			@keydown="keys"
		>
			<span v-if="icon" :class="icon" class="size-4 shrink-0 text-ink-gray-5" />
			<span
				class="truncate"
				:class="[
					label ? 'text-ink-gray-8' : 'text-ink-gray-4',
					value || broken ? 'max-w-[65%] shrink-0' : 'min-w-0 flex-1',
				]"
				:title="label"
			>
				{{ label || placeholder }}
			</span>
			<span
				v-if="value || broken"
				class="min-w-0 flex-1 truncate text-right text-sm"
				:title="broken || value"
				:class="broken ? 'text-ink-red-7' : 'text-ink-gray-5'"
				>{{ broken || value }}</span
			>
		</button>
		<button
			v-if="removable"
			type="button"
			tabindex="-1"
			class="grid w-7 shrink-0 place-items-center rounded-r-4 ml-px text-ink-gray-4 outline-none hover:bg-surface-gray-3 hover:text-ink-gray-7"
			:aria-label="__('Remove {0}', [label])"
			@click="remove_from_keys($event.currentTarget.previousElementSibling)"
		>
			<span class="lucide-x size-3.5" />
		</button>
	</div>

	<!-- stacked -->
	<div v-else-if="shape === 'stacked'" class="flex min-w-0 flex-col gap-1" data-item>
		<span class="truncate text-xs text-ink-gray-5">{{ label }}</span>
		<div
			class="flex h-7 min-w-0 items-center rounded-4 bg-surface-gray-2 text-base"
			:class="active ? 'ring-2 ring-outline-gray-3' : ''"
		>
			<button
				type="button"
				class="flex h-full min-w-0 flex-1 items-center gap-2 rounded-l-4 px-2 text-left outline-none hover:bg-surface-gray-3 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
				:aria-label="label + (value ? ': ' + value : '')"
				@click="emit('open', $event.currentTarget)"
				@keydown="keys"
			>
				<span v-if="icon" :class="icon" class="size-4 shrink-0 text-ink-gray-5" />
				<span
					class="min-w-0 flex-1 truncate"
					:class="
						broken ? 'text-ink-red-7' : value ? 'text-ink-gray-8' : 'text-ink-gray-4'
					"
					>{{ broken || value || placeholder }}</span
				>
				<span class="lucide-chevron-down size-4 shrink-0 text-ink-gray-4" />
			</button>
			<button
				v-if="removable"
				type="button"
				tabindex="-1"
				class="grid h-full w-7 shrink-0 place-items-center rounded-r-4 text-ink-gray-4 outline-none hover:bg-surface-gray-3 hover:text-ink-gray-7"
				:aria-label="__('Remove {0}', [label])"
				@click="emit('remove')"
			>
				<span class="lucide-x size-3.5" />
			</button>
		</div>
	</div>

	<!-- sentence -->
	<div
		v-else
		class="flex min-h-7 min-w-0 items-center gap-1 rounded-4 px-1 py-0.5 text-base hover:bg-surface-gray-1"
		:class="active ? 'bg-surface-gray-1 ring-2 ring-outline-gray-3' : ''"
		data-item
	>
		<span v-if="icon" :class="icon" class="mx-1 size-4 shrink-0 text-ink-gray-5" />
		<div class="flex min-w-0 flex-1 flex-wrap items-center gap-x-1 gap-y-0.5">
			<template v-for="(w, k) in words" :key="k">
				<button
					v-if="w.chip"
					type="button"
					class="h-6 max-w-full truncate rounded-4 bg-surface-gray-2 px-1.5 text-ink-gray-8 outline-none hover:bg-surface-gray-3 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
					@click="emit('open', $event.currentTarget, w.part)"
					@keydown="keys($event, w.part)"
				>
					{{ w.text }}
				</button>
				<span v-else class="text-ink-gray-5">{{ w.text }}</span>
			</template>
		</div>
		<button
			v-if="removable"
			type="button"
			tabindex="-1"
			class="grid size-6 shrink-0 place-items-center rounded-4 text-ink-gray-4 outline-none hover:bg-surface-gray-3 hover:text-ink-gray-7"
			:aria-label="__('Remove {0}', [label])"
			@click="emit('remove')"
		>
			<span class="lucide-x size-3.5" />
		</button>
	</div>
</template>
