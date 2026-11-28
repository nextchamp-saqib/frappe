import { test, expect } from "../support";

// The Insights page reports the DocType of the record a screen shows (insights.vue), and the
// sidebar lights that DocType's row (pageview.js, sidebar.js find_active_item). Without the
// report, a chart's or a dashboard's URL lights Home, the row of the page itself.
const SPEC = { version: 1, metrics: [{ label: "To Dos", doctype: "ToDo", aggregate: "count" }] };
const DASHBOARD = "PW Insights Sidebar";

test.describe("Insights page in its sidebar", () => {
	test.describe.configure({ mode: "serial" });

	let enabled_before = 0;
	let chart = null;
	let dashboard = null;

	test.beforeAll(async ({ admin }) => {
		enabled_before = (await admin.get_doc("System Settings", "System Settings")).data
			.enable_analytics;
		await admin.set_value("System Settings", "System Settings", { enable_analytics: 1 });
		chart = await admin.insert_doc("Chart", {
			chart_name: "PW Insights Sidebar",
			chart_type: "Number",
			spec: JSON.stringify(SPEC),
		});
		await admin.remove_doc("Dashboard", DASHBOARD, true);
		dashboard = await admin.insert_doc("Dashboard", {
			dashboard_name: DASHBOARD,
			items: [{ item_type: "Chart", chart: chart.name, width: "Half" }],
		});
	});

	test.afterAll(async ({ admin }) => {
		try {
			if (dashboard) await admin.remove_doc("Dashboard", dashboard.name, true);
			if (chart) await admin.remove_doc("Chart", chart.name, true);
		} finally {
			await admin.set_value("System Settings", "System Settings", {
				enable_analytics: enabled_before || 0,
			});
		}
	});

	async function lit_on(page, path) {
		await page.goto(path);
		await expect(page.locator(".body-sidebar")).toHaveAttribute("data-title", "Insights");
		const lit = page.locator(".active-sidebar .item-anchor");
		await expect(lit).toHaveCount(1);
		return lit;
	}

	test("lights the row of the DocType a screen of one record stands for", async ({ page }) => {
		const rows = page.locator(".body-sidebar .item-anchor[data-link-type='DocType']");

		let lit = await lit_on(page, `/desk/insights/charts/${encodeURIComponent(chart.name)}`);
		await expect(lit).toHaveAttribute(
			"href",
			await rows.filter({ hasText: "Charts" }).getAttribute("href")
		);

		lit = await lit_on(
			page,
			`/desk/insights/dashboards/${encodeURIComponent(dashboard.name)}`
		);
		await expect(lit).toHaveAttribute(
			"href",
			await rows.filter({ hasText: "Dashboards" }).getAttribute("href")
		);

		// a screen that stands for no DocType leaves the URL to answer
		lit = await lit_on(page, "/desk/insights/explore");
		await expect(lit).toHaveAttribute("href", "/desk/insights/explore");
	});
});
