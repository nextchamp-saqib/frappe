// A dashboard's state apart from how the screen draws it: loading it, the reader's filter values
// and date in the address, and Edit's draft (items, filters, the cards changed in the panel) with
// Discard and Save. Moved from the old Desk-tree dashboard island, on frappe-ui's `call`.
import { computed, ref, shallowRef } from "vue";
import { call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { filters_after_removal } from "./card_filters.js";

// "Any time" reads every date, past a chart's own timespan; no pick keeps each chart's own
export const ANY_TIME = "any";

// the presets of the date filter, as the reader reads them and the address keeps them
export const DATE_PRESETS = [
	"Today",
	"This Week",
	"This Month",
	"This Quarter",
	"This Year",
	"Last Month",
	"Last Quarter",
	"Last Year",
];

/** A preset as the time range of spec v1: "This Year" is the current calendar year, "Last Month" the
 * calendar month before this one. `any` stays `any`; no pick is none. */
export function time_range_of(preset) {
	if (!preset || preset === ANY_TIME) return preset || null;
	if (preset === "Today") return { calendar: "current", unit: "day" };
	const [which, unit] = preset.toLowerCase().split(" ");
	return { calendar: which === "this" ? "current" : "previous", unit };
}

/** A spec with what a run added to it (a dashboard's filter values and time range), as a spec of its
 * own: what the rows behind a point and Open in Explore read. A filter the run skipped for some
 * metric is left out, as the run left it out. */
export function spec_as_run(spec, { filters = [], time_range = null } = {}, skipped = []) {
	const out = JSON.parse(JSON.stringify(spec));
	const left_out = new Set(skipped.map((s) => JSON.stringify(s.filter)));
	const kept = filters.filter((f) => !left_out.has(JSON.stringify(f)));
	if (kept.length) out.filters = [...(out.filters || []), ...kept];
	if (
		time_range === ANY_TIME ||
		(time_range && left_out.has(JSON.stringify(["(date)", "range"])))
	) {
		if (time_range === ANY_TIME && out.time) delete out.time.range;
	} else if (time_range) out.time = { ...(out.time || {}), range: time_range };
	if (out.time && !Object.keys(out.time).length) delete out.time;
	return out;
}

export const WIDTHS = ["Quarter", "Third", "Half", "Full"];
export const WIDTH_SHARE = { Quarter: 0.25, Third: 1 / 3, Half: 0.5, Full: 1 };

// a filter as a dashboard keeps it; anything else is the editor's own state
const FILTER_KEYS = [
	"label",
	"fieldname",
	"fieldtype",
	"options",
	"default",
	"note",
	"applies_to",
];
export function clean_filter(f) {
	return Object.fromEntries(
		FILTER_KEYS.filter((k) => f[k] !== undefined && f[k] !== null && f[k] !== "").map((k) => [
			k,
			f[k],
		])
	);
}

/** A card's title: what was typed on it, else its chart's title (a chart's name is made for it). */
export function card_title(item) {
	return item.title ?? item.chart_doc?.title ?? item.chart ?? "";
}

/** A server error as one line of text: frappe-ui's error carries the server's messages. */
export function error_text(e) {
	const text = (e?.messages?.length ? e.messages.join(" ") : e?.message) || String(e || "");
	return text.replace(/<[^>]*>/g, "");
}

export function is_permission_error(e) {
	return e?.exc_type === "PermissionError" || /not permitted|permission/i.test(error_text(e));
}

// a new dashboard opens in Edit: the New Dashboard dialog leaves this key in the session
const OPEN_IN_EDIT = "frappe.analytics.dashboard.new_chart";

let next_key = 0;
const keyed = (item) => ({ ...item, _key: item._key || item.name || `new-${++next_key}` });

export function use_dashboard(name) {
	const dash = shallowRef(null);
	const load_error = ref(null);
	const values = ref({});
	const timespan = ref(null);
	const refresh_key = ref(0);

	const editing = ref(false);
	const draft = ref(null);
	// what an edit took with it, said under the filters until the next edit ends
	const note = ref(null);
	const saving = ref(false);

	async function load() {
		try {
			const answer = await call("frappe.analytics.api.get_dashboard", { name: name() });
			answer.items = answer.items.map(keyed);
			dash.value = answer;
			load_error.value = null;
		} catch (e) {
			load_error.value = error_text(e);
			return;
		}
		read_url_state();
		if (dash.value.can_write && take_open_in_edit()) start_editing();
	}

	function take_open_in_edit() {
		try {
			const pending = JSON.parse(sessionStorage.getItem(OPEN_IN_EDIT) || "null");
			if (pending?.dashboard !== name()) return false;
			sessionStorage.removeItem(OPEN_IN_EDIT);
			return true;
		} catch {
			return false;
		}
	}

	// -- the reader's filters, in the address so a copied link shows the same

	function read_url_state() {
		const params = new URLSearchParams(window.location.search);
		const out = {};
		for (const f of dash.value.filters) {
			const v = params.has(f.fieldname) ? params.get(f.fieldname) : f.default;
			if (v) out[f.fieldname] = v;
		}
		values.value = out;
		const t = params.get("timespan");
		timespan.value = t === ANY_TIME || DATE_PRESETS.includes(t) ? t : null;
	}

	function write_url_state() {
		if (!dash.value) return;
		const params = new URLSearchParams();
		if (timespan.value) params.set("timespan", timespan.value);
		for (const f of filters.value) {
			const v = values.value[f.fieldname];
			if (v) params.set(f.fieldname, v);
			// a default the reader cleared
			else if (f.default) params.set(f.fieldname, "");
		}
		const query = params.toString();
		const url = window.location.pathname + (query ? `?${query}` : "");
		if (url !== window.location.pathname + window.location.search)
			window.history.replaceState(window.history.state, "", url);
	}

	// -- what is on screen: the draft while editing

	const items = computed(() => (editing.value ? draft.value.items : dash.value?.items) || []);
	const filters = computed(
		() => (editing.value ? draft.value.filters : dash.value?.filters) || []
	);
	// values of filters the dashboard still has
	const active_values = computed(() => {
		const known = new Set(filters.value.map((f) => f.fieldname));
		return Object.fromEntries(Object.entries(values.value).filter(([k]) => known.has(k)));
	});
	/** The filter values a card takes: a filter whose `applies_to` leaves the chart out is not
	 * sent. The server applies the saved dashboard's rule too; this is the draft's. */
	function values_for(chart) {
		const out = {};
		for (const f of filters.value) {
			const v = active_values.value[f.fieldname];
			if (!v) continue;
			// a card not saved yet has no chart to name: a filter reaches it until Save
			if (chart && Array.isArray(f.applies_to) && !f.applies_to.includes(chart)) continue;
			out[f.fieldname] = v;
		}
		return out;
	}

	/** The labels of the filters with a value that `chart` does not take (its `applies_to`). */
	function left_out_for(chart) {
		if (!chart) return [];
		return filters.value
			.filter(
				(f) =>
					active_values.value[f.fieldname] &&
					Array.isArray(f.applies_to) &&
					!f.applies_to.includes(chart)
			)
			.map((f) => f.label || f.fieldname);
	}

	// -- Edit

	function start_editing() {
		draft.value = {
			items: dash.value.items.map((i) => ({ ...i })),
			filters: dash.value.filters.map((f) => ({ ...f })),
		};
		editing.value = true;
		note.value = null;
	}

	function discard() {
		editing.value = false;
		draft.value = null;
		note.value = null;
	}

	function add_item(item, at = null) {
		const added = keyed({ item_type: "Chart", width: "Half", ...item });
		if (at === null) draft.value.items.push(added);
		else draft.value.items.splice(at, 0, added);
		return added;
	}

	function remove_item(key) {
		const item = draft.value.items.find((i) => i._key === key);
		draft.value.items = draft.value.items.filter((i) => i._key !== key);
		const { filters: kept, gone } = filters_after_removal(
			draft.value.filters,
			draft.value.items,
			item?.chart
		);
		draft.value.filters = kept;
		if (gone.length === 1) note.value = __("Removed with it: the {0} filter.", [gone[0]]);
		else if (gone.length)
			note.value = __("Removed with it: the filters {0}.", [gone.join(", ")]);
		else note.value = null;
	}

	function move_item(from_key, to_key) {
		const list = draft.value.items;
		const from = list.findIndex((i) => i._key === from_key);
		const to = list.findIndex((i) => i._key === to_key);
		if (from < 0 || to < 0 || from === to) return;
		const [item] = list.splice(from, 1);
		list.splice(to, 0, item);
	}

	function add_filter(field) {
		draft.value.filters.push(
			clean_filter({
				label: field.label,
				fieldname: field.fieldname,
				fieldtype: field.fieldtype,
				options: ["Link", "Select"].includes(field.fieldtype) ? field.options : undefined,
			})
		);
	}

	function remove_filter(fieldname) {
		draft.value.filters = draft.value.filters.filter((f) => f.fieldname !== fieldname);
	}

	/**
	 * Saves the draft. `save_cards()` saves the cards changed in the panel first and returns
	 * `{renamed: {old: new}, added: {key: [chart, ...]}}`: a card's new chart name, and a card
	 * whose numbers became several charts. Then the dashboard's items and filters follow them.
	 */
	async function save(save_cards) {
		saving.value = true;
		try {
			const { renamed = {}, added = {} } = (await save_cards()) || {};
			const items = [];
			for (const i of draft.value.items) {
				const charts = added[i._key] || [renamed[i.chart] || i.chart];
				let first = true;
				for (const chart of charts) {
					if (i.item_type === "Chart" && !chart) continue;
					// only the first of a card's charts takes its row: the others are new rows
					items.push({
						...i,
						name: first ? i.name : undefined,
						chart: i.item_type === "Chart" ? chart : null,
					});
					first = false;
				}
			}
			const doc = await call("frappe.client.get", { doctype: "Dashboard", name: name() });
			const kept = new Set(doc.items.map((i) => i.name));
			doc.items = items.map((i, idx) => ({
				// a row that was there keeps its name
				...(i.name && kept.has(i.name) ? { name: i.name } : {}),
				doctype: "Dashboard Item",
				item_type: i.item_type,
				chart: i.item_type === "Chart" ? i.chart : null,
				text: i.item_type === "Text" ? i.text || "" : null,
				width: i.width || "Half",
				idx: idx + 1,
			}));
			const charts = new Set(items.map((i) => i.chart).filter(Boolean));
			// a new card joins every filter; a card that became several charts keeps its filters
			const new_charts = [];
			const parts_of = {};
			for (const i of draft.value.items) {
				if (!added[i._key]) continue;
				if (i.chart) parts_of[i.chart] = added[i._key];
				else new_charts.push(...added[i._key]);
			}
			doc.filters_json = JSON.stringify(
				draft.value.filters.map((f) => {
					const out = clean_filter(f);
					// its box in Applies to unticks a new card
					if (Array.isArray(out.applies_to))
						out.applies_to = [
							...new Set([
								...out.applies_to.flatMap((c) => parts_of[c] || [renamed[c] || c]),
								...new_charts,
							]),
						].filter((c) => charts.has(c));
					return out;
				}),
				null,
				1
			);
			await call("frappe.client.save", { doc });
			editing.value = false;
			draft.value = null;
			note.value = null;
			await load();
			refresh_key.value++;
		} finally {
			saving.value = false;
		}
	}

	/** Whether the dashboard holds Desk's own charts or number cards, which Desk's own view draws.
	 * Asked only of a dashboard with no items: one with nothing at all is this page's. */
	async function has_desk_widgets() {
		try {
			const doc = await call("frappe.client.get", { doctype: "Dashboard", name: name() });
			return Boolean(doc.charts?.length || doc.cards?.length);
		} catch {
			return false;
		}
	}

	async function delete_dashboard() {
		await call("frappe.client.delete", { doctype: "Dashboard", name: name() });
	}

	return {
		dash,
		load_error,
		left_out_for,
		values,
		timespan,
		refresh_key,
		editing,
		draft,
		note,
		saving,
		items,
		filters,
		active_values,
		values_for,
		load,
		write_url_state,
		start_editing,
		discard,
		add_item,
		remove_item,
		move_item,
		add_filter,
		remove_filter,
		save,
		has_desk_widgets,
		delete_dashboard,
	};
}
