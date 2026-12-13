# Intelligence dashboard test map

Scope: the 13 dashboards in `frontend/src/intelligence/helpers/dashboards.ts` (executive, revenue-customers, financial, tax, procurement, price, inventory, manufacturing, marketing, hr, esg, risk, machine_learning) and their endpoints in `nakhoda/api/intelligence/`.

This is a map: what to test, at which layer, and what exists today. Status column: **have** / **partial** / **none**.

Status columns and section 1 describe the state when this map was written. The current pass rate per dashboard, with evidence, is in `dashboard-scorecard.md`.

## 1. Coverage today (measured 2026-12)

| Layer | State |
|---|---|
| Shared frontend components and utils (`*.spec.ts`, 33 files, 272 tests) | have: KpiCard, StatStrip, InsightBanner, IntelligenceChart, Shell, DrillDown, WaterfallRows, status, format, fmt, chart config/theme/contrast |
| Page-level frontend specs (any `pages/*Intelligence.vue`) | **none**. No spec mounts a dashboard page. The pages hold most of the logic (strip figures, tab notes, heat map, delta basis) |
| Backend tab briefs (`intelligence/tab_briefs/*.py`) | partial: `finance_actuals` (overview only), `risk` (compliance only), `hr` and `marketing` (overview). **none** for customer, finance_planning, inventory, manufacturing, procurement, revenue, tax |
| Backend payload repairs | partial: `test_dashboard_{finance,people_sales,stock_risk,tax_procurement,snapshot}_repairs`, `test_hr_projection_basis`, `test_finance_prior_year`, `test_tax_risk_additions`, `test_executive_*`, `test_fifo_replay_age` |
| Cross-cutting backend | have: `test_determinism`, `test_no_global_cache`, `test_shared_metrics*`, `test_warm_endpoints`, `test_endpoint_guard`, `test_permissions`, `test_no_raw_sql` |
| Browser (Playwright `tests/`) | **none** for dashboards. Specs cover Ask, settings, provenance, chart/table geometry and contrast on the Ask screen only. 6 Ask specs already fail on stale `agent.ask` mocks |
| Visual regression, performance budgets | **none** |

Known failing before this map: `test_frappe_get_all_is_banned`, `test_bridge_permissions.StaticBoundary.test_only_bridge_imports_insights`, `test_dashboard_tax_procurement_repairs`, `test_dashboard_people_sales_repairs`.

## 2. Layers and what each proves

| # | Layer | Proves | Runs on | Tooling |
|---|---|---|---|---|
| L0 | Payload contract | Each endpoint returns its declared keys and types; missing data is `null`, never `0`; every period figure carries its period and basis; currency present | fixture or scratch site | `unittest` |
| L1 | Brief rules | Every tab brief's severity and wording follows a table of inputs to outputs, including the empty and unknown cases | pure functions | `unittest`, table-driven |
| L2 | Reconciliation | The same figure agrees wherever it appears: strip, table, chart, brief, drill-down, other tab. Totals equal the sum of parts. Independent recomputation from the source documents matches | scratch site | `unittest` against seeded data |
| L3 | Page unit | A page mounts on a fixture payload and renders its strip, tabs, notes and states: loading, empty, error, partial, stale | vitest + jsdom | page specs, one per dashboard |
| L4 | Character | The domain features in section 4 are present and correct | L1 to L3 plus browser | per-dashboard checklist |
| L5 | Design conformance | Panel and table convention, text size floor, tokens only, no em dashes, sentence case, no raw colours | source scan | one repo-wide vitest scan |
| L6 | Browser walk | Every dashboard x every tab: no console error, no failed request, no truncated header, drill-downs open, focus ring present, keyboard reachable, contrast AA in light and dark | scratch site | Playwright, data-driven over the registry |
| L7 | Permissions | Role without access gets no data from any endpoint or drill-down; drill-down cannot widen filters | scratch site | `unittest` |
| L8 | Performance | Cold and warm time per endpoint within budget; no unbounded `get_all`; cache keys are per-site and per-role | scratch site | `unittest` with timing |
| L9 | Visual | Screenshot per tab at 1440 and a narrow width against an approved baseline | scratch site | Playwright snapshots |

## 3. Cross-cutting checks (apply to every dashboard)

| ID | Check | Layer |
|---|---|---|
| X1 | Registry rows resolve: route exists, `chatType` is in `AgentRegistry`, endpoint in `_DASHBOARD_ENDPOINTS` is whitelisted | L0 (have, partial) |
| X2 | Verdict banner present on every tab and its severity equals the table rule | L1, L3 |
| X3 | Strip has at most six figures; each has label, period, basis | L3 |
| X4 | Missing values render "Not measured" or "-", never `0` or `NaN` or `undefined` | L0, L3 |
| X5 | Every figure with a delta states the comparison basis; adverse direction is correct (`higherIsBetter`) | L3 |
| X6 | Actual vs forecast notation: forecast dashed, actual solid | L3 |
| X7 | Currency and number format come from the site, not hard-coded | L0, L3 |
| X8 | Rankings capped with "Top N of M" and a "Show all" row | L3 |
| X9 | Every list row that names a record opens its drill-down or the record | L6 |
| X10 | Source line and "As of" date on every tab | L3 |
| X11 | Same input, same output (determinism); no per-process global cache | L0 (have) |
| X12 | No `text-xs` on dashboards, no raw hex colours, no em dashes in copy, sentence case titles | L5 |
| X13 | Dark mode: text contrast at least 4.5:1, non-text 3:1 | L6 |
| X14 | Narrow window: tables scroll, grids stack, no clipped header | L6, L9 |
| X15 | Role without permission sees an explicit "no access" state, not an empty chart | L3, L7 |
| X16 | Endpoint cold time and warm time inside budget; unbounded queries banned | L8 |
| X17 | Empty site (no data) renders every tab without error | L3, L6 |
| X18 | Stale cache state ("Preparing data", "Check again") renders and recovers | L3, L6 |

## 4. Per-dashboard character checks

IDs are `<dashboard>.<n>`. "Have" means a test exists today.

### Executive overview (`executive`, single page; plus Executive reports, Board presentation, Search)

| ID | Check | Layer | Status |
|---|---|---|---|
| E1 | One verdict first, then one headline per domain | L3 | none |
| E2 | Each headline links to its own dashboard and the figure equals that dashboard's own figure | L2 | partial (`test_executive_*`) |
| E3 | Alerts and strengths are ranked worst and best first, with a next action | L1 | partial (`test_executive_alerts_strengths`) |
| E4 | Period helpers (month to date, fiscal year, prior period) are correct across year ends and leap years | L0 | have (`test_executive_period_helpers`) |
| E5 | Reports: daily, weekly, monthly narratives contain only figures that exist in the payload; currency text uses the site format | L2 | none (about 18 old-format sites known) |
| E6 | Board presentation: one slide per domain, no domain missing, charts render in presentation mode | L6 | none |

### Revenue and customers (13 tabs)

| ID | Check | Layer | Status |
|---|---|---|---|
| R1 | Net sales = invoiced less returns and credit notes; equals the sum of the monthly trend | L2 | partial (`test_sales_monthly_trend_helpers`) |
| R2 | Prior-year and forecast comparison: actual solid, forecast dashed, basis labelled | L3 | none |
| R3 | Cash vs credit shares add to 100% of net sales | L2 | none |
| R4 | Margin shown beside revenue; negative-margin products flagged | L1, L2 | none |
| R5 | Top-N concentration: shares add up, top customer share equals the Risk concentration figure | L2 | none |
| R6 | Cohorts: each cohort's month-0 equals its size; retention is non-increasing unless reactivation is stated | L2 | none (Cohorts tab was redesigned this session) |
| R7 | Geography: every sale has a region or is counted as "Unassigned", and totals tie | L2 | partial (`test_dashboard_snapshot_repairs`) |
| R8 | Customer row opens the customer page; Actions tab items have a link and a count | L6 | none |
| R9 | Attribution: sources add to total; "Unknown" is shown, not dropped | L2 | none |
| R10 | `tab_briefs/revenue.py` and `customer.py` rule tables | L1 | none |

### Finance (8 actuals tabs, 5 planning tabs)

| ID | Check | Layer | Status |
|---|---|---|---|
| F1 | Profit, liquid cash and runway all shown; overdrawn cash with profit is critical | L1 | have (`test_finance_overview_brief`) |
| F2 | Receivables and payables aging buckets sum to the ledger outstanding for the same date | L2 | partial |
| F3 | Working-capital days (DSO, DPO, DIO) use stated formulas and equal a hand computation on seeded data | L2 | partial (`finance_days`) |
| F4 | Every ratio shows its formula; denominators of zero show "Not measured" | L0, L3 | none |
| F5 | Budget variance: adverse is red, favourable not red; cost-centre matching is exact (open backend finding) | L1, L2 | partial |
| F6 | Cash forecast: lower and upper bounds bracket the line; stale forecast warns | L0, L3 | none |
| F7 | 13-week cash flow opening balance = liquid cash today; weekly flows sum to the closing change | L2 | none |
| F8 | Forex: unrealised gain/loss uses the stated rate date | L2 | none |
| F9 | Same figure on Overview, Cash and Ratios tabs is identical | L2 | none |
| F10 | `tab_briefs/finance_actuals.py` (all tabs) and `finance_planning.py` rule tables | L1 | partial (overview only) |
| F11 | Prior-year comparison for the same period length | L0 | have (`test_finance_prior_year`) |

### Tax (8 tabs)

| ID | Check | Layer | Status |
|---|---|---|---|
| T1 | Return status per period: Compliant, Pending, Overdue, Not due, Unknown; Pending is never called overdue; Unknown is at least medium | L1 | have for Risk compliance (`test_risk_compliance_brief`), none for the Tax tab itself |
| T2 | Output tax less input credit = net payable; matches the GST return log | L2 | partial (`test_tax_risk_additions`) |
| T3 | Books against portal reconciliation gap equals the sum of the unmatched lines | L2 | none |
| T4 | E-invoice coverage = e-invoiced / eligible invoices | L2 | none |
| T5 | TDS and TCS: deducted vs deposited vs filed tie by section | L2 | none |
| T6 | Notices list sorted by due date, overdue first; deadline shown | L1, L3 | none |
| T7 | Statutory period labels (month, quarter, FY) correct at year end | L0 | none |
| T8 | `tab_briefs/tax.py` rule table | L1 | none |

### Procurement (6 tabs)

| ID | Check | Layer | Status |
|---|---|---|---|
| P1 | Spend by supplier and by category each sum to total spend | L2 | partial (`test_dashboard_tax_procurement_repairs`, currently failing) |
| P2 | On-time delivery = receipts on or before the due date / receipts; PO to receipt days are positive | L2 | none |
| P3 | Supplier score is on 0 to 100 with the stated formula; suppliers with fewer than 2 purchase orders are excluded and the count says so | L1, L2 | none |
| P4 | Purchase price change is against the previous purchase of the same item and unit | L2 | none |
| P5 | Concentration: top supplier share equals the Risk supplier figure | L2 | none |
| P6 | Open commitments = submitted, not fully received, orders | L2 | none |
| P7 | `tab_briefs/procurement.py` rule table | L1 | none |

### Inventory (7 tabs)

| ID | Check | Layer | Status |
|---|---|---|---|
| I1 | Stock value equals the stock ledger balance at period end | L2 | partial (`test_dashboard_stock_risk_repairs`) |
| I2 | Turns = COGS / average stock; days of sales in stock = 365 / turns | L0 | none |
| I3 | ABC classes cover 100% of value; XYZ uses stated variation thresholds | L1, L2 | none |
| I4 | FIFO aging buckets sum to stock value; no lot has a negative age | L2 | have (`test_fifo_replay_age`) |
| I5 | Aging fills: safe grey, at risk amber, write-off red | L3 | none |
| I6 | Warehouse transfers never move stock out of a warehouse below zero | L1 | none |
| I7 | Stockouts count items with zero or negative projected stock, not zero-value items | L1 | partial |
| I8 | Itemwise break-even uses unit cost and price on the same unit of measure | L2 | none |
| I9 | `tab_briefs/inventory.py` rule table | L1 | none |

### Marketing and CRM (5 tabs)

| ID | Check | Layer | Status |
|---|---|---|---|
| M1 | Funnel stages are monotone non-increasing and drop-offs sum correctly | L2 | partial (`test_people_marketing_baselines`) |
| M2 | Conversion rate = converted / leads created in the period | L2 | partial |
| M3 | Won value = ordered quotations in the period | L2 | partial |
| M4 | Channels: source shares add to total including "Unknown" | L2 | none |
| M5 | Trend: months with no leads show zero, not a gap | L3 | none |
| M6 | Win probability states its model and sample size; below a minimum sample it says "Not enough history" | L1, L3 | none |
| M7 | Open leads and expired quotations actions open filtered lists | L6 | none |
| M8 | `tab_briefs/marketing.py` rule table | L1 | partial (overview) |

### People (5 tabs)

| ID | Check | Layer | Status |
|---|---|---|---|
| H1 | Headcount waterfall: opening + hires - exits (+ stated other) = closing | L2 | partial (`test_hr_projection_basis`) |
| H2 | Attrition = exits / average headcount; voluntary + involuntary = exits; period basis stated | L2 | none |
| H3 | Payroll per head uses the same headcount as the overview | L2 | none |
| H4 | Department health: no department with fewer than the minimum staff shows an individual-level figure | L1 | none |
| H5 | Workforce plan: gaps = approved positions - filled | L2 | none |
| H6 | Payroll access is role-restricted; a non-HR role gets "no access" | L7 | none |
| H7 | `tab_briefs/hr.py` rule table | L1 | partial |

### Risk (8 tabs)

| ID | Check | Layer | Status |
|---|---|---|---|
| K1 | Overall score = weighted sum of the four components; band edges 25/50/75 | L0 | have (`test_risk_verdict`) |
| K2 | Heat map: a cell holding a risk has that risk's server category; empty cells use the band-midpoint product | L3 | none |
| K3 | Band, dot and strip colours use one mapping | L3 | none |
| K4 | Compliance verdict rules (Unknown, Pending, Overdue) | L1 | have (`test_risk_compliance_brief`) |
| K5 | High-risk supplier and customer counts count High and Critical | L0 | partial (`test_dashboard_stock_risk_repairs`) |
| K6 | Ledger scan: 2 standard-deviation rule, basis text matches the code | L0 | none |
| K7 | Credit and payables note wording matches the rule in `risk.py` | L1 | none |
| K8 | Aging figures equal the Finance tab figures | L2 | none |

### Price, Manufacturing, ESG, Machine learning (not in the user's list; included so the map is complete)

| ID | Check | Layer | Status |
|---|---|---|---|
| PR1 | Discount given = (list - invoiced) / list; realised margin uses invoiced cost | L2 | none |
| PR2 | Price-floor breaches list only quotations below the floor | L1 | none |
| MF1 | OEE = availability x performance x quality, each between 0 and 1 | L0 | none |
| MF2 | Tabs with no data are hidden, not empty | L3 | none |
| ES1 | ESG shows "not backed by real data" and no invented figures | L3 | none |
| ML1 | Model metrics show sample size and training date; no prediction below a minimum sample | L0, L3 | partial (`test_ml`) |

## 5. Build order (value per effort)

1. **L5 source scan** (1 file). Enforces X12 and panel and table convention on all pages at once.
2. **L1 brief tables** for the seven briefs with no tests (revenue, customer, finance_planning, inventory, manufacturing, procurement, tax). Pure functions, fast.
3. **L3 page specs**, one data-driven spec over the registry: mount each page on a fixture payload, assert the strip count (X3), banner (X2), notes, empty state (X17) and "Not measured" (X4). Add page-specific specs for the heat map (K2, K3) and headcount waterfall (H1).
4. **L2 reconciliation** on the seeded scratch site: the tie-outs F2, F7, H1, I1, I4, P1, R1, R3, K8, E2.
5. **L6 browser walk** over the registry and tabs, on the scratch site; replaces eyeballing screenshots. Needs the stale Ask specs fixed first so the Playwright suite is green.
6. **L7 and L8** permission and timing checks.
7. **L9 visual baselines** last, once the pages are stable.

## 6. Acceptance for "comprehensive"

- Every dashboard has at least one test at L1, L2, L3 and L6.
- Every check ID above is mapped to a test file or marked deferred with a reason.
- Every X-check runs for every dashboard in the registry, so a new dashboard row is tested without new test code.
- Scoring: a dashboard passes when all its L2 ties hold and at least 85% of its character IDs and design checks pass.

## 7. Open points

- Seeded data on the scratch site is limited; some L2 ties (forex, TDS, customs, manufacturing) need extra seed documents.
- Existing tests may be edited only with approval; failing ones listed in section 1 need a decision before the suite can go green.
- Dark mode, narrow-window and visual checks need a real browser session; the harness here cannot resize the window.
