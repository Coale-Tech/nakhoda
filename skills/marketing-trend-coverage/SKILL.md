---
name: marketing-trend-coverage
description: "The Marketing 'Trend', 'Coverage' and 'Win Probability' tabs: monthly lead intake and conversions, peak vs recent, last-12 vs prior-12 months, territory and lead-owner performance, unassigned leads, CRM data freshness and open-lead scoring. Use when the question is about lead volume over time, intake falling, seasonality, which territory or sales owner converts, coverage gaps, or which open leads to chase."
---
# Marketing trend, coverage and lead priority

## Where the data is
- `get_marketing_overview.lead_trend`: list of {month "YYYY-MM", leads, converted} for the 12 months before the period start through the latest month with data (so up to about 24 rows).
- `get_marketing_overview.trend_summary`: `peak_month` {month, leads, converted, label}, `last_12_months` {leads, label}, `prior_12_months` (null unless 24 months exist), `basis`.
- `get_marketing_overview.territory_performance`: top 10 {territory, leads, converted}.
  - `.owner_performance`: top 10 {owner, leads, converted, conversion_rate}. Both ALL TIME. `Unassigned` is a bucket.
- `get_marketing_overview.data_freshness`: `latest_activity`, `days_stale`. `.kpis.new_leads` (selected period) and `.kpis.period_label`.
- `get_marketing_overview.tab_briefs.trend` and `.tab_briefs.coverage`: server sentences with actions.
- Win Probability tab: separate endpoint, not in the snapshot.
  - open leads ranked by a weighted rule score on source, territory, industry, engagement, size and age. It is not a trained model, so no accuracy exists.
  - it learns from closed leads (won/lost counts). Reproduce the idea with run_pipeline on Lead.
- Units: leads and conversions are counts.
  - `conversion_rate` is percent. Territory and owner rows are NOT limited to the period.

## What it means
- The trend months are by Lead.creation. The last month on the chart is the latest month with data, not necessarily this month.
  - `last_12_months.label` shows its true span. If `days_stale` is large, "last 12 months" ends in the past.
- Intake drop = 1 - (average of last 3 months / peak month). The trend brief is "high" at 50% or more below peak. A fall of that size with stale data usually means CRM not maintained.
  - confirm against Sales Order creation.
- `converted` in a month is leads CREATED that month which have since become Converted, so recent months look worse simply because they have had less time to convert (cohort lag). Compare conversion only among months at least 3-6 months old.
- Coverage thresholds the brief uses: a territory counts only with 100 or more leads, an owner with 50 or more.
  - below that a rate is noise. Territory is "low" when its rate is under the overall `lead_conversion_rate`.
- `owner_performance.conversion_rate` partly reflects lead quality assigned (a rep fed portal leads converts less than one handed referrals).
  - do not rank people on it alone.
- `Unassigned` territory or owner means leads never routed; nobody is accountable.

## Reading patterns
- Intake down sharply while conversion % stable: top of funnel problem (spend, portal listing, CRM entry), not sales skill.
- Intake stable while converted per month falls: sales follow-up or pricing problem.
  - check Expired quotations in `marketing-leads-funnel`.
- Seasonality: Indian chemical demand tracks the April start of fiscal year, post-monsoon and pre-festival buying.
  - compare the same month year on year via `prior_12_months`, not month to month.
- One big territory with low conversion: coverage gap or a lead-quality problem (portal-heavy city).
  - check its sources.
- Owner with high conversion on high volume: keep and learn from.
  - owner with high volume and very low conversion: reassign or retrain.
- Many `Unassigned` leads: set Lead Owner assignment rules; unassigned leads convert worst.

## Drill down
Lead: group by month of creation, territory, lead_owner, status, qualification_status, industry; filter creation range; count rows older than 30 days still Open or Lead for the chase list. Opportunity (opportunity_owner, territory, status). Quotation (territory, status, transaction_date). ToDo and Event on Lead for follow-up activity; Communication count per lead for engagement. Territory (parent_territory) for hierarchy.

## Answer playbook
- "Is lead volume falling": fetch `get_marketing_overview.trend_summary` and `.lead_trend`.
  - give peak, recent 3-month average, last 12 vs prior 12 if present, and the stale-data caveat.
- "Which territory is weak": fetch `territory_performance`.
  - list territories with 100+ leads under the overall conversion rate with counts.
- "Who converts best": fetch `owner_performance`; name owners with 50+ leads, note lead-mix caveat.
- "Which leads should we chase": run_pipeline on Lead where status in (Open, Interested, Lead), order by creation desc, limit 20, with owner and territory.
  - say the ranking is by recency and status, not a model.
- "Why did intake drop in month X": show the monthly rows around X.
  - check whether CRM activity stopped (`data_freshness`).

## Reply shape
Headline: intake now versus peak with months and counts. Bullets: last 12 vs prior 12, weakest territory and rate, best owner and rate, freshness. Under 150 words. Next action: sales head audits CRM entry for the dropped months, or reassigns Unassigned leads.

## Grounding
Call `dashboard_snapshot(dashboard="Marketing", skill="nakhoda/marketing-trend-coverage")` once for instructions and topic data. Topics: `get_marketing_overview.lead_trend`, `get_marketing_overview.territory_performance`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name stale CRM data and null prior-12 as missing. Never present the win-probability ranking as a trained forecast.
