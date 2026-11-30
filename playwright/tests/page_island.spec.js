import { test, expect } from "../support";

const PAGE = "playwright-island-page";
const ISLAND = `frappe.page.${PAGE}`;
const GETPAGE = "/api/method/frappe.desk.desk_page.getpage";

const FIXTURE_MODULE = `
	export function mount(el, context) {
		const node = document.createElement("div");
		node.className = "page-island-fixture";
		el.appendChild(node);

		let props = { ...(context.props || {}) };
		const render = () => (node.textContent = (props.route || []).join("/"));
		render();

		props.onTitle?.("Reported Title");
		props.onActions?.([{ label: "Reported Action", onClick: () => (window.__action_ran = true) }]);

		return Promise.resolve({
			update(next) {
				props = { ...props, ...next };
				render();
			},
			unmount() {
				node.remove();
			},
		});
	}
`;

// holds the desk on its page while `window.__may_leave` is false, and lists where it was asked to go;
// with `window.__wait` set, it waits until the test calls `window.__answer(yes)`
const GUARDED_MODULE = `
	export function mount(el, context) {
		window.__asked = [];
		window.__may_leave = false;
		window.__host = context.host;
		const release = context.host.before_leave((to) => {
			window.__asked.push(to);
			if (window.__wait) return new Promise((resolve) => (window.__answer = resolve));
			return Promise.resolve(window.__may_leave);
		});
		return Promise.resolve({ update() {}, unmount: release });
	}
`;

// a broken guard before one that refuses
const THROWING_MODULE = `
	export function mount(el, context) {
		window.__asked = [];
		context.host.before_leave(() => {
			throw new Error("a broken guard");
		});
		context.host.before_leave((to) => {
			window.__asked.push(to);
			return false;
		});
		return Promise.resolve({ update() {}, unmount() {} });
	}
`;

// shows the query it was handed, and gives the test its host
const QUERY_MODULE = `
	export function mount(el, context) {
		const node = document.createElement("div");
		node.className = "page-island-fixture";
		el.appendChild(node);
		window.__host = context.host;
		const render = (props) => (node.textContent = JSON.stringify(props.query || {}));
		render(context.props || {});
		return Promise.resolve({ update: render, unmount() { node.remove(); } });
	}
`;

function page_doc() {
	return {
		docs: [
			{
				doctype: "Page",
				name: PAGE,
				page_name: PAGE,
				title: "Page Title",
				module: "Desk",
				standard: "Yes",
				type: "Frappe UI",
				island: ISLAND,
				script: "",
				style: "",
				content: null,
			},
		],
	};
}

async function visit_page(
	page,
	desk,
	{ build = true, route = [], module = FIXTURE_MODULE, query = null } = {}
) {
	await page.goto("/app/website");
	await desk.ready();

	const getpage = page.waitForResponse((res) => res.url().includes(GETPAGE));
	await page.evaluate(
		([page_name, island, module, build, route, query]) => {
			localStorage.removeItem(`_page:${page_name}`);
			if (build) {
				frappe.boot.assets_json[`${island}.island.js`] = URL.createObjectURL(
					new Blob([module], { type: "text/javascript" })
				);
			}
			frappe.boot.ui_islands = [...(frappe.boot.ui_islands || []), island];
			frappe.route_options = query;
			frappe.set_route(page_name, ...route);
		},
		[PAGE, ISLAND, module, build, route, query]
	);
	await getpage;
}

test.describe("Frappe UI page", () => {
	test.beforeEach(async ({ page }) => {
		await page.route(
			(url) => url.pathname === GETPAGE,
			(route) => route.fulfill({ json: page_doc() })
		);
	});

	test("mounts the island the page names, inside the page content", async ({ page, desk }) => {
		await visit_page(page, desk);
		await expect(
			page.locator(`#page-${PAGE} .page-content .page-island-fixture`)
		).toBeAttached();
		await expect(page.locator(`#page-${PAGE} .page-head`)).toBeAttached();
	});

	test("takes the page title from what the island reports", async ({ page, desk }) => {
		await visit_page(page, desk);
		await expect(page).toHaveTitle(/Reported Title/);
	});

	test("fills the page menu from the actions the island reports", async ({ page, desk }) => {
		await visit_page(page, desk);
		await page.locator(`#page-${PAGE} .menu-btn-group`).click();
		await expect(page.locator(`#page-${PAGE} .menu-btn-group .dropdown-menu`)).toContainText(
			"Reported Action"
		);
	});

	test("hands the island the route below the page", async ({ page, desk }) => {
		await visit_page(page, desk, { route: ["one", "two"] });
		await expect(page.locator(".page-island-fixture")).toHaveText("one/two");
	});

	test("updates the island in place when the route below the page moves", async ({
		page,
		desk,
	}) => {
		await visit_page(page, desk);
		await expect(page.locator(".page-island-fixture")).toHaveText("");
		await page.evaluate((page_name) => frappe.set_route(page_name, "later"), PAGE);
		await expect(page.locator(".page-island-fixture")).toHaveText("later");
	});

	test("asks the island before set_route leaves, and stays when it says no", async ({
		page,
		desk,
	}) => {
		await visit_page(page, desk, { module: GUARDED_MODULE });
		await expect.poll(() => page.evaluate(() => frappe.router.leave_guards.size)).toBe(1);
		const here = new URL(page.url()).pathname;

		expect(await page.evaluate(() => frappe.set_route("todo"))).toBe(false);
		const asked = await page.evaluate(() => window.__asked);
		expect(asked).toHaveLength(1);
		expect(asked[0]).toMatch(/\/todo$/);
		expect(new URL(page.url()).pathname).toBe(here);

		await page.evaluate(() => (window.__may_leave = true));
		expect(await page.evaluate(() => frappe.set_route("todo"))).toBe(true);
		await expect(page).toHaveURL(/\/todo$/);
	});

	test("asks the next guard when one throws", async ({ page, desk }) => {
		await visit_page(page, desk, { module: THROWING_MODULE });
		await expect.poll(() => page.evaluate(() => frappe.router.leave_guards.size)).toBe(2);
		const here = new URL(page.url()).pathname;

		expect(await page.evaluate(() => frappe.set_route("todo"))).toBe(false);
		expect(await page.evaluate(() => window.__asked.length)).toBe(1);
		expect(new URL(page.url()).pathname).toBe(here);
	});

	test("refuses a second move while the page is asked, and keeps the first one's flags", async ({
		page,
		desk,
	}) => {
		await visit_page(page, desk, { module: GUARDED_MODULE });
		await expect.poll(() => page.evaluate(() => frappe.router.leave_guards.size)).toBe(1);
		const length = await page.evaluate(() => history.length);

		await page.evaluate(() => {
			window.__wait = true;
			frappe.route_flags.replace_route = true;
			window.__first = frappe.set_route("todo");
		});
		expect(await page.evaluate(() => frappe.set_route("user"))).toBe(false);
		expect(await page.evaluate(() => window.__asked.length)).toBe(1);

		await page.evaluate(() => window.__answer(true));
		expect(await page.evaluate(() => window.__first)).toBe(true);
		await expect(page).toHaveURL(/\/todo$/);
		// the first move replaced the page's address, as its flags asked
		expect(await page.evaluate(() => history.length)).toBe(length);
	});

	test("does not ask a page that is no longer on screen", async ({ page, desk }) => {
		await visit_page(page, desk, { module: GUARDED_MODULE });
		await expect.poll(() => page.evaluate(() => frappe.router.leave_guards.size)).toBe(1);
		await page.evaluate(() => (window.__may_leave = true));
		await page.evaluate(() => frappe.set_route("todo"));
		await expect(page).toHaveURL(/\/todo$/);

		// the island stays mounted, and holds its guard, while its page is hidden; the move goes at
		// once, as with no guard
		await page.evaluate(() => (window.__may_leave = false));
		const moved = await page.evaluate(() => {
			const done = frappe.set_route("user");
			window.__moved_at_once = window.location.pathname;
			return done;
		});
		expect(moved).toBe(true);
		expect(await page.evaluate(() => window.__moved_at_once)).toMatch(/\/user$/);
		expect(await page.evaluate(() => frappe.router.leave_guards.size)).toBe(1);
		expect(await page.evaluate(() => window.__asked.length)).toBe(1);
	});

	test("puts the page back when the island refuses Back", async ({ page, desk }) => {
		await visit_page(page, desk, { module: GUARDED_MODULE });
		await expect.poll(() => page.evaluate(() => frappe.router.leave_guards.size)).toBe(1);
		const here = new URL(page.url()).pathname;

		await page.goBack();
		await expect.poll(() => page.evaluate(() => window.__asked.length)).toBe(1);
		await expect.poll(() => new URL(page.url()).pathname).toBe(here);
		await expect(page.locator(`#page-${PAGE}`)).toBeVisible();

		await page.evaluate(() => (window.__may_leave = true));
		await page.goBack();
		await expect(page).toHaveURL(/\/website$/);
	});

	test("keeps the page's own address and the forward history when Back or Forward is refused", async ({
		page,
		desk,
	}) => {
		await visit_page(page, desk, { module: GUARDED_MODULE });
		await expect.poll(() => page.evaluate(() => frappe.router.leave_guards.size)).toBe(1);
		const here = new URL(page.url()).pathname;

		// a later address in the page, then back to its start: a Forward to come
		await page.evaluate(() => (window.__may_leave = true));
		await page.evaluate((name) => frappe.set_route(name, "later"), PAGE);
		await expect(page).toHaveURL(/\/later$/);
		await page.goBack();
		await expect.poll(() => new URL(page.url()).pathname).toBe(here);
		// the page writes its state into its own address, as a dashboard writes its filters
		await page.evaluate(() =>
			history.replaceState(history.state, "", location.pathname + "?company=A")
		);
		await page.evaluate(() => (window.__may_leave = false));
		const asked = await page.evaluate(() => window.__asked.length);

		await page.goBack();
		await expect.poll(() => page.evaluate(() => window.__asked.length)).toBe(asked + 1);
		await expect.poll(() => page.url()).toMatch(new RegExp(`${here}\\?company=A$`));

		await page.goForward();
		await expect.poll(() => page.evaluate(() => window.__asked.length)).toBe(asked + 2);
		await expect.poll(() => page.url()).toMatch(new RegExp(`${here}\\?company=A$`));

		await page.evaluate(() => (window.__may_leave = true));
		await page.goForward();
		await expect(page).toHaveURL(/\/later$/);
		await page.goBack();
		await expect.poll(() => page.url()).toMatch(new RegExp(`${here}\\?company=A$`));
		await page.goBack();
		await expect(page).toHaveURL(/\/website$/);
	});

	test("leaves the history alone when set_route is refused, without the Navigation API", async ({
		page,
		desk,
	}) => {
		await visit_page(page, desk, { module: GUARDED_MODULE });
		await expect.poll(() => page.evaluate(() => frappe.router.leave_guards.size)).toBe(1);
		await page.evaluate(() => {
			Object.defineProperty(window, "navigation", { value: undefined, configurable: true });
			history.replaceState(history.state, "", location.pathname + "?company=A");
		});
		const before = await page.evaluate(() => [location.href, history.length]);

		expect(await page.evaluate(() => frappe.set_route("todo"))).toBe(false);
		expect(await page.evaluate(() => [location.href, history.length])).toEqual(before);
	});

	test("asks the browser on a reload only while a page holds work", async ({ page, desk }) => {
		// the beforeunload listeners on the window, as added and removed
		await page.addInitScript(() => {
			window.__unload_listeners = new Set();
			const add = window.addEventListener;
			const remove = window.removeEventListener;
			window.addEventListener = function (type, listener, options) {
				if (type === "beforeunload") window.__unload_listeners.add(listener);
				return add.call(this, type, listener, options);
			};
			window.removeEventListener = function (type, listener, options) {
				if (type === "beforeunload") window.__unload_listeners.delete(listener);
				return remove.call(this, type, listener, options);
			};
		});
		const dialogs = [];
		page.on("dialog", (dialog) => {
			dialogs.push(dialog.type());
			dialog.dismiss();
		});
		await visit_page(page, desk);
		expect(await page.evaluate(() => window.__unload_listeners.size)).toBe(0);

		await page.evaluate(() => {
			window.__marker = 1;
			window.__release = frappe.router.hold_leave(() => true);
		});
		// a browser asks only on a page the person has used
		await page.locator(`#page-${PAGE} .page-head`).click();
		await page.reload({ timeout: 2000 }).catch(() => {});
		expect(dialogs).toEqual(["beforeunload"]);
		expect(await page.evaluate(() => window.__marker)).toBe(1);

		await page.evaluate(() => window.__release());
		expect(await page.evaluate(() => window.__unload_listeners.size)).toBe(0);
		await page.goto("/desk/website");
		await desk.ready();
		expect(dialogs).toEqual(["beforeunload"]);
	});

	test("set_route stays synchronous while no island holds the page", async ({ page, desk }) => {
		await visit_page(page, desk);
		const moved = await page.evaluate(() => {
			frappe.set_route("todo");
			return window.location.pathname;
		});
		expect(moved).toMatch(/\/todo$/);
	});

	test("hands the island its query and leaves none for the next page", async ({
		page,
		desk,
	}) => {
		await visit_page(page, desk, { module: QUERY_MODULE, query: { company: "A" } });
		await expect(page.locator(".page-island-fixture")).toHaveText('{"company":"A"}');

		await page.evaluate(() => frappe.set_route("todo"));
		await expect(page).toHaveURL(/\/todo$/);
	});

	test("navigate writes the route's own query, and no route options left over", async ({
		page,
		desk,
	}) => {
		await visit_page(page, desk, { module: QUERY_MODULE });
		await expect(page.locator(".page-island-fixture")).toHaveText("{}");

		await page.evaluate(() => {
			frappe.route_options = { stale: 1 };
			return window.__host.navigate("todo");
		});
		await expect(page).toHaveURL(/\/todo$/);

		await page.evaluate((name) => frappe.set_route(name), PAGE);
		await page.evaluate(() => window.__host.navigate("/desk/todo?status=Closed"));
		await expect(page).toHaveURL(/\/todo\?status=Closed$/);
		await expect
			.poll(() => page.evaluate(() => JSON.stringify(cur_list?.filters)))
			.toContain('"status","=","Closed"');
	});

	test("says the page is unbuilt when its bundle is missing", async ({ page, desk }) => {
		await visit_page(page, desk, { build: false });
		await expect(page.locator(`#page-${PAGE} .page-content`)).toContainText(
			"has not been built"
		);
	});
});

test.describe("A Desk form on a site with analytics off", () => {
	let enabled_before = null;

	test.beforeAll(async ({ admin }) => {
		enabled_before = (await admin.get_doc("System Settings", "System Settings")).data
			.enable_analytics;
		await admin.set_value("System Settings", "System Settings", { enable_analytics: 0 });
	});

	test.afterAll(async ({ admin }) => {
		await admin.set_value("System Settings", "System Settings", {
			enable_analytics: enabled_before || 0,
		});
	});

	test("still asks on a reload with unsaved changes, and nothing else does", async ({
		page,
		desk,
	}) => {
		const dialogs = [];
		page.on("dialog", (dialog) => {
			dialogs.push(dialog.type());
			dialog.dismiss();
		});
		await page.goto("/desk/todo/new");
		await desk.ready();
		await page.reload();
		await desk.ready();
		expect(dialogs).toEqual([]);

		await page.evaluate(() => (frappe.boot.developer_mode = 0));
		await page.evaluate(() => cur_frm.set_value("description", "unsaved"));
		await expect.poll(() => page.evaluate(() => cur_frm.is_dirty())).toBe(true);
		expect(await page.evaluate(() => frappe.router.leave_guards.size)).toBe(0);
		await page.locator(".page-head").click();
		await page.reload({ timeout: 2000 }).catch(() => {});
		expect(dialogs).toEqual(["beforeunload"]);
		await expect(page).toHaveURL(/\/todo\/new/);
	});
});
