// A dashboard's state apart from how the screen draws it: loading it, the reader's filter values
// and date in the address, and Edit's draft (items, filters, the cards changed in the panel) with
// Discard and Save. Moved from the old Desk-tree dashboard island, on frappe-ui's `call`.
import { computed, ref, shallowRef } from "vue";
import { call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";
import { save_as_read } from "../charts.js";
import { error_text as plain_error_text } from "../errors.js";

import { clean_filter, filters_after_removal } from "./card_filters.js";
import {
	address_values,
	applies_after_save,
	filter_reaches,
	is_own_address,
	same_value,
	set_address_values,
} from "./filter_pick.js";
import {
	address_compare,
	address_interval,
	address_period,
	key_of_range,
	opening_compare,
	opening_interval,
	opening_period,
	stored_compare,
	stored_interval,
	stored_range,
} from "./periods.js";
import { is_record } from "./record_filters.js";

export { spec_as_run } from "./card_filters.js";

export const WIDTHS = ["Quarter", "Third", "Half", "Full"];
export const WIDTH_SHARE = { Quarter: 0.25, Third: 1 / 3, Half: 0.5, Full: 1 };

/** A card's title: what was typed on it, else its chart's title (a chart's name is made for it). */
export function card_title(item) {
	return item.title ?? item.chart_doc?.title ?? item.chart ?? "";
}

export { is_permission_error } from "../errors.js";

/** A server error as one line of text, in the person's words (errors.js). */
export const error_text = (e) => plain_error_text(e, __);

// a new dashboard opens in Edit: the New Dashboard dialog leaves this key in the session
const OPEN_IN_EDIT = "frappe.analytics.dashboard.new_chart";

let next_key = 0;
const keyed = (item) => ({ ...item, _key: item._key || item.name || `new-${++next_key}` });

/** The key a filter on a record of `doctype` holds its value by, in the address and the request. */
export const record_fieldname = (doctype) => String(doctype).toLowerCase().replace(/ /g, "_");

export function use_dashboard(name) {
	const dash = shallowRef(null);
	const load_error = ref(null);
	const values = ref({});
	const timespan = ref(null);
	// "Show by": the interval every card over time reads in; null is each card's own
	const interval = ref(null);
	// what every number card's change is against while it is set: "year", the same days a year
	// before (32 B); "previous" only over a saved "year", for a visit; null is each card's own
	const compare = ref(null);
	const refresh_key = ref(0);

	const editing = ref(false);
	const draft = ref(null);
	// what an edit took with it, said under the filters until the next edit ends
	const note = ref(null);
	const saving = ref(false);

	async function load() {
		try {
			const answer = await call("frappe.analytics.page.insights.api.get_dashboard", {
				name: name(),
			});
			answer.items = answer.items.map(keyed);
			dash.value = answer;
			load_error.value = null;
		} catch (e) {
			load_error.value = error_text(e);
			return;
		}
		read_url_state();
		if (can_edit.value && take_open_in_edit()) start_editing();
	}

	// Edit is offered on what this page draws: a dashboard it refuses, or one Desk's own view draws,
	// is no place to edit; one Save there would have Insights draw Desk's dashboard (critic 7 #4)
	const can_edit = computed(() =>
		Boolean(
			(dash.value?.can_write || customizing.value) &&
				!dash.value.locked &&
				!dash.value.desk_view
		)
	);
	// a dashboard an app ships: Edit is Customize, and Save keeps the site's layer over the app's
	// (`save_customization`); what it cannot hold (a card's chart, the filters) is not offered
	const customizing = computed(() => Boolean(dash.value?.customize));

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
		values.value = address_values(params, dash.value.filters);
		timespan.value = opening_period(
			params.get("timespan"),
			key_of_range(dash.value.time_range)
		);
		interval.value = opening_interval(params.get("interval"), dash.value.time_interval);
		compare.value = opening_compare(params.get("compare"), dash.value.compare);
	}

	function write_url_state() {
		if (!dash.value || !is_own_address(window.location.pathname, name())) return;
		const params = new URLSearchParams();
		const period = address_period(timespan.value, key_of_range(dash.value.time_range));
		if (period !== null) params.set("timespan", period);
		const by = address_interval(interval.value, dash.value.time_interval);
		if (by !== null) params.set("interval", by);
		const against = address_compare(compare.value, dash.value.compare);
		if (against !== null) params.set("compare", against);
		set_address_values(params, filters.value, values.value);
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
	 * sent. The server applies the saved dashboard's rule too, and in Edit the draft's, with its
	 * map of the field a filter on a record reaches each DocType by. */
	function values_for(chart, fresh = false) {
		const out = {};
		for (const f of filters.value) {
			const v = active_values.value[f.fieldname];
			if (!v) continue;
			// a card not saved yet is named by its key (`fresh`)
			if (chart && !filter_reaches(f, chart, fresh)) continue;
			out[f.fieldname] = v;
		}
		return out;
	}

	/** Whether a card was added in this Edit (a new chart or a saved one): a filter reaches it
	 * unless it was unticked, and Save adds it to the filter's `applies_to`, as Where it applies
	 * says. A card the dashboard holds has its row's name. */
	const is_fresh = (item) => !item.name;
	/** The draft's filters as the server reads them for `item`: a saved chart added in this Edit is
	 * named in the `applies_to` of each filter that reaches it, as Save will name it. */
	function filters_for(item) {
		if (!editing.value || !item.chart || !is_fresh(item)) return filters.value;
		return filters.value.map((f) =>
			Array.isArray(f.applies_to) &&
			!f.applies_to.includes(item.chart) &&
			filter_reaches(f, item.chart, true)
				? { ...f, applies_to: [...f.applies_to, item.chart] }
				: f
		);
	}

	/** The fieldnames of the filters with a value that `chart` does not take (its `applies_to`). */
	function left_out_for(chart, fresh = false) {
		if (!chart) return [];
		return filters.value
			.filter((f) => active_values.value[f.fieldname] && !filter_reaches(f, chart, fresh))
			.map((f) => f.fieldname);
	}

	// -- Edit

	function start_editing() {
		draft.value = {
			items: dash.value.items.map((i) => ({ ...i })),
			filters: dash.value.filters.map((f) => ({ ...f })),
		};
		period_at_edit.value = timespan.value;
		interval_at_edit.value = interval.value;
		compare_at_edit.value = compare.value;
		values_at_edit.value = { ...values.value };
		editing.value = true;
		note.value = null;
	}

	function discard() {
		editing.value = false;
		draft.value = null;
		note.value = null;
		timespan.value = period_at_edit.value;
		interval.value = interval_at_edit.value;
		compare.value = compare_at_edit.value;
		values.value = values_at_edit.value;
	}

	/** Whether the period on the bar changed in this Edit: Save keeps it as the dashboard's. One
	 * a link brought in is the reader's for that visit, not a change. */
	const period_at_edit = ref(null);
	const period_changed = computed(
		() => editing.value && address_period(timespan.value, period_at_edit.value) !== null
	);
	/** And "Show by": Save keeps it as the dashboard's `time_interval`. */
	const interval_at_edit = ref(null);
	const interval_changed = computed(
		() => editing.value && address_interval(interval.value, interval_at_edit.value) !== null
	);
	/** And what the number cards compare with: Save keeps it in the dashboard's filters. */
	const compare_at_edit = ref(null);
	const compare_changed = computed(
		() => editing.value && address_compare(compare.value, compare_at_edit.value) !== null
	);
	/** And a filter's value: Save keeps it as the filter's default, the value it opens on. */
	const values_at_edit = ref({});
	const changed_values = computed(() => {
		if (!editing.value) return {};
		const out = {};
		for (const f of draft.value.filters) {
			const now = values.value[f.fieldname] || "";
			if (!same_value(now, values_at_edit.value[f.fieldname])) out[f.fieldname] = now;
		}
		return out;
	});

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

	/** A filter on a record of `doctype` (Customer): each card takes it by the field its DocType
	 * links a Customer by; `fields` holds the picks the server cannot make alone. */
	function add_record_filter(doctype, fields = {}) {
		draft.value.filters.push(
			clean_filter({
				label: doctype,
				fieldname: record_fieldname(doctype),
				fieldtype: "Link",
				options: doctype,
				match: "record",
				fields: Object.keys(fields).length ? fields : undefined,
			})
		);
	}

	/** A filter's field for one DocType, the person's pick; null takes the server's rule again. */
	function set_record_field(fieldname, doctype, field) {
		const f = draft.value.filters.find((x) => x.fieldname === fieldname);
		if (!f) return;
		const fields = { ...(f.fields || {}) };
		if (field === null) delete fields[doctype];
		else fields[doctype] = field;
		if (Object.keys(fields).length) f.fields = fields;
		else delete f.fields;
	}

	function remove_filter(fieldname) {
		draft.value.filters = draft.value.filters.filter((f) => f.fieldname !== fieldname);
	}

	/**
	 * Saves the draft. `save_cards()` saves the cards changed in the panel first and returns
	 * `{renamed: {old: new}, added: {key: [chart, ...]}}`: a card's new chart name, and a card
	 * whose numbers became several charts. Then the dashboard's items and filters follow them.
	 * `as_read`, `{name, modified}` as the cards read them, are the saved charts `save_cards` writes.
	 */
	async function save(save_cards, as_read = []) {
		saving.value = true;
		try {
			// refused before any chart is written, which a refused dashboard would leave off it; a
			// customization's own layer is checked by the server
			await refuse_if_changed(
				as_read.filter((c) => c?.modified),
				!customizing.value
			);
			const doc = doc_of((await save_cards()) || {}, {
				compare: compare_changed.value
					? stored_compare(compare.value)
					: dash.value.compare,
			});
			// the period on the bar is the dashboard's own from now on (std 8: the person set it)
			if (period_changed.value) doc.time_range = stored_range(timespan.value);
			if (interval_changed.value) doc.time_interval = stored_interval(interval.value);
			if (customizing.value)
				await call("frappe.analytics.page.insights.api.save_customization", {
					dashboard: name(),
					values: doc,
					modified: dash.value.customize.modified,
				});
			else await save_as_read("Dashboard", name(), doc, dash.value.modified);
			editing.value = false;
			draft.value = null;
			note.value = null;
			await load();
			refresh_key.value++;
		} finally {
			saving.value = false;
		}
	}

	/** The person's changes, kept as a new dashboard when the one they opened changed under them:
	 * its cards changed in the panel become new charts (`save_cards` writes them so), the others are
	 * the same charts. Returns the new dashboard's name. */
	async function save_as_copy(save_cards) {
		saving.value = true;
		try {
			const doc = doc_of((await save_cards()) || {}, {
				copy: true,
				compare: stored_compare(compare.value),
			});
			doc.time_range = stored_range(timespan.value);
			doc.time_interval = stored_interval(interval.value);
			const title = dash.value.dashboard_name || dash.value.name;
			let wanted = __("{0} (copy)", [title]);
			for (let n = 2; await exists(wanted); n++) wanted = __("{0} (copy {1})", [title, n]);
			const made = await call("frappe.client.insert", {
				doc: { doctype: "Dashboard", dashboard_name: wanted, ...doc },
			});
			editing.value = false;
			draft.value = null;
			note.value = null;
			return made.name;
		} finally {
			saving.value = false;
		}
	}
	const exists = (dashboard) =>
		call("frappe.client.get_count", {
			doctype: "Dashboard",
			filters: { name: dashboard },
		}).then((n) => n > 0);

	// the dashboard as Save writes it, from the draft and the charts its cards became; a copy's rows
	// are all new
	function doc_of({ renamed = {}, added = {} }, { copy = false, compare = null } = {}) {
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
		const doc = {};
		const kept = new Set(copy ? [] : dash.value.items.map((i) => i.name));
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
		// a card added in this Edit, new or saved, joins every filter it was not unticked in; a
		// card that became several charts keeps its filters
		const fresh = [];
		const parts_of = {};
		for (const i of draft.value.items) {
			if (i.item_type !== "Chart") continue;
			if (is_fresh(i)) fresh.push(i.chart || i._key);
			if (!added[i._key]) continue;
			if (i.chart) parts_of[i.chart] = added[i._key];
			parts_of[i._key] = added[i._key];
		}
		const defaults = changed_values.value;
		// spec.parse_dashboard_filters: the server stores it with the lowest version that reads it
		doc.filters_json = JSON.stringify(
			{
				// a comparison every card follows is a key of the version that reads it
				version: compare ? 2 : 1,
				...(compare ? { compare } : {}),
				filters: draft.value.filters.map((f) => {
					const out = clean_filter(f);
					if (f.fieldname in defaults) {
						if (defaults[f.fieldname]) out.default = defaults[f.fieldname];
						else delete out.default;
					}
					if (Array.isArray(out.applies_to))
						out.applies_to = applies_after_save(
							{ ...out, _seen: f._seen },
							{ fresh, parts_of, renamed, charts }
						);
					return out;
				}),
			},
			null,
			1
		);
		return doc;
	}

	async function refuse_if_changed(charts, board_too = true) {
		// the lists' call, which names who changed it as the lists do (`modified_by_name`)
		const [board, stored] = await Promise.all([
			board_too ? last_changed_board() : dash.value,
			charts.length
				? call("frappe.analytics.page.insights.api.get_list", {
						doctype: "Chart",
						filters: [["name", "in", charts.map((c) => c.name)]],
						fields: ["name", "chart_name", "modified", "modified_by"],
						limit_page_length: 0,
				  })
				: [],
		]);
		const now = Object.fromEntries(stored.map((c) => [c.name, c]));
		const chart = charts.find((c) => now[c.name] && now[c.name].modified !== c.modified);
		const changed =
			board?.modified !== dash.value.modified
				? { by: board?.modified_by, by_name: board?.modified_by_name, at: board?.modified }
				: chart
				? {
						by: now[chart.name].modified_by,
						by_name: now[chart.name].modified_by_name,
						at: now[chart.name].modified,
						chart: now[chart.name].chart_name || chart.name,
				  }
				: null;
		if (changed)
			throw Object.assign(
				new Error(__("This dashboard has been modified after you opened it")),
				{ exc_type: "TimestampMismatchError", changed }
			);
	}

	/** Who changed the dashboard last, and when, for a Save the server refused: a customization's
	 * layer, read again, when Customize saves it. */
	async function last_change() {
		if (customizing.value) {
			const now = await call("frappe.analytics.page.insights.api.get_dashboard", {
				name: name(),
			}).catch(() => null);
			const layer = now?.customize;
			return layer?.modified
				? { by: layer.modified_by, by_name: layer.modified_by_name, at: layer.modified }
				: null;
		}
		const board = await last_changed_board().catch(() => null);
		return board
			? { by: board.modified_by, by_name: board.modified_by_name, at: board.modified }
			: null;
	}
	async function last_changed_board() {
		const rows = await call("frappe.analytics.page.insights.api.get_list", {
			doctype: "Dashboard",
			filters: [["name", "=", name()]],
			fields: ["name", "modified", "modified_by"],
			limit_page_length: 1,
		});
		return rows?.[0] || null;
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

	// -- a shipped dashboard's layer

	/** The app's cards not on the draft: a hidden one is brought back with Add Chart. */
	const hidden_charts = computed(() => {
		if (!customizing.value || !editing.value) return [];
		const on = new Set(draft.value.items.map((i) => i.chart).filter(Boolean));
		return dash.value.customize.shipped
			.filter((c) => c.item_type === "Chart" && !on.has(c.chart))
			.map((c) => c.chart);
	});

	/** Where the app puts its card `chart` in the draft: after the nearest of the app's cards before
	 * it that is on the draft, else first. */
	function app_place(chart) {
		const shipped = dash.value.customize.shipped;
		const at = shipped.findIndex((c) => c.chart === chart);
		for (let i = at - 1; i >= 0; i--) {
			const before = draft.value.items.findIndex((x) =>
				shipped[i].item_type === "Chart"
					? x.chart === shipped[i].chart
					: x.item_type === "Text" && x.text === shipped[i].text
			);
			if (before >= 0) return before + 1;
		}
		return 0;
	}

	/** A hidden card of the app's back, at its place and width: Save keeps no row for it. */
	function restore_card(chart, item = {}) {
		const app = dash.value.customize.shipped.find((c) => c.chart === chart);
		return add_item({ ...item, chart, width: app?.width || "Half" }, app_place(chart));
	}

	/** Whether a card of the app's is not as the app has it: moved or resized by the site. */
	function is_reset_offered(item) {
		if (!customizing.value || item.added || !item.chart) return false;
		const app = dash.value.customize.shipped.find((c) => c.chart === item.chart);
		return Boolean(app && (item.customized || (item.width || "Half") !== app.width));
	}

	/** Reset this card: back at the app's place and width; Save deletes its row. */
	function reset_card(key) {
		const list = draft.value.items;
		const at = list.findIndex((i) => i._key === key);
		if (at < 0) return;
		const [item] = list.splice(at, 1);
		const app = dash.value.customize.shipped.find((c) => c.chart === item.chart);
		list.splice(app_place(item.chart), 0, {
			...item,
			width: app?.width || "Half",
			customized: false,
		});
	}

	/** Reset to the app's: the site's layer is deleted. */
	async function reset_customization() {
		await call("frappe.analytics.page.insights.api.reset_customization", {
			dashboard: name(),
		});
		await load();
		refresh_key.value++;
	}

	async function delete_dashboard() {
		await call("frappe.client.delete", { doctype: "Dashboard", name: name() });
	}

	return {
		dash,
		load_error,
		left_out_for,
		is_fresh,
		filters_for,
		values,
		timespan,
		interval,
		compare,
		compare_changed,
		refresh_key,
		editing,
		can_edit,
		customizing,
		hidden_charts,
		restore_card,
		is_reset_offered,
		reset_card,
		reset_customization,
		period_changed,
		interval_changed,
		changed_values,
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
		add_record_filter,
		set_record_field,
		remove_filter,
		save,
		save_as_copy,
		last_change,
		has_desk_widgets,
		delete_dashboard,
	};
}
