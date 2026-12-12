---
name: revenue-attribution
description: "Revenue and gross profit by lead source, the quotation funnel (won, lost, open) and why quotations are lost. Use when the question is about the Attribution tab: which lead source brings revenue, marketing or channel return, quote conversion, win rate, lost reasons, unattributed revenue."
---
# Attribution tab

## Where the data is

The Attribution tab loads on demand and is NOT in `dashboard_snapshot`. There is no attribution key in `sales_intelligence`. Use these instead:

- Quote conversion in the snapshot: `customer_intelligence.summary` (`quote_conversion_rate` in percent, `total_quotes`, `converted_quotes`).
- Its scope is quotations to Customers only, submitted and dated inside the window. Status Ordered counts as converted.
- The tab's own funnel also includes quotations to Leads, so its totals and rate differ. State which one you quote.
- Revenue by source and the funnel: run_pipeline. First call find_tables for Lead, Opportunity, Quotation, Sales Order Item and Sales Invoice Item.
- Total to reconcile with: `sales_intelligence.summary.total_revenue`. Margin context: `sales_intelligence.margins.overall_margin`.
- If run_pipeline cannot reach a table, say it is not permitted or missing. Do not substitute another source.
- Related snapshot figures: `customer_intelligence.summary.total_quotes` and `customer_intelligence.summary.converted_quotes` give the customer-scope funnel counts directly.
- Lead-source tables are often empty in trading companies that log enquiries by phone or WhatsApp. Say so rather than treating it as a failure of the dashboard.
- Margin by source needs the same cost logic as the Margins tab. Reuse revenue-margins for the definition.

## What it means

- Attribution walks the chain Lead.source, then Opportunity (`opportunity_from` Lead, `party_name` the lead), then Quotation (`opportunity`), then Sales Order Item (`prevdoc_docname` is the quotation), then Sales Invoice Item (`sales_order`).
- Only invoices traced through the full chain get a real source. Every other invoice goes to "Unattributed", so source totals still add up to company revenue (returns excluded, net of tax).
- Coverage is the key quality measure. A small attributed share (single-digit percent is common when quotes are raised without opportunities, or sales orders are created directly) means the table says little about channel effectiveness.
- In that case say "mostly unattributed" instead of ranking sources.
- The field used is Lead `source`, the legacy source field. UTM source is usually unfilled.
- Funnel: total is submitted quotations. Won is status Ordered. Lost is status Lost, whether or not a reason is filled. Open or expired is the rest. Conversion is won over total.
- Quotation win rates for a trading business are often 20 to 40 percent. Quotes are heavily price-driven, so a much lower rate with "Price" as top loss reason points at pricing rather than sales effort. Treat the range as a rule of thumb.
- Lost reasons come from the Quotation Lost Reason Detail child table. One quotation can carry several reasons, each counted once per quotation. Free-text `order_lost_reason` is not used.
- Source margin is judged against blended margin. Above 1.2 times is strong, below 0.8 times is weak.
- Attribution is first-touch by the Lead source field. It does not credit repeat orders to marketing, so repeat revenue from a source-acquired customer stays unattributed.

## Reading patterns

- High quote count, low conversion, Price top reason: quotes are not competitive. Check Margins for room to cut, or qualify leads harder.
- Many open or expired quotes: a follow-up gap. List quotes older than their `valid_till`.
- One source with large revenue but low margin: volume at discount. Check the items sold.
- High unattributed share: a process gap, leads not converted to opportunities in ERPNext. Fixing capture matters more than any ranking.
- Source with few orders but high AOV: relationship or tender channel. Small sample, avoid over-reading.
- Transport or sampling as common lost reasons: logistics and sample terms are costing deals, not price.
- Customer-scope conversion higher than the all-quotes funnel rate: lead-stage quotes may be losing more often. Test it by splitting on `quotation_to`.
- Quotes won but invoices unattributed: the Sales Order was created without linking the Quotation. Fix the order entry process.

## Drill down

- Quotation: `status`, `quotation_to`, `party_name`, `transaction_date`, `valid_till`, `grand_total`, `opportunity`, `docstatus = 1`.
- Quotation Lost Reason Detail: `parent`, `lost_reason`.
- Lead: `name`, `source`, `status`, `creation`.
- Opportunity: `opportunity_from`, `party_name`, `status`, `source`.
- Sales Order Item: `prevdoc_docname`, `parent`.
- Group Quotation by `status`, by month, by `party_name`. Group lost reasons by `lost_reason` with a distinct parent count.
- Coverage recipe: Sales Invoice Item with a non-empty `sales_order`, then Sales Order Item with a non-empty `prevdoc_docname`. The share of invoice revenue passing both is the attribution coverage.

## Answer playbook

- "Which lead source brings the most revenue?": say attribution is partial. Run the chain query if feasible. Report the unattributed share first, then the top sources.
- "What is our quote win rate?": `customer_intelligence.summary.quote_conversion_rate` with counts. For all quotes, query Quotation by `status`.
- "Why do we lose quotes?": query Quotation Lost Reason Detail grouped by `lost_reason`. Give the top three with counts.
- "Is marketing working?": revenue by source, margin by source and coverage. Refuse a conclusion if coverage is poor.
- "How many quotes are still open?": Quotation with status Open and `valid_till` not yet passed, against expired.
- "What is our attribution coverage?": the coverage recipe above. Report attributed revenue over `sales_intelligence.summary.total_revenue`.

## Reply shape

Headline: win rate and the coverage caveat. Bullets: top source or top loss reason with counts, open quotes, margin by source if available. Under 150 words. Action: "Sales ops: create an Opportunity for every Lead quote so Lead source flows to the invoice (Quotation.opportunity)."

## Grounding

Call `dashboard_snapshot(dashboard="Sales", skill="nakhoda/revenue-attribution")` once for instructions and topic data. Topics: `sales_intelligence.summary`, `sales_intelligence.margins`, `customer_intelligence.summary`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. State the quotation scope you used. Never rank sources without stating the unattributed share.
