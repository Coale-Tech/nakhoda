---
name: marketing-campaigns-attribution
description: "The Marketing 'Channels' tab: lead sources (IndiaMart, Trade India, Google, existing customers and so on), per-source leads, conversion, quoted and won value, value per lead, channel concentration, and why campaign-level ROI or cost per lead cannot be answered. Use when the question is about channels, lead sources, which source pays, campaign performance, attribution, marketing ROI or cost per lead."
---
# Marketing channels and attribution

## Where the data is
- `get_marketing_overview.source_performance`: list (top 12 sources by lead count) of {source, leads, converted, quotations, quoted_value, won_value, conversion_rate, value_per_lead}. Index paths work, for example `get_marketing_overview.source_performance.0`.
- `get_marketing_overview.tab_briefs.channels`: headline contrasting best value-per-lead source with the largest-volume source, details per source, and actions (protect best, review largest, follow up zero-won channels).
- `get_marketing_overview.alerts[]`: look for "Lead supply is concentrated in one channel".
- `get_marketing_overview.kpis.total_leads` is the denominator for each source's share.
- Units: counts are leads (all time).
  - `quoted_value`, `won_value` and `value_per_lead` are INR (`get_marketing_overview.currency`), all time, NOT period-filtered by design (channel quality is structural).
- A source named `Unattributed` holds leads with no source recorded.
- NOT AVAILABLE: spend per channel, cost per lead, ROAS, per-campaign revenue. The payload has no cost data.
  - `Campaign` has a single record and UTM fields are essentially unpopulated on this site. Say so.
  - do not invent a cost.

## What it means
- `source` is the legacy Lead/Quotation source column.
  - this site has historically filled it for nearly all records while `utm_source` and `utm_campaign` stay empty (verify with a count on Lead before asserting). So attribution is by that source label, not UTM.
- `conversion_rate` = converted leads / leads of that source (percent). `won_value` = sum of Quotation value with status Ordered tagged with that source (quotation source, which can differ from the lead source for the same customer). `value_per_lead` = `won_value` / `leads`.
- `quotations` counts Quotation documents and may exceed `leads` (several quotes per lead).
  - `quoted_value` is every non-cancelled quote of that source, so quoted value is demand signalled, not pipeline.
- Concentration: one source above 60% of all leads triggers the alert. For B2B chemicals the portals (IndiaMart, Trade India) give volume at low conversion (single digit percent) while existing-customer and referral sources give small volume at conversion several times higher.
  - that contrast is the typical finding.
- Healthy: top source under 60% of leads.
  - every source over 100 leads with at least some won value.
  - value per lead of paid portals above their annual subscription divided by leads (ask the owner for the subscription amount, it is not in ERPNext data).
- Concerning: a high-volume source with zero or tiny `won_value`.
  - large `Unattributed`.
  - quoted value huge but won value near zero (quotes not turning into orders).

## Reading patterns
- Biggest source by volume has the lowest value per lead: the pipeline depends on the noisiest channel.
  - shift effort to higher value-per-lead sources.
- Source with high conversion_rate but low value per lead: converts small orders.
  - compare average order via won_value / converted.
- Source with many quotations per lead and no won value: sales effort is being spent on unqualified enquiries.
  - qualify before quoting.
- `Unattributed` rising: source not captured at lead creation; fix at intake.
- Existing Customer source winning far more per lead: repeat business is the engine.
  - protect account management, not just lead generation.
- Won value by source adds to less than `kpis.won_value`: sources outside the top 12 and period vs all-time windows differ.
  - say so rather than reconciling.

## Drill down
Lead: group by source column only if find_tables exposes it (it is a legacy column and may not be listed); otherwise group by territory, industry, lead_owner, utm_source, utm_campaign, type, request_type. Quotation: group by status and party; Sales Order and Sales Invoice by customer for realised revenue; Customer (customer_group, territory) to tell new from existing. Campaign (campaign_name). Opportunity (opportunity_from, order_lost_reason). Expense accounts for marketing and portal subscriptions: GL Entry filtered to accounts such as Advertisement and Marketing Expenses to get spend, then divide by `leads` yourself, naming the assumption.

## Answer playbook
- "Which channel is best": fetch `get_marketing_overview.source_performance`.
  - rank by `value_per_lead`, then by `conversion_rate`.
  - show leads and won value.
  - mention volume share.
- "Are we over-dependent on a channel": top source share of `kpis.total_leads`, and whether the concentration alert is present.
- "Marketing ROI / cost per lead": state no spend is in the payload.
  - offer GL spend by marketing account from run_pipeline and compute only from that result.
- "Which campaign worked": no campaign attribution; give channel-level results and say campaigns are not tagged.
- "Where is quoted value not converting": rows with large `quoted_value` and low `won_value`.

## Reply shape
Headline: best channel versus largest channel with value per lead for each. Bullets: concentration share, zero-won channels, attribution gap. Under 150 words. Next action: sales head to tag source and campaign (UTM) on every Lead, and review the return on the largest channel.

## Grounding
Call `dashboard_snapshot(dashboard="Marketing", skill="nakhoda/marketing-campaigns-attribution")` once for instructions and topic data. Topics: `get_marketing_overview.source_performance`. Use `section` only for a narrower follow-up. Every figure from a tool result in INR. Never state cost, ROI or ROAS without a spend figure from a tool result.
