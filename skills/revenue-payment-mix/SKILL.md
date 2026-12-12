---
name: revenue-payment-mix
description: "Cash versus credit sales split, days sales outstanding (DSO), receivables locked in credit terms and the daily cash ratio. Use when the question is about the Cash vs Credit tab: how much is sold on credit, DSO, receivables, working capital tied up, collection, cash ratio."
---
# Cash vs Credit tab

## Where the data is

Root `sales_intelligence`. Currency `sales_intelligence.base_currency`, tax-exclusive.

- Split: `sales_intelligence.payment_mix` (`cash_ratio` and `credit_ratio` in percent, `cash_total`, `credit_total`, `today_cash_pct`, `today_total`).
- Daily series: `sales_intelligence.payment_mix.daily_mix` (`sale_date`, `Cash`, `Credit`, `total`, `cash_pct`). It covers the last 30 days of data, ending at the latest invoice, not today.
- DSO and receivables: `sales_intelligence.fulfillment` (`dso`, `total_receivables`, `avg_daily_sales`, `dso_basis`, `receivables_basis`).
- The same DSO sits in `sales_intelligence.summary.dso`.
- Server brief: `sales_intelligence.tab_briefs.rev-payment` (severity, headline, impact detail, action).
- Empty cases:
  - `today_total` of 0 means no invoice dated today. Often the books lag, not that there were no sales.
  - An empty `daily_mix` means no invoices in the last 30 days of data. The brief then asks to check the payment-mode record.
  - `dso` can be absent when the window has no billing. `dso_basis` then says so.
- Companion figures on the same page: `sales_intelligence.summary.total_revenue` for the base the ratios apply to, and `sales_intelligence.summary.mom_growth` to see whether a ratio shift coincides with a revenue swing.

## What it means

- Cash means an invoice fully paid (`outstanding_amount` 0) whose due date is on or before its posting date.
- Everything else is credit, including an invoice on credit terms that has since been paid. So the credit ratio measures terms granted, not money still owed.
- `cash_total` plus `credit_total` equals total revenue (net of tax, returns excluded).
- DSO is open invoices today divided by average daily billing in the window.
- `total_receivables` counts open invoices only, credit notes excluded.
- DSO bands: 30 days or less is good, 31 to 60 is watch, above 60 is high.
- The brief's impact arithmetic: receivables at a 30-day DSO would be 30 x `avg_daily_sales`. The excess is `total_receivables` minus that. Each day of DSO removed releases about one `avg_daily_sales` of cash.
- A credit ratio near 60 percent or more with DSO above 45 means the business is financing its customers. For a trader buying from suppliers on short terms, that is a working-capital squeeze.
- India context: the MSME 45-day rule (Section 43B(h)) governs what JKM owes MSME suppliers. Do not cite it against customers.
- Large buyers deducting TDS under Section 194Q on purchases above 50 lakh can leave small residual balances on paid invoices. These inflate receivables slightly.
- A rising `cash_ratio` is not automatically good. It can follow a shift to small walk-in sales while large credit accounts slow down.

## Reading patterns

- Credit ratio up and DSO up: terms are loosening or collections are slipping. List the oldest open invoices.
- Credit ratio steady but DSO up: collections are slower, not policy. Chase overdue accounts.
- DSO high and revenue falling: stale receivables, possibly disputed or bad debt. Consider provisioning.
- Cash ratio spikes on certain days: walk-in or advance-payment sales, or a single large prepaid order. Check `daily_mix.total` to see whether the day was small.
- DSO inflated by one large open invoice: check the top open invoices before generalising.
- Receivables much larger than 60 days of billing: go to the Financial dashboard ageing. The sales page does not age them.
- Credit ratio high but DSO low: customers take terms and pay on time. The cost is financing, not risk.

## Drill down

- Sales Invoice (`docstatus = 1`, `is_return = 0`): `outstanding_amount`, `due_date`, `posting_date`, `customer`, `base_net_total`.
- Group open balances by `customer` and by days overdue (today minus `due_date`).
- Payment Entry (`payment_type = Receive`, `party_type = Customer`, `unallocated_amount`) for advances not yet applied.
- Customer payment terms (`payment_terms`) for the agreed terms.
- Ageing recipe: Sales Invoice with `outstanding_amount > 0`, bucket by days past `due_date` into 0 to 30, 31 to 60, 61 to 90 and over 90. Over 90 needs a provisioning decision.
- Disputed or short-paid invoices: compare `outstanding_amount` with `base_net_total` where payments exist in Payment Entry Reference.

## Answer playbook

- "How much do we sell on credit?": `payment_mix` ratios and totals. Add that credit means terms granted.
- "What is our DSO and what does it cost us?": `fulfillment.dso`, `total_receivables`, `avg_daily_sales`. Compute the excess over 30 days and say it is cash tied up.
- "Which customers owe us the most?": run_pipeline on Sales Invoice with `outstanding_amount > 0`, grouped by `customer`, sorted descending. Add days past `due_date`.
- "Is cash collection improving?": `payment_mix.daily_mix` trend of `cash_pct`. Caveat that it covers 30 days only.
- "How can we cut DSO?": quote the brief action (bring receivables to 30 days) and name the top open balances.
- "Do we have bad debts building up?": the ageing recipe above. Quote the over-90 share of `total_receivables`.

## Reply shape

Headline: credit share and DSO against the 30-day target. Bullets: receivables amount, excess cash tied up, one concentration or data-gap note, the daily mix caveat. Under 150 words. Action: "Accounts receivable: call the top five overdue customers from Sales Invoice by outstanding amount."

## Grounding

Call `dashboard_snapshot(dashboard="Sales", skill="nakhoda/revenue-payment-mix")` once for instructions and topic data. Topics: `sales_intelligence.payment_mix`, `sales_intelligence.fulfillment`. Use `section` only for a narrower follow-up. Quote `dso_basis` when giving DSO. Every figure comes from a tool result. If `daily_mix` is empty, say the daily split is unavailable. Do not invent customer balances. Query them.
