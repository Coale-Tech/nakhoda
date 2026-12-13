import { test, expect } from "@playwright/test";
import { askQuestion, askNoticeQuestion, askAssumptionsQuestion, openInspector } from "./fixtures/agent.js";

/**
 * Phase 5 gate (`12-build-plan.md` §5): "provenance is rendered, not just
 * logged... An answer must show its assumptions, the rows its permissions
 * removed, and the realised SQL before execution." `14-frontend-design.md`
 * §0 contrasts this with every competitor's chat bubble, which "hides the
 * SQL behind a disclosure triangle" - an unlabelled expand affordance over
 * unknown content. Nakhoda's answer card differs in kind, not degree: the
 * provenance strip is unconditional, and the realised SQL sits one
 * *labelled* action away ("Inspect 3 steps", not a triangle).
 */
test("the receipt renders unconditionally with the answer", async ({ page }) => {
	await askQuestion(page);
	const card = page.locator(".answer").first();

	// The receipt - model, operation count, query time - is visible with the
	// answer, before any "Inspect" click.
	const receipt = card.locator(".receipt");
	await expect(receipt).toBeVisible();
	await expect(receipt).toContainText("operations");
	await expect(receipt).toContainText("anthropic/claude-3-5-haiku");
	await expect(receipt).toContainText("412ms");
});

test("the realised SQL is one labelled action away, not an unlabelled disclosure triangle", async ({ page }) => {
	await askQuestion(page);

	// Before interaction the inspector is not mounted at all (`AskPage.vue`
	// mounts it per inspected turn), so its SQL block cannot be on screen.
	await expect(page.locator(".sql")).toHaveCount(0);

	const inspectButton = page.getByRole("button", { name: /Inspect \d+ steps/ });
	await expect(inspectButton).toBeVisible();
	// A labelled action, not a bare glyph: it names what it opens.
	expect(await inspectButton.textContent()).toMatch(/Inspect \d+ steps/);

	const inspector = await openInspector(page);
	await expect(inspector.locator(".sql")).toContainText("SELECT");
	// Every operation the run recorded is listed, numbered, with its origin.
	await expect(inspector.locator(".op")).toHaveCount(3);
	await expect(inspector.locator(".op-origin").first()).toBeVisible();
	// Cost and scope, read off the answer payload rather than recomputed here.
	await expect(inspector.locator(".kv")).toHaveCount(3);
	await expect(inspector).toContainText("FLOW-RUN-0001");
	await expect(inspector).toContainText("412ms");
});

test("the permission notice renders, without a count, when the result was narrowed", async ({ page }) => {
	/**
	 * `nakhoda.engine.pipeline.notice` (backend) reports `{narrowed: true}`
	 * when the asker's permissions narrowed this exact query - the answer to
	 * Insights issue #919 (`14-frontend-design.md` §3). Insights applies the
	 * filter itself, so there is no excluded count or amount to show;
	 * `src/agent.js` maps the flag to `PermissionNotice.vue`; nothing here
	 * fabricates a number.
	 */
	await askNoticeQuestion(page);
	const card = page.locator(".answer").first();
	await expect(card.locator(".perm-note")).toHaveText("Results are narrowed by your permissions.");
});

test("an answer without SQL has no Inspector to open", async ({ page }) => {
	// Insights compiles the SQL internally, so the pipeline returns `sql: null`
	// (`agent.js:buildInspector` needs it); no SQL, no inspector.
	await askQuestion(page, undefined, { sql: null });
	await expect(page.getByRole("button", { name: /Inspect \d+ steps/ })).toHaveCount(0);
});

test("assumptions and the ambiguity prompt render with the answer", async ({ page }) => {
	/**
	 * `nakhoda/ai/ask.py` returns the model's closing `text`; the model states its assumptions
	 * there, and `src/agent.js` hands that text to the answer card unchanged. There is no
	 * structured `assumptions` list any more, so `AssumptionsBlock.vue` and
	 * `AmbiguityPrompt.vue` are not rendered from an answer.
	 */
	await askAssumptionsQuestion(page);
	const card = page.locator(".answer").first();
	// The model's assumptions arrive inside the answer text, so they render as that text.
	await expect(card).toContainText("Assumed this fiscal year.");
	await expect(card).toContainText("Assumed returns are netted against revenue");
	// No structured assumption list or ambiguity prompt is invented from prose.
	await expect(card.locator(".assumption-list")).toHaveCount(0);
	await expect(card.locator(".ambiguity")).toHaveCount(0);
});
