// X7: currency and number format come from the site. A currency symbol or code in executable dashboard
// code relabels every figure on a site that reports in something else.
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const ROOT = __dirname
const SKIP_DIRS = new Set(['__fixtures__'])
// Reasoned exceptions: the locale table keyed by code, the formatter default that callers override with '',
// and the agent-text rewriter that turns a stray rupee sign into the site currency.
const ALLOWED = new Set(['utils/format.ts', 'composables/useCurrency.ts', 'pages/TaxIntelligence.vue'])

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n)
    if (statSync(p).isDirectory()) return SKIP_DIRS.has(n) ? [] : files(p)
    return /\.(vue|ts)$/.test(n) && !/\.(spec|d)\.ts$/.test(n) ? [p] : []
  })
}

const code = (s: string) =>
  s
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/(^|[^:])\/\/.*$/gm, '$1')

describe('currency is never written into dashboard code', () => {
  const offenders = files(ROOT)
    .filter((f) => !ALLOWED.has(f.slice(ROOT.length + 1)))
    .filter((f) => /[₹€£]|['"`](KES|USD|INR|ZMW|Rs\.?)['"`]|\b(KES|USD|INR|ZMW) \$\{/.test(code(readFileSync(f, 'utf8'))))
    .map((f) => f.slice(ROOT.length + 1))
  it('has no symbol or code literal outside the reasoned exceptions', () => expect(offenders).toEqual([]))
})
