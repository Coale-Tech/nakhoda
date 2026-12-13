import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * L5 of docs/design/dashboard-test-map.md: every dashboard source file is held to the same
 * visual conventions, so a new page cannot drift. One test per (dashboard, file, rule); a
 * failure names the file and the offending lines.
 */
const ROOT = join(process.cwd(), 'src/intelligence')

const walk = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? walk(join(dir, e.name)) : e.name.endsWith('.vue') ? [join(dir, e.name)] : [],
  )

/** Dashboard that owns a file; shared components are checked too, under "shared". */
const owner = (rel: string): string => {
  const rules: [RegExp, string][] = [
    [/pages\/(ExecutiveDashboard|ExecutiveReports|BoardPresentationMode|PresentationSlide|CrossDashboardSearch|AIInsights)\./, 'executive'],
    [/pages\/(RevenueCustomerIntelligence|RevenueSections|CustomerSections|CustomerDetail)\./, 'revenue-customers'],
    [/pages\/FinancialIntelligence\.|components\/(financial|strategic-finance)\//, 'financial'],
    [/pages\/TaxIntelligence\./, 'tax'],
    [/pages\/ProcurementIntelligence\./, 'procurement'],
    [/pages\/PriceIntelligence\./, 'price'],
    [/pages\/InventoryIntelligence\./, 'inventory'],
    [/pages\/ManufacturingIntelligence\./, 'manufacturing'],
    [/pages\/MarketingCRMIntelligence\.|components\/LeadWinProbability\./, 'marketing'],
    [/pages\/HRIntelligence\./, 'hr'],
    [/pages\/ESGIntelligence\./, 'esg'],
    [/pages\/RiskIntelligence\.|components\/LedgerAnomalies\./, 'risk'],
    [/pages\/MachineLearning\./, 'machine_learning'],
  ]
  return rules.find(([re]) => re.test(rel))?.[1] ?? 'shared'
}

/** Drop comments so a rule never fires on prose the user cannot see. */
const strip = (src: string) =>
  src
    .replace(/<!--[\s\S]*?-->/g, (m) => m.replace(/[^\n]/g, ' '))
    .replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, ' '))
    .replace(/(^|[^:'"`])\/\/.*$/gm, '$1')

const hits = (src: string, re: RegExp) =>
  strip(src)
    .split('\n')
    .map((l, i) => (re.test(l) ? `${i + 1}: ${l.trim().slice(0, 100)}` : ''))
    .filter(Boolean)

// Two or more Capitalised words in a visible label ("Win Probability"). Acronyms, "Aging (FIFO)" and brand names pass.
const TITLE_CASE = /\blabel: '[A-Z][a-z]+( [A-Z][a-z]+)+'/
const ALLOWED_TITLE_CASE = /'(Last \d+ Months?|Current FY)'/

type Rule = { id: string; name: string; bad: (src: string) => string[] }
const RULES: Rule[] = [
  { id: 'D1', name: 'no text below 14px (text-xs, text-[Npx])', bad: (s) => hits(s, /\btext-xs\b|\btext-\[(?:9|10|11|12|13)px\]/) },
  { id: 'D2', name: 'no em dashes in copy', bad: (s) => hits(s, /—/) },
  { id: 'D3', name: 'no raw hex or rgb colours', bad: (s) => hits(s, /#[0-9a-fA-F]{6}\b|\brgba?\(/) },
  { id: 'D4', name: 'panels use bg-card, not bg-surface-white', bad: (s) => hits(s, /\bbg-surface-white\b/) },
  { id: 'D5', name: 'panels use rounded-lg, not rounded-xl or rounded-2xl', bad: (s) => hits(s, /\brounded-(?:xl|2xl)\b/) },
  {
    id: 'D6',
    name: 'ListHeader carries the grey header classes',
    bad: (s) => hits(s, /<ListHeader\b(?![^>]*bg-surface-gray-1)(?![^>]*:class)/),
  },
  {
    id: 'D7',
    name: 'tab and metric labels are sentence case',
    bad: (s) =>
      hits(s, TITLE_CASE).filter((l) => !ALLOWED_TITLE_CASE.test(l)),
  },
  { id: 'D8', name: 'no inline style colours', bad: (s) => hits(s, /\bstyle="[^"]*(?:color|background)\s*:/) },
]

const files = walk(ROOT)
  .map((f) => ({ f, rel: relative(ROOT, f) }))
  .filter(({ rel }) => !rel.includes('.spec.') && /^(pages|components)\//.test(rel))

const byDashboard = new Map<string, { f: string; rel: string }[]>()
for (const x of files) byDashboard.set(owner(x.rel), [...(byDashboard.get(owner(x.rel)) ?? []), x])

for (const [dash, list] of [...byDashboard].sort()) {
  describe(`design conformance: ${dash}`, () => {
    for (const { f, rel } of list) {
      const src = readFileSync(f, 'utf8')
      for (const r of RULES) {
        it(`${rel} ${r.id} ${r.name}`, () => {
          expect(r.bad(src)).toEqual([])
        })
      }
    }
  })
}
