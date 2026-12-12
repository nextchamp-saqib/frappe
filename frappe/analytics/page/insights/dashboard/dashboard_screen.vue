<script setup>
// A dashboard at /desk/insights/dashboards/<name>, drawn by the Insights page.
// The reader: the period, "Show by" and the dashboard's own filters on one bar of buttons (grammar
// D1), then the cards. A click
// on a bar or a point, or View rows in a card's ⋯, opens the rows behind it in a drawer.
// Edit is the same page, as wide: Add Chart in the page head, + Filter on the bar, and a click on a
// card opens the builder panel for it on the right; a click outside closes it. Discard or Save.
import {
	computed,
	markRaw,
	nextTick,
	onBeforeUnmount,
	onMounted,
	reactive,
	ref,
	watch,
} from "vue";
import { Alert, Button, call, Dialog } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import DiscardDialog from "../discard_dialog.vue";
import { is_changed_since } from "../errors.js";
import ResultState from "../builder_shell/result_state.vue";
import RowsDrawer from "../builder_shell/rows_drawer.vue";
import { field_icon } from "../builder_shell/use_field_picker.js";
import { relative_time } from "../dates.js";
import { dashboard_href, desk_dashboard_href, explore_href } from "../explore_link.js";
import { copy_href, standard_menu, standard_note } from "../standard.js";
import ShipDialog from "../ship_dialog.vue";
import { use_ship } from "../use_ship.js";
import { describe, describe_dataset } from "../explore/links.js";
import { load_meta } from "../explore/meta.js";
import { pick_date_field } from "../explore/state.js";
import { ask_before_leaving, pending_question } from "../leave_guard.js";
import AddChartMenu from "./add_chart_menu.vue";
import BarButton from "./bar_button.vue";
import CardEditor from "./card_editor.vue";
import DashboardCard from "./dashboard_card.vue";
import { delete_words as deleting_words } from "./delete_words.js";
import { stale_words } from "./stale_words.js";
import FilterControl from "./filter_control.vue";
import { record_groups, rows_only_words } from "./filter_pick.js";
import IntervalPicker from "./interval_picker.vue";
import PeriodPicker from "./period_picker.vue";
import { card_compare } from "./periods.js";
import {
	candidates,
	card_doctypes,
	card_datasets,
	card_specs,
	dataset_has,
	fields_to_store,
	is_record,
	resolve,
} from "./record_filters.js";
import { card_width, number_rows } from "./grid_rows.js";
import { metric_card } from "../metric/metric_card.js";
import {
	WIDTH_SHARE,
	card_title,
	error_text,
	record_fieldname,
	use_dashboard,
} from "./use_dashboard.js";

const props = defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();

const name = computed(() => props.route[0] || "");
const d = use_dashboard(() => name.value);
const { dash, editing, draft, items, filters } = d;

const root = ref(null);

async function open() {
	stale.value = false;
	selected.value = null;
	editors.value = {};
	await d.load();
	// a dashboard of Desk's own charts and cards, with no items, is drawn by Desk's own view, in
	// this address's place: Back returns to where the person came from. One with nothing on it is
	// this page's, and says it is empty; one with nothing on it that opens for the person is
	// refused here, as any dashboard is (critic 6 #9)
	if (dash.value?.desk_view && !dash.value.locked && !d.editing.value) {
		host.navigate?.(desk_dashboard_href(dash.value.name), { replace: true });
		return;
	}
	report();
}

// -- the cards: one panel state each, once opened in Edit

const selected = ref(null); // an item's _key
const editors = ref({}); // _key -> {ex, changed}
const chart_cards = computed(() =>
	items.value
		.filter((i) => i.item_type === "Chart" && i.chart)
		.map((i) => ({ chart: i.chart, title: card_title(i) }))
);
const selected_item = computed(() => items.value.find((i) => i._key === selected.value) || null);
// a list's editor waits on choice 12: its card moves, resizes and goes, and opens no panel; nor
// does an app's card in Customize, whose chart is the app's (`fixed`)
const opens_panel = (i) =>
	i?.item_type === "Chart" &&
	i.chart_doc?.chart_type !== "List" &&
	!(d.customizing.value && i.fixed);
const panel_open = computed(
	() => editing.value && opens_panel(selected_item.value) && !adding.value
);

function select(item) {
	selected.value = item._key;
}
// a narrow screen draws the panel under the grid, as Explore draws its own under the result
// (critic 7 #8): a card picked there brings the panel into view
const panel_el = ref(null);
watch([selected, () => panel_open.value], ([key, open]) => {
	if (!key || !open) return;
	nextTick(() => {
		const panel = panel_el.value;
		const left = (el) => el?.getBoundingClientRect().left ?? 0;
		const under = panel && left(panel) <= left(root.value) + 1;
		if (under) panel.scrollIntoView({ block: "start", behavior: "smooth" });
	});
});
function deselect() {
	selected.value = null;
}
function set_title(item, title) {
	item.title = title;
}
function remove(item) {
	d.remove_item(item._key);
	delete editors.value[item._key];
	if (selected.value === item._key) selected.value = null;
}

// -- what each card reads: its DocTypes and their meta, for a filter on a record in Edit

const metas = reactive({});
const metric_doctypes = reactive({});
const spec_of = (item) =>
	editors.value[item._key]?.ex?.spec?.value || item.chart_doc?.spec || null;
const item_doctypes = (item) => card_doctypes(spec_of(item), metric_doctypes);
async function ensure_sources() {
	const named = new Set();
	for (const item of items.value)
		for (const m of card_specs(spec_of(item)).flatMap((s) => s.metrics || []))
			for (const part of [m, ...(m.parts || [])])
				if (part.metric && !(part.metric in metric_doctypes)) named.add(part.metric);
	if (named.size) {
		const found = await call("frappe.analytics.page.insights.api.search_metrics", {
			names: [...named],
		}).catch(() => []);
		for (const m of found || []) metric_doctypes[m.name] = m.doctypes || [];
		for (const n of named) if (!(n in metric_doctypes)) metric_doctypes[n] = [];
	}
	const wanted = [...new Set(items.value.flatMap(item_doctypes))].filter((dt) => !(dt in metas));
	await Promise.all(wanted.map(async (dt) => (metas[dt] = await load_meta(dt))));
	const sets = [...new Set(items.value.flatMap((i) => card_datasets(spec_of(i))))].filter(
		(name) => !(name in dataset_columns)
	);
	await Promise.all(
		sets.map(async (name) => {
			const out = await describe_dataset(name).catch(() => null);
			dataset_columns[name] = (out?.fields || []).filter((f) => !f.via);
		})
	);
}
// each Dataset a card reads: its own columns, for Where it applies
const dataset_columns = reactive({});
watch(
	() => editing.value && JSON.stringify(items.value.map(spec_of)),
	(on) => on && ensure_sources(),
	{ immediate: true }
);
// Where it applies: each card on screen, saved or not (as + Filter reads them), with the DocTypes
// it reads whose meta is known, and how the filter reaches each: by a field of a record's map
// (`resolve`), or by its own fieldname (`has`). A card not saved yet is named by its key.
const STANDARD = ["name", "owner", "creation", "modified", "modified_by", "docstatus"];
function cards_for(f) {
	return items.value
		.filter((i) => i.item_type === "Chart" && (i.chart || spec_of(i)))
		.map((item) => ({
			chart: item.chart || item._key,
			fresh: d.is_fresh(item),
			title: card_title(item) || __("Untitled chart"),
			chart_type:
				editors.value[item._key]?.ex?.chart_type?.value ||
				item.chart_doc?.chart_type ||
				"Bar",
			sources: [
				...card_datasets(spec_of(item))
					.filter((name) => name in dataset_columns && !is_record(f))
					.map((name) => ({
						doctype: name,
						has: dataset_has(f, name, dataset_columns[name]),
					})),
				...item_doctypes(item)
					.filter((dt) => dt in metas)
					.map((doctype) =>
						is_record(f)
							? {
									doctype,
									r: resolve(
										doctype,
										metas[doctype],
										f.options,
										f.fields?.[doctype],
										__
									),
							  }
							: {
									doctype,
									// a field one link away (`customer.territory`) by its Link
									has:
										STANDARD.includes(f.fieldname) ||
										(metas[doctype]?.fields || []).some(
											(df) => df.fieldname === f.fieldname.split(".")[0]
										),
							  }
					),
			],
		}));
}
// the cards a filter reaches, and the cards not saved yet that were on screen as they were named:
// Save adds one added later, and keeps out one unticked (filter_pick.js `filter_reaches`)
function set_applies_to(f, charts) {
	f.applies_to = charts ?? undefined;
	f._seen = charts
		? items.value
				.filter((i) => i.item_type === "Chart" && d.is_fresh(i))
				.map((i) => i.chart || i._key)
		: undefined;
}
// the picks a filter on a record keeps, and a tie's Link named as the record, which the server
// does not pick alone: stored on Save so the person's map is the one that runs
function fill_record_fields() {
	const doctypes = items.value.flatMap(item_doctypes);
	for (const f of d.draft.value.filters)
		if (is_record(f)) {
			const fields = fields_to_store(doctypes, metas, f.options, f.fields);
			if (Object.keys(fields).length) f.fields = fields;
			else delete f.fields;
		}
}

// "Show by" reaches a chart over time: the bar offers it when one is on the dashboard, and in Edit
const shows_interval = computed(
	() =>
		editing.value ||
		Boolean(d.interval.value) ||
		items.value.some((i) => spec_of(i)?.time?.interval)
);

// -- move: drag a card by its grip onto another

const dragging = ref(null);
const drag_over = ref(null);
let pressed_grip = false;
// where a dragged card lands, by the card under the pointer: before it when the card comes from
// later, after it when from earlier (use_dashboard.js `move_item`), marked by a line in the gap
function landing(item) {
	if (!dragging.value || drag_over.value !== item._key || dragging.value === item._key)
		return "";
	const list = items.value;
	const from = list.findIndex((i) => i._key === dragging.value);
	const to = list.findIndex((i) => i._key === item._key);
	return from < to ? "drop-after" : "drop-before";
}
function on_drag_start(item, event) {
	if (!editing.value || !pressed_grip) {
		event.preventDefault();
		return;
	}
	dragging.value = item._key;
	event.dataTransfer.effectAllowed = "move";
	event.dataTransfer.setData("text/plain", item._key);
}
function on_drop(item) {
	const key = dragging.value;
	if (key && key !== item._key) {
		d.move_item(key, item._key);
		say_place(key);
	}
	dragging.value = drag_over.value = null;
	pressed_grip = false;
}

// what a move did, said to a screen reader (the aria-live region under the grid)
const moved_words = ref("");
// a width picked in a card's ⋯ (Width), said as its place is
const WIDTH_SAID = { Quarter: "quarter", Third: "a third of the", Half: "half", Full: "full" };
function set_width(item, width) {
	item.width = width;
	const title = card_title(item) || __("Untitled chart");
	moved_words.value = __("{0} is now {1} width", [title, __(WIDTH_SAID[width] || width)]);
}
function say_place(key) {
	const list = items.value;
	const at = list.findIndex((i) => i._key === key);
	if (at < 0) return;
	const title = card_title(list[at]) || __("Untitled chart");
	moved_words.value = __("{0} moved to place {1} of {2}", [title, at + 1, list.length]);
}

// -- resize: the right edge, to the nearest of Quarter, Third, Half and Full

function start_resize(item, event) {
	const card = event.target.closest("[data-grid-item]");
	const grid = card?.parentElement;
	if (!card || !grid) return;
	const left = card.getBoundingClientRect().left;
	const width = grid.getBoundingClientRect().width;
	const move = (e) => {
		const share = (e.clientX - left) / width;
		let best = "Full";
		for (const [w, s] of Object.entries(WIDTH_SHARE))
			if (Math.abs(s - share) < Math.abs(WIDTH_SHARE[best] - share)) best = w;
		item.width = best;
	};
	const up = () => {
		window.removeEventListener("pointermove", move);
		window.removeEventListener("pointerup", up);
		stop_resize = null;
	};
	window.addEventListener("pointermove", move);
	window.addEventListener("pointerup", up);
	stop_resize = up;
}
let stop_resize = null;

// -- Add Chart

const adding = ref(false);
// what opened Add Chart (the page head's button, or the empty board's), which takes the focus back
// when it closes (grammar A3, critic 7 #19): Desk's button is outside the island, so it is read
// from the focus as the menu opens
const add_chart_opener = ref(null);
const period_picker = ref(null);
function open_add_chart() {
	let at = document.activeElement;
	while (at?.shadowRoot?.activeElement) at = at.shadowRoot.activeElement;
	add_chart_opener.value = at && at !== document.body ? markRaw(at) : null;
	selected.value = null;
	adding.value = true;
}
async function add_chart(from) {
	adding.value = false;
	// a card of the app's the site hid comes back where the app puts it, as the app has it
	if (from.chart && d.hidden_charts.value.includes(from.chart)) {
		const item = d.restore_card(from.chart, {
			chart_doc: { title: from.title },
			fixed: true,
		});
		load_chart_doc(item, from.chart);
		return;
	}
	// a count reads the DocType's usual date, so the dashboard's period bar reaches it
	const date_field = from.doctype
		? await describe(from.doctype)
				.then(({ fields }) => pick_date_field(fields))
				.catch(() => null)
		: null;
	// a metric is its card, the one its page's Add to Dashboard makes (metric_card.js)
	const card = from.metric ? metric_card(from.metric, { title: from.title }) : null;
	const item = from.chart
		? d.add_item({
				chart: from.chart,
				chart_doc: { title: from.title },
				width: card_width(from.chart_type),
		  })
		: card
		? d.add_item({
				from: { spec: card.spec, chart_type: card.chart_type },
				title: card.title,
				width: card.width,
		  })
		: d.add_item({
				// a DocType starts as its count, the product's default and the person's to change: a
				// list of its rows would be no card (L1)
				from: { ...from, spec: count_of(from.doctype, date_field) },
				width: "Quarter",
		  });
	// a saved chart is on as it is; a new one opens in the panel to be made
	if (!from.chart) selected.value = item._key;
	// its spec, as a saved dashboard's cards have it, so Where it applies knows its fields before Save
	else load_chart_doc(item, from.chart);
	setTimeout(() => {
		root.value
			?.querySelector(`[data-grid-item="${item._key}"]`)
			?.scrollIntoView({ block: "nearest", behavior: "smooth" });
	}, 50);
}
function load_chart_doc(item, chart) {
	call("frappe.analytics.page.insights.api.get_chart", { name: chart })
		.then((c) => {
			const on = items.value.find((i) => i._key === item._key);
			if (on) on.chart_doc = c;
		})
		.catch(() => {});
}

const count_of = (doctype, date_field) => ({
	version: 1,
	metrics: [
		{ key: "count", doctype, aggregate: "count", ...(date_field ? { date_field } : {}) },
	],
});

// -- + Filter: a field the dashboard's charts share, the ones every card takes first

// a card not saved yet offers its fields too, from its spec: its filter is added in the same Edit
const unsaved_specs = computed(() =>
	items.value
		.filter((i) => i.item_type === "Chart" && !i.chart)
		.map(spec_of)
		.filter(Boolean)
);
const add_filter_reason = computed(() =>
	chart_cards.value.length || unsaved_specs.value.length ? "" : __("Add a chart first")
);
// the last list + Filter showed, filled: a filter picked from it has its value as a step of it
let last_filter_level = null;
function filter_root() {
	const level = reactive({
		title: __("Filter"),
		placeholder: __("Filter by…"),
		noun: __("field"),
		hints: "always",
		loading: true,
		groups: [],
	});
	Promise.all([
		call("frappe.analytics.page.insights.api.get_dashboard_filter_fields", {
			charts: chart_cards.value.map((c) => c.chart),
			specs: unsaved_specs.value,
		}),
		often_filtered(),
		ensure_sources(),
	])
		.then(([fields, often]) => {
			const taken = new Set(filters.value.map((f) => f.fieldname));
			// a record on the bar already: as a record, or by a field that links to it
			const records_taken = new Set(
				filters.value
					.filter((f) => is_record(f) || f.fieldtype === "Link")
					.map((f) => f.options)
			);
			const total = chart_cards.value.length + unsaved_specs.value.length;
			const reach = (f) =>
				// one already on the bar stays findable, so a search for it does not say "no field"
				taken.has(f.fieldname)
					? __("on the bar")
					: f.charts === total
					? ""
					: __("{0} of {1} cards", [f.charts, total]);
			const row = (f) => ({
				key: f.fieldname,
				label: __(f.label),
				icon: field_icon(f),
				// a Link to a Dataset says which Dataset's keys it holds: "Bill · Bills"
				hint: f.of_dataset
					? [__(f.of_dataset), reach(f)].filter(Boolean).join(" · ")
					: reach(f),
				hint_always: Boolean(f.of_dataset),
				disabled: taken.has(f.fieldname),
				field: f,
			});
			// a date is the period's (S6): a dashboard filter holds one value, so it could pick one day.
			// A Link is a filter on its record (spec-next 9b), which reaches each card by the field its
			// DocType links the record by: one row for each DocType linked, however many fields link it.
			// Then fixed options. Amended From is Desk's own bookkeeping.
			// A record reaches the cards whose DocType has a Link to it (two are picked from in Where
			// it applies); one held by a Dynamic Link (Payment Entry's Party) is picked there too. A
			// DocType record is Desk's own bookkeeping (a Dynamic Link's type).
			const records = new Map();
			const options = [];
			for (const f of fields || []) {
				if (f.fieldname === "amended_from") continue;
				// a Dataset's column is a filter by its value, on each card's own column
				if (f.dataset) options.push(f);
				else if (f.fieldtype === "Link" && f.options && f.options !== "DocType") {
					const r = records.get(f.options) || { doctype: f.options, setup: true };
					r.often ||= often.has(f.fieldname);
					// Desk's setup record (Letter Head) when no field to it is the cards' own
					r.setup &&= Boolean(f.setup) && !r.often;
					records.set(f.options, r);
				} else if (f.fieldtype === "Select") options.push(f);
			}
			const chart_items = items.value.filter((i) => i.item_type === "Chart" && spec_of(i));
			for (const r of records.values())
				r.charts = chart_items.filter((i) =>
					item_doctypes(i).some(
						(dt) =>
							dt === r.doctype ||
							candidates(dt, metas[dt], r.doctype, __).some((c) => !c.dynamic)
					)
				).length;
			const record_row = (r) => ({
				key: `record:${r.doctype}`,
				label: __(r.doctype),
				icon: "lucide-link",
				hint: records_taken.has(r.doctype)
					? __("on the bar")
					: r.charts === total
					? ""
					: __("{0} of {1} cards", [r.charts, total]),
				disabled: records_taken.has(r.doctype) || taken.has(record_fieldname(r.doctype)),
				record: r.doctype,
			});
			const all = [...records.values()].sort(
				(a, b) => b.charts - a.charts || __(a.doctype).localeCompare(__(b.doctype))
			);
			// a Select Desk keeps for itself (Series) is never "Often used" (critic 6 #26)
			const often_option = (f) => often.has(f.fieldname) && !f.setup;
			const { groups, search_only } = record_groups(
				all.filter((r) => !r.often),
				total,
				record_row,
				__,
				options.filter((f) => !often_option(f)),
				row
			);
			level.groups = [
				{
					label: __("Often used"),
					items: [
						...all.filter((r) => r.often).map(record_row),
						...options.filter(often_option).map(row),
					],
				},
				// the records most cards take first, then by name, then the options; Desk's setup
				// records and fields by search
				...groups,
			].filter((g) => g.items.length);
			level.search_only = search_only;
			level.search_only_label = __("Other records");
			level.empty = __("The cards share no other field to filter on.");
			level.loading = false;
			// a record only the cards' rows link to (Item, on an invoice's items) is no filter of
			// the bar's: a search for it says where it is (critic 7 #20). Until Saqib's pick of how
			// such a record reaches a card (ticket 158's Answer), this is all it does
			rows_only(chart_items, records).then((rows) => {
				const none = level.no_match;
				level.no_match = (q) =>
					rows_only_words(q, rows, __) ||
					(none ? none(q) : __('No {0} named "{1}"', [level.noun, q]));
			});
		})
		.catch((e) => {
			level.loading = false;
			level.error = error_text(e);
		});
	last_filter_level = level;
	return level;
}
// the Links of the cards' DocTypes' child tables to records no field of the cards' own links:
// [{record, table, parent}]
async function rows_only(chart_items, records) {
	const parents = [...new Set(chart_items.flatMap(item_doctypes))];
	const tables = parents.flatMap((parent) =>
		(metas[parent]?.fields || [])
			.filter((f) => ["Table", "Table MultiSelect"].includes(f.fieldtype) && f.options)
			.map((f) => ({ parent, table: f.options }))
	);
	const rows = [];
	const seen = new Set();
	for (const { parent, table } of tables) {
		const meta = await load_meta(table).catch(() => null);
		for (const f of meta?.fields || []) {
			const record = f.fieldtype === "Link" ? f.options : null;
			if (!record || record === "DocType" || records.has(record) || seen.has(record))
				continue;
			seen.add(record);
			rows.push({ record, table, parent });
		}
	}
	return rows;
}
// + Filter's list again, with the row of `key` leading to its value step (`next`)
function fields_step(key) {
	const level = last_filter_level;
	if (!level) return null;
	return (next) => ({
		...level,
		current: key,
		groups: level.groups.map((g) => ({
			...g,
			items: g.items.map((i) => (i.key === key ? { ...i, next, disabled: false } : i)),
		})),
		search_only: (level.search_only || []).map((i) =>
			i.key === key ? { ...i, next, disabled: false } : i
		),
	});
}
// a field picked back in + Filter's list, from the value step of the one just added
async function swap_filter(fieldname, item) {
	d.remove_filter(fieldname);
	await nextTick();
	add_filter({ item });
}
// the fields a person filters the cards' DocTypes by: their list view's and standard filters'
async function often_filtered() {
	const specs = items.value.map(spec_of).filter(Boolean);
	const doctypes = new Set();
	const metrics = [];
	for (const spec of specs)
		for (const m of spec.metrics || []) {
			if (m.doctype) doctypes.add(m.doctype);
			else if (m.metric) metrics.push(m.metric);
		}
	if (metrics.length) {
		const found = await call("frappe.analytics.page.insights.api.search_metrics", {
			names: metrics,
		}).catch(() => []);
		for (const m of found || []) if (m.doctype) doctypes.add(m.doctype);
	}
	const out = new Set();
	for (const meta of await Promise.all([...doctypes].map((d) => load_meta(d))))
		for (const df of meta?.fields || [])
			if (df.in_standard_filter || df.in_list_view) out.add(df.fieldname);
	return out;
}
// the bar's filter controls, by fieldname: a filter just added opens on its value (P1)
const filter_controls = {};
async function add_filter({ item }) {
	let fieldname;
	if (item?.record) {
		await ensure_sources();
		const doctypes = items.value.flatMap(item_doctypes);
		d.add_record_filter(item.record, fields_to_store(doctypes, metas, item.record));
		fieldname = record_fieldname(item.record);
	} else if (item?.field) {
		d.add_filter(item.field);
		fieldname = item.field.fieldname;
	}
	if (!fieldname) return;
	await nextTick();
	const fields = fields_step(item.key);
	// after + Filter's picker has closed and given the focus back
	setTimeout(() => filter_controls[fieldname]?.open_value(fields, item.key), 0);
}

// -- Save and Discard

function start_editing() {
	d.start_editing();
	report();
}
// the charts a card already became in a Save that failed later: a retry updates them, not
// makes them again
let saved_cards = new Map();
// the charts of the last Save, by card key
let last_saved = new Map();
const saved_chart_of = (key) => last_saved.get(key)?.charts?.[0] || null;
// a Save refused because the dashboard, or a card's chart, changed since it was opened: the edit
// stays, and Reload, or Discard, reads the dashboard again once its changes may go. `changed` is who
// changed it and when ({by, at, chart?}), as Desk's form says it.
const stale = ref(false);
const changed = ref(null);

function discard() {
	d.discard();
	selected.value = null;
	editors.value = {};
	saved_cards = new Map();
	report();
	if (!stale.value) return;
	stale.value = false;
	d.load().then(() => d.refresh_key.value++);
}
// Discard throws away the draft and the cards changed in the panel: it asks first when there is
// anything to lose, and so does every way off the page (leave_guard.js)
const discarding = ref(false);
const discard_question = pending_question(discarding);
function has_changes() {
	if (!editing.value || !draft.value) return false;
	const plain = (v) => JSON.stringify(v);
	return (
		plain(draft.value?.items) !== plain(dash.value?.items) ||
		plain(draft.value?.filters) !== plain(dash.value?.filters) ||
		d.period_changed.value ||
		d.interval_changed.value ||
		d.compare_changed.value ||
		Object.keys(d.changed_values.value).length > 0 ||
		Object.values(editors.value).some((e) => e?.changed?.())
	);
}
async function ask_discard() {
	if (!has_changes()) return discard();
	if (await discard_question.ask()) discard();
}
ask_before_leaving(host, has_changes, async () => {
	if (!(await discard_question.ask())) return false;
	discard();
	return true;
});
async function save() {
	try {
		await ensure_sources();
		fill_record_fields();
		await d.save(
			save_cards,
			cards_to_save().map(({ editor }) => editor.ex.chart_ref.value)
		);
		selected.value = null;
		editors.value = {};
		last_saved = saved_cards;
		saved_cards = new Map();
		stale.value = false;
		host.notify?.(__("Saved"), "green");
	} catch (e) {
		if (is_changed_since(e)) {
			stale.value = true;
			changed.value = e.changed || (await d.last_change());
			show_stale();
		} else host.notify?.(error_text(e), "red");
	}
	report();
}
// the person's changes as a new dashboard, with the cards they changed as new charts: what Reload
// would throw away is kept
async function save_copy() {
	try {
		await ensure_sources();
		fill_record_fields();
		saved_cards = new Map();
		const made = await d.save_as_copy(() => save_cards({ copy: true }));
		selected.value = null;
		editors.value = {};
		stale.value = false;
		changed.value = null;
		host.notify?.(__("Saved your changes as {0}", [made]), "green");
		host.navigate?.(dashboard_href(made));
	} catch (e) {
		host.notify?.(error_text(e), "red");
	}
}
// the refusal is said where the person is: the page scrolls to it and its first way out takes the
// focus, as Save was pressed far below it (critic 4 #7)
const stale_box = ref(null);
async function show_stale() {
	await nextTick();
	const el = stale_box.value;
	if (!el) return;
	el.scrollIntoView({ block: "nearest", behavior: "smooth" });
	el.querySelector("button")?.focus({ preventScroll: true });
}
const stale_title = computed(() =>
	stale_words(
		changed.value,
		host.user,
		changed.value?.by ? relative_time(changed.value.at, host.locale, host.timezone) : "",
		__
	)
);
async function reload() {
	if (has_changes() && !(await discard_question.ask())) return;
	discard();
}
// the cards changed in the panel, or retitled, whose charts Save writes
function cards_to_save() {
	return draft.value.items
		.map((item) => ({ item, editor: editors.value[item._key] }))
		.filter(({ item, editor }) => {
			const title_changed =
				item.title !== undefined &&
				item.title !== card_title({ ...item, title: undefined });
			return editor && (editor.changed() || title_changed);
		});
}
async function save_cards({ copy = false } = {}) {
	const renamed = {};
	const added = {};
	for (const { item, editor } of cards_to_save()) {
		const { ex } = editor;
		const title = card_title(item).trim() || ex.save_title.value;
		// the panel could not rebuild this chart: saving it would replace its spec with nothing
		if (ex.load_error.value)
			throw new Error(__("{0} cannot be changed here. Open it from its own page.", [title]));
		if (ex.current_mode.value === "rows")
			throw new Error(
				__("{0} lists rows: pick a value or a Group By to put it on a dashboard.", [title])
			);
		const prior = saved_cards.get(item._key);
		// a card that became several charts is not saved twice; a copy's changed card is a new chart
		const out =
			prior?.charts.length > 1
				? prior
				: await ex.save({
						title,
						chart: prior?.charts[0] || (copy ? undefined : item.chart) || undefined,
				  });
		saved_cards.set(item._key, out);
		if (item.chart) renamed[item.chart] = out.charts[0];
		if (!item.chart || out.charts.length > 1) added[item._key] = out.charts;
	}
	return { renamed, added };
}

// -- who may change it, said on the screen (std 8)

const changers = ref(null);
watch(
	() => dash.value?.name,
	async (n) => {
		changers.value = null;
		if (!n || dash.value.can_write) return;
		const who = await call("frappe.analytics.access.who_can_change", {
			doctype: "Dashboard",
			name: n,
		}).catch(() => null);
		// a slower answer for the dashboard before is not this one's
		if (n === dash.value?.name) changers.value = who;
	}
);
// one who may change a dashboard someone else made is told whose it is, in Edit, where a change
// happens, and in Delete's question: what they save or delete is gone for everyone
const others = computed(() =>
	dash.value?.can_write && dash.value.owner && dash.value.owner !== host.user
		? dash.value.owner_name || dash.value.owner
		: ""
);
const access_text = computed(() => {
	if (!dash.value) return "";
	// a shipped dashboard: what Customize keeps, and what it leaves to a copy, said once (Custom
	// Workspace's words)
	if (editing.value && d.customizing.value)
		return __(
			"Your changes are saved as a customization. To change a card's chart or the filters, duplicate the dashboard."
		);
	if (d.customizing.value) {
		const from = changers.value?.standard;
		if (!dash.value.customize.customized) return from ? __("From {0}.", [from]) : "";
		return from ? __("From {0}, customized.", [from]) : __("Customized.");
	}
	if (editing.value)
		return others.value
			? __("{0} made this dashboard: what you save changes it for everyone who opens it", [
					others.value,
			  ])
			: "";
	// who may change it is said to a reader only: a writer has Edit
	if (dash.value.can_write) return "";
	if (changers.value?.standard) return standard_note(changers.value, __);
	const who = [...(changers.value?.roles || [])];
	if (changers.value?.owner) who.unshift(changers.value.owner);
	return who.length
		? __("Read only. {0} can change it.", [who.join(__(" or "))])
		: __("Read only.");
});

// a standard one is changed as a copy, which opens in its place
async function duplicate() {
	try {
		const out = await call("frappe.analytics.page.insights.api.duplicate", {
			doctype: "Dashboard",
			name: dash.value.name,
		});
		host.navigate?.(copy_href("Dashboard", out.name));
	} catch (e) {
		host.notify?.(error_text(e), "red");
	}
}

// Ship with an app (developer mode): it keeps its name, and opens again as standard
const ship = use_ship(host, "Dashboard", () => dash.value?.name || null);
const shipping = ref(false);
async function shipped() {
	host.notify?.(__("Shipped {0}", [dash.value.dashboard_name || dash.value.name]), "green");
	await open();
	ship.ask();
}
// what the menu offers comes after the page is drawn
watch([changers, ship.may], () => dash.value && !editing.value && report());

// -- the page head

function report() {
	emit("title", dash.value?.dashboard_name || dash.value?.name || name.value);
	const actions = [];
	if (editing.value) {
		actions.push({
			label: __("Add Chart"),
			icon: "plus",
			kind: "button",
			onClick: open_add_chart,
		});
		actions.push({ label: __("Discard"), kind: "button", onClick: ask_discard });
		actions.push({ label: __("Save"), icon: "save", kind: "primary", onClick: save });
	} else if (dash.value) {
		actions.push({
			label: __("Refresh"),
			icon: "refresh-cw",
			kind: "icon",
			onClick: () => {
				d.fresh_key.value++;
				d.refresh_key.value++;
			},
		});
		if (d.can_edit.value)
			actions.push({
				label: d.customizing.value ? __("Customize") : __("Edit"),
				icon: "pencil",
				kind: "primary",
				onClick: start_editing,
			});
		actions.push(
			...standard_menu(
				{
					changers: changers.value,
					may: ship.may.value,
					on: { duplicate, ship: () => (shipping.value = true) },
				},
				__
			)
		);
		actions.push({
			label: __("Open as form"),
			onClick: () =>
				host.navigate?.(`/desk/dashboard/${encodeURIComponent(dash.value.name)}`),
		});
		// a refusal offers a way out, not an editor: no Delete where the page refuses or Desk's view
		// draws it, by Edit's guard (critic 7 #4)
		if (dash.value.can_delete && !dash.value.locked && !dash.value.desk_view)
			actions.push({ label: __("Delete"), onClick: () => (deleting.value = true) });
	}
	emit("actions", actions);
}

const deleting = ref(false);
const resetting = ref(false);
async function reset_customization() {
	try {
		await d.reset_customization();
		resetting.value = false;
		host.notify?.(__("Reset to the app's"), "green");
		report();
	} catch (e) {
		host.notify?.(error_text(e), "red");
	}
}
const delete_words = computed(() =>
	deleting_words(
		dash.value && dash.value.owner !== host.user
			? dash.value.owner_name || dash.value.owner
			: "",
		__
	)
);
async function delete_dashboard() {
	try {
		await d.delete_dashboard();
		deleting.value = false;
		host.notify?.(__("Deleted {0}", [dash.value.dashboard_name || dash.value.name]), "green");
		// the dashboard is gone, so Back does not return to it; to the dashboards list, as a deleted
		// chart lands on the charts list (critic 5 #32)
		host.navigate?.("/desk/insights/dashboards", { replace: true });
	} catch (e) {
		host.notify?.(error_text(e), "red");
	}
}

// -- the rows behind a point

const drill = ref(null);

// the chart as the card shows it: its own type, title and options, with the dashboard's filters
// and period over it as unsaved work (use_explore.js reads `chart` with `spec`)
function open_in_explore(item, spec, left_out) {
	const href = explore_href({
		chart: item.chart || undefined,
		spec: spec || undefined,
		left_out,
	});
	// from Edit with changes: Explore opens the card as saved, so the dashboard is saved first
	if (editing.value && has_changes()) going_to_explore.value = { item, spec, left_out };
	else host.navigate?.(href);
}
const going_to_explore = ref(null);
async function save_then_explore() {
	const { item, spec, left_out } = going_to_explore.value;
	going_to_explore.value = null;
	const key = item._key;
	await save();
	if (editing.value) return; // not saved: the bar says why
	// a card made in this Edit is a chart now: Explore opens that chart
	const now = items.value.find((i) => i._key === key);
	const chart = item.chart || saved_chart_of(key);
	host.navigate?.(
		explore_href({
			chart: chart || now?.chart || undefined,
			spec: spec || undefined,
			left_out,
		})
	);
}

// -- a click outside a card, in Edit, closes its panel

function on_main_click() {
	if (editing.value) deselect();
}

// and Escape, unless it is closing a menu or a picker first
// Alt+↑ or Alt+← moves the selected card one place earlier, Alt+↓ or Alt+→ one later: the
// grip's drag without a pointer.
const STEP = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1 };
// a card's grip with the focus: the arrows, with Alt or without, move that card, and the focus
// stays on its grip
function grip_key(event) {
	const grip = event
		.composedPath()
		.find((n) => n instanceof Element && n.hasAttribute("data-grip"));
	const key = grip?.closest("[data-grid-item]")?.getAttribute("data-grid-item");
	if (!key) return false;
	event.preventDefault();
	const list = items.value;
	const at = list.findIndex((i) => i._key === key);
	const to = list[at + STEP[event.key]];
	if (at < 0 || !to) {
		const title = card_title(list[at] || {}) || __("Untitled chart");
		moved_words.value =
			STEP[event.key] < 0 ? __("{0} is first", [title]) : __("{0} is last", [title]);
		return true;
	}
	d.move_item(key, to._key);
	say_place(key);
	nextTick(() =>
		root.value?.querySelector(`[data-grid-item="${CSS.escape(key)}"] [data-grip]`)?.focus()
	);
	return true;
}
function on_key(event) {
	if (STEP[event.key] && editing.value && !event.shiftKey && !event.ctrlKey && !event.metaKey)
		if (grip_key(event)) return;
	if (event.altKey && STEP[event.key] && editing.value && selected.value) {
		const list = items.value;
		const at = list.findIndex((i) => i._key === selected.value);
		const to = list[at + STEP[event.key]];
		if (at >= 0 && to) {
			event.preventDefault();
			d.move_item(selected.value, to._key);
			say_place(selected.value);
		}
		return;
	}
	if (event.key !== "Escape" || !editing.value || !selected.value) return;
	if (shadow?.querySelector("[data-dismissable-layer]")) return;
	deselect();
}

// A pointerdown in a reka layer of the shadow root reaches the document retargeted to the host;
// stop it at the shadow root so a pick inside a menu is not read as a click outside (as Explore).
let shadow = null;
function keep_layers(event) {
	const path = event.composedPath();
	if (path.some((n) => n instanceof Element && n.hasAttribute("data-dismissable-layer")))
		event.stopPropagation();
}
onMounted(() => {
	const r = root.value?.getRootNode?.();
	if (typeof ShadowRoot !== "undefined" && r instanceof ShadowRoot) {
		shadow = r;
		shadow.addEventListener("pointerdown", keep_layers);
	}
	document.addEventListener("keydown", on_key);
});
onBeforeUnmount(() => {
	shadow?.removeEventListener("pointerdown", keep_layers);
	document.removeEventListener("keydown", on_key);
	stop_resize?.();
});

watch(name, open, { immediate: true });
watch([d.values, d.timespan, d.interval, d.compare], () => d.write_url_state(), { deep: true });
// a number card's change can be against a year before: the period offers it (32 B), where a card
// shows a change at all (a Number read by a grain; one with none shows its value alone)
const has_numbers = computed(() =>
	d.items.value.some(
		(i) =>
			(i.chart_doc?.chart_type || i.from?.chart_type) === "Number" &&
			Boolean((i.chart_doc?.spec || i.from?.spec)?.time?.interval)
	)
);

// numbers in a row of numbers stand level, at each width the grid has (grid_rows.js)
const level_rows = computed(() => {
	const is_number = (i) => i.chart_doc?.chart_type === "Number";
	return {
		wide: number_rows(items.value, is_number, "wide"),
		mid: number_rows(items.value, is_number, "mid"),
	};
});
const SPAN = {
	Full: "span-full",
	Half: "span-half",
	Third: "span-third",
	Quarter: "span-quarter",
};
</script>

<template>
	<div ref="root" class="dashboard-screen h-full min-h-0 w-full" data-dashboard>
		<!-- the panel beside the grid, or under it on a narrow screen, as Explore draws its own -->
		<div class="dashboard-body flex h-full min-h-0 w-full">
			<div
				class="dashboard-main min-h-0 min-w-0 flex-1 overflow-y-auto"
				@click="on_main_click"
			>
				<ResultState
					v-if="d.load_error.value"
					kind="failed"
					:message="__('This dashboard could not load')"
					:detail="d.load_error.value"
					data-dashboard-retry
					@action="open()"
				/>
				<ResultState
					v-else-if="dash?.locked && !editing"
					kind="refused"
					:message="dash.locked"
					data-dashboard-locked
				/>
				<div v-else-if="dash" class="flex flex-col gap-4 px-4 pb-8 pt-4">
					<div class="flex flex-wrap items-center gap-2" data-filter-bar>
						<PeriodPicker
							ref="period_picker"
							v-model="d.timespan.value"
							v-model:compare="d.compare.value"
							:numbers="has_numbers"
						/>
						<IntervalPicker v-if="shows_interval" v-model="d.interval.value" />
						<FilterControl
							v-for="f in filters"
							:key="f.fieldname"
							:ref="(el) => (filter_controls[f.fieldname] = el)"
							:filter="f"
							:value="d.values.value[f.fieldname] || null"
							:editing="editing && !d.customizing.value"
							:cards="editing && !d.customizing.value ? cards_for(f) : []"
							@value="
								(v) =>
									(d.values.value = {
										...d.values.value,
										[f.fieldname]: v || '',
									})
							"
							@applies_to="(v) => set_applies_to(f, v)"
							@remove="d.remove_filter(f.fieldname)"
							@field="(dt, field) => d.set_record_field(f.fieldname, dt, field)"
							@swap="(item) => swap_filter(f.fieldname, item)"
						/>
						<template v-if="editing && !d.customizing.value">
							<BarButton
								v-if="!add_filter_reason"
								action
								variant="ghost"
								icon="lucide-plus"
								:label="__('Filter')"
								:name="__('Add a dashboard filter')"
								:root="filter_root"
								data-add-filter
								@pick="add_filter"
							/>
							<Button
								v-else
								variant="ghost"
								icon-left="lucide-plus"
								:label="__('Filter')"
								:tooltip="add_filter_reason"
								disabled
								data-add-filter
							/>
							<span v-if="add_filter_reason" class="text-sm text-ink-gray-5">{{
								add_filter_reason
							}}</span>
						</template>
						<span class="flex-1" />
						<span class="text-sm text-ink-gray-5" data-dashboard-access
							>{{ access_text }}
							<button
								v-if="
									changers?.standard &&
									changers.can_duplicate &&
									(editing ? d.customizing.value : !d.customizing.value)
								"
								type="button"
								class="ml-1 whitespace-nowrap text-ink-gray-7 underline decoration-outline-gray-3 underline-offset-2 hover:decoration-ink-gray-6"
								data-duplicate
								@click="duplicate"
							>
								{{ __("Duplicate") }}
							</button>
							<button
								v-if="!editing && dash.customize?.customized"
								type="button"
								class="ml-1 whitespace-nowrap text-ink-gray-7 underline decoration-outline-gray-3 underline-offset-2 hover:decoration-ink-gray-6"
								data-reset-customization
								@click="resetting = true"
							>
								{{ __("Reset to the app's") }}
							</button></span
						>
					</div>
					<div v-if="stale" ref="stale_box" class="scroll-my-4">
						<Alert
							theme="amber"
							:title="stale_title"
							:description="
								__(
									'Your changes are not saved. Reload shows the latest and drops your changes; Save as a copy keeps them as a new dashboard.'
								)
							"
							:primary-action="{ label: __('Save as a copy'), onClick: save_copy }"
							:secondary-action="{ label: __('Reload'), onClick: reload }"
							data-dashboard-stale
						/>
					</div>
					<p
						v-if="d.note.value"
						class="-mt-2 text-p-sm text-ink-gray-5"
						data-dashboard-note
					>
						{{ d.note.value }}
					</p>

					<!-- the product's own words, never stored as a card: gone once there is one -->
					<div
						v-if="!items.length"
						class="rounded-4 border border-dashed border-outline-gray-2"
						data-dashboard-empty
					>
						<ResultState
							kind="empty"
							icon="lucide-layout-dashboard"
							:message="__('This dashboard is empty')"
							:detail="
								editing
									? __(
											'Add a saved chart, a metric or a DocType with Add Chart.'
									  )
									: d.can_edit.value
									? d.customizing.value
										? __('Customize it to add charts.')
										: __('Edit it to add charts.')
									: ''
							"
							:actions="
								editing
									? [
											{
												key: 'add',
												label: __('Add Chart'),
												icon: 'lucide-plus',
												variant: 'solid',
											},
									  ]
									: d.can_edit.value
									? [
											{
												key: 'edit',
												label: d.customizing.value
													? __('Customize')
													: __('Edit'),
												icon: 'lucide-pencil',
											},
									  ]
									: null
							"
							@action="(k) => (k === 'add' ? open_add_chart() : start_editing())"
						/>
					</div>

					<div class="sr-only" aria-live="polite" data-move-said>{{ moved_words }}</div>
					<div class="dashboard-grid">
						<div
							v-for="item in items"
							:key="item._key"
							class="min-w-0"
							:class="[
								SPAN[item.width] || SPAN.Half,
								level_rows.wide.has(item._key) ? 'level-wide' : '',
								level_rows.mid.has(item._key) ? 'level-mid' : '',
								landing(item),
								dragging === item._key ? 'opacity-50' : '',
							]"
							:data-grid-item="item._key"
							:draggable="editing"
							@dragstart="on_drag_start(item, $event)"
							@dragover.prevent="drag_over = item._key"
							@drop.prevent="on_drop(item)"
							@dragend="dragging = drag_over = null"
						>
							<DashboardCard
								:item="item"
								:dashboard="dash.name"
								:values="d.values_for(item.chart || item._key, d.is_fresh(item))"
								:left_out="
									d.left_out_for(item.chart || item._key, d.is_fresh(item))
								"
								:filters="d.filters_for(item)"
								:timespan="d.timespan.value"
								:interval="d.interval.value"
								:compare="card_compare(d.compare.value)"
								:refresh_key="d.refresh_key.value"
								:fresh_key="d.fresh_key.value"
								:editing="editing"
								:selected="editing && selected === item._key"
								:editor="editors[item._key] || null"
								:fixed_text="d.customizing.value && Boolean(item.fixed)"
								:resettable="editing && d.is_reset_offered(item)"
								@reset="d.reset_card(item._key)"
								@select="select(item)"
								@text="(t) => (item.text = t)"
								@remove="remove(item)"
								@grip="pressed_grip = true"
								@resize="(e) => start_resize(item, e)"
								@width="(w) => set_width(item, w)"
								@drill="(at) => (drill = at)"
								@explore="
									(spec, left_out) => open_in_explore(item, spec, left_out)
								"
								@open_filter="
									(k) =>
										k === 'timespan'
											? period_picker?.open()
											: filter_controls[k]?.open_value()
								"
							/>
						</div>
					</div>
				</div>
			</div>

			<aside
				v-show="panel_open"
				ref="panel_el"
				class="dashboard-panel flex w-[19rem] shrink-0 flex-col border-l border-outline-gray-1 pt-2"
				data-builder-panel
			>
				<template v-if="editing">
					<CardEditor
						v-for="item in items.filter(
							(i) => opens_panel(i) && (editors[i._key] || i._key === selected)
						)"
						v-show="item._key === selected"
						:key="item._key"
						:item="item"
						@ready="(e) => (editors[item._key] = markRaw(e))"
						@title="(t) => set_title(item, t)"
					/>
				</template>
			</aside>
		</div>

		<AddChartMenu
			v-if="adding"
			:corner="root"
			:opener="add_chart_opener"
			:on_dashboard="chart_cards.map((c) => c.chart)"
			:hidden_charts="d.hidden_charts.value"
			@pick="add_chart"
			@close="adding = false"
		/>
		<RowsDrawer
			v-if="drill"
			:key="JSON.stringify(drill.point)"
			:spec="drill.spec"
			:run="drill.run"
			:point="drill.point"
			:columns="drill.columns"
			:title="drill.title || ''"
			:subtitle="drill.subtitle || ''"
			:drill_by="drill.drill_by || null"
			@close="drill = null"
		/>
		<DiscardDialog
			:open="discarding"
			:description="__('The dashboard goes back to how it was saved.')"
			@update:open="(v) => !v && discard_question.answer(false)"
			@discard="discard_question.answer(true)"
		/>
		<Dialog
			size="md"
			:open="Boolean(going_to_explore)"
			:title="__('Save the dashboard first?')"
			@update:open="(v) => !v && (going_to_explore = null)"
		>
			<p class="text-p-base text-ink-gray-7">
				{{
					__(
						"Explore opens the card as it is saved. Your changes stay once the dashboard is saved."
					)
				}}
			</p>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button
						variant="outline"
						:label="__('Cancel')"
						@click="going_to_explore = null"
					/>
					<Button
						variant="solid"
						:label="__('Save and open')"
						data-save-then-explore
						@click="save_then_explore"
					/>
				</div>
			</template>
		</Dialog>
		<ShipDialog
			v-if="dash"
			v-model:open="shipping"
			doctype="Dashboard"
			:name="dash.name"
			@shipped="shipped"
		/>
		<Dialog
			size="md"
			v-model:open="resetting"
			:title="__('Reset {0} to the app\'s?', [dash?.dashboard_name || dash?.name || ''])"
		>
			<p class="text-p-base text-ink-gray-7">
				{{
					__(
						"The cards added, hidden, moved or resized here, and the defaults set here, are removed for everyone. The dashboard is the app's again, and follows its updates."
					)
				}}
			</p>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button variant="outline" :label="__('Cancel')" @click="resetting = false" />
					<Button
						variant="solid"
						theme="red"
						:label="__('Reset')"
						data-confirm-reset
						@click="reset_customization"
					/>
				</div>
			</template>
		</Dialog>
		<Dialog
			size="md"
			v-model:open="deleting"
			:title="__('Delete {0}?', [dash?.dashboard_name || dash?.name || ''])"
		>
			<p class="text-p-base text-ink-gray-7">
				{{ delete_words }}
			</p>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button variant="outline" :label="__('Cancel')" @click="deleting = false" />
					<Button
						variant="solid"
						theme="red"
						:label="__('Delete')"
						@click="delete_dashboard"
					/>
				</div>
			</template>
		</Dialog>
	</div>
</template>

<style>
.dashboard-screen {
	container: dashboard-screen / inline-size;
}
.dashboard-main {
	container-type: inline-size;
}
/* a screen too narrow for the panel beside a grid of some width: the panel goes under the grid,
across the screen, and the two scroll as one page, as Explore's panel goes under its result
(critic 7 #8: beside it, every card became a 44px strip) */
@container dashboard-screen (max-width: 719.98px) {
	.dashboard-body {
		flex-direction: column;
		overflow-y: auto;
	}
	.dashboard-body > .dashboard-main {
		flex: none;
		overflow: visible;
	}
	.dashboard-body > .dashboard-panel {
		width: 100%;
		border-left-width: 0;
		border-top-width: 1px;
	}
}
.dashboard-grid {
	display: grid;
	grid-template-columns: minmax(0, 1fr);
	gap: 1rem;
	/* a number is as tall as its figure, not as the chart beside it */
	align-items: start;
}
/* where a dragged card lands: a line in the gap before or after the card under the pointer,
across it in one column, beside it in more */
.dashboard-grid > .drop-before,
.dashboard-grid > .drop-after {
	position: relative;
}
.dashboard-grid > .drop-before::after,
.dashboard-grid > .drop-after::after {
	content: "";
	position: absolute;
	left: 0;
	right: 0;
	height: 3px;
	border-radius: 9999px;
	background: var(--ink-gray-7);
	pointer-events: none;
}
.dashboard-grid > .drop-before::after {
	top: calc(-0.5rem - 1.5px);
}
.dashboard-grid > .drop-after::after {
	bottom: calc(-0.5rem - 1.5px);
}
@container (min-width: 640px) {
	.dashboard-grid {
		grid-template-columns: repeat(12, minmax(0, 1fr));
	}
	.dashboard-grid > .drop-before::after,
	.dashboard-grid > .drop-after::after {
		top: 0;
		bottom: 0;
		left: auto;
		right: auto;
		width: 3px;
		height: auto;
	}
	.dashboard-grid > .drop-before::after {
		left: calc(-0.5rem - 1.5px);
	}
	.dashboard-grid > .drop-after::after {
		right: calc(-0.5rem - 1.5px);
	}
	.dashboard-grid > .span-full {
		grid-column: span 12 / span 12;
	}
	.dashboard-grid > .span-half,
	.dashboard-grid > .span-third,
	.dashboard-grid > .span-quarter {
		grid-column: span 6 / span 6;
	}
}
@container (min-width: 640px) and (max-width: 959.98px) {
	.dashboard-grid > .level-mid {
		align-self: stretch;
	}
	/* a subtitle wraps to two lines at most: each takes two, so the row's figures line up */
	.dashboard-grid > .level-mid [data-number-subtitle] {
		min-height: 2lh;
	}
}
@container (min-width: 960px) {
	.dashboard-grid > .level-wide {
		align-self: stretch;
	}
	.dashboard-grid > .level-wide [data-number-subtitle] {
		min-height: 2lh;
	}
	.dashboard-grid > .span-third {
		grid-column: span 4 / span 4;
	}
	.dashboard-grid > .span-quarter {
		grid-column: span 3 / span 3;
	}
}
</style>
