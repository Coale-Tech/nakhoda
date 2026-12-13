// L3/X: structure every dashboard must share. Reads the page sources so a new dashboard cannot ship
// without the shell, the drill-down, a loading and error state, and server briefs.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { INTELLIGENCE_DASHBOARDS } from './helpers/dashboards'

const PAGES: Record<string, string> = {
  executive: 'ExecutiveDashboard',
  'revenue-customers': 'RevenueCustomerIntelligence',
  financial: 'FinancialIntelligence',
  tax: 'TaxIntelligence',
  procurement: 'ProcurementIntelligence',
  price: 'PriceIntelligence',
  inventory: 'InventoryIntelligence',
  manufacturing: 'ManufacturingIntelligence',
  marketing: 'MarketingCRMIntelligence',
  hr: 'HRIntelligence',
  esg: 'ESGIntelligence',
  risk: 'RiskIntelligence',
  machine_learning: 'MachineLearning',
}
const read = (name: string) => readFileSync(join(__dirname, 'pages', `${name}.vue`), 'utf8')
// Revenue and customers is one page whose tabs live in two section files.
const source = (id: string) =>
  id === 'revenue-customers' ? [PAGES[id], 'RevenueSections', 'CustomerSections'].map(read).join('\n') : read(PAGES[id])

describe('dashboard registry', () => {
  it('has a page mapped here for every registered dashboard, and no extras', () => {
    expect(INTELLIGENCE_DASHBOARDS.map((d) => d.id).sort()).toEqual(Object.keys(PAGES).sort())
  })
})

describe.each(Object.keys(PAGES))('%s page structure', (id) => {
  const src = source(id)
  it('renders inside the shared shell', () => expect(src).toContain('<IntelligenceDashboardShell'))
  it('opens drill-downs through the shared drawer, or says why it has none', () => {
    expect(src).toMatch(/<IntelligenceDrillDown|No `useDrillDown`, deliberately/)
  })
  it('has a loading state and an error state', () => {
    expect(src).toMatch(/loading|isLoading|pending/i)
    expect(src).toMatch(/error/i)
  })
  it('reads the server-built brief, never composes its own severity words', () => {
    expect(src).toMatch(/tab_?[Bb]riefs?|brief/)
  })
  it('does not type with any or leave console output behind', () => {
    expect(src).not.toMatch(/:\s*any\b|\bas any\b|<any>/)
    expect(src).not.toMatch(/console\.(log|debug)\(/)
  })
  it('never invents a number for a missing value', () => {
    expect(src).not.toMatch(/Math\.random\(/)
  })
})
