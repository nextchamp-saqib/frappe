/**
 * frappe.ui.mount_island: the desk loader, the one call desk makes to put an
 * app's island on a page.
 *
 *     const island = frappe.ui.mount_island("insights.dashboard", el, {
 *         dashboard: "sales",
 *         onTitle: (title) => frappe.utils.set_title(title || __("Dashboard")),
 *     });
 *     island.update({ filters });
 *     island.unmount();
 *
 * The host loop in `@framework/ui/island/host` defines the props object, the
 * handle and `ready`. This file is desk's half. It resolves a name against
 * boot, assembles the desk context, and publishes the `frappe.ui` API.
 *
 * Resolution runs from the name to the registry in boot, then to assets.json,
 * then to the module URL the host loop imports. An island is a self-contained
 * ES module, so this file is part of desk's normal esbuild bundle, and the page
 * needs nothing loaded ahead of the island.
 *
 * The caller passes the island's props. Desk adds `host` and `styles`. What the
 * island does with them is the app's own build. See
 * ui/island/decisions/0001-an-app-bundles-its-own-island.md.
 */

import {
	mountIsland,
	preloadIsland,
	reloadChangedIslands,
	unmountIsland,
} from "@framework/ui/island/host";

const ISLAND_JS_SUFFIX = ".island.js";
const ISLAND_CSS_SUFFIX = ".island.css";

/**
 * @param {string} name        Island name, as the app's build registered it.
 * @param {HTMLElement|JQuery} el
 * @param {Object} [props]     Vue's props object: data and `on*` listeners.
 * @returns {{ update: (props: Object) => void, unmount: () => void, ready: Promise }}
 */
function mount_island(name, el, props = {}) {
	return mountIsland(name, el, {
		resolve: resolve_island,
		host: build_desk_context(el),
		props,
	});
}

/** Starts downloading an island this site has, so a mount soon after finds it loaded. */
export function preload_island(name) {
	if (
		frappe.boot?.ui_islands?.includes(name) &&
		frappe.boot.assets_json?.[name + ISLAND_JS_SUFFIX]
	) {
		preloadIsland(resolve_island(name));
	}
}

function resolve_island(name) {
	const assets_json = frappe.boot?.assets_json || {};
	// assets.json is bench-wide. The registry is the part of it this site has.
	const js = frappe.boot?.ui_islands?.includes(name) && assets_json[name + ISLAND_JS_SUFFIX];
	if (!js) {
		throw new Error(
			__('Island "{0}" is not on this site. Build the app that ships it.', [name])
		);
	}

	return { js, css: assets_json[name + ISLAND_CSS_SUFFIX] || null };
}

/**
 * The ambient context every island receives. The caller never assembles it, so an
 * island honors desk's language and timezone with no per-island wiring. The mount
 * contract adds `theme`, where it can be a tracked read.
 *
 * Everything here is data or a desk call. Nothing in it is a Vue value, because
 * desk's bundle and the island run on separate copies of Vue.
 */
function build_desk_context(el) {
	const boot = frappe.boot || {};
	const context = {
		locale: boot.lang || "en",
		timezone: boot.time_zone?.user || boot.time_zone?.system || null,
		user: frappe.session?.user || boot.user?.name || null,
		base_url: frappe.urllib ? frappe.urllib.get_base_url() : window.location.origin,

		// Desk routing, which an island cannot do for itself. The browser
		// retargets a click inside a shadow root to the island's host element.
		// Desk's anchor delegation then never matches, and a plain link reloads
		// the page.
		// The route's query is the next page's to read: a list takes its filters from it, through
		// the route options the router copies from the address. A page island reads its query
		// from the address and leaves none behind (pageview.js).
		// `replace` takes the place of the address on screen, so Back skips it (decisions/0019).
		navigate: (route, { replace = false } = {}) => {
			// an island sets no route options: set_route would write any left over into this
			// route's address
			frappe.route_options = null;
			if (replace) frappe.route_flags.replace_route = true;
			return frappe.set_route(route);
		},
		// While an island holds unsaved work, desk asks it before it routes anywhere else, and the
		// browser asks on a reload or a close (decisions/0020). A hidden page keeps its island and
		// the work in it, so desk asks it only while it is on screen.
		before_leave: (ask) => frappe.router.hold_leave(ask, () => $(el).is(":visible")),

		// A value as desk prints a field of its type, as text. `doc` is what a fieldtype's
		// `options` read, such as the field a Currency names for its currency.
		format: (value, df, doc) =>
			readable_sign(
				frappe.utils.html2text(frappe.format(value, df, { inline: true }, doc)),
				df,
				doc
			),
		format_axis_number: (value, df, doc) =>
			readable_sign(format_axis_number(value, df, doc), df, doc),
		currency: boot.sysdefaults?.currency || null,
		// how desk groups and rounds a number, and each currency's own way when the site takes it
		// from the currency. See decisions/0021-the-host-gives-its-number-formats.md.
		number_formats: number_formats(boot),
		// Desk's alert: an island has no toaster of its own, since the mount renders no
		// FrappeUIProvider. See decisions/0017-the-host-shows-an-islands-messages.md.
		notify: (message, indicator = "blue") => frappe.show_alert({ message, indicator }),
		// a user's name as Desk shows it, from the users boot knows. See
		// decisions/0018-the-host-names-a-user.md.
		full_name: (user) => frappe.user.full_name(user),
		developer_mode: Boolean(boot.developer_mode),
		first_day_of_the_week: frappe.sys_defaults?.first_day_of_the_week || null,
		date_format: boot.sysdefaults?.date_format || "dd-mm-yyyy",
	};

	return context;
}

/** `{ number_format, currencies: { code: number_format } }`, as `get_number_format` reads them.
 * `currencies` is empty unless System Settings takes the format from the currency. */
function number_formats(boot) {
	const currencies = {};
	if (frappe.defaults.is_enabled("use_number_format_from_currency")) {
		for (const doc of Object.values(locals[":Currency"] || {})) {
			if (doc.number_format) currencies[doc.name] = doc.number_format;
		}
	}
	return { number_format: boot.sysdefaults?.number_format || "#,###.##", currencies };
}

/** An amount whose currency sign the page's fonts cannot draw says its code instead ("AED 1,200",
 * not two empty boxes): a sign no font on the machine holds is drawn as the font's missing glyph. */
function readable_sign(text, df, doc) {
	if (df?.fieldtype !== "Currency" || !text) return text;
	const currency = frappe.meta.get_field_currency(df, doc);
	const sign = currency && window.get_currency_symbol(currency);
	if (!sign || sign === currency || !text.includes(sign) || can_draw(sign)) return text;
	return text.replace(sign, currency);
}

const drawn = new Map();
function can_draw(text) {
	if (!/[^\u0000-\u024f]/.test(text)) return true;
	if (!drawn.has(text)) drawn.set(text, [...text].every(draws));
	return drawn.get(text);
}
// a character is drawn when its pixels differ from those of a private-use character, which no
// font holds: the browser draws that one as its missing glyph
function draws(ch) {
	if (ch.codePointAt(0) <= 0x024f) return true;
	try {
		const canvas = document.createElement("canvas");
		canvas.width = canvas.height = 32;
		const ctx = canvas.getContext("2d", { willReadFrequently: true });
		ctx.font = `24px ${getComputedStyle(document.body).fontFamily}`;
		ctx.textBaseline = "top";
		const pixels = (c) => {
			ctx.clearRect(0, 0, 32, 32);
			ctx.fillText(c, 0, 0);
			return ctx.getImageData(0, 0, 32, 32).data.join(",");
		};
		return pixels(ch) !== pixels("\ue000");
	} catch {
		return true;
	}
}

/** An axis tick, shortened. A Currency axis keeps its symbol: "₹ 40 K". */
function format_axis_number(value, df, doc) {
	const shortened = frappe.utils.format_chart_axis_number(value);
	if (df?.fieldtype !== "Currency") return shortened;

	// as the number card prints a shortened amount
	const [digits, unit] = shortened.split(" ");
	const number = parseFloat(digits);
	const decimals = frappe.utils.get_number_of_decimals(number);
	const currency = frappe.meta.get_field_currency(df, doc);
	return format_currency(number, currency, decimals) + (unit ? " " + unit : "");
}

// frappe-ui's requests (`frappeRequest`, which its Link and Filter use) read the CSRF token from
// `window.csrf_token`; desk keeps it on `frappe.csrf_token`. One live alias serves every island.
if (!Object.getOwnPropertyDescriptor(window, "csrf_token")?.get) {
	Object.defineProperty(window, "csrf_token", {
		configurable: true,
		get: () => frappe.csrf_token,
		set: (token) => {
			frappe.csrf_token = token;
		},
	});
}

frappe.provide("frappe.ui");
frappe.ui.mount_island = mount_island;
frappe.ui.unmount_island = unmountIsland;

if (frappe.boot?.developer_mode) {
	frappe.hot_update = frappe.hot_update || [];
	// A rebuild moves the asset hash, so the islands on the page point at a stale
	// module. Only the islands whose URL moved re-mount.
	frappe.hot_update.push(() => reloadChangedIslands());
}
