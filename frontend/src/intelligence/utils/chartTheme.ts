/**
 * Chart colour resolution for frappe-ui's chart components.
 *
 * `AxisChart`, `DonutChart` and `FunnelChart` wrap ECharts, which renders to a
 * canvas. Canvas cannot resolve CSS custom properties, so passing
 * `var(--app-accent)` into a chart `colors` array yields no colour at all: the
 * same silent-failure class as the dead `indigo-*` utilities.
 *
 * Reading the computed value at call time keeps one source of truth in
 * `src2/index.css` AND keeps the charts correct after a `[data-theme]` switch,
 * which a hardcoded hex array would not.
 *
 * Every colour below is drawn from the >= 3:1 non-text fill set, because a chart
 * series is a non-text graphic. Series must still be labelled: a legend or axis
 * label is what makes the chart readable without colour.
 */

/**
 * Theme tokens that are safe as chart series fills, ordered for distinguishability
 * (the Coale Insights order: accent, amber, green, red, strong accent, muted).
 *
 * `--app-info-fill` is deliberately absent: it resolves to the same colour as
 * `--app-accent`, so having both made `chartPalette(2)` return one colour twice.
 * Status hues appear here because this set is also the >= 3:1 non-text fill set;
 * every series must stay labelled, since a legend or axis label carries the
 * meaning, never the colour.
 */
const SERIES_TOKENS = [
  '--app-accent',
  '--app-warn-fill',
  '--app-pos-fill',
  '--app-neg-fill',
  '--app-accent-strong',
  '--app-muted-fill',
] as const

/** Fallbacks matched to the light theme's default values (`:root` in
 *  index.css), used before mount or in tests. */
const FALLBACKS: Record<string, string> = {
  '--app-accent': '#0070cc',
  '--app-accent-strong': '#005ca3',
  '--app-info-fill': '#0070cc',
  '--app-pos-fill': '#278f5e',
  '--app-warn-fill': '#db7706',
  '--app-neg-fill': '#cc2929',
  '--app-muted-fill': '#7c7c7c',
  '--app-card': '#ffffff',
  '--ink-gray-9': '#171717',
  '--ink-gray-5': '#666666',
  '--ink-gray-4': '#6e6e6e',
  '--outline-gray-2': '#e2e2e2',
  '--app-hairline': '#ededed',
}

/** Resolve a font-family token so canvas text matches the page typeface. */
export function themeFont(token: string): string {
  if (typeof document === 'undefined') return 'sans-serif'
  return getComputedStyle(document.documentElement).getPropertyValue(token).trim() || 'sans-serif'
}

/** Resolve one theme token to a literal colour ECharts can paint. */
export function themeColor(token: keyof typeof FALLBACKS | string): string {
  if (typeof document === 'undefined') return FALLBACKS[token] ?? '#0070cc'
  const value = getComputedStyle(document.documentElement).getPropertyValue(token).trim()
  return value || FALLBACKS[token] || '#0070cc'
}

/**
 * Ordered palette for multi-series charts.
 *
 *   <AxisChart :config="{ ...cfg, colors: chartPalette() }" />
 *
 * Accent first, so a single-series chart matches the rest of the app chrome
 * rather than introducing a sixth hue.
 */
export function chartPalette(count?: number): string[] {
  const all = SERIES_TOKENS.map(themeColor)
  return count ? all.slice(0, count) : all
}

/** Semantic pair for charts where one series is good and the other is bad. */
export function signedPalette(): string[] {
  return [themeColor('--app-pos-fill'), themeColor('--app-neg-fill')]
}

const HEX = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i

function rgb(color: string): [number, number, number] | null {
  const m = HEX.exec(color.trim())
  if (!m) return null
  const h = m[1].length === 3 ? [...m[1]].map((c) => c + c).join('') : m[1]
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as [number, number, number]
}

/** `fg` over `bg` at weight `t` (0..1) as an opaque hex; a non-hex token comes back unchanged. */
export function mixColor(fg: string, bg: string, t: number): string {
  const a = rgb(fg)
  const b = rgb(bg)
  if (!a || !b) return fg
  const c = a.map((v, i) => Math.round(v * t + b[i] * (1 - t)))
  return `#${c.map((v) => v.toString(16).padStart(2, '0')).join('')}`
}

/** `color` as an rgba() with the given alpha; a non-hex token comes back unchanged. */
export function alphaColor(color: string, alpha: number): string {
  const c = rgb(color)
  return c ? `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${alpha})` : color
}

/**
 * The inks scenarios are drawn in, resolved at call time so a theme switch is
 * followed. Actual is the accent, prior year the muted grey (opaque, so the in-bar
 * label contrast maths keep working). Fill pattern still tells plan and forecast
 * apart from actual.
 */
export function scenarioInks() {
  const dark = themeColor('--app-accent')
  const mid = themeColor('--app-muted-fill')
  return { dark, lightFill: mid, lightLine: mid }
}
