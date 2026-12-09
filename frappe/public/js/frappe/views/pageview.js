// Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
// MIT License. See license.txt

import { preload_island } from "../ui/island/loader.js";

frappe.provide("frappe.views.pageview");
frappe.provide("frappe.standard_pages");

// Set on <body> while a Frappe UI page is on screen. `island_page.scss` keys the
// bounded box off this class. The island scrolls its own body, which needs a
// definite height to scroll in, and desk's page is document-scrolled.
const ISLAND_PAGE_CLASS = "island-page";

/**
 * Starts loading a page's island while `getpage` is on its way. A page island is
 * registered as `<app>.page.<page>`, so boot already names it. A page whose `island`
 * names an app's own island loads once `getpage` returns, as before.
 */
function preload_page_island(name) {
	const island = frappe.boot.ui_islands?.find((island) => island.endsWith(`.page.${name}`));
	if (island) preload_island(island);
}

frappe.views.pageview = {
	with_page: function (name, callback) {
		if (frappe.standard_pages[name]) {
			if (!frappe.pages[name]) {
				frappe.standard_pages[name]();
			}
			callback();
			return;
		}

		if (
			(locals.Page && locals.Page[name] && locals.Page[name].script) ||
			name == window.page_name
		) {
			// already loaded
			callback();
		} else if (localStorage["_page:" + name] && frappe.boot.developer_mode != 1) {
			// cached in local storage
			frappe.model.sync(JSON.parse(localStorage["_page:" + name]));
			callback();
		} else if (name) {
			// get fresh
			preload_page_island(name);
			return frappe.call({
				method: "frappe.desk.desk_page.getpage",
				args: { name: name },
				type: "GET",
				callback: function (r) {
					if (!r.docs._dynamic_page) {
						try {
							localStorage["_page:" + name] = JSON.stringify(r.docs);
						} catch (e) {
							console.warn(e);
						}
					}
					callback();
				},
				error: function () {
					frappe.search.utils.results_to_hide.push(name);
				},
				freeze: true,
			});
		}
	},

	show: function (name) {
		if (!name) {
			name = frappe.boot ? frappe.boot.home_page : window.page_name;
		}
		frappe.model.with_doctype("Page", function () {
			frappe.views.pageview.with_page(name, function (r) {
				if (r && r.exc) {
					if (!r["403"]) frappe.show_not_found(name);
				} else if (!frappe.pages[name]) {
					new frappe.views.Page(name);
				}
				frappe.container.change_to(name);
			});
		});
	},
};

frappe.views.Page = class Page {
	constructor(name) {
		this.name = name;
		var me = this;

		// web home page
		if (name == window.page_name) {
			this.wrapper = document.getElementById("page-" + name);
			this.wrapper.label = document.title || window.page_name;
			this.wrapper.page_name = window.page_name;
			frappe.pages[window.page_name] = this.wrapper;
		} else {
			this.pagedoc = locals.Page[this.name];
			if (!this.pagedoc) {
				frappe.show_not_found(name);
				return;
			}

			this.wrapper = frappe.container.add_page(this.name);
			this.wrapper.page_name = this.pagedoc.name;

			if (this.pagedoc.island) {
				// A Frappe UI page. `island` is the name its Page row registered,
				// and desk ships no script or style for one of these.
				this.setup_island_page();
			} else {
				// set content, script and style
				if (this.pagedoc.content) this.wrapper.innerHTML = this.pagedoc.content;
				frappe.dom.eval(this.pagedoc.__script || this.pagedoc.script);
				frappe.dom.set_style(this.pagedoc.style || "");
			}
		}

		this.trigger_page_event("on_page_load");
		this.wrapper.page?.set_breadcrumbs([{ label: __(this.pagedoc.title) }]);

		// set events
		$(this.wrapper).on("show", function () {
			window.cur_frm = null;
			me.trigger_page_event("on_page_show");
			me.trigger_page_event("refresh");
		});
	}

	/**
	 * A Frappe UI page: desk builds the page, and an island draws its body.
	 *
	 * Desk keeps its page head and sets the chrome from what the island reports.
	 * `title` names the page, `actions` fill the page menu and `doctype` lights
	 * the sidebar's row. See ui/island/decisions/0010 and 0019.
	 *
	 * The island stays mounted while the page is hidden, so coming back keeps
	 * what the reader left. A route change inside the page updates its props
	 * instead of re-mounting it.
	 */
	setup_island_page() {
		frappe.ui.make_app_page({ parent: this.wrapper, single_column: true });
		this.island_container = $('<div class="island-page-body">').appendTo(
			$(this.wrapper).find(".page-content")
		);

		// What the island last reported. Desk re-applies both on every visit,
		// because another page owns the head in between.
		this.island_title = null;
		this.island_parent = null;
		this.island_actions = [];

		$(this.wrapper).on("show", () => {
			document.body.classList.add(ISLAND_PAGE_CLASS);
			this.show_island();
			this.set_island_chrome();
		});

		$(this.wrapper).on("hide", () => {
			document.body.classList.remove(ISLAND_PAGE_CLASS);
		});
	}

	/**
	 * Mounts the island on the first visit and updates its props on the rest.
	 *
	 * The props are the part of the URL below the page. An island reads its own
	 * address from them rather than from desk's router, so the same component
	 * runs under a host that has no desk.
	 */
	show_island() {
		const props = {
			route: frappe.get_route().slice(1),
			query: Object.fromEntries(new URLSearchParams(window.location.search)),
		};
		// the router copied the query into route options for a list to read; the island has it
		// above, and the next set_route would otherwise write it into another page's address
		frappe.route_options = null;

		if (this.island) {
			this.island.update(props);
			return;
		}

		// The island's own bundle loads first, which on a slow network leaves an empty page.
		// A failed load replaces the skeleton with its error (show_island_error).
		const $skeleton = $(
			`<div class="island-page-skeleton" aria-busy="true">
				<span class="sr-only">${frappe.utils.escape_html(__("Loading..."))}</span>
				${"<div></div>".repeat(6)}
			</div>`
		).appendTo(this.island_container);

		this.island = frappe.ui.mount_island(this.pagedoc.island, this.island_container[0], {
			...props,
			onTitle: (title) => {
				this.island_title = title;
				this.set_island_chrome();
			},
			// the list a record's page belongs to, a crumb before the title (decisions/0022)
			onParent: (parent) => {
				this.island_parent = parent || null;
				this.set_island_chrome();
			},
			onActions: (actions) => {
				this.island_actions = actions || [];
				this.set_island_chrome();
			},
			// the state of the record a page shows, as a form's indicator beside its title:
			// `{ label, theme }` with a Desk indicator colour, or null
			onIndicator: (indicator) => {
				this.island_indicator = indicator || null;
				this.set_island_chrome();
			},
			// the DocType the island stands for, which the sidebar lights (decisions/0019)
			onDoctype: (doctype) => {
				this.wrapper.page.doctype = doctype || null;
				if (frappe.container.page === this.wrapper)
					frappe.app.sidebar?.highlight_active_item();
			},
		});

		this.island.ready
			.then(() => $skeleton.remove())
			.catch((error) => this.show_island_error(error));
	}

	/**
	 * The page head, from what the island reported.
	 *
	 * The title is the last breadcrumb, and also names the browser tab.
	 *
	 * An action is `{ label, icon?, kind?, group?, theme? }` plus either an `onClick` or an
	 * `href`. An `href` leads out of desk, so desk opens it in a new tab. A desk
	 * menu row is a click handler rather than a link, because
	 * `add_dropdown_item` writes its own `href="#"`.
	 *
	 * `kind` places it: `"menu"` (the default) is a row of the page menu,
	 * `"primary"` the page's primary button, `"icon"` an icon button beside the
	 * menu, named by its label in a tooltip, `"title"` an icon button beside the
	 * title (what the page is about, on every screen width; `theme: "amber"`
	 * marks that something there is wrong now), `"button"` a plain button with its
	 * label. Only the first primary action is drawn as one; a later one is a
	 * menu row. `disabled` greys a button out. A menu row shows its `icon`, sits
	 * under its `group` (rows of one group together, a group's heading its
	 * name), and `theme: "red"` marks one that destroys.
	 *
	 * `onClick` gets the element that was clicked, so the island can open a menu
	 * under it.
	 */
	set_island_chrome() {
		const label = this.island_title || __(this.pagedoc.title) || this.pagedoc.name;
		const page = this.wrapper.page;
		const parent = this.island_parent;
		page.set_breadcrumbs(
			parent?.label ? [{ label: parent.label, href: parent.href }, { label }] : [{ label }]
		);
		frappe.utils.set_title(label);

		const indicator = this.island_indicator;
		if (indicator?.label)
			page.set_indicator(
				frappe.utils.escape_html(indicator.label),
				indicator.theme || "gray"
			);
		else page.clear_indicator();

		page.clear_menu();
		page.clear_primary_action();
		page.clear_icons();
		page.clear_custom_actions();
		page.$title_area.find(".page-title-action").remove();
		let has_primary = false;
		let rows = 0;
		let buttons = 0;
		let icons = 0;
		this.island_actions.forEach((action) => {
			const click = action.href
				? () => window.open(action.href, "_blank")
				: function () {
						// a menu row's link sits in the menu's hidden store: what the action opens
						// under it opens under the menu's button
						const shown = this?.getClientRects?.().length;
						const menu = page.menu_btn_group.find("button").get(0);
						return action.onClick?.(shown ? this : menu || this);
				  };
			let button = null;
			if (action.kind === "primary" && !has_primary) {
				has_primary = true;
				button = page.set_primary_action(action.label, click, action.icon);
			} else if (action.kind === "icon" && action.icon) {
				button = page.add_action_icon(action.icon, click, "", action.label);
				// the icons hide on a narrow screen (`hidden-xs hidden-sm`): there it is a menu row
				const row = page.add_dropdown_item({
					label: action.label,
					click,
					parent: page.menu,
					icon: action.icon,
				});
				row.parent().addClass("hidden-lg");
				row.toggleClass("disabled", Boolean(action.disabled));
				icons++;
			} else if (action.kind === "title" && action.icon) {
				button = $(
					frappe.ui.button.html({
						icon: action.icon,
						variant: "ghost",
						css_class: "page-title-action icon-btn",
						attrs: action.theme === "amber" ? { "data-warn": "" } : {},
					})
				)
					.attr("aria-label", action.label)
					.insertAfter(page.$title_area.find(".navbar-breadcrumbs"))
					.on("click", click);
				frappe.ui.tooltip(button, { text: action.label });
			} else if (action.kind === "button") {
				button = page.add_button(action.label, click, { icon: action.icon });
				buttons++;
			} else {
				const row = page.add_dropdown_item({
					label: action.label,
					click,
					parent: page.menu,
					icon: action.icon || null,
					theme: action.theme || null,
					group: action.group || null,
				});
				row.toggleClass("disabled", Boolean(action.disabled));
				rows++;
			}
			button?.prop("disabled", Boolean(action.disabled));
			// why it cannot be pressed now, on hover; gone with the reason (the button is reused).
			// An icon says it in its own Espresso tooltip, never a second, native one
			const tip = ["icon", "title"].includes(action.kind) && button?.data("es-tooltip");
			if (tip) tip.set_text(action.title || action.label);
			else button?.attr("title", action.title || null);
		});
		// a button's or an icon's menu row is for a narrow screen only: with no row of its own the
		// menu shows only there, and with none it does not show, rather than say "No options"
		page.menu_btn_group.toggleClass("hide", !rows && !buttons && !icons);
		page.menu_btn_group.toggleClass("hidden-xl", !rows && Boolean(buttons));
		page.menu_btn_group.toggleClass("hidden-lg", !rows && !buttons && Boolean(icons));
	}

	/**
	 * The island did not load. It is the whole page here, so desk says so where
	 * the page would have been. Nearly every cause is a bundle that was never
	 * built, and the loader's own message names the asset and the fix, so
	 * developer mode shows it as it is.
	 */
	show_island_error(error) {
		console.error(`could not mount the "${this.pagedoc.island}" island`, error);

		this.island_container.empty().append(
			frappe.ui.empty_state({
				icon: "package",
				title: __("This page has not been built"),
				description: frappe.boot.developer_mode
					? error.message
					: __("Its assets are missing. Build the app that ships this page."),
			})
		);
	}

	trigger_page_event(eventname) {
		var me = this;
		if (me.wrapper[eventname]) {
			me.wrapper[eventname](me.wrapper);
		}
	}
};

frappe.show_not_found = function (page_name) {
	frappe.show_message_page({
		page_name: page_name,
		message: __("Sorry! I could not find what you were looking for."),
		img: "/assets/frappe/images/ui/bubble-tea-sorry.svg",
	});
};

frappe.show_not_permitted = function (page_name) {
	frappe.show_message_page({
		page_name: page_name,
		message: __("Sorry! You are not permitted to view this page."),
		img: "/assets/frappe/images/ui/bubble-tea-sorry.svg",
	});
};

frappe.show_message_page = function (opts) {
	// opts can include `page_name`, `message`, `icon` or `img`
	if (!opts.page_name) {
		opts.page_name = frappe.get_route_str();
	}

	if (opts.icon) {
		opts.img = repl('<span class="%(icon)s message-page-icon"></span> ', opts);
	} else if (opts.img) {
		opts.img = repl('<img src="%(img)s" class="message-page-image">', opts);
	}

	var page = frappe.pages[opts.page_name] || frappe.container.add_page(opts.page_name);
	$(page).html(
		repl(
			'<div class="page message-page">\
			<div class="text-center message-page-content">\
				%(img)s\
				<p class="lead">%(message)s</p>\
				<a class="btn btn-default btn-sm btn-home" href="/desk">%(home)s</a>\
			</div>\
		</div>',
			{
				img: opts.img || "",
				message: opts.message || "",
				home: __("Home"),
			}
		)
	);

	frappe.container.change_to(opts.page_name);
};
