---
name: marketing-leads-funnel
description: "The Marketing 'Funnel' tab: lead to opportunity to quotation to order stages, stage-to-stage conversion, lead status mix, open vs converted leads, quotation values (open, won, expired) and win rate. Use when the question is about the sales funnel, where leads drop, conversion rate, pipeline value, expired quotations, win rate, or lead statuses."
---
# Marketing funnel and pipeline

## Where the data is
- `get_marketing_overview.funnel`: 4 rows in order Leads, Reached Opportunity, Quoted, Ordered, each with `label`, `count`, `value`, `conversion_from_prev` (percent, null for the first stage), and on Quoted and Ordered also `count_basis`, `doc_count`, `doc_count_basis`. Index paths work, for example `get_marketing_overview.funnel.2`.
- `get_marketing_overview.pipeline_by_status`: list of {status, count} for all leads (Quotation, Converted, Lost Quotation, Open, Interested, Lead, Opportunity, Replied, Do Not Contact, Unset).
- `get_marketing_overview.kpis`: `total_leads`, `open_leads`, `converted_leads`, `lead_conversion_rate`, `open_quote_value`, `won_value`, `expired_value`, `win_rate_by_value`, `period_won_count`.
- `get_marketing_overview.alerts[]` ({severity, title, description}); `.data_freshness.days_stale`.
- Units: counts of distinct leads.
  - values in `get_marketing_overview.currency` (INR). Funnel counts are ALL TIME and cumulative by status.
  - `won_value`, `expired_value` and `win_rate_by_value` are the selected period.

## What it means
- Stages count the same unit (leads), so each `conversion_from_prev` is meaningful. Reached Opportunity = leads at Opportunity, Quotation, Converted or Lost Quotation. Quoted = leads at Quotation or beyond. Ordered = leads with status Converted.
- `doc_count` on Quoted is the number of Quotation DOCUMENTS (all statuses, can exceed lead count). `doc_count` on Ordered is quotations with status Ordered (one lead can have several), so it can be larger than Converted leads.
- `value` on Quoted is the sum of Quotation base_grand_total of every quote that is not cancelled, any status.
  - it is not pipeline. Pipeline value to chase is `kpis.open_quote_value` (Draft only).
- `win_rate_by_value` = ordered / (ordered + expired + lost) by value in the period.
  - open quotes are excluded, so a high rate can sit beside a large unresolved pile.
- Healthy: Reached Opportunity over 40% of leads for a qualified-lead business, Quoted to Ordered over 20% in B2B chemicals, open leads under 50% of all leads, expired value below won value. Concerning: biggest single stage drop below 10% pass-through, `open_leads` over half of all leads (alert "Funnel is bottlenecked at intake"), expired above won (alert "Quotations are expiring unconverted").
- Conversion here is lead-based.
  - repeat customers who order without a Lead record do not appear, so true customer win rate is higher than `lead_conversion_rate`.

## Reading patterns
- Largest drop at Lead to Reached Opportunity: qualification is the leak.
  - check Lead `qualification_status` and unanswered Open/Inquiry leads.
- Large drop at Quoted to Ordered: pricing, follow-up or competition.
  - check Quotation `order_lost_reason` and Expired.
- Lots of leads in Interested or Open for months: unworked inventory of leads; assign owners.
- `Lost Quotation` leads count as reached Quoted: a high number means quotes are being lost, not leads failing to qualify.
- Expired value above won value in the same period: quotes are valid for a window (valid_till).
  - follow-ups happen after expiry or never.
- Funnel looks fine but `days_stale` is high: stages are frozen in time; recent weeks are missing.

## Drill down
Lead grouped by status, lead_owner, territory, industry, qualification_status, month of creation. Opportunity grouped by status, sales_stage, order_lost_reason, opportunity_owner. Quotation grouped by status, party_name, territory, month, with sum of base_grand_total; filter status=Draft with valid_till past for stale drafts; status=Expired for lapsed value. Sales Order joined by quotation link for ordered value. Lost Reason Detail for loss causes.

## Answer playbook
- "Where does the funnel leak": fetch `get_marketing_overview.funnel`.
  - compute the pass-through at each stage from counts, name the lowest, give the numbers.
- "What is our conversion": `kpis.lead_conversion_rate` with converted and total counts, label it all time and lead-based.
- "How much pipeline is open": `kpis.open_quote_value`.
  - say it is Draft quotations at any age, then list the top 5 Drafts by value via run_pipeline.
- "How much expired / what is the win rate": `expired_value`, `won_value`, `win_rate_by_value` for the stated period.
- "Lead status breakdown": `pipeline_by_status`; share of open versus Quotation versus Converted.

## Reply shape
Headline: all-time conversion with counts, or the biggest funnel leak. Bullets: stage pass-through, open Draft value, won versus expired this period, freshness warning if any. Under 150 words. Next action: sales owner chases oldest Draft quotations or assigns unworked Open leads.

## Grounding
Call `dashboard_snapshot(dashboard="Marketing", skill="nakhoda/marketing-leads-funnel")` once for instructions and topic data. Topics: `get_marketing_overview.funnel`, `get_marketing_overview.pipeline_by_status`. Use `section` only for a narrower follow-up. Every figure from a tool result in INR. Name the window of every number. Do not call quoted value pipeline.
