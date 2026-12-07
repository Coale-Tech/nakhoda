import { expect, test } from "@playwright/test";

/**
 * The floating chat opens Flow's panel (`window.flow`) on the dashboard's own agent. Flow's
 * launcher is not loaded in these static pages, so the test stands in for it and records the call.
 */
async function stubFlow(page) {
	await page.addInitScript(() => {
		window.flowOpened = [];
		window.flow = { open: (arg) => window.flowOpened.push(arg) };
	});
	const created = [];
	await page.route("**/api/method/frappe.flow.api.create_session**", (route) => {
		created.push(route.request().postDataJSON());
		return route.fulfill({ json: { message: { name: `S-${created.length}` } } });
	});
	await page.route("**/api/method/frappe.flow.api.session**", (route) =>
		route.fulfill({ json: { message: { name: "S-1", runs: [] } } }),
	);
	return created;
}

test.describe("floating chat", () => {
	test("on a dashboard it opens that dashboard's agent, and reopens the same chat", async ({ page }) => {
		const created = await stubFlow(page);
		await page.goto("tax-intelligence");
		const button = page.getByRole("button", { name: "Chat · Tax" });
		await button.click();
		await expect.poll(() => page.evaluate(() => window.flowOpened)).toEqual([{ session: "S-1" }]);
		expect(created).toEqual([{ agent: "nakhoda/Tax Intelligence" }]);

		await button.click();
		await expect.poll(() => page.evaluate(() => window.flowOpened.length)).toBe(2);
		expect(created).toHaveLength(1);
	});

	test("pages that are not dashboards have no floating chat", async ({ page }) => {
		await stubFlow(page);
		await page.goto("./");
		await expect(page.getByRole("button", { name: /^Chat/ })).toHaveCount(0);
	});
});
