<script setup>
// Where a Dataset's SELECT is written: the SQL in a monospace box on frappe-ui's subtle Textarea
// surface (its own classes, as a box around a gutter), its line numbers in a gutter as Desk's Code
// field draws them, and under it Run, which Ctrl+Enter also presses, with what a run is allowed
// behind an info button.
// A textarea, not a code editor: frappe-ui ships none, and Desk's (Ace) is not in the island.
import { computed } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const sql = defineModel({ type: String, default: "" });
const props = defineProps({
	rows: { type: Number, default: 8 },
	// taller than this many lines, the box scrolls and the rows under it stay in view
	max_lines: { type: Number, default: 9 },
	running: { type: Boolean, default: false },
	// the run's verdict beside Run: "1,284 rows · 0.21 s"
	said: { type: String, default: "" },
	// shown, not written: no Run
	readonly: { type: Boolean, default: false },
	// on a Data Source: the info button names its database and dialect, and the example
	// is no DocType's table
	hint: { type: String, default: "" },
	placeholder: { type: String, default: "" },
});
const emit = defineEmits(["run"]);
const about = computed(
	() =>
		props.hint ||
		__(
			"A SELECT on this site's database. It is run read-only, for at most 15 seconds and 100,000 rows."
		)
);
const lines = computed(() => Math.max(props.rows, sql.value.split("\n").length));
function key(e) {
	if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
		e.preventDefault();
		emit("run");
	}
}
</script>

<template>
	<div
		class="flex flex-col gap-2"
		:style="{ '--sql-h': max_lines * 20 + 18 + 'px' }"
		data-sql-box
	>
		<div
			class="flex max-h-[var(--sql-h)] overflow-auto rounded-4 border border-[--surface-gray-2] bg-surface-gray-2 hover:border-outline-elevation-2 hover:bg-surface-gray-3 focus-within:border-outline-gray-4 focus-within:bg-surface-base focus-within:shadow-sm"
		>
			<div
				class="h-fit shrink-0 select-none px-2 py-2 text-right font-mono text-sm leading-5 text-ink-gray-4"
				aria-hidden="true"
			>
				<div v-for="n in lines" :key="n">{{ n }}</div>
			</div>
			<textarea
				v-model="sql"
				class="min-w-0 flex-1 resize-none overflow-hidden whitespace-pre border-0 bg-transparent py-2 pl-1 pr-3 font-mono text-sm leading-5 text-ink-gray-8 placeholder:text-ink-gray-4 focus:ring-0"
				:rows="lines"
				wrap="off"
				:readonly="readonly"
				spellcheck="false"
				:placeholder="placeholder || __('select … from `tabToDo`')"
				:aria-label="__('Query')"
				data-sql
				@keydown="key"
			/>
		</div>
		<div class="flex flex-wrap items-center gap-x-3 gap-y-1.5">
			<div class="ml-auto flex shrink-0 items-center gap-3">
				<span v-if="said" class="text-sm tabular-nums text-ink-gray-6" data-run-said>{{
					said
				}}</span>
				<!-- what it may run, on demand (quiet-screens rule 2) -->
				<Button
					variant="ghost"
					icon="lucide-info"
					:tooltip="about"
					:aria-label="about"
					data-sql-about
				/>
				<Button
					v-if="!readonly"
					icon-left="lucide-play"
					:label="__('Run')"
					:loading="running"
					:title="__('Run (Ctrl+Enter)')"
					data-run
					@click="emit('run')"
				/>
			</div>
		</div>
	</div>
</template>
