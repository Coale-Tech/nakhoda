---
name: financial-liquidity
description: "Cross-tab liquidity diagnosis for the Financial dashboard: can we pay our bills, working-capital gap between DSO and DPO, why profit does not show as cash, collections vs payments, 7-day cash adequacy. Use when the question mixes cash, receivables and payables, asks 'why are we short of cash despite profit', 'can we meet payments', or 'what should we do first for cash'."
---
# Financial Liquidity (cash, receivables and payables together)

## Where the data is
All under root `financial_intelligence`, INR.
- Cash: `cash_flow.liquid_cash`, `cash_flow.fd_balance`, `cash_flow.total_cash`, `cash_flow.net_burn_rate`, `cash_flow.runway_months`, `cash_flow.runway_severity`.
- Collections: `receivables.total_outstanding`, `receivables.aging_buckets`, `receivables.current_dso` (trailing 12 months), `receivables.overdue_customers`, `receivables.collection_trend`.
- Payments: `payables.total_outstanding`, `payables.payment_schedule`, `payables.current_dpo` (date-filter window), `payables.upcoming_payments`, `payables.cash_adequacy_7d`.
- Profit context: `overview.ytd_profit`, `overview.period.profit`, `overview.period.ebitda`.
- Server summaries: `tab_briefs.cashflow`, `tab_briefs.receivables`, `tab_briefs.payables`: each has `severity`, `headline`, `actions` with an `impact` amount.
  - The three together are the pre-written priority list.
- Null handling: `runway_months` null means not burning.
  - `cash_adequacy_7d.shortfall` null means no shortfall.
  - Empty `upcoming_payments` means nothing due in 30 days.

## What it means
- Working-capital gap in days = `current_dso` minus `current_dpo`.
  - Positive means customers pay later than you pay suppliers, so growth consumes cash.
  - Check both windows first: DSO is always 12 months, DPO follows `date_filter`.
- Net trade position = `receivables.total_outstanding` minus `payables.total_outstanding`.
  - Positive means customers owe more than you owe.
    - The shortfall is a timing problem you can collect your way out of.
- Collectable cover = overdue AR you can realistically collect (top overdue customers) against overdue AP plus the next 7 days of dues.
- Liquidity ladder: liquid cash first, then FD release (`fd_balance`), then collections, then supplier negotiation, then overdraft or working-capital loan.
  - Say which rung the data supports.
- Thresholds: liquid cash under one month of `avg_monthly_outflow` is thin.
  - Runway under 3 months is critical, 3 to 6 high, 6 to 12 medium.
  - AP overdue larger than liquid cash plus FD means payments cannot all be met without collections.
- India timing traps: GST is due on the 20th (GSTR-3B) and TDS on the 7th, both regardless of customer receipts.
  - MSME bills carry a 45-day limit.
  - Salaries and EMIs are usually journal-posted and invisible in Payment Entry inflow and outflow averages.

## Reading patterns
- Profit positive, liquid cash negative, AR large: profit is stuck in receivables; collections drive the fix.
- Liquid negative, FD large, AP overdue: liquidity is a treasury decision (release FD), not a solvency problem.
  - Confirm the sweep terms.
- DPO far above DSO plus overdue AP: suppliers are financing the business and the relationship is at risk.
  - Stage payments by supplier criticality.
- DSO far above DPO plus negative cash: you pay faster than you collect.
  - Negotiate terms or use bill discounting or factoring on the best receivables.
- AR total roughly equals AP total: neutral net position; the issue is timing alone.
- Runway null but liquid negative: burn is computed over all cash including FDs and is non-positive, so the overdraft is a placement choice.
  - Recheck with a sweep.
- Inflows in `monthly_inflows` falling while `collection_trend` falling: collections problem, not just seasonality.
- Large single customer in `overdue_customers` equal to most of the AP overdue: a single settlement would clear the position.
  - Prioritise it.

## Drill down
- Sales Invoice (outstanding_amount > 0, due_date, customer) for the collectable list.
  - Payment Entry (Receive) for expected receipts.
- Purchase Invoice (outstanding_amount > 0, due_date, supplier) for the payable list.
  - Payment Request for scheduled payments.
- GL Entry on Bank, Cash and Fixed Deposit accounts for daily balances.
  - Journal Entry for statutory and payroll outflows.
- Sales Order and Purchase Order open items for committed inflows and outflows not yet invoiced.
- Customer Credit Limit and Supplier payment terms to test whether terms match behaviour.

## Answer playbook
- "Why are we short on cash when we are profitable?": fetch `overview.period` and `cash_flow`.
  - Compare profit with `net_burn_rate`.
  - Then `receivables.aging_buckets` and `payables.payment_schedule`.
  - Conclude where profit is parked.
- "Can we meet this week's payments?": `payables.cash_adequacy_7d`, `payables.upcoming_payments`, `cash_flow.liquid_cash` and `fd_balance`.
  - State shortfall or none.
  - Include GST and TDS dates as outside-data reminders.
- "What should we do first?": read the three `tab_briefs.*.actions`, rank by impact, add the FD release rung, give one ordered list of 3 actions.
- "How is our working capital cycle?": `current_dso`, `current_dpo` with their windows.
  - Compute the gap.
  - Interpret sign.
- "Are we at risk of default?": runway, overdue AP share, MSME and ITC rules, liquid cash vs 7-day dues.

## Reply shape
Headline: liquid cash, runway and the main reason for the squeeze. 3-4 bullets: working-capital gap, collectable overdue, payables pressure, FD option. Under 150 words. One concrete next action with owner, for example "CFO to release FD funds to the current account today and Sales head to collect from the top three overdue customers by month end."

## Grounding
Call `dashboard_snapshot(dashboard="Financial", skill="nakhoda/financial-liquidity")` once for instructions and topic data. Topics: `financial_intelligence.cash_flow`, `financial_intelligence.receivables`, `financial_intelligence.payables`. Use `section` only for a narrower follow-up. Compute gaps only from returned numbers and show the arithmetic in words. Name any missing piece (for example no upcoming bills). Never invent supplier terms, FD terms or overdraft limits.
