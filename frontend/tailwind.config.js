import frappeUIPreset from "frappe-ui/tailwind";

/**
 * The frappe-ui preset owns every design token this app uses - the semantic
 * `ink-*`/`surface-*`/`outline-*` colour ramps, the `text-*`/`text-p-*` type
 * scales, radii, elevations and the `lucide-*` icon classes. It replaces the
 * hand-copied espresso variables this frontend shipped before
 * (`src/assets/tokens.css`), so there is exactly one source for a colour and
 * dark mode flips with `[data-theme="dark"]` for free.
 *
 * `content` must list frappe-ui's own source: Tailwind v3 reads `content`
 * only from the top-level config and silently ignores a preset's, so without
 * these globs every class used *inside* a frappe-ui component is purged.
 *
 * `spacing['7.5']` is the one addition. Insights' sidebar rows and inline
 * editors are `h-7.5` (30px) - a step Tailwind's default scale does not define
 * above 3.5, and one the frappe-ui preset's own gap-filling skips because it
 * only walks whole integers (`tailwind/preset.js`). Without it `h-7.5` compiles
 * to nothing and every ported row silently collapses to its content height, so
 * the class has to exist for the geometry to be real rather than approximate.
 *
 * @type {import('tailwindcss').Config}
 */
export default {
	presets: [frappeUIPreset],
	theme: {
		extend: {
			spacing: { 7.5: "1.875rem" },
			// frappe-ui 1.x removed the named radius aliases, so `rounded-lg` (334 uses here)
			// compiled to nothing and every panel drew square. Same map as frappe-ui's
			// tokens-v2 codemod: sm 4px, md 10px, lg 12px, xl 16px, bare 8px.
			borderRadius: {
				DEFAULT: "var(--radius-4)",
				sm: "var(--radius-1)",
				md: "var(--radius-5)",
				lg: "var(--radius-6)",
				xl: "var(--radius-7)",
				"2xl": "var(--radius-8)",
			},
			// The preset defines `ink-*` for text only, so `bg-ink-gray-N` compiled to
			// nothing and every bar, zero line and marker that used it drew invisibly.
			backgroundColor: {
				"ink-gray-5": "var(--ink-gray-5)",
				"ink-gray-8": "var(--ink-gray-8)",
				"ink-gray-9": "var(--ink-gray-9)",
			},
			// The intelligence dashboards' semantic colours. `extend`, never a
			// replacement: the frappe-ui preset sets `theme.colors` wholesale, and
			// overwriting it makes families like `indigo` silently emit zero CSS.
			// Values are the custom properties in `src/intelligence/styles.css`,
			// which flip with `[data-theme="dark"]`, so no call site needs `dark:`.
			colors: {
				canvas: "var(--app-canvas)",
				card: "var(--app-card)",
				accent: {
					DEFAULT: "var(--app-accent)",
					strong: "var(--app-accent-strong)",
					soft: "var(--app-accent-soft)",
				},
				highlight: "var(--app-highlight)",
				// Text-safe status (WCAG AA on canvas and card).
				pos: "var(--app-pos)",
				warn: "var(--app-warn)",
				neg: "var(--app-neg)",
				// Non-text fills for bars, series, indicators (3:1 graphics threshold).
				"pos-fill": "var(--app-pos-fill)",
				"warn-fill": "var(--app-warn-fill)",
				"neg-fill": "var(--app-neg-fill)",
				"info-fill": "var(--app-info-fill)",
				"muted-fill": "var(--app-muted-fill)",
				"neg-wash": "var(--app-neg-wash)",
				"warn-wash": "var(--app-warn-wash)",
				"pos-wash": "var(--app-pos-wash)",
			},
			screens: {
				// Six KPI cards across need ~1400px: below it exact nine-digit money figures truncate.
				wide: "1400px",
			},
		},
	},
	content: [
		"./index.html",
		"./src/**/*.{vue,js,ts,jsx,tsx}",
		"./node_modules/frappe-ui/src/**/*.{vue,js,ts,jsx,tsx}",
		"./node_modules/frappe-ui/frappe/**/*.{vue,js,ts,jsx,tsx}",
	],
};
