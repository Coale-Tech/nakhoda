import { createRouter, createWebHistory } from "vue-router";
import AskPage from "./pages/AskPage.vue";
import { intelligenceRoutes } from "./intelligence/routes";
import { INTELLIGENCE_DASHBOARDS } from "./intelligence/helpers/dashboards";

/**
 * History base is `/nakhoda` when the Frappe www route serves the SPA, but
 * Vite preview serves the built bundle at `/assets/nakhoda/frontend/` and the
 * tests use that URL. If `window.location.pathname` is under the asset base,
 * use the asset base as the router base so client-side pushes stay inside the
 * preview server; otherwise use the production `/nakhoda` base.
 */
const assetBase = import.meta.env.BASE_URL; // e.g. /assets/nakhoda/frontend/
const currentPath = window.location.pathname || "/nakhoda";
const isPreview = currentPath.startsWith(assetBase) && assetBase !== "/nakhoda/";
export const HISTORY_BASE = isPreview ? assetBase : "/nakhoda";

/**
 * Ask and the Coale intelligence dashboards (`intelligence/routes.js`).
 * Workbooks, Queries and Data Sources live in stock Frappe Insights, reached by
 * a plain link. A router is not optional even so: frappe-ui's
 * `<Button>` injects `Symbol(router)` and warns on every render without one,
 * and `Button :route` / `ListRow :to` only work with an instance installed.
 *
 * `/nakhoda` is the Frappe www route that serves this SPA
 * (`nakhoda/www/_nakhoda.py`), so it is the history base - not `/`.
 */
export const router = createRouter({
	history: createWebHistory(HISTORY_BASE),
	routes: [
		{ path: "/", name: "Ask", component: AskPage, meta: { label: "Ask", icon: "lucide-message-circle" } },
		...intelligenceRoutes,
		{ path: "/:pathMatch(.*)*", redirect: "/" },
	],
});

export default router;

// Intelligence dashboards are KeepAlive'd, so a title set in `setup` would run
// once and later views would inherit it; set it per navigation from the registry.
router.afterEach((to) => {
	const dashboard = INTELLIGENCE_DASHBOARDS.find((d) => d.route === to.name);
	document.title = dashboard ? `${dashboard.label} | Nakhoda` : "Nakhoda";
});

// A tab opened before a build still points at chunk hashes the build deleted
// (`emptyOutDir`), so a lazy route import 404s and the click does nothing. Reload
// onto the target once; the flag stops a genuinely missing chunk looping.
router.onError((err, to) => {
	if (!/dynamically imported module|importing a module script|Unable to preload/i.test(String(err?.message))) return;
	if (sessionStorage.getItem("chunk-reload") === to.fullPath) return;
	sessionStorage.setItem("chunk-reload", to.fullPath);
	window.location.assign(router.resolve(to.fullPath).href);
});
router.afterEach(() => sessionStorage.removeItem("chunk-reload"));
