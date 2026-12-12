---
name: customer-cohorts
description: "Retention of new customers by the month they first bought: share who buy again in month 1, 2, 3 and later, cohort sizes, and average retention curve. Use when the question is about the Cohorts tab: do new customers come back, repeat purchase, retention, churn after first order, which acquisition month retained best."
---
# Cohorts tab

## Where the data is

Root `customer_intelligence`.

- Matrix: `customer_intelligence.cohort_analysis.cohort_retention`. It holds up to the last 12 cohorts. Each has `cohort` as YYYY-MM, `size`, and `retention` keyed by month offset "0", "1" and so on, in percent.
- A single cohort is `customer_intelligence.cohort_analysis.cohort_retention.0`.
- Average curve: `customer_intelligence.cohort_analysis.average_retention`. Keys run from "0" (always 100) to the oldest reachable month.
- Cohort count: `customer_intelligence.cohort_analysis.cohort_count`.
- Server brief: `customer_intelligence.tab_briefs.cust-cohorts` (month 1 and month 2 retention, month 2 drop, best month-1 cohort, severity).
- Context: `customer_intelligence.summary.total_customers` (all buyers) against the sum of cohort `size` (only newly acquired customers).
- Empty cases:
  - A `cohort_count` of 0 and an empty matrix mean no customer made a first-ever purchase inside the window. Say there is nothing to cohort.
  - A cohort's missing high offsets are unknown (that month has not happened yet), not zero.

## What it means

- Cohort month is the month of the customer's lifetime first invoice. A long-standing customer is never relabelled new by the window.
- Only customers acquired inside the window are cohorted. Activity counted is inside the window.
- `retention["n"]` is the percent of the cohort with at least one invoice in the calendar month n months after the cohort month.
- Offset 1 is the next calendar month. A customer whose first order was on the 28th and who reorders on the 3rd counts as month-1 retained.
- Averages include only cohorts that have reached each offset. Later offsets rest on fewer, older cohorts and move more.
- Page severity for month-1 retention: 50 percent or more is good, 25 to 50 is watch, below 25 is concerning.
- Those bands suit consumer products. A B2B chemicals buyer commonly orders every 1 to 3 months or by season, so month-1 retention of 15 to 30 percent can be normal.
- Judge by the plateau (months 3 to 9), which shows the loyal core, and by whether it holds or keeps sinking.
- A zero at one offset followed by a positive value later is a buyer who skips months, not a lost customer.
- Cohort `size` under about 10 makes every percent coarse, since one customer is 10 percent. Do not rank small cohorts.
- The newest cohort is a partial month with few offsets. The oldest cohort in the window may be partial at its start.
- Cohorts show repeat behaviour of new buyers only. Retention of the whole base is a different question, answered by churn risk in the customer skill.

## Reading patterns

- Month 1 low and months 2 to 9 flat near the same number: first-order churn, then a stable repeat core. Fix the first 30 days.
- Steady decline across months: no habit forms. Look at product fit and service after the first order.
- Best cohort tied to a campaign, tender or season: replicate what brought those customers in.
- Month 1 high but falling hard by month 3: trial-and-leave buyers (one sample, one order).
- Average curve rising at later offsets: seasonal repurchase. Compare with customer-patterns.
- Large cohort sizes with weak retention: acquisition effort is leaking.
- Retention fine but revenue per returning customer falling: they return for smaller orders. Check order value in the directory.
- Retention rising in newer cohorts: onboarding or product mix improved. Confirm it is not just because newer cohorts have fewer months observed.

## Drill down

- Sales Invoice: `customer`, `posting_date`, `base_net_total`, `is_return = 0`, `docstatus = 1`. Use it for each customer's first invoice date and later months.
- Customer: `creation`, `customer_group`, `territory`, `lead_name`. Lead: `source`. These show where retained or lost cohorts came from.
- Quotation and Opportunity for the first-order channel.
- Group first-invoice month by `territory` or `customer_group` for retention drivers.
- No-second-order recipe: Sales Invoice grouped by `customer` having exactly one invoice in the window, with first `posting_date` more than 30 days ago. This is the follow-up list.

## Answer playbook

- "Do new customers come back?": `average_retention` months 1 to 3 with the plateau. Add the brief headline.
- "Which cohort retained best or worst?": `cohort_retention`. Compare offset 1 and offset 3 for cohorts of at least 10. Name cohort, size and percents.
- "Is retention improving?": compare older and newer cohorts at the same offset only.
- "How many new customers did we get?": cohort `size` per month, summed. Mention the window.
- "What should we do about repeat orders?": the brief action (re-engage within the first month) plus the new customers with no second invoice, from run_pipeline.
- "Which new customers never reordered?": the no-second-order recipe. Give names, first invoice value and days since.

## Reply shape

Headline: month-1 retention and where the curve settles. Bullets: best and weakest cohort with size, the month 2 drop, a caveat about small or partial cohorts. Under 150 words. Action: "Sales team: call every new customer 3 weeks after first invoice (Customer, Sales Invoice date)."

## Grounding

Call `dashboard_snapshot(dashboard="Customer", skill="nakhoda/customer-cohorts")` once for instructions and topic data. Topics: `customer_intelligence.cohort_analysis`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. Treat missing offsets as unknown. Quote cohort size next to every percent.
