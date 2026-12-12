import { describe, expect, it } from 'vitest'
import { semanticColors } from 'frappe-ui/tailwind/tokens'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
const css = readFileSync(resolve(process.cwd(), 'src/intelligence/styles.css'), 'utf8')

/**
 * Locks the text tokens at 4.5:1 (WCAG 1.4.3) on the surfaces text sits on, in both
 * themes, measured on the real values: the hex written in styles.css against
 * frappe-ui's own oklch surface tokens. The tint surfaces (g3 and the pale
 * red/amber/blue washes) are out of scope on purpose: they are for fills.
 */
type Theme = 'light' | 'dark'

function block(selector: string): string {
  const start = css.indexOf(`${selector} {`)
  return css.slice(start, css.indexOf('}', start))
}

function tokens(theme: Theme): Record<string, string> {
  const out: Record<string, string> = {}
  for (const [, name, value] of block(theme === 'light' ? ':root' : "[data-theme='dark']").matchAll(
    /(--[\w-]+):\s*(#[0-9a-f]{6})/gi,
  )) {
    out[name] = value
  }
  return out
}

const lin = (c: number) => {
  const s = c / 255
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
}
function luminance(rgb: number[]): number {
  return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2])
}
function oklchToRgb(value: string): number[] {
  const m = value.match(/oklch\(([\d.]+)\s+([\d.]+)\s+([\d.]+)\)/)
  if (!m) throw new Error(`unsupported colour ${value}`)
  const [L, C, h] = [+m[1], +m[2], (+m[3] * Math.PI) / 180]
  const a = C * Math.cos(h)
  const b = C * Math.sin(h)
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
  const mm = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
  const lrgb = [
    4.0767416621 * l - 3.3077115913 * mm + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * mm - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * mm + 1.707614701 * s,
  ]
  return lrgb.map((x) => {
    const c = Math.min(1, Math.max(0, x))
    return Math.round((c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055) * 255)
  })
}
const hexToRgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))
function ratio(a: number[], b: number[]): number {
  const [x, y] = [luminance(a), luminance(b)]
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}

const SURFACES = ['base', 'gray-1', 'gray-2'] as const
const TEXT = ['--ink-gray-4', '--ink-gray-5', '--app-accent-strong', '--app-pos', '--app-warn', '--app-neg']

describe.each(['light', 'dark'] as Theme[])('%s theme', (theme) => {
  const t = tokens(theme)
  const surfaces = (semanticColors as Record<Theme, { surface: Record<string, string> }>)[theme].surface

  it.each(TEXT)('%s reaches 4.5:1 on white, canvas and the grey wells', (name) => {
    expect(t[name], `${name} must be a hex in styles.css`).toBeDefined()
    for (const surface of SURFACES) {
      expect(ratio(hexToRgb(t[name]), oklchToRgb(surfaces[surface])), `${name} on ${surface}`).toBeGreaterThanOrEqual(4.5)
    }
  })

  it('keeps the focus ring at 3:1 (WCAG 1.4.11) on those surfaces', () => {
    for (const surface of SURFACES) {
      expect(ratio(hexToRgb(t['--app-accent']), oklchToRgb(surfaces[surface]))).toBeGreaterThanOrEqual(3)
    }
  })
})
