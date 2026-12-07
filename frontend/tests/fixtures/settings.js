/**
 * Mocks for `useSettings.js` - GET returns a fixed row, PUT echoes back
 * whatever body it was sent, so a save round-trips through the same
 * component code a real PUT would exercise.
 */
export const SETTINGS_ROW = {
	name: "Nakhoda Settings",
	max_rows: 100000,
	cache_ttl: 3600,
	strict_columns: 0,
	quota_reset_schedule: "Daily",
	daily_ai_quota: 100,
	ai_quota_used: 12,
	last_ai_answer: "2026-08-15 09:30:00",
};

/** What `nakhoda.api.ai.status` reports for `SETTINGS_ROW`. */
export const AI_STATUS = {
	quota_used: SETTINGS_ROW.ai_quota_used,
	daily_quota: SETTINGS_ROW.daily_ai_quota,
	unlimited: false,
	last_answer: SETTINGS_ROW.last_ai_answer,
};

const skill = (name) => ({ name: `nakhoda/${name}`, description: `${name} playbook` });

/** What `nakhoda.api.agents.list_agents` returns: two models, a Tax agent and a bare General one. */
export const AGENTS = {
	model: "ChatGPT",
	models: [
		{ name: "ChatGPT", title: "ChatGPT", model_id: "chatgpt/gpt-5.6-terra" },
		{ name: "Claude", title: "Claude", model_id: "anthropic/claude-sonnet-5" },
	],
	agents: [
		{
			dashboard_type: "Tax",
			agent: "nakhoda/Tax Intelligence",
			title: "Tax Intelligence Agent",
			synced: true,
			enabled: true,
			model: "ChatGPT",
			skills: [skill("tax")],
			guidance: "Quote KES.",
		},
		{
			dashboard_type: "General",
			agent: "nakhoda/General Intelligence",
			title: "General Intelligence Agent",
			synced: true,
			enabled: true,
			model: "ChatGPT",
			skills: [],
			guidance: "",
		},
	],
};

/** Mock the Nakhoda Settings document endpoint. Call before `page.goto`. */
export async function mockSettings(page) {
	const row = { ...SETTINGS_ROW };
	await page.route("**/document/Nakhoda*Settings**", async (route) => {
		if (route.request().method() === "GET") {
			return route.fulfill({ json: { data: row } });
		}
		if (route.request().method() === "PUT") {
			const body = route.request().postDataJSON();
			return route.fulfill({ json: { data: { ...row, ...body } } });
		}
		return route.continue();
	});
}

/**
 * Mock the AI Model and Agents tabs' calls. Returns the bodies sent to the write endpoints, so a
 * test can assert what a click asked the server to do.
 */
export async function mockAgents(page, { agents = AGENTS } = {}) {
	const writes = [];
	await page.route("**/api/method/nakhoda.api.ai.status**", (route) =>
		route.fulfill({ json: { message: AI_STATUS } }),
	);
	// frappe-ui `call` POSTs reads too, so the endpoint name is what tells a read from a write
	await page.route("**/api/method/nakhoda.api.agents.*", (route) => {
		const method = route.request().url().split("nakhoda.api.agents.")[1].split("?")[0];
		if (method === "list_agents") return route.fulfill({ json: { message: agents } });
		writes.push({ url: method, body: route.request().postDataJSON() });
		return route.fulfill({ json: { message: null } });
	});
	return writes;
}
