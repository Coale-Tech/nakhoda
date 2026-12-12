---
name: financial-forex
description: "The Financial dashboard Forex Exposure tab: open foreign-currency receivables and payables, net exposure per currency, unrealised gain or loss at today's rate, at-risk invoices and the realised exchange gain or loss trend. Use when the question is about currency risk, USD or EUR exposure, exchange gains and losses, hedging or imports and exports."
---
# Financial Forex Exposure

## Where the data is
Root `financial_intelligence.forex`; every `*_base` and total is in INR (`base_currency`).
- `receivables_by_currency` and `payables_by_currency` [{currency, invoice_count, outstanding_foreign, outstanding_base, avg_rate, current_rate, current_value, unrealized_gain_loss}]: open submitted invoices whose currency differs from base.
  - `avg_rate` is the average booking conversion_rate.
    - `current_rate` is the latest Currency Exchange rate on or before today (falls back to avg_rate when no rate is stored, which makes unrealised 0).
- `exposure_summary` [{currency, receivable, payable, net_exposure, current_rate, net_exposure_base, position}]: position `Long` (net receivable, loses if the foreign currency falls) or `Short` (net payable, loses if it rises).
- `total_receivable_base`, `total_payable_base`, `net_exposure_base`, `total_unrealized_ar`, `total_unrealized_ap`, `net_unrealized`.
- `at_risk_invoices` up to 20 [{doctype, name, party, currency, outstanding_amount, conversion_rate, due_date, days_to_due}]: the largest open foreign invoices, sales and purchase mixed.
  - Negative days_to_due means overdue.
- `realized_forex_trend` [{period, forex_gain, forex_loss}]: Journal Entry lines on accounts whose name contains "Exchange Gain", "Exchange Loss" or "Forex", last 12 months.
  - Empty when none posted.
- `financial_intelligence.tab_briefs.forex`: headline such as "No foreign currency exposure" when every open invoice is in INR.
- Empty lists everywhere: no open invoice is outside INR. That is a true zero for open items, not proof the company never trades abroad.
  - Check historical invoices by currency before saying so.

## What it means
- Unrealised gain or loss = outstanding foreign x current rate minus the base value booked.
  - It is a mark-to-market, not a cash result, and ERPNext only books it when an Exchange Rate Revaluation is run (typically at period end).
- Net exposure nets receivables against payables in the same currency, so a USD sale and a USD import partly hedge each other naturally.
- Position Short on imports is the usual shape for a chemicals trader that buys in USD and sells in INR: a weaker rupee raises cost. Position Long suits an exporter.
- Realised gain or loss is booked when a foreign invoice is settled at a rate different from the booking rate.
- Rules of thumb: net exposure above 10% of monthly revenue deserves a hedge discussion.
  - One currency above 70% of exposure is concentration.
  - At-risk bills overdue (negative days_to_due) keep the exposure open and growing.
  - A 1% move in the rate changes the INR value by 1% of `net_exposure_base`.
- India context: authorised dealer banks quote forward contracts for trade.
  - Import payments are subject to RBI/FEMA timelines (settlement of import bills generally within 6 months of shipment).
  - GST on imports (IGST) is paid at the Bill of Entry rate, not the payment rate.

## Reading patterns
- Net unrealised negative while Short: INR weakened since booking.
  - Every day of delay costs more, so pay or hedge the biggest bill.
- Long position with `at_risk_invoices` overdue: foreign receivable ageing in a falling currency.
  - Chase and consider invoicing in INR.
- Realised losses repeatedly exceeding gains: payment timing is poor or rates at booking are stale.
  - Check how conversion_rate is set on invoices.
- `current_rate` equal to `avg_rate` for every row: no Currency Exchange records, so unrealised shows 0 and is not trustworthy.
  - Ask to load rates.
- Receivables and payables in the same currency nearly equal: naturally hedged, no action.
- Exposure present but `realized_forex_trend` empty: gains and losses are not posted to named exchange accounts.
  - Query GL Entry on the company's exchange gain/loss account.
- Exposure concentrated in few invoices: one settlement date drives the risk.

## Drill down
- Sales Invoice and Purchase Invoice where currency != company default currency and outstanding_amount > 0: party, conversion_rate, due_date, outstanding_amount.
- Currency Exchange: from_currency, to_currency, exchange_rate, date, to confirm rate freshness.
- Exchange Rate Revaluation and its accounts: whether revaluation was run and for which period.
- GL Entry on the exchange gain/loss account (Company.exchange_gain_loss_account) by posting month.
- Payment Entry with source_exchange_rate / target_exchange_rate for realised difference_amount.
- Account where account_currency != INR for foreign-currency bank accounts.

## Answer playbook
- "Do we have currency risk?": fetch `financial_intelligence.forex`.
  - If `exposure_summary` is empty say no open foreign-currency invoices.
  - Else give net_exposure_base and position per currency.
- "How much have we gained or lost on forex?": `realized_forex_trend` summed over 12 months as gain minus loss.
  - Separate unrealised from `net_unrealized`.
- "Which foreign invoices are risky?": `at_risk_invoices` top 3 with currency, amount, days_to_due.
- "What if the dollar moves 2%?": 2% x |`net_exposure_base`| as an approximation, labelled as such, direction by position.
- "Should we hedge?": compare net exposure with monthly revenue and due dates, recommend a bank forward-contract conversation only if exposure is material.

## Reply shape
Headline: net exposure in INR and its position, or the statement that nothing is open in foreign currency. 3-4 bullets: per-currency position, unrealised vs realised result, riskiest invoice, rate-data caveat. Under 150 words. One action with owner, for example "Treasury to run Exchange Rate Revaluation for the quarter and quote forwards for the largest USD payable."

## Grounding
Call `dashboard_snapshot(dashboard="Financial", skill="nakhoda/financial-forex")` once for instructions and topic data. Topics: `financial_intelligence.forex`. Use `section` only for a narrower follow-up. All figures come from tool results; state the INR base and the rate date. If Currency Exchange rates are missing, say unrealised is unreliable. Never assume a currency or a hedge position that is not in the data.
