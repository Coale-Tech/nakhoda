import vue from "@vitejs/plugin-vue";
import path from "path";
import frappeui from "frappe-ui/vite";
import { defineConfig } from "vitest/config";

// Unit specs live beside the ported intelligence code in `src/`. `tests/` holds
// the Playwright E2E specs (`playwright.config.js`), which import
// `@playwright/test` and need a live server, so they are not collected here.
export default defineConfig({
	// `frappeui` resolves the `~icons/lucide/*` virtual imports frappe-ui's own
	// components use, exactly as `vite.config.js` does for the build.
	plugins: [frappeui({ frappeProxy: false, jinjaBootData: false, buildConfig: false }), vue()],
	test: {
		environment: "jsdom",
		globals: true,
		// jsdom ships no Web Storage under this Node; the persistence specs need one.
		setupFiles: ["./vitest.setup.ts"],
		include: ["src/**/*.spec.{ts,js}"],
		server: {
			deps: {
				// frappe-ui ships untranspiled ESM from src/; inline it so Vite, not
				// Node's resolver, loads it (as in the app build).
				inline: ["frappe-ui"],
			},
		},
	},
	resolve: {
		alias: {
			"@": path.resolve(__dirname, "src"),
			"frappe-ui/src": path.resolve(__dirname, "node_modules/frappe-ui/src"),
			// frappe-ui's utils/dayjs.js does a directory import of 'dayjs/esm';
			// Vite resolves it in a build, Node's ESM resolver in vitest does not.
			"dayjs/esm/plugin": path.resolve(__dirname, "node_modules/dayjs/esm/plugin"),
			"dayjs/esm": path.resolve(__dirname, "node_modules/dayjs/esm/index.js"),
		},
	},
});
