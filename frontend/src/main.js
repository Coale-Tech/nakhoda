import { createApp } from "vue";
import { FrappeUI, frappeRequest } from "frappe-ui";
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
// render without an instance. `FrappeUI` installs the app-level injections the
// components and `useCall` expect.
app.use(router);
// `Pinia` is the global state layer for the workbench (dashboards, asks).
// It must be installed before any component reads a store.
app.use(createPinia());
// `socketio: false`: the plugin otherwise opens a socket.io connection to the
// bench's realtime port on boot and retries forever. Nothing in this app
// subscribes to realtime events, so the only thing it produced was a console
// error loop wherever that port isn't reachable.
// `createResource({ url: 'a.b.c' })` is fetched relative to the page without this;
// frappeRequest prefixes `/api/method/` (stock Insights sets the same in main.ts).
app.use(FrappeUI, { socketio: false, config: { resourceFetcher: frappeRequest } });
app.mount("#app");
