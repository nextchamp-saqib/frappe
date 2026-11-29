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

// holds the desk on its page while `window.__may_leave` is false, and lists where it was asked to go
const GUARDED_MODULE = `
	export function mount(el, context) {
		window.__asked = [];
		window.__may_leave = false;
		const release = context.host.before_leave((to) => {
			window.__asked.push(to);
			return Promise.resolve(window.__may_leave);
		});
		return Promise.resolve({ update() {}, unmount: release });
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

async function visit_page(page, desk, { build = true, route = [], module = FIXTURE_MODULE } = {}) {
	await page.goto("/app/website");
	await desk.ready();

	const getpage = page.waitForResponse((res) => res.url().includes(GETPAGE));
	await page.evaluate(
		([page_name, island, module, build, route]) => {
			localStorage.removeItem(`_page:${page_name}`);
			if (build) {
				frappe.boot.assets_json[`${island}.island.js`] = URL.createObjectURL(
					new Blob([module], { type: "text/javascript" })
				);
			}
			frappe.boot.ui_islands = [...(frappe.boot.ui_islands || []), island];
			frappe.set_route(page_name, ...route);
		},
		[PAGE, ISLAND, module, build, route]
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

		await page.evaluate(() => frappe.set_route("todo"));
		const asked = await page.evaluate(() => window.__asked);
		expect(asked).toHaveLength(1);
		expect(asked[0]).toMatch(/\/todo$/);
		expect(new URL(page.url()).pathname).toBe(here);

		await page.evaluate(() => (window.__may_leave = true));
		await page.evaluate(() => frappe.set_route("todo"));
		await expect(page).toHaveURL(/\/todo$/);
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

	test("set_route stays synchronous while no island holds the page", async ({ page, desk }) => {
		await visit_page(page, desk);
		const moved = await page.evaluate(() => {
			frappe.set_route("todo");
			return window.location.pathname;
		});
		expect(moved).toMatch(/\/todo$/);
	});

	test("says the page is unbuilt when its bundle is missing", async ({ page, desk }) => {
		await visit_page(page, desk, { build: false });
		await expect(page.locator(`#page-${PAGE} .page-content`)).toContainText(
			"has not been built"
		);
	});
});
