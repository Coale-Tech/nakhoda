import { mount, type VueWrapper } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import CapitalPlanningTab from '../components/strategic-finance/CapitalPlanningTab.vue'
import CashForecastingTab from '../components/strategic-finance/CashForecastingTab.vue'
import FinancialRatiosTab from '../components/strategic-finance/FinancialRatiosTab.vue'
import PeriodComparisonTab from '../components/strategic-finance/PeriodComparisonTab.vue'
import ScenarioAnalysisTab from '../components/strategic-finance/ScenarioAnalysisTab.vue'
import ThirteenWeekCashFlowTab from '../components/strategic-finance/ThirteenWeekCashFlowTab.vue'
import WorkingCapitalTab from '../components/strategic-finance/WorkingCapitalTab.vue'
import CashFlowTab from '../components/financial/CashFlowTab.vue'
import ForexExposureTab from '../components/financial/ForexExposureTab.vue'
import PayablesTab from '../components/financial/PayablesTab.vue'
import ReceivablesTab from '../components/financial/ReceivablesTab.vue'
import { rateText, unrealisedItem } from '../components/financial/forexFigures'
import { capRows, rankingHint } from '../components/financial/ranking'
import { staleForecastNote } from '../components/strategic-finance/forecastStale'

const stubs = { IntelligenceChart: true, CashForecastChart: true, ScrollX: false }
const drillDown = { open: vi.fn() } as never
const mountTab = (component: object, props: Record<string, unknown>): VueWrapper =>
  mount(component, { props, global: { stubs, provide: { currency: ref('INR') } } })

vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })

const BAD = /NaN|undefined|\bnull\b|Infinity/

describe('forex: the rate date is part of the figure (F8)', () => {
  it('states the rate date beside the unrealised figure', () => {
    const item = unrealisedItem({ net_unrealized: -120, rates_as_of: '2026-12-10', unrated_currencies: [] })
    expect(item.sublabel).toContain('2026-12-10')
    expect(item.tone).toBe('neg')
  })

  it('shows a dash, never a zero gain, when no rate exists, and names the unrated currencies', () => {
    const item = unrealisedItem({ net_unrealized: null, rates_as_of: null, unrated_currencies: ['JPY'] })
    expect(item.amount).toBeNull()
    expect(item.sublabel).toContain('No exchange rate on file')
    expect(item.sublabel).toContain('JPY')
  })

  it('prints the rate with its date, or Not measured', () => {
    expect(rateText({ current_rate: 83.1, rate_date: '2026-12-10' })).toBe('83.1 (2026-12-10)')
    expect(rateText({ current_rate: null, rate_date: null })).toBe('Not measured')
  })

  it('renders a currency with no rate as Not measured in the table and a dash for its value', () => {
    const w = mountTab(ForexExposureTab, {
      data: {
        net_exposure_base: 1000,
        total_receivable_base: 1000,
        total_payable_base: 0,
        net_unrealized: null,
        unrated_currencies: ['JPY'],
        exposure_summary: [{ currency: 'JPY', receivable: 1000, payable: 0, net_exposure: 1000, current_rate: null, rate_date: null, net_exposure_base: null, position: 'Long' }],
        at_risk_invoices: [],
      },
      currency: 'INR',
      finEndpoint: 'x',
      drillDown,
    })
    expect(w.text()).toContain('Not measured')
    expect(w.text()).not.toMatch(BAD)
  })
})

describe('cash forecast: a stale forecast warns (F6)', () => {
  const forecast = (firstDay: string) => [{ date: firstDay, day: 1, balance: 1 }]

  it('is silent when the forecast was built today or yesterday', () => {
    expect(staleForecastNote(forecast('2026-12-13'), '2026-12-12')).toBe('')
    expect(staleForecastNote(forecast('2026-12-12'), '2026-12-12')).toBe('')
  })

  it('warns, with the build date and age, once it is more than a day old', () => {
    const note = staleForecastNote(forecast('2026-12-06'), '2026-12-12')
    expect(note).toContain('2026-12-05')
    expect(note).toContain('7 days ago')
  })

  it('says nothing when there is no forecast to judge', () => {
    expect(staleForecastNote([], '2026-12-12')).toBe('')
    expect(staleForecastNote(undefined, '2026-12-12')).toBe('')
  })

  it('shows the warning on the tab for an old forecast and not for a fresh one', () => {
    const old = mountTab(CashForecastingTab, { data: { current_cash: 5, base_forecast: forecast('2020-01-02'), weekly_summary: [] } })
    expect(old.find('[role=status]').text()).toContain('2020-01-01')
    const tomorrow = new Date(Date.now() + 86_400_000).toLocaleDateString('en-CA')
    const fresh = mountTab(CashForecastingTab, { data: { current_cash: 5, base_forecast: forecast(tomorrow), weekly_summary: [] } })
    expect(fresh.find('[role=status]').exists()).toBe(false)
  })
})

describe('ratios: formula on every ratio, missing is a dash (F4, X3, X4)', () => {
  const data = {
    period: { start: '2026-04-01', end: '2026-09-14' },
    current_ratios: { period: 'p', gross_margin: 7.8, net_margin: 4.3, roe: null, roa: 22.5, roce: 51.8, debt_to_equity: null, asset_turnover: 5.2, working_capital_turnover: 14.29, interest_coverage: null, dscr: null, ebit: 100 },
    ratio_cards: [
      { name: 'Gross Margin', value: 7.8, benchmark: 20, status: 'warning' },
      { name: 'Net Margin', value: 4.3, benchmark: 10, status: 'warning' },
      { name: 'ROE', value: null, benchmark: 15, status: 'unavailable' },
      { name: 'ROA', value: 22.5, benchmark: 8, status: 'good' },
      { name: 'ROCE', value: 51.8, benchmark: 12, status: 'good' },
      { name: 'Asset Turnover', value: 5.2, benchmark: 1.2, status: 'good' },
      { name: 'Debt/Equity', value: null, benchmark: 1, status: 'unavailable' },
      { name: 'Interest Coverage', value: null, benchmark: 3, status: 'unavailable' },
    ],
    trends: [],
    benchmarks: {},
  }
  const w = mountTab(FinancialRatiosTab, { data, workingCapital: { current_ratio: null, quick_ratio: null }, currency: 'INR' })

  it('prints the formula under every ratio that has a value', () => {
    const full = { ...data, current_ratios: { ...data.current_ratios, roe: 12, debt_to_equity: 1.2, interest_coverage: 4, dscr: 2 } }
    const t = mountTab(FinancialRatiosTab, { data: full, workingCapital: { current_ratio: 1.2, quick_ratio: 0.9 }, currency: 'INR' }).text()
    for (const f of ['Gross profit / revenue', 'Net income / revenue', 'Net income / shareholders equity', 'Current assets / current liabilities', '(Current assets - inventory) / current liabilities', 'Total debt / shareholders equity', 'EBIT / interest expense', 'EBITDA / (interest + principal repaid)', 'Revenue / total assets (annualised)']) {
      expect(t).toContain(f)
    }
  })

  it('shows a dash for a ratio whose denominator is zero, never 0, NaN or undefined, and says why', () => {
    const t = w.text()
    expect(t).not.toMatch(BAD)
    expect(t).toContain('No interest expense in this period')
    expect(t).toContain('No Equity-type balance in the ledger')
    expect(t).toContain('No equity recorded')
  })

  it('has at most six figures in the strip, each with a label and its benchmark basis', () => {
    const cells = w.find('dl').findAll('dt')
    expect(cells.length).toBeLessThanOrEqual(6)
    expect(w.find('dl').text()).toContain('Benchmark 20.0%')
  })
})

describe('rankings are capped with a Show all row (X8)', () => {
  const rows = Array.from({ length: 15 }, (_, i) => i)

  it('caps to the limit until expanded, then shows every row, never a silent truncation', () => {
    expect(capRows(rows, false, 5)).toHaveLength(5)
    expect(capRows(rows, true, 5)).toHaveLength(15)
  })

  it('says how much of the ranking is shown', () => {
    expect(rankingHint('INR; largest first', 15, 5, false)).toBe('INR; largest first; top 5 of 15')
    expect(rankingHint('INR; largest first', 15, 5, true)).toBe('INR; largest first')
    expect(rankingHint('INR; largest first', 3, 5, false)).toBe('INR; largest first')
  })

  it('overdue customers: 5 rows, "Show all 15", then all 15 on click', async () => {
    const customers = rows.map((i) => ({ customer: `C${i}`, customer_name: `Customer ${i}`, total_outstanding: 1000 - i, invoice_count: 1, max_overdue_days: 10 }))
    const w = mountTab(ReceivablesTab, { data: { total_outstanding: 1, aging_buckets: [], overdue_customers: customers }, currency: 'INR', finEndpoint: 'x', drillDown })
    const shown = () => (w.text().match(/Customer \d+/g) ?? []).length
    expect(shown()).toBe(5)
    expect(w.text()).toContain('top 5 of 15')
    const showAll = w.findAll('button').find((b) => b.text() === 'Show all 15')
    expect(showAll).toBeTruthy()
    await showAll!.trigger('click')
    expect(shown()).toBe(15)
  })
})

describe('every finance tab renders an empty site without NaN, undefined or a made-up zero (X17, X4)', () => {
  const common = { currency: 'INR', finEndpoint: 'x', drillDown }
  const cases: [string, object, Record<string, unknown>][] = [
    ['cash flow', CashFlowTab, { ...common, data: {} }],
    ['receivables', ReceivablesTab, { ...common, data: {} }],
    ['payables', PayablesTab, { ...common, data: {}, cashFlow: {} }],
    ['forex', ForexExposureTab, { ...common, data: {} }],
    ['working capital', WorkingCapitalTab, { ...common, data: undefined }],
    ['ratios', FinancialRatiosTab, { data: undefined, workingCapital: null, currency: 'INR' }],
    ['cash forecast', CashForecastingTab, { data: null }],
    ['13-week', ThirteenWeekCashFlowTab, { data: null }],
    ['capital', CapitalPlanningTab, { data: undefined }],
    ['scenarios', ScenarioAnalysisTab, { data: undefined }],
    ['comparison', PeriodComparisonTab, { data: undefined }],
  ]
  for (const [name, component, props] of cases) {
    it(name, () => {
      const w = mountTab(component, props)
      expect(w.text()).not.toMatch(BAD)
    })
  }
})
