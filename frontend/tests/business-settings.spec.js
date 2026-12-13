import { expect, test } from "@playwright/test";
import { mockSettings } from "./fixtures/settings.js";

/**
 * The Finance and reports tab: executive report recipients, finance parameters and cost
 * benchmarks, saved through `nakhoda.api.business_settings`. What is graded: a stored blank shows
 * as an empty box and is sent back as `null` (never an invented 0), one Save sends the whole tab,
 * a refusal leaves what was typed and lists the reasons, and unsaved edits survive a tab switch.
 */
const STORED = {
	executive_report_recipients: "cfo@example.com",
	corporate_tax_rate: 25,
	roce_target: null,
	fixed_cost_centers: "Main - JKM",
	variable_cost_centers: "",
	gp_salary_ideal: 3,
	gp_salary_risky: 1.5,
	np_salary_ideal: 1,
	np_salary_risky: 0.3,
	fixed_cost_np_ideal: 0.5,
	fixed_cost_np_risky: 1.5,
	fixed_cost_gp_ideal: 0.4,
	fixed_cost_gp_risky: 0.8,
	marketing_pct_ideal: 8,
	marketing_pct_risky: 15,
	training_pct_ideal: 3,
	training_pct_risky: 6,
	incentive_pct_ideal: 5,
	incentive_pct_risky: 10,
	rent_pct_ideal: 8,
	rent_pct_risky: 15,
	electricity_pct_ideal: 3,
	electricity_pct_risky: 6,
	salary_cost_keywords: "Salary\nPayroll",
	marketing_cost_keywords: "",
	training_cost_keywords: "Training",
	incentive_cost_keywords: "Bonus",
	rent_cost_keywords: "Rent",
	electricity_cost_keywords: "Power",
};

const serverMessages = (...messages) =>
	JSON.stringify(messages.map((message) => JSON.stringify({ message, indicator: "red" })));

/** Mock the endpoints; `refuse` makes the next saves fail with those reasons. Returns what was saved. */
async function mockBusiness(page, { refuse = null } = {}) {
	const saves = [];
	let state = { ...STORED };
	await page.route("**/api/method/nakhoda.api.business_settings.*", (route) => {
		const method = route.request().url().split("business_settings.")[1].split("?")[0];
		if (method === "get_settings") return route.fulfill({ json: { message: state } });
		const { values } = route.request().postDataJSON();
		saves.push(values);
		if (refuse) {
			return route.fulfill({
				status: 417,
				json: { exc_type: "ValidationError", _server_messages: serverMessages(...refuse, "Settings were not saved.") },
			});
		}
		state = { ...state, ...values };
		return route.fulfill({ json: { message: state } });
	});
	return saves;
}

async function open(page, options) {
	await mockSettings(page);
	const saves = await mockBusiness(page, options);
	await page.goto("./");
	await page.getByRole("button", { name: "Settings" }).click();
	await page.getByRole("button", { name: "Finance and reports" }).click();
	await expect(page.getByRole("heading", { name: "Finance and reports" })).toBeVisible();
	return saves;
}

test.describe("settings: Finance and reports", () => {
	test("shows the three sections with the stored values, and a stored blank as empty", async ({ page }) => {
		await open(page);
		for (const section of ["executive-reports", "finance-parameters", "cost-benchmarks"]) {
			await expect(page.locator(`[data-section="${section}"]`)).toBeVisible();
		}
		await expect(page.getByLabel("Recipients")).toHaveValue("cfo@example.com");
		await expect(page.getByLabel("Corporate tax rate (%)")).toHaveValue("25");
		await expect(page.getByLabel("ROCE target (%)")).toHaveValue("");
		await expect(page.getByLabel("Fixed cost centers")).toHaveValue("Main - JKM");
		await expect(page.getByLabel("Gross profit / salary, ideal")).toHaveValue("3");
		await expect(page.getByLabel("Gross profit / salary, risky")).toHaveValue("1.5");
		await expect(page.getByLabel("Salary and payroll accounts")).toHaveValue("Salary\nPayroll");
		await expect(page.getByRole("button", { name: "Save" })).toBeDisabled();
	});

	test("an edit enables Save, saving sends the whole tab with blanks as null and disables Save again", async ({ page }) => {
		const saves = await open(page);
		const save = page.getByRole("button", { name: "Save" });
		await page.getByLabel("Recipients").fill("cfo@example.com\nceo@example.com");
		await page.getByLabel("ROCE target (%)").fill("18");
		await expect(save).toBeEnabled();
		await expect(page.getByText("Unsaved changes")).toBeVisible();

		await save.click();
		await expect(save).toBeDisabled();
		expect(saves).toHaveLength(1);
		expect(saves[0]).toMatchObject({
			executive_report_recipients: "cfo@example.com\nceo@example.com",
			roce_target: 18,
			corporate_tax_rate: 25,
			variable_cost_centers: "",
		});
		await expect(page.getByLabel("ROCE target (%)")).toHaveValue("18");
	});

	test("clearing a number is sent as null, not 0", async ({ page }) => {
		const saves = await open(page, { refuse: ["Corporate tax rate needs a number."] });
		await page.getByLabel("Corporate tax rate (%)").fill("");
		await page.getByRole("button", { name: "Save" }).click();
		await expect.poll(() => saves.length).toBe(1);
		expect(saves[0].corporate_tax_rate).toBeNull();
	});

	test("a refusal lists every reason, keeps what was typed and leaves Save enabled", async ({ page }) => {
		await open(page, { refuse: ["ROCE target must be between 0 and 100.", "Not an email address: nope"] });
		await page.getByLabel("ROCE target (%)").fill("150");
		await page.getByLabel("Recipients").fill("nope");
		await page.getByRole("button", { name: "Save" }).click();

		const problems = page.getByTestId("business-settings-problems");
		await expect(problems).toContainText("Nothing was saved.");
		await expect(problems).toContainText("ROCE target must be between 0 and 100.");
		await expect(problems).toContainText("Not an email address: nope");
		await expect(problems).not.toContainText("Settings were not saved.");
		await expect(page.getByLabel("ROCE target (%)")).toHaveValue("150");
		await expect(page.getByLabel("Recipients")).toHaveValue("nope");
		await expect(page.getByRole("button", { name: "Save" })).toBeEnabled();
	});

	test("Discard puts back the stored values", async ({ page }) => {
		await open(page);
		await page.getByLabel("Corporate tax rate (%)").fill("40");
		await page.getByRole("button", { name: "Discard" }).click();
		await expect(page.getByLabel("Corporate tax rate (%)")).toHaveValue("25");
		await expect(page.getByRole("button", { name: "Save" })).toBeDisabled();
	});

	test("unsaved edits survive switching to another tab and back", async ({ page }) => {
		await open(page);
		await page.getByLabel("Corporate tax rate (%)").fill("40");
		await page.getByRole("button", { name: "Permissions" }).click();
		await expect(page.getByText("Fail On Unreadable Columns")).toBeVisible();
		await page.getByRole("button", { name: "Finance and reports" }).click();
		await expect(page.getByLabel("Corporate tax rate (%)")).toHaveValue("40");
		await expect(page.getByRole("button", { name: "Save" })).toBeEnabled();
	});

	test("a load failure says so instead of showing empty fields", async ({ page }) => {
		await mockSettings(page);
		await page.route("**/api/method/nakhoda.api.business_settings.*", (route) =>
			route.fulfill({ status: 403, json: { exc_type: "PermissionError", _server_messages: serverMessages("No permission") } }),
		);
		await page.goto("./");
		await page.getByRole("button", { name: "Settings" }).click();
		await page.getByRole("button", { name: "Finance and reports" }).click();
		await expect(page.getByText("Could not load these settings.")).toBeVisible();
		await expect(page.getByLabel("Recipients")).toHaveCount(0);
	});
});
