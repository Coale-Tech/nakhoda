---
name: financial-overview
description: "The Financial dashboard Overview tab: revenue, expenses, profit, EBITDA and margins for the month, fiscal year to date and the selected window, the monthly P&L trend, income and expense breakdowns, and 12-month revenue growth. Use when the question is about profit, margin, P&L, EBITDA, expenses, revenue growth, loss months, cost structure or 'how are we doing financially'."
---
# Financial Overview (P&L and profitability)

## Where the data is
All figures are INR (base currency) from the General Ledger, root `financial_intelligence`.
- `financial_intelligence.revenue_growth` {value %, basis}: trailing 12 months vs the 12 before, submitted Sales Invoices, base_net_total, credit notes netted, tax excluded.
  - Fixed window: it never moves with the date filter and is the same figure on every dashboard.
- `financial_intelligence.overview` has THREE windows, never mix them:
  - `mtd_revenue`, `mtd_expenses`, `mtd_profit`: current calendar month.
  - `ytd_revenue`, `ytd_expenses`, `ytd_profit`, `ytd_ebitda`, `ebitda_margin`, `net_margin`, `ebitda_addbacks.{interest,depreciation}`: fiscal year to date (Indian FY April to March, taken from the Fiscal Year record).
  - `overview.period`: exactly the date-filter window (`financial_intelligence.date_filter`, default `12m`): `revenue`, `expenses`, `profit`, `net_margin`, `ebitda`, `ebitda_margin`, `gross_profit`, `gross_margin`, `direct_expenses`, `indirect_expenses`, `other_expenses`, `revenue_breakdown`, `expense_breakdown`, `ebitda_addbacks`, `start`, `end`, `fiscal_ytd`.
- `overview.monthly_trend` [{period "YYYY-MM", revenue, expenses, profit, margin %}] across the filter window.
  - The last month is partial.
- `overview.revenue_breakdown` and `overview.expense_breakdown` [{category, amount, pct}]: fiscal YTD, top 10 by parent account.
  - The `overview.period.*_breakdown` pair is the same for the window.
- `overview.gross_margin` is ALWAYS null (not computed in that block). Use `overview.period.gross_margin` and `overview.period.gross_profit`.
- Null or empty: margins are null when revenue is 0 or less.
  - `period.gross_margin` is null when no invoice margin data exists.
  - `mtd_*` of 0 early in the month, or when the ledger lags, means nothing posted yet, not zero sales.
  - `period.fiscal_ytd` false means the window is not the fiscal year.

## What it means
- Revenue = Income-type GL credit minus debit, cancelled entries and Period Closing Vouchers excluded.
  - It includes other income (FD interest, forex gains), so it can exceed the Sales Invoice figure behind `revenue_growth`.
- Expenses = Expense-type GL debit minus credit. With perpetual inventory, "Stock Expenses" is cost of goods sold and is usually 90%+ of a trader's expenses.
- Profit = revenue minus expenses, before income tax unless a provision was booked. net_margin = profit / revenue.
- EBITDA = profit + interest (accounts with "Interest" in the name) + depreciation (account_type Depreciation).
  - If addbacks are 0, EBITDA equals profit and the two margins are identical: no interest or depreciation was posted in that window (depreciation is often booked once a year), not that none exists.
- gross_profit and gross_margin come from item-level invoice margin (selling price less valuation cost), so they differ from a GL-only view.
- direct / indirect / other expenses split by the chart branch the account sits under.
- Thresholds: a chemicals trader typically earns 8-15% gross and 2-5% EBITDA, so thin is normal but fragile.
  - Gross margin under about 8% means a 1-2% freight or price slip wipes profit.
  - The Executive scorecard paints net margin green at 10% or more, amber at 5% or more.
    - Revenue growth green at 15% or more, amber at 5% or more.
  - Name these as the page's targets, not universal truths.
  - The page raises an attention item when growth is under -10%. Overheads (`indirect_expenses`) above about 70% of `gross_profit` leave no buffer.
  - EBITDA / interest under 2 means debt service is a real risk.
- Two or more consecutive loss months in `monthly_trend` is a pattern; one is noise unless large.

## Reading patterns
- `revenue_growth` negative but the last 3 `monthly_trend` revenues rising: recovery under way, quantify with the same months last year via Sales Invoice.
- Revenue flat, margin falling: look at the top `expense_breakdown` category pct.
  - Rising COGS share is a purchase-price or pricing problem (check the Pricing dashboard).
    - Rising indirect share is overhead creep.
- `ytd_profit` positive while `cash_flow.liquid_cash` is negative: profit is tied up in receivables, stock or fixed deposits.
  - Go to the cash and receivables skills.
- EBITDA well above profit: interest burden; check overdue payables and borrowings.
- Revenue in GL clearly above Sales Invoice revenue: other income (FD interest, exchange gains) is propping the top line.
- One month with a revenue spike and a margin dip: a bulk low-margin deal; find it by customer.
- `mtd_*` zero but `ytd_*` healthy: posting lag, do not read it as a collapse.
- A revenue breakdown that is 100% one account: no product split exists in the ledger.
  - Use Sales Invoice Item item_group.

## Drill down
- GL Entry joined to Account: group by account, parent_account, posting_date month.
  - Filter is_cancelled = 0 and voucher_type != "Period Closing Voucher".
  - root_type Income or Expense.
- Sales Invoice (docstatus 1): base_net_total by month, customer, territory; is_return = 1 are credit notes.
- Sales Invoice Item: base_net_amount, qty by item_group, item_code.
- Purchase Invoice: base_net_total by supplier or item for cost drivers.
- Journal Entry Account: expenses booked outside invoices (payroll, depreciation, interest).

## Answer playbook
- "Are we profitable?": fetch `financial_intelligence.overview.period`.
  - State profit, net_margin, ebitda_margin for the window.
  - Add `revenue_growth.value`.
  - Flag the weakest month from `overview.monthly_trend`.
- "Why did margin drop?": fetch `overview.period.expense_breakdown` and `overview.monthly_trend`.
  - Compare direct vs indirect expense share.
  - Name the top category.
  - Then query Sales Invoice Item by item_group if COGS is the cause.
- "Revenue growth?": quote `revenue_growth` with its basis, then `overview.monthly_trend` direction.
  - Say the basis is 12 months vs 12 months.
- "How much did we make this year so far?": use `overview.ytd_*`, say it is fiscal year to date, not the filter window.
- "Which costs are biggest?": `overview.period.expense_breakdown` top 3 with pct; mention direct vs indirect.

## Reply shape
Headline with profit or margin for the named window and the growth figure, then 3-4 bullets (trend, biggest cost, one risk, one comparison), under 150 words. End with one action and owner, for example "Finance head to review COGS accounts for the two loss months in Purchase Invoice."

## Grounding
Call `dashboard_snapshot(dashboard="Financial", skill="nakhoda/financial-overview")` once for instructions and topic data. Topics: `financial_intelligence.overview`, `financial_intelligence.revenue_growth`. Use `section` only for a narrower follow-up. Every figure comes from a tool result; say which window it covers (month, fiscal YTD, filter window). Name missing data as missing (for example "gross margin is not computed in the top block"). Never invent a number or a target.
