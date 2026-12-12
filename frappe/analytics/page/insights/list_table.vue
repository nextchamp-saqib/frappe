<script setup>
// The island's one table: frappe-ui's List drawn as its own stories draw a table (Columns,
// RowActions, Virtual): a header of sort buttons, full dividers, 44px rows, a rounded hover
// surface, text-base cells, `list-row-px-3`. Every list of records and every result uses it; no
// other file composes `frappe-ui/list` parts (list_table.test.mjs). Where it differs from the
// stories, the reason:
// - columns sit 1rem apart (`list-gap-4`, frappe-ui's hook), so a right-aligned number never touches the text after it;
// - a number column is right-aligned with tabular figures, its head too (`align: "end"`, frappe-ui's own prop);
// - a row that opens and holds a ⋯ is a static row with a stretched link, as RowActions does it;
// - a row that only opens is one Tab stop for all rows, ↑ ↓ move, so Tab reaches what follows a long result;
// - a load keeps the header and draws the rows' shape with frappe-ui's Skeleton (List draws no load);
// - columns with no `width` share the box by list_fit.js's rule: a figure is never cut, a text gives
//   way to its least width, cut at a word (`cut`, a slot gets it too); the table scrolls sideways
//   only when that does not fit;
// - `scroll`: a result wider than its box scrolls sideways under a sticky header, said by a shade
//   and ‹ › buttons beside it, never over a head (scroll_buttons.vue);
// - a column marked `phone: false` leaves the table below `sm`, as the Responsive story hides one,
//   and a fitted one also leaves before the table would scroll sideways;
// - `head_menu`: a head opens a menu of what can be done by its column (grammar S5, ticket 130);
// - `scroll` with more than 200 rows: only the rows near the box's view are mounted (`virtual`);
// - `filters`: a row of text boxes under the head, sticky with it, one under each column it names,
//   as Desk's list view filters by a field; the caller narrows the rows (`filter`).
// - `foot_row`: a sticky last row in medium weight (text-base-medium), the result's totals; one total a currency grows it.
// - `grid`: a table of data (quiet screens, rule 5), the Insights app's data table look from these
//   parts: 32px rows, a line between columns, each cell padded 8px, heads in dark medium text,
//   a muted row number (`muted`).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";
import { Button, Dropdown, Skeleton, TextInput } from "frappe-ui";
import {
	List,
	ListCell,
	ListHeader,
	ListHeaderCell,
	ListHeaderCellSort,
	ListRow,
	ListRows,
} from "frappe-ui/list";
import { TooltipProvider } from "reka-ui";
import { translate as __ } from "@framework/ui/utils";

import ScrollButtons from "./builder_shell/scroll_buttons.vue";
import ScrollShades from "./builder_shell/scroll_shades.vue";
import { use_scroll_edges } from "./builder_shell/scroll_edges.js";
import {
	cut_at_word,
	distinct_width,
	mark_of,
	plan_columns,
	plan_tracks,
	whole_kind,
} from "./list_fit.js";

const props = defineProps({
	// [{key, label, width?: a grid track (none: fitted, list_fit.js), figure?: true (never cut),
	//   measure?: (row) => the text a slot draws, extra?: px a slot adds (an icon), align?: "end",
	//   format?: (value, row) => text, blank?: text for no value, first?: "asc"|"desc", phone?: false,
	//   keep?: (row) => the part of its text never cut (a period's date before its note),
	//   chart?: true (drawn by its slots, `cell-<key>` and `foot-<key>`: a line, no text)}]
	columns: { type: Array, required: true },
	rows: { type: Array, default: () => [] },
	row_key: { type: [String, Function], default: "name" },
	// {key, direction}, or a list of them (a table ordered by several columns: each head shows
	// its arrow); with `sortable`, a head click emits `sort` with the next one
	sort: { type: [Object, Array], default: null },
	sortable: { type: Boolean, default: false },
	// (column) => frappe-ui Dropdown options: the head is the trigger of a menu (sort, filter...),
	// frappe-ui's own sort cell inside frappe-ui's Dropdown, so it keeps its look and its arrow
	head_menu: { type: Function, default: null },
	// (row) => URL: the row is a link to it (`open` on a plain click)
	href: { type: Function, default: null },
	// the row is a button that emits `open` (row, the clicked column's key)
	clickable: { type: Boolean, default: false },
	// (row) => attributes for the row: what scripts and tests find it by
	row_attrs: { type: Function, default: null },
	// (row) => frappe-ui Dropdown options: a ⋯ at the row's end
	menu: { type: Function, default: null },
	menu_label: { type: Function, default: null },
	loading: { type: Boolean, default: false },
	header: { type: Boolean, default: true },
	// {column's key: the text typed}: a row of filters under the head, a box under each key named
	filters: { type: Object, default: null },
	// a row of the same columns under the rows: the totals
	foot_row: { type: Object, default: null },
	// the table scrolls in its own box, both ways
	scroll: { type: Boolean, default: false },
	min_width: { type: String, default: undefined },
	// (row, column) => a style for the cell: a colour scale's tint
	cell_style: { type: Function, default: null },
	// the surface under a sticky header and foot: "base", or "card" (a card is on elevation-2)
	surface: { type: String, default: "base" },
	// false: the caller draws the ‹ › (it hears `sideways` and calls `slide`), as a result puts
	// them in its foot beside its count; true: under the table
	own_buttons: { type: Boolean, default: true },
	// the data table's look (above): every result's table, never a list of records
	grid: { type: Boolean, default: false },
	// a list of records: its head on a grey band, as a Desk list view's (quiet screens, rule 5)
	band: { type: Boolean, default: false },
});
const emit = defineEmits(["sort", "open", "menu-open", "sideways", "filter"]);

const key_of = (row, i) =>
	typeof props.row_key === "function" ? props.row_key(row, i) : row[props.row_key] ?? i;
const items = computed(() => props.rows.map((row, i) => ({ row, __k: key_of(row, i), __i: i })));
// a long result mounts only the rows near its box's view (frappe-ui's virtual rows): 10,000 rows
// mounted, each patched in one flush when the columns' widths came, froze the page for minutes
// (Vue scans its whole queue for every component it patches). Only in its own box: a list in the
// page's scroll would be windowed against the page, not against where it sits
const WINDOWED_FROM = 200;
const windowed = computed(() => props.scroll && props.rows.length > WINDOWED_FROM);

const tracks = (cols) => [
	...cols.map((c) => c.width || "minmax(0,1fr)"),
	...(props.menu ? ["2rem"] : []),
];
const template = computed(() => {
	if (fit.value) return fit.value.tracks;
	const all = tracks(props.columns);
	if (!props.columns.some((c) => c.phone === false)) return all;
	return { base: tracks(props.columns.filter((c) => c.phone !== false)), sm: all };
});
const SURFACES = {
	base: ["bg-surface-base", "from-surface-base", "max-sm:bg-surface-base"],
	card: ["bg-surface-elevation-2", "from-surface-elevation-2", "max-sm:bg-surface-elevation-2"],
};
const bg = computed(() => SURFACES[props.surface][0]);
// frappe-ui's list draws its dividers in outline-gray-1, which in dark is elevation-2 itself: on a
// card they would not show (critic 6 #13)
const DIVIDERS = {
	base: "",
	card: "dark:[&_[data-slot=list-divider]]:border-outline-gray-2 dark:[&_[data-slot=list-header-border]]:border-outline-gray-2",
};
// a Desk list view's head: a rounded grey band with no line under it
const BAND = "rounded-[10px] bg-surface-gray-2 [&_[data-slot=list-header-border]]:hidden mb-1";
// the grid's lines and padding, on frappe-ui's own cells (frappe-ui's List draws no column lines)
const GRID = [
	"[--list-gap:0px] [--list-row-padding-x:0px]",
	"[&_[data-slot=list-cell]]:self-stretch [&_[data-slot=list-cell]]:px-2",
	"[&_[data-slot=list-cell]]:border-r [&_[data-slot=list-cell]]:border-outline-gray-1",
	// a head with a menu is its Dropdown's trigger, not a list-header-cell: each head by its place
	"[&_[data-slot=list-header]>*:not([data-slot=list-header-border])]:self-stretch [&_[data-slot=list-header]>*:not([data-slot=list-header-border])]:px-2",
	"[&_[data-slot=list-header]>*:not([data-slot=list-header-border])]:border-r [&_[data-slot=list-header]>*:not([data-slot=list-header-border])]:border-outline-gray-1",
	"[&_[data-slot=list-header]>*:not([data-slot=list-header-border])]:text-ink-gray-8 [&_[data-slot=list-header]_button]:text-ink-gray-8",
	"[&_[data-slot=list-header]>*:not([data-slot=list-header-border])]:font-medium",
].join(" ");
const hide = (c) =>
	fit.value
		? fit.value.dropped.has(c.key)
			? "hidden"
			: ""
		: c.phone === false
		? "max-sm:hidden"
		: "";
// a phone keeps the first column (the names) while a result scrolls sideways: frappe-ui's List
// has no pinned column, and lets a consumer's sticky class win, as the header is pinned. Not with
// `href`: its row's stretched link would take the pinned cell as its box. 1px off the row's divider
// (above a row, under the head) so the divider shows
const pin = (i, head = false) =>
	props.scroll && !props.href && i === 0
		? [
				"max-sm:sticky max-sm:left-0 max-sm:z-[1] max-sm:self-stretch",
				head ? "max-sm:mb-px" : "max-sm:mt-px",
				SURFACES[props.surface][2],
		  ]
		: "";
const end = (c) => c.align === "end";
// a sort head's arrow: shown on the column sorted by and on a number's head (where it leads), else
// only on hover, over the gap after the head (`resting`: its box takes no room, list_fit.js mark_of)
const sorts = (c) => Boolean((props.head_menu?.(c) || props.sortable) && !props.loading);
const resting = (c) => sorts(c) && !dir(c) && !end(c);
const sort_mark = (c) => (!sorts(c) ? undefined : resting(c) ? "resting" : "shown");
const mark = (c) => mark_of({ sort: sort_mark(c) });
const RESTING = "[&_button>span:last-child]:w-0 [&_button>span:last-child]:overflow-visible";

// a head menu closed with nothing picked gives the focus back to its head's button: the menu's
// trigger is the cell, which cannot take it
function head_back(c) {
	setTimeout(() => {
		const root = box.value?.getRootNode();
		const now = root?.activeElement;
		if (now && now !== root.body && now !== document.body) return;
		box.value?.querySelector(`[data-head="${c.key}"] button`)?.focus();
	}, 50);
}
const dir = (c) => [].concat(props.sort || []).find((s) => s?.key === c.key)?.direction || null;
function toggle(c) {
	const now = dir(c);
	const first = c.first || (end(c) ? "desc" : "asc");
	emit("sort", {
		key: c.key,
		direction: now ? (now === "asc" ? "desc" : "asc") : first,
	});
}

const text = (row, c) => {
	const v = c.format ? c.format(row[c.key], row) : row[c.key];
	return v === null || v === undefined || v === "" ? null : String(v);
};
const lines = (c) => {
	// a drawn total (a trend's line) is its slot's, no text
	if (c.chart) return [];
	const v = props.foot_row?.[c.key];
	return v == null ? [] : Array.isArray(v) ? v : [String(v)];
};
// a total a currency is a line each: the row grows, with room above and below its lines so they
// never sit on the last row's divider
const tall_foot = computed(() => props.columns.some((c) => lines(c).length > 1));

// a click on a cell says which column it was on (a metric's cell opens that metric)
let clicked = null;
function open(row, e) {
	emit("open", row, clicked, e);
	clicked = null;
}
function follow(row, e) {
	if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
	e.preventDefault();
	open(row, e);
}

// one Tab stop for the rows that only open: the row that has it moves with ↑ ↓
const roving = ref(0);
const box = ref(null);
function keys(e, i) {
	if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
	e.preventDefault();
	roving.value = Math.min(
		Math.max(i + (e.key === "ArrowDown" ? 1 : -1), 0),
		items.value.length - 1
	);
	nextTick(() => box.value?.querySelector(`[data-row="${roving.value}"]`)?.focus());
}

const edges = use_scroll_edges(box);

// the columns' widths by their widest value, measured in the cells' own fonts
const fitting = computed(() => props.columns.some((c) => !c.width));
const fonts = ref(0);
const narrow = ref(false);
let pen = null;
const measured = new Map();
function font_of(selector, size, weight) {
	const el = box.value?.querySelector(selector) || box.value;
	if (!el) return null;
	const cs = getComputedStyle(el);
	const own = el !== box.value;
	return {
		font: `${own ? cs.fontWeight : weight} ${own ? cs.fontSize : size} ${cs.fontFamily}`,
		spacing: cs.letterSpacing,
		scale: 1,
	};
}
function measure(text, font) {
	const key = `${font.font}|${font.spacing}|${font.scale}|${text}`;
	if (measured.has(key)) return measured.get(key);
	pen ||= document.createElement("canvas").getContext("2d");
	pen.font = font.font;
	pen.letterSpacing = font.spacing === "normal" ? "0px" : font.spacing;
	const w = pen.measureText(text).width * font.scale;
	if (measured.size > 20000) measured.clear();
	measured.set(key, w);
	return w;
}
// a canvas measures fast but knows no optical size or alternates (InterVariable's "opsz", "cv11"):
// scaled by what the page draws for a sample, it cuts within a pixel of the cell
const SAMPLE = "Sacramento Construction, Agra Builders & Sons 0123456789";
const cell_font = computed(() => {
	fonts.value;
	if (!box.value || !ruler.value) return null;
	const font = font_of('[data-slot="list-cell"]', "14px", 420);
	const drawn = widest_of([SAMPLE], false);
	const sketched = measure(SAMPLE, font);
	return { ...font, scale: drawn && sketched ? drawn / sketched : 1 };
});
// a column's widest value, drawn by the page itself (its fonts, tabular figures): one line a value
const ruler = ref(null);
function widest_of(lines, figure, head = false) {
	const el = ruler.value;
	if (!el || !lines.length) return 0;
	el.className = head
		? "inline-block whitespace-pre text-sm-medium"
		: figure
		? "inline-block whitespace-pre text-base tabular-nums"
		: "inline-block whitespace-pre text-base";
	el.textContent = lines.join("\n");
	return el.getBoundingClientRect().width;
}
// while a filter row narrows the rows, the columns keep the widths of every row: none jumps as a
// reader types, nor shrinks to its head when nothing is left
const filtering = computed(() => Object.values(props.filters || {}).some((t) => String(t).trim()));
const sized = shallowRef(props.rows);
watch([() => props.rows, filtering], ([rows, narrowed]) => {
	if (!narrowed) sized.value = rows;
});
const widest = computed(() => {
	if (!fitting.value || !ruler.value) return null;
	fonts.value;
	return props.columns.map((c, i) => {
		if (c.width) return null;
		const values = sized.value.map((row) =>
			c.measure ? c.measure(row) : text(row, c) ?? c.blank ?? "—"
		);
		const value = widest_of([...values, ...lines(c)], c.figure);
		// a head's words; cut, it ends after its first word. Its sort mark's room is `mark`
		const label = String(c.label || "");
		const words = label.trim().split(/\s+/);
		const head = props.header ? widest_of([label], false, true) : 0;
		const head_word =
			props.header && words.length > 1 ? widest_of([`${words[0]}…`], false, true) : head;
		// the part of a value never cut (a period's date before its note), with the ellipsis
		// that follows it when the rest is cut
		const keep = c.keep
			? widest_of(
					sized.value.map((row) => {
						const k = c.keep(row) ?? "";
						return k === (text(row, c) ?? "") ? k : `${k}…`;
					}),
					c.figure
			  ) + 3
			: 0;
		// 3px over what the page draws: `cut` keeps 2px for a canvas that measures a hair wide
		const whole = c.figure ? null : whole_kind(values);
		// a name cut no further than its neighbours read alike ("Belgaum…" twice, critic 7 #13)
		const font = !c.figure && whole !== "code" && !c.measure ? cell_font.value : null;
		// whole as `cut` measures it too: the canvas can read a value a hair wider than the page
		// draws it ("Data Source Warehouse"), and a column planned whole then cut it
		const drawn = font
			? values.reduce((w, v) => Math.max(w, measure(String(v), font)), value)
			: value;
		const distinct = font
			? distinct_width(values, (x) => measure(x, font)) + (c.extra || 0) + 3
			: 0;
		// the row's name, the first column when it is a text: its first two words, which it keeps
		// before the table scrolls (list_fit.js)
		const name =
			i === 0 && font
				? widest_of(
						values.map((v) => {
							const words = String(v).trim().split(/\s+/);
							return words.length > 2
								? `${words.slice(0, 2).join(" ")}…`
								: String(v);
						}),
						false
				  ) +
				  (c.extra || 0) +
				  3
				: 0;
		return {
			distinct,
			name,
			value: drawn + (c.extra || 0) + 3,
			head,
			head_word,
			sort: sort_mark(c),
			keep,
			extra: c.extra || 0,
			whole,
		};
	});
});
const rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
// the grid's cells hold their own padding (px-2, both sides) and their line (border-r): a track
// is its text and those
const GRID_PAD = 17;
const padded = (c) => {
	const add = (x) => (x ? x + GRID_PAD : x);
	if (c.fixed != null) return { ...c, fixed: c.fixed + GRID_PAD };
	return {
		...c,
		value: add(c.value),
		head: add(c.head),
		head_word: add(c.head_word),
		keep: add(c.keep),
		name: add(c.name),
		distinct: add(c.distinct),
	};
};
const px = (w) => {
	const m = /^(\d+(?:\.\d+)?)(px|rem)$/.exec(w || "");
	return m ? Number(m[1]) * (m[2] === "rem" ? rem() : 1) : null;
};
// a head is whole before a text grows past 4rem, a text then keeps 6rem while there is room, so a
// name reads ("Sacramento…"); an optional column (`phone: false`) leaves on a phone and before a
// text would go under 6rem, the last first; only when 4rem does not fit does the table scroll,
// each text at its own width up to half the box (8rem to 16rem) and each head whole (list_fit.js)
// a short text (`soft`) is whole as a figure is, unless only giving it way keeps the table from
// scrolling
const read_whole_in = (w, soft) => w.whole === "code" || (w.whole === "short" && !soft);
function plan_for(shown, soft = false) {
	const cols = shown.map(({ c, w }) =>
		c.width
			? { fixed: px(c.width) ?? 0, value: 0 }
			: {
					...w,
					figure: !!c.figure || read_whole_in(w, soft),
					lead: !c.figure,
					code: !c.figure && w.whole === "code",
			  }
	);
	if (props.menu) cols.push({ fixed: 2 * rem(), value: 0 });
	if (props.grid)
		return plan_columns(cols.map(padded), edges.width.value, {
			gap: 0,
			pad: 0,
			least: 4 * rem() + GRID_PAD,
			ease: 6 * rem() + GRID_PAD,
			cap: [8 * rem() + GRID_PAD, 16 * rem() + GRID_PAD],
			shade: props.scroll ? 2.5 * rem() : 0,
		});
	return plan_columns(cols, edges.width.value, {
		least: 4 * rem(),
		ease: 6 * rem(),
		cap: [8 * rem(), 16 * rem()],
		// scroll_shades.vue's fade, w-10
		shade: props.scroll ? 2.5 * rem() : 0,
	});
}
const fit = computed(() => {
	if (!widest.value || !edges.width.value) return null;
	let shown = props.columns
		.map((c, i) => ({ c, w: widest.value[i] }))
		.filter(({ c }) => !(narrow.value && c.phone === false));
	let plan = plan_for(shown);
	for (;;) {
		const last = shown.findLastIndex(({ c }) => c.phone === false);
		if (!(plan.scroll || plan.tight) || last < 0) break;
		shown = shown.filter((_, i) => i !== last);
		plan = plan_for(shown);
	}
	let soft = false;
	if (plan.scroll) {
		const eased = plan_for(shown, true);
		if (!eased.scroll) [plan, soft] = [eased, true];
	}
	const dropped = new Set(props.columns.map((c) => c.key));
	for (const { c } of shown) dropped.delete(c.key);
	// each column's width as drawn: the one that grows takes what is left
	const left = plan.scroll ? 0 : Math.floor(edges.width.value) - plan.total;
	const inner = props.grid ? GRID_PAD : 0;
	const widths = Object.fromEntries(
		shown.map(({ c }, i) => [c.key, plan.widths[i] + (i === plan.grow ? left : 0) - inner])
	);
	return {
		tracks: plan_tracks(plan),
		min_width: plan.scroll ? `${plan.total}px` : undefined,
		widths,
		dropped,
		soft,
	};
});
// a head as it shows: whole, or cut after a word when its column is narrower (list_fit.js)
function head_text(c) {
	const label = String(c.label || "");
	const room = fit.value?.widths[c.key];
	if (!room || !ruler.value) return label;
	return cut_at_word(label, room - mark(c), (x) => widest_of([x], false, true)) ?? label;
}
// a fitted text as its cell shows it: cut at a word, or null when it is whole
function cut(c, t) {
	const room = fit.value?.widths[c.key];
	if (
		t == null ||
		!room ||
		c.figure ||
		end(c) ||
		read_whole_in(widest.value?.[props.columns.indexOf(c)] || {}, fit.value?.soft)
	)
		return null;
	const font = cell_font.value;
	return font ? cut_at_word(t, room - (c.extra || 0) - 2, (x) => measure(x, font)) : null;
}
onMounted(() => {
	const sm = window.matchMedia("(min-width: 640px)");
	narrow.value = !sm.matches;
	sm.addEventListener?.("change", () => (narrow.value = !sm.matches));
	fonts.value++;
	document.fonts?.ready.then(() => fonts.value++);
});
watch(
	() => [props.min_width, props.rows.length, fit.value?.min_width],
	() => nextTick(edges.update)
);
// a ‹ › at a scrolled edge moves the table by most of its box
function slide(way) {
	const el = box.value;
	el?.scrollBy({ left: way * el.clientWidth * 0.8, behavior: "smooth" });
}
const anchors = {};
// said at once and on every change, and taken back when the table leaves (a result unmounts it
// while it loads): a caller's ‹ › never outlive what they scroll
watch(
	() => [edges.left.value, edges.right.value],
	([left, right]) => emit("sideways", { left, right }),
	{ immediate: true }
);
onBeforeUnmount(() => emit("sideways", { left: false, right: false }));
defineExpose({ anchor: (row) => anchors[key_of(row)] || null, box, slide });
</script>

<template>
	<div
		class="relative"
		:class="[scroll ? 'flex min-h-0 flex-col overflow-hidden' : '', DIVIDERS[surface]]"
		data-list-table
	>
		<div
			class="pointer-events-none invisible absolute h-0 w-0 overflow-hidden"
			aria-hidden="true"
		>
			<span ref="ruler" />
		</div>
		<div
			ref="box"
			:class="scroll ? 'min-h-0 flex-1 overflow-auto' : ''"
			@scroll.passive="scroll && edges.update()"
		>
			<List
				class="w-full"
				:class="grid ? GRID : 'list-gap-4 list-row-px-3'"
				:style="{ minWidth: min_width ?? fit?.min_width }"
				:columns="template"
				:row-height="grid ? 32 : 44"
				:aria-busy="loading || undefined"
			>
				<ListHeader
					v-if="header"
					:class="[scroll ? ['sticky top-0 z-10', band ? '' : bg] : '', band && BAND]"
				>
					<template v-for="(c, i) in columns" :key="c.key">
						<slot
							name="head"
							:column="c"
							:direction="dir(c)"
							:toggle="() => toggle(c)"
						>
							<!-- frappe-ui's sort cell carries the tooltip "Order by …", which a head that opens
							its menu does not do; and it opened again on the focus the closed menu gives back,
							over the period line (critic 5 A-10). reka's provider turns it off here only -->
							<TooltipProvider v-if="head_menu?.(c) && !loading" disabled>
								<Dropdown
									:options="head_menu(c)"
									align="start"
									@update:open="(o) => !o && head_back(c)"
								>
									<ListHeaderCellSort
										:class="[hide(c), pin(i, true), resting(c) && RESTING]"
										:align="c.align"
										:direction="dir(c)"
										data-list-head-menu
										:data-head="c.key"
										:title="head_text(c) === c.label ? undefined : c.label"
										>{{ head_text(c) }}</ListHeaderCellSort
									>
								</Dropdown>
							</TooltipProvider>
							<ListHeaderCellSort
								v-else-if="sortable && !loading && c.sortable !== false"
								:class="[hide(c), pin(i, true), resting(c) && RESTING]"
								:align="c.align"
								:direction="dir(c)"
								:title="head_text(c) === c.label ? undefined : c.label"
								@click="toggle(c)"
								>{{ head_text(c) }}</ListHeaderCellSort
							>
							<ListHeaderCell
								v-else
								:class="[hide(c), pin(i, true), end(c) && 'justify-end']"
								:title="head_text(c) === c.label ? undefined : c.label"
								>{{ head_text(c) }}</ListHeaderCell
							>
						</slot>
					</template>
					<ListHeaderCell v-if="menu"
						><span class="sr-only">{{ __("Actions") }}</span></ListHeaderCell
					>
				</ListHeader>
				<ListRow
					v-if="filters && header"
					:class="[scroll && ['sticky top-8 z-10', bg], 'h-auto py-1']"
					data-list-filters
				>
					<ListCell
						v-for="(c, i) in columns"
						:key="c.key"
						:class="[hide(c), pin(i, true)]"
					>
						<TextInput
							v-if="c.key in filters"
							class="w-full"
							size="sm"
							type="text"
							:model-value="filters[c.key]"
							:aria-label="__('Filter {0}', [c.label])"
							:data-filter="c.key"
							@update:model-value="(text) => emit('filter', c.key, text)"
							@keydown.esc="
								(e) =>
									filters[c.key] &&
									(e.stopPropagation(), emit('filter', c.key, ''))
							"
						>
							<template #prefix>
								<span
									class="lucide-search size-3.5 text-ink-gray-4"
									aria-hidden="true"
								/>
							</template>
						</TextInput>
					</ListCell>
					<ListCell v-if="menu" />
				</ListRow>

				<ListRows v-if="loading" :items="[0, 1, 2, 3, 4, 5]" v-slot="{ item }">
					<ListRow :key="item" aria-hidden="true">
						<ListCell
							v-for="c in columns"
							:key="c.key"
							:class="[hide(c), end(c) && 'justify-end']"
						>
							<Skeleton class="h-3.5 rounded-4" :class="end(c) ? 'w-16' : 'w-3/4'" />
						</ListCell>
						<ListCell v-if="menu" />
					</ListRow>
				</ListRows>

				<ListRows
					v-else
					:items="items"
					row-key="__k"
					:virtual="windowed"
					v-slot="{ item }"
				>
					<ListRow
						:data-row="item.__i"
						v-bind="row_attrs?.(item.row)"
						:class="
							href || menu
								? 'active:bg-surface-gray-2 sm:rounded-[10px] sm:hover:bg-surface-gray-1'
								: ''
						"
						:tabindex="clickable && !href ? (item.__i === roving ? 0 : -1) : undefined"
						v-on="
							clickable && !href
								? {
										click: (e) => open(item.row, e),
										keydown: (e) => keys(e, item.__i),
								  }
								: {}
						"
					>
						<ListCell
							v-for="(c, i) in columns"
							:key="c.key"
							:class="[
								hide(c),
								pin(i),
								end(c) && 'justify-end tabular-nums',
								c.muted
									? 'text-sm text-ink-gray-5'
									: [
											i === 0 ? 'gap-2 text-ink-gray-8' : 'text-ink-gray-7',
											'text-base',
									  ],
							]"
							:style="cell_style?.(item.row, c)"
							@click="clicked = c.key"
						>
							<a
								v-if="i === 0 && href"
								:href="href(item.row)"
								class="absolute inset-0 sm:rounded-[10px]"
								:aria-label="text(item.row, c) || undefined"
								@click="follow(item.row, $event)"
							/>
							<slot
								:name="`cell-${c.key}`"
								:row="item.row"
								:column="c"
								:cut="(t) => cut(c, t) ?? t"
							>
								<span v-if="text(item.row, c) === null" class="text-ink-gray-4">{{
									c.blank ?? "—"
								}}</span>
								<span
									v-else
									class="truncate"
									:title="end(c) ? undefined : text(item.row, c)"
									>{{ cut(c, text(item.row, c)) ?? text(item.row, c) }}</span
								>
							</slot>
						</ListCell>
						<ListCell v-if="menu" class="justify-end">
							<Dropdown
								:options="menu(item.row)"
								align="end"
								@update:open="(o) => o && emit('menu-open', item.row)"
							>
								<template #default="{ ...attrs }">
									<Button
										v-bind="attrs"
										class="relative"
										variant="ghost"
										icon="lucide-ellipsis"
										:aria-label="
											menu_label
												? menu_label(item.row)
												: __('Actions for {0}', [
														text(item.row, columns[0]),
												  ])
										"
										:ref="(b) => b && (anchors[item.__k] = b.$el || b)"
									/>
								</template>
							</Dropdown>
						</ListCell>
					</ListRow>
				</ListRows>

				<ListRow
					v-if="foot_row && !loading"
					:class="[scroll && ['sticky bottom-0 z-10', bg], tall_foot && 'py-2']"
					:style="tall_foot ? { height: 'auto' } : undefined"
					data-list-foot
				>
					<ListCell
						v-for="(c, i) in columns"
						:key="c.key"
						:class="[hide(c), pin(i), end(c) && 'justify-end tabular-nums']"
					>
						<slot
							v-if="c.chart"
							:name="`foot-${c.key}`"
							:value="foot_row[c.key]"
							:column="c"
						/>
						<span
							v-else-if="lines(c).length"
							class="flex min-w-0 flex-col text-base-medium text-ink-gray-8"
							:class="end(c) ? 'items-end' : ''"
						>
							<span v-for="line in lines(c)" :key="line" class="truncate">{{
								line
							}}</span>
						</span>
					</ListCell>
					<ListCell v-if="menu" />
				</ListRow>
			</List>
			<slot name="after" />
		</div>
		<ScrollShades
			v-if="scroll"
			:left="edges.left.value"
			:right="edges.right.value"
			:bottom="edges.bottom.value && !foot_row"
			:surface="SURFACES[surface][1]"
		/>
		<div
			v-if="scroll && own_buttons && (edges.left.value || edges.right.value)"
			class="flex justify-end pt-2"
		>
			<ScrollButtons :left="edges.left.value" :right="edges.right.value" @slide="slide" />
		</div>
		<slot name="foot" />
	</div>
</template>
