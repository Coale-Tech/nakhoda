import { expect, test } from "@playwright/test";
import { mockAgents, mockSettings, SETTINGS_ROW } from "./fixtures/settings.js";

/**
 * Settings is a dialog opened from `AppSidebar.vue`'s footer link, not a
 * routed page - mirrors Insights, whose own settings screen has no URL of
 * its own either. Every test opens it the same way: land on any page, click
 * the "Settings" trigger, wait for its General tab (the default active tab).
 */
async function openSettings(page) {
	await page.goto("./");
	await page.getByRole("button", { name: "Settings" }).click();
	await expect(page.getByText("Max Rows Returned")).toBeVisible();
}

/** Open a tab that reads the agents endpoint, with its calls mocked. */
async function openTab(page, tab, heading, options) {
	await mockSettings(page);
	const writes = await mockAgents(page, options);
	await openSettings(page);
	await page.getByRole("button", { name: tab }).click();
	await expect(page.getByRole("heading", { name: heading })).toBeVisible();
	return writes;
}

test.describe("settings", () => {
	test("loads current limits and permission fields", async ({ page }) => {
		await mockSettings(page);
		await openSettings(page);
		const maxRows = page.locator("input[type='number']").first();
		await expect(maxRows).toHaveValue(String(SETTINGS_ROW.max_rows));
	});

	test("editing a field enables Save, saving persists it and disables Save again", async ({ page }) => {
		await mockSettings(page);
		await openSettings(page);

		const saveButton = page.getByRole("button", { name: "Save" });
		await expect(saveButton).toBeDisabled();

		const maxRows = page.locator("input[type='number']").first();
		await maxRows.fill("250000");
		await maxRows.blur();
		await expect(saveButton).toBeEnabled();

		await saveButton.click();
		await expect(saveButton).toBeDisabled();
	});

	test("the Permissions tab switches without losing the General tab's state", async ({ page }) => {
		await mockSettings(page);
		await openSettings(page);

		const maxRows = page.locator("input[type='number']").first();
		await maxRows.fill("250000");
		await maxRows.blur();

		await page.getByRole("button", { name: "Permissions" }).click();
		await expect(page.getByText("Fail On Unreadable Columns")).toBeVisible();

		await page.getByRole("button", { name: "General" }).click();
		await expect(maxRows).toHaveValue("250000");
	});

	test("Appearance switches the theme at once and keeps it after a reload", async ({ page }) => {
		await mockSettings(page);
		await page.emulateMedia({ colorScheme: "light" });
		await openSettings(page);
		const theme = () => page.evaluate(() => document.documentElement.dataset.theme);
		await expect.poll(theme).toBe("light");

		await page.getByRole("radio", { name: "Dark" }).click();
		await expect.poll(theme).toBe("dark");
		await page.reload();
		await expect.poll(theme).toBe("dark");

		await openSettings(page);
		await page.getByRole("radio", { name: "System" }).click();
		await expect.poll(theme).toBe("light");
		expect(await page.evaluate(() => localStorage.getItem("nakhoda:theme"))).toBeNull();
	});

	test("the old dead 'Model Provider' field stays gone", async ({ page }) => {
		await mockSettings(page);
		await openSettings(page);
		await expect(page.getByText("Model Provider")).toHaveCount(0);
	});
});

test.describe("settings: AI Model", () => {
	test("shows the model every agent runs on and the usage", async ({ page }) => {
		await openTab(page, "AI Model", "AI Model");
		await expect(page.getByRole("combobox").first()).toContainText("ChatGPT");
		await expect(page.getByText("12 / 100")).toBeVisible();
	});

	test("choosing another model applies it to every agent", async ({ page }) => {
		const writes = await openTab(page, "AI Model", "AI Model");
		const apply = page.getByRole("button", { name: "Use for all agents" });
		await expect(apply).toBeDisabled();
		await page.getByRole("combobox").first().click();
		await page.getByRole("option", { name: /Claude/ }).click();
		await apply.click();
		await expect.poll(() => writes).toEqual([{ url: "set_model", body: { model: "Claude" } }]);
	});

	test("with no model enabled it says where to add one", async ({ page }) => {
		await openTab(page, "AI Model", "AI Model", { agents: { model: null, models: [], agents: [] } });
		await expect(page.getByRole("link", { name: "Flow Model" })).toBeVisible();
		await expect(page.getByRole("button", { name: "Use for all agents" })).toHaveCount(0);
	});

	test("the provider blocks are gone", async ({ page }) => {
		await openTab(page, "AI Model", "AI Model");
		await expect(page.getByText("OpenRouter")).toHaveCount(0);
	});
});

test.describe("settings: Agents", () => {
	test("lists each dashboard agent with its skills", async ({ page }) => {
		await openTab(page, "Agents", "Agents");
		const tax = page.locator("[data-agent='Tax']");
		await expect(tax.getByText("Tax Intelligence Agent")).toBeVisible();
		await expect(tax.getByText("1 skill", { exact: true })).toBeVisible();
		await expect(tax.getByText("tax", { exact: true })).toBeVisible();
		await expect(page.locator("[data-agent='General']").getByText("0 skills")).toBeVisible();
	});

	test("saving guidance sends it for that dashboard only", async ({ page }) => {
		const writes = await openTab(page, "Agents", "Agents");
		const tax = page.locator("[data-agent='Tax']");
		const save = tax.getByRole("button", { name: "Save guidance" });
		await expect(save).toBeDisabled();
		await tax.locator("textarea").fill("Quote KES. File by the 20th.");
		await save.click();
		await expect
			.poll(() => writes)
			.toEqual([{ url: "update_agent", body: { dashboard_type: "Tax", guidance: "Quote KES. File by the 20th." } }]);
	});
});
