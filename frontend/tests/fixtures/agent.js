import { expect } from "@playwright/test";

/**
 * One deterministic answer, served by intercepting the two requests
 * `src/agent.js:useAsk` makes. The question runs on Frappe Flow, so
 * `nakhoda.api.agent.ask` answers `{session, run}` and the client polls
 * `nakhoda.api.agent.get_answer` until the run leaves "running" (a verified query
 * is the one case `ask` finishes in a single call). Mocking the transport (not
 * the components, not the turn builder) keeps every assertion below a statement
 * about the shipped build: real `agent.js` mapping, real components, real
 * tokens - only the two HTTP responses are fixed.
 *
 * The finished payload is the contract in `nakhoda/ai/ask.py:answer`: the
 * model's `text`, its `model`, the last pipeline's `operations`, and that
 * pipeline re-run as the reader (`columns`, `rows`, `row_count`, ...).
 * `src/agent.js:buildTurn` reads the receipt and the Inspector off this one
 * payload; there is no `Nakhoda Agent Run` record to fetch any more.
 */
export const SESSION_NAME = "FLOW-SESSION-0001";
export const RUN_NAME = "FLOW-RUN-0001";
export const MODEL = "anthropic/claude-3-5-haiku";

export const SQL =
	"SELECT territory, SUM(grand_total) AS total FROM `tabSales Invoice` " +
	"WHERE docstatus = 1 AND territory IN ('Kenya','Tanzania','Uganda') GROUP BY territory";

export const OPERATIONS = [
	{ type: "source", doctype: "Sales Invoice" },
	{ type: "filter", expr: "docstatus == 1" },
	{ type: "summarize", measure: "grand_total", by: "territory" },
];

export const ASK_RESPONSE = {
	columns: ["Territory", "Invoices", "Total"],
	rows: [
		{ Territory: "Kenya", Invoices: 412, Total: 12400000 },
		{ Territory: "Tanzania", Invoices: 208, Total: 6100000 },
		{ Territory: "Uganda", Invoices: 96, Total: 2950000 },
	],
	row_count: 3,
	truncated: false,
	execution_time: 0.412,
	sql: SQL,
	operations: OPERATIONS,
	model: MODEL,
	run: RUN_NAME,
};

/** Two columns (label, measure), few enough rows - `nakhoda.agent.charts.pick`'s
 * eligibility shape, so `mockAgent(page, { ask: CHART_ASK_RESPONSE })` renders
 * the `Chart.vue` branch instead of the table one. */
export const CHART_ASK_RESPONSE = {
	columns: ["Territory", "Total"],
	rows: [
		{ Territory: "Kenya", Total: 12400000 },
		{ Territory: "Tanzania", Total: 6100000 },
		{ Territory: "Uganda", Total: 2950000 },
	],
	row_count: 3,
	truncated: false,
	execution_time: 0.412,
	sql: SQL,
	run: RUN_NAME,
	chart: {
		series: [
			{ label: "Kenya", value: 12400000 },
			{ label: "Tanzania", value: 6100000 },
			{ label: "Uganda", value: 2950000 },
		],
	},
};

/** Same shape as `ASK_RESPONSE`, plus `notice` - `nakhoda.engine.pipeline.notice`'s
 * real return shape when the asker's permissions narrowed the result (a flag,
 * no counts: Insights applies the filter itself), so
 * `mockAgent(page, { ask: NOTICE_ASK_RESPONSE })` renders the
 * `PermissionNotice.vue` branch. */
export const NOTICE_ASK_RESPONSE = {
	...ASK_RESPONSE,
	notice: { narrowed: true },
};

/** Same shape as `ASK_RESPONSE`, plus the model's assumptions. Assumptions are part of the
 * answer `text` (`nakhoda/ai/ask.py`, `src/agent.js`), not a structured list, so they render
 * as the answer's own text and `mockAgent(page, { ask: ASSUMPTIONS_ASK_RESPONSE })` shows them
 * there. */
export const ASSUMPTIONS_TEXT =
	"Assumed this fiscal year. Assumed returns are netted against revenue; excluding returns would give \u20b94.34 Cr instead.";
export const ASSUMPTIONS_ASK_RESPONSE = {
	...ASK_RESPONSE,
	text: ASSUMPTIONS_TEXT,
};

/** Route both agent endpoints. Call before `page.goto`. `ask` overrides the finished answer. */
export async function mockAgent(page, { ask = {} } = {}) {
	await page.route("**/api/v2/method/nakhoda.api.agent.ask**", (route) =>
		route.fulfill({ json: { data: { session: SESSION_NAME, run: RUN_NAME } } }),
	);
	await page.route("**/api/v2/method/nakhoda.api.agent.get_answer**", (route) =>
		route.fulfill({
			json: { data: { status: "done", session: SESSION_NAME, ...ASK_RESPONSE, ...ask } },
		}),
	);
}

/** An `ask()` payload with more rows than the answer table renders
 * (`agent.js:PREVIEW_ROWS` = 100). Shaped like the live payload that exposed
 * the need for the cap: a question the pipeline answered with a bare `source`
 * operation, so the whole table came back. */
export function bigAnswer(rowCount = 250) {
	return {
		columns: ["Invoice", "Customer", "Total"],
		rows: Array.from({ length: rowCount }, (_, i) => ({
			Invoice: `SINV-${String(i + 1).padStart(5, "0")}`,
			Customer: `Customer ${i + 1}`,
			Total: (i + 1) * 1000,
		})),
		row_count: rowCount,
		truncated: false,
		execution_time: 0.9,
		sql: SQL,
		run: RUN_NAME,
	};
}

/** Mocked answer on screen, asked the way a user asks it. `ask` overrides the default
 * finished answer (`get_answer`'s payload) for tests that need a different result shape. */
export async function askQuestion(page, question = "Revenue by territory this quarter", ask = {}) {
	await mockAgent(page, { ask });
	await page.goto("./");
	await page.locator("textarea.composer-input").fill(question);
	// The workbench sidebar also has an "Ask" navigation button; scope the click to the
	// main composer area so the selector is not ambiguous.
	await page.locator("main").getByRole("button", { name: /^Ask/ }).click();
	await expect(page.locator(".answer").first()).toBeVisible();
	await expect(page.locator('.answer [data-slot="list-row"]').first()).toBeVisible();
}

/** Mocked chart-eligible answer on screen - same flow as `askQuestion`, but
 * `ask.chart` makes `Turn.vue` render the `Chart.vue` branch instead of the
 * table one. */
export async function askChartQuestion(page, question = "Revenue by territory this quarter") {
	await mockAgent(page, { ask: CHART_ASK_RESPONSE });
	await page.goto("./");
	await page.locator("textarea.composer-input").fill(question);
	await page.locator("main").getByRole("button", { name: /^Ask/ }).click();
	await expect(page.locator(".answer").first()).toBeVisible();
	await expect(page.locator(".answer .chart").first()).toBeVisible();
}

/** Mocked answer-with-permission-notice on screen - same flow as `askQuestion`,
 * but `ask.notice` makes `Turn.vue` render the `PermissionNotice.vue` branch. */
export async function askNoticeQuestion(page, question = "Revenue by territory this quarter") {
	await mockAgent(page, { ask: NOTICE_ASK_RESPONSE });
	await page.goto("./");
	await page.locator("textarea.composer-input").fill(question);
	await page.locator("main").getByRole("button", { name: /^Ask/ }).click();
	await expect(page.locator(".answer").first()).toBeVisible();
	await expect(page.locator(".answer .perm-note").first()).toBeVisible();
}

/** Mocked answer whose `text` carries the model's own assumptions - same flow as
 * `askQuestion`, with `Turn.vue` rendering that text in the answer card. */
export async function askAssumptionsQuestion(page, question = "Revenue by territory this quarter") {
	await mockAgent(page, { ask: ASSUMPTIONS_ASK_RESPONSE });
	await page.goto("./");
	await page.locator("textarea.composer-input").fill(question);
	await page.locator("main").getByRole("button", { name: /^Ask/ }).click();
	await expect(page.locator(".answer").first()).toBeVisible();
	await expect(page.locator(".answer").first()).toContainText(ASSUMPTIONS_TEXT.split(".")[0]);
}

/** Open the single reused inspector on the first answer. */
export async function openInspector(page) {
	await page.getByRole("button", { name: /Inspect \d+ steps/ }).click();
	const inspector = page.locator(".inspector");
	await expect(inspector).toBeVisible();
	await expect(inspector.locator(".sql")).toBeVisible();
	return inspector;
}
