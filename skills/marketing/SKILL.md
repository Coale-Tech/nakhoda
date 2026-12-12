---
name: marketing
description: "Overview of the Marketing and CRM dashboard (ERPNext Lead, Opportunity, Quotation): KPIs, which window each figure uses, alerts, data freshness, and which tab skill to load. Use for broad questions such as 'summarise marketing', 'how is the pipeline', 'is CRM healthy', 'what should sales and marketing fix', or anything spanning funnel, sources, trend and territory."
---
# Marketing & CRM overview

## Where the data is
Root key `get_marketing_overview`. Call `dashboard_snapshot` with dashboard="Marketing", then fetch `section` for depth.
- `get_marketing_overview.kpis`: `total_leads`, `new_leads` (created in the period), `open_leads`, `converted_leads`, `lead_conversion_rate`, `open_quote_value` (Draft quotations), `won_value`, `period_won_count`, `expired_value`, `win_rate_by_value`, plus `*_basis` sentences that state each window.
- `get_marketing_overview.funnel` (skill `marketing-leads-funnel`), `.pipeline_by_status`, `.alerts`.
- `get_marketing_overview.source_performance` (skill `marketing-campaigns-attribution`).
- `get_marketing_overview.lead_trend`, `.trend_summary`, `.territory_performance`, `.owner_performance` (skill `marketing-trend-coverage`).
- `get_marketing_overview.data_freshness` (`latest_activity`, `days_stale`), `.currency` (INR), `.period`, `.period_start`.
- `get_marketing_overview.tab_briefs.<channels|trend|coverage>`: server-written headline, details, actions.
  - quote them.
- The Win Probability tab is not in this payload.
  - it ranks open leads by a weighted rule score (not a trained model). Use run_pipeline on Lead for it.

## What it means
- The data is ERPNext's own Lead, Opportunity and Quotation.
  - the separate Frappe CRM app (CRM Lead / CRM Deal) is deliberately not read.
- Windows differ, read the `*_basis` text: `new_leads`, `won_value`, `expired_value`, `win_rate_by_value` and `period_won_count` use the selected period (YTD here is January 1, calendar year). `total_leads`, `converted_leads`, `lead_conversion_rate`, funnel, source, territory and owner tables are ALL TIME. `open_quote_value` is the live Draft pile, any age.
- `lead_conversion_rate` = Converted leads / all leads (all time). `win_rate_by_value` = won / (won + expired + lost) in value, period only.
- `open_leads` counts Lead status Lead, Open, Inquiry, Interested; Replied is not counted open.
- Alerts (`alerts[]`) fire at fixed thresholds: more than 50% of leads still open.
  - expired value above won value.
  - last 3 months of intake under half of the first 3 of the trend.
  - one source above 60% of leads.
  - latest activity older than 60 days (critical).
- Healthy: `days_stale` under 7.
  - conversion at or above the B2B chemicals rule of thumb of 5-10% for portal leads.
  - expired below won.
  - no source over 60%. Concerning: stale data, expired above won, intake falling over 50% from peak.

## Reading patterns
- `days_stale` over 60: everything after `latest_activity` is missing. Lead intake "collapse" may be a CRM not being used, not demand falling.
  - check Sales Orders and Sales Invoices for the same weeks before blaming marketing.
- Huge `open_quote_value` but small `won_value`: quotes are being raised and left Draft.
  - clean up or follow up.
  - expired value shows what already lapsed.
- Conversion low overall but high for one source or owner: the process works, the lead supply is the issue.
  - see `marketing-campaigns-attribution`.
- `new_leads` far below the monthly run-rate in `lead_trend`: period window starts recently, or intake dropped.
  - compare with `trend_summary`.
- Quotations count above leads for a source: several quotes per lead, so quotations per lead is not conversion.
- `period_won_count` high but `lead_conversion_rate` low: wins come mostly from existing customers, not new leads (Customer link on Quotation).

## Drill down
Lead (status, source column if exposed, territory, lead_owner, industry, qualification_status, creation, utm_source, utm_campaign), Opportunity (status, opportunity_from, party_name, sales_stage, order_lost_reason, expected_closing), Quotation (status, party_name, base_grand_total, valid_till, order_lost_reason, territory, transaction_date), Sales Order (customer, transaction_date, grand_total), Campaign (campaign_name), Communication and Event for follow-up activity.

## Answer playbook
- "Summarise marketing": snapshot, then headline conversion plus won value with windows named.
  - stale-data alert first if present.
  - one bullet each on funnel, channel, trend.
- "Is CRM healthy": `data_freshness.days_stale`, open lead share, expired vs won, alerts list.
- "What to fix first": the highest-severity `alerts` and `tab_briefs.*.actions` with their DocType owner.
- Anything on one tab: load that tab skill.

## Reply shape
Headline with the key number and its window (for example conversion all time, won value this period). 3-4 bullets: funnel leak, best and worst channel, intake trend, data freshness. Under 150 words. One next action naming the DocType and who owns it (sales rep on Lead, manager on Draft Quotations).

## Grounding
Call `dashboard_snapshot(dashboard="Marketing", skill="nakhoda/marketing")` once for instructions and topic data. Topics: `get_marketing_overview.kpis`, `get_marketing_overview.funnel`. Use `section` only for a narrower follow-up. Every figure from a tool result in INR. Never mix all-time and period figures in one ratio; name each window. Name missing data (no UTM, unattributed source) as missing.
