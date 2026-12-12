import { createApp } from "vue";
import { FrappeUI, frappeRequest, setConfig } from "frappe-ui";
import { createPinia } from "pinia";
import router from "./router";
import App from "./App.vue";
import "./style.css";
// Applies `<html data-theme>` (OS preference, or the saved choice) before the
// first render so Ask, Dashboards and the intelligence pages all share one theme.
import "./intelligence/composables/useTheme";

// Keyboard-only focus rings for tab strips (`intelligence/styles.css`): headless-ui
// re-focuses a clicked tab by script, which Chrome counts as :focus-visible.
const root = document.documentElement;
document.addEventListener("keydown", () => (root.dataset.input = "keyboard"), true);
document.addEventListener("pointerdown", () => delete root.dataset.input, true);

const app = createApp(App);
// `router` first: frappe-ui's <Button> injects Symbol(router) and warns on every
// render without an instance.
app.use(router);
// `Pinia` is the global state layer for the workbench (dashboards, asks).
// It must be installed before any component reads a store.
app.use(createPinia());
// frappe-ui 1.x opens no socket and takes no plugin `config`; `setConfig` is the
// only entry point. Without the fetcher, `createResource({ url: 'a.b.c' })` is
// fetched relative to the page; frappeRequest prefixes `/api/method/`.
setConfig("resourceFetcher", frappeRequest);
app.use(FrappeUI);
app.mount("#app");
