import { expect, test } from "@playwright/test";
import { mockSettings } from "./fixtures/settings.js";

const MARIADB = {
	engine: "MariaDB",
	active: "MariaDB",
	reason: null,
	synced_at: null,
	age_hours: null,
	max_age_hours: 26,
	building: false,
};
const STALE = {
	...MARIADB,
	engine: "DuckDB",
	reason: "code_changed",
	synced_at: "2026-12-08 17:38:22",
	age_hours: 21.9,
};

/** Mock the warehouse endpoints; returns the calls the page made, in order. */
async function mockWarehouse(page, initial) {
	const calls = [];
	let state = initial;
	await page.route("**/api/method/nakhoda.api.warehouse.*", (route) => {
		const method = route.request().url().split("nakhoda.api.warehouse.")[1].split("?")[0];
		const body = method === "status" ? null : route.request().postDataJSON();
		calls.push({ method, body });
		if (method === "save") {
			state = { ...state, engine: body.query_engine, max_age_hours: body.max_age_hours };
		}
		if (method === "rebuild") state = { ...state, building: true };
		return route.fulfill({ json: { message: state } });
	});
	return calls;
}

async function open(page, initial) {
	await mockSettings(page);
	const calls = await mockWarehouse(page, initial);
	await page.goto("./");
	await page.getByRole("button", { name: "Settings" }).click();
	await expect(page.getByTestId("query-engine")).toBeVisible();
	return calls;
}

test.describe("query engine setting", () => {
	test("says which engine the dashboards read, and why it is not the one chosen", async ({ page }) => {
		await open(page, STALE);
		const status = page.getByTestId("query-engine-status");
		await expect(status).toContainText("Dashboards are reading MariaDB.");
		await expect(status).toContainText("2026-12-08 17:38");
		await expect(status).toContainText("The dashboards changed since the copy was built.");
	});

	test("choosing DuckDB enables Apply and sends the engine and age", async ({ page }) => {
		const calls = await open(page, MARIADB);
		const apply = page.getByRole("button", { name: "Apply" });
		await expect(apply).toBeDisabled();
		await page.getByTestId("query-engine").getByRole("combobox").click();
		await page.getByRole("option", { name: "DuckDB" }).click();
		await expect(apply).toBeEnabled();
		await apply.click();
		await expect(page.getByRole("button", { name: "Rebuild now" })).toBeEnabled();
		expect(calls.find((c) => c.method === "save").body).toEqual({
			query_engine: "DuckDB",
			max_age_hours: 26,
		});
	});

	test("Rebuild now starts a rebuild and shows it is running", async ({ page }) => {
		const calls = await open(page, STALE);
		await page.getByRole("button", { name: "Rebuild now" }).click();
		await expect(page.getByTestId("query-engine-status")).toContainText("Rebuilding now.");
		expect(calls.some((c) => c.method === "rebuild")).toBe(true);
	});

	test("Rebuild now is off while MariaDB is the engine", async ({ page }) => {
		await open(page, MARIADB);
		await expect(page.getByRole("button", { name: "Rebuild now" })).toBeDisabled();
	});
});
