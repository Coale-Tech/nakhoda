---
name: financial-cashflow
description: "The Financial dashboard Cash Flow tab: total vs liquid cash, bank overdraft, cash on hand, cash accounts, monthly cash movement, burn and runway, Payment Entry inflows and outflows, inflow sources, outflow uses and large transactions. Use when the question is about cash, liquidity, runway, burn, overdraft, bank balance or where money came from and went."
---
# Financial Cash Flow

## Where the data is
INR, root `financial_intelligence.cash_flow` (balances as of `as_of`, today).
- Balances: `total_cash` (bank + cash + fixed deposits), `liquid_cash` (bank + cash, FDs excluded), `bank_balance`, `cash_on_hand`, `fd_balance`.
  - `runway_basis` and `total_cash_basis` spell out which is which.
- `cash_accounts` [{account, account_name, account_type, balance, is_fd, account_class, share_pct}]: only non-zero balances.
  - A share_pct above 100 means another account is negative (overdrawn bank).
- `post_dated`: null, or {entries, net, last_date} for postings dated in the future. A cheque booked today can make the book bank balance negative before money leaves.
- `monthly_cash_movement` [{period, inflow, outflow, net, closing}]: from the GL over the date-filter window, each voucher counted once by its net effect on cash, so internal transfers (bank to FD, contra) do not inflate it.
  - `closing` is walked back from today's total.
- `net_burn_rate` (positive means burning), `runway_months`, `runway_severity`: GL net change of cash accounts over the last 6 complete months, divided by 6.
- `avg_monthly_inflow`, `avg_monthly_outflow`: Payment Entries (Receive and Pay), 6 complete months, divided by 6.
  - Journal-posted movements are NOT included, so inflow minus outflow will not equal burn.
- `monthly_inflows`, `monthly_outflows` [{period, amount}]: Payment Entry per month for the last 6 months.
  - A month with no entries is absent, not zero in the list.
- `inflow_by_source` [{source = party_type, amount}], `outflow_by_use` [{category = party_type, amount}]: last 90 days.
  - `large_transactions`: 15 biggest Payment Entries in 30 days (empty when none).
- `financial_intelligence.tab_briefs.cashflow` {severity, headline, details, actions}: the server's own summary.
  - Quote it, do not contradict it.
- Null: `runway_months` null means no net burn (cash positive), not missing data. `runway_months` 0.0 with burn means liquid cash is zero or negative (overdrawn).

## What it means
- Runway = liquid_cash / net_burn_rate in months.
  - Severity: liquid cash 0 or less is critical regardless of burn.
    - Under 3 months critical, 3 to 6 high, 6 to 12 medium, 12 or more none (shared rule across Finance, Risk, Executive).
  - The Cash tab itself shades under 3 red, under 6 amber.
- Liquid cash excludes fixed deposits because a deposit is not spendable without breaking or sweeping it.
  - If the FDs are on a sweep facility they are callable in a day, which softens a negative liquid figure but does not remove the need to fund the current account.
- An overdrawn bank on a sweep or OD facility is borrowing at the overdraft rate.
  - Check the sanctioned limit before calling it a crisis.
- Payment Entry inflow in a month will run about 1.05 to 1.18 times booked revenue because receipts include GST while revenue does not.
- Free cash below one month of `avg_monthly_outflow` is thin for a trader who pays suppliers on 30-day terms.

## Reading patterns
- Liquid negative, FD large: structural mismatch between where cash sits and where it is needed.
  - Action is a sweep or release, then ask why cash was parked.
- Inflow below outflow for 3+ consecutive months in `monthly_cash_movement` with growing receivables: collections are the lever.
  - Go to the receivables skill.
- Burn positive while P&L profit positive: working capital absorbing cash (receivables up, payables paid down, stock build).
- Big `outflow_by_use` Supplier but small Customer inflow: paying faster than collecting; check DSO vs DPO.
- `post_dated.net` large negative: the negative bank balance is partly timing; say so before alarming.
- `avg_monthly_*` and `net_burn_rate` disagree: journal-posted payments (loan EMI, statutory dues, salary by JE) are in the GL but not in Payment Entries.
  - Query Journal Entry.
- Closing balance falling while inflows fall: revenue problem, not just timing.
- A large single outflow in `large_transactions` explains a one-month dip; do not extrapolate it.

## Drill down
- GL Entry joined to Account where account_type in (Bank, Cash) or account_name starts "Fixed Deposit": group by account, voucher_type, posting_date month.
- Payment Entry (docstatus 1): payment_type, party_type, party, paid_amount, posting_date, mode_of_payment, reference_no.
- Journal Entry and Journal Entry Account: debit/credit on bank accounts for non-PE movements.
- Bank Transaction (if reconciled) and Bank Account: unreconciled items explain book vs bank gaps.

## Answer playbook
- "How much cash do we have?": fetch `financial_intelligence.cash_flow`.
  - Give total_cash, then liquid_cash, with FDs split out.
  - Say if bank is overdrawn.
- "How long can we last?": `runway_months`, `net_burn_rate`, `runway_basis`.
  - If null say not burning.
  - If 0.0 say overdrawn.
- "Why is cash falling?": `monthly_cash_movement` last 6 complete months, `outflow_by_use`, `inflow_by_source`.
  - Name the largest gap month.
- "What are the big payments?": `large_transactions`, party and amount, 30 days.
- "Can we pay suppliers this week?": cross-read `financial_intelligence.payables.cash_adequacy_7d` (see financial-liquidity).

## Reply shape
Headline: liquid cash and runway in one sentence. Then 3-4 bullets (FD split, burn, largest inflow or outflow driver, one caveat such as post-dated cheques). Under 150 words. One action with an owner, for example "Treasury to sweep an FD release into the current account before Friday."

## Grounding
Call `dashboard_snapshot(dashboard="Financial", skill="nakhoda/financial-cashflow")` once for instructions and topic data. Topics: `financial_intelligence.cash_flow`. Use `section` only for a narrower follow-up. Quote only tool figures with INR units and the as_of date. State which basis (liquid or total) every cash figure uses. If a list is empty say there was no activity, not that data is missing.
