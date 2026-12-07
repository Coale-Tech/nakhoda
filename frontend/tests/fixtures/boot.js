/**
 * The site's `System Settings.time_zone`, as `www/_nakhoda.py` ships it in
 * boot. Offset from the browser's pinned zone (`playwright.config.js`) on
 * purpose: reading a naive site timestamp as browser-local would render
 * relative times visibly wrong.
 */
export const SITE_TIME_ZONE = "Asia/Kolkata";

/**
 * A `/api/v2` error exactly as Frappe sends one: the message lives in
 * `errors[0]`, and `frappe-ui`'s fetch layer reads it from there
 * (`useFrappeFetch.ts:89-109`). A v1-shaped `{exception, message}` body parses
 * as no error at all, leaving components with the bare HTTP reason phrase -
 * so a fixture in the wrong shape silently grades the wrong string.
 */
export function frappeError(type, message, status = 417) {
	return {
		status,
		json: { errors: [{ type, message, title: "Message", indicator: "red" }] },
	};
}

/**
 * Stub the Jinja boot payload, which Playwright never gets: it serves the built
 * bundle statically with no renderer. The one key the SPA reads is `time_zone`
 * (`useTimestamp.js`); pass `null` to render a page that never received it, so
 * `timeAgo` falls back to browser-local.
 */
export async function mockBoot(page, { timeZone = SITE_TIME_ZONE } = {}) {
	await page.addInitScript((zone) => {
		window.boot = {
			csrf_token: "test",
			site_name: "test",
			user: { name: "test@example.com", full_name: "Test User" },
			...(zone ? { time_zone: zone } : {}),
		};
	}, timeZone);
}
