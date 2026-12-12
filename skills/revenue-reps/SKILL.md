---
name: revenue-reps
description: "Sales representative leaderboard: revenue, orders, customers, average order value, margin and incentives per Sales Person, revenue concentration in one rep, and unattributed revenue. Use when the question is about the Sales Reps tab: who sells the most, rep performance, dependence on one salesperson, rep margin, incentives, commission."
---
# Sales Reps tab

## Where the data is

Root `sales_intelligence`. Currency `sales_intelligence.base_currency`.

- Leaderboard: `sales_intelligence.sales_reps.reps`, ordered by revenue. Row 0 is `sales_intelligence.sales_reps.reps.0`.
- Row fields: `sales_person`, `sales_person_name`, `rank`, `total_revenue`, `total_orders`, `unique_customers`, `avg_order_value`, `total_incentives`, `gross_profit`, `margin_pct`, `trend`.
- Totals on `sales_intelligence.sales_reps`: `top_performer`, `total_reps`, `total_team_revenue`, `total_revenue`, `unattributed_revenue`, `unattributed_revenue_pct`, `unattributed_gross_profit`, `revenue_basis`.
- Blended margin for comparison: `sales_intelligence.margins.overall_margin`.
- Server brief: `sales_intelligence.tab_briefs.rev-reps`.
- Known empties:
  - `reps[].trend` is always an empty list. No per-rep time series exists, so never describe rep trends.
  - `total_incentives` is 0 for every rep when incentives are not recorded on Sales Team. Say "not captured", never "no incentives paid".
- Companion figures: `sales_intelligence.summary.total_sales_reps` is the rep count the page headlines, and `sales_intelligence.dimensions.by_territory` helps check whether a rep's strength is one territory.

## What it means

- Attribution comes from the Sales Team child table on each Sales Invoice. `allocated_amount` is the rep's share of the invoice, and credit notes carry negative shares.
- It does not use the invoice creator, so a billing clerk never ranks as a rep.
- Sales Team amounts often do not add up to invoice totals (partial splits, stale carry-over on returns). `unattributed_revenue` is that shortfall.
- Reps plus unattributed equal `total_revenue`.
- Rep gross profit is the invoice gross profit times the rep's share of that invoice. `margin_pct` is gross profit over the rep's allocated revenue.
- Top-rep share is the top rep's `total_revenue` over `total_team_revenue`. The brief rates 50 percent or more as medium risk.
- The Herfindahl index (sum of squared shares in percent) runs from 10000 divided by rep count (even split) to 10000 (one rep). Above 2500 is concentrated.
- Margin quality is judged against the company's blended margin. Above 1.2 times blended is strong, below 0.8 times is weak, between is in line.
- `unique_customers` per rep can overlap. A customer sold through two reps counts for both, so rep counts can sum to more than the company's `unique_customers`.
- Rep rank is by allocated revenue, not by margin or growth. Say which measure you rank on.

## Reading patterns

- One rep above 50 percent of revenue: key-person risk. Reassign the largest accounts to a second rep.
- High revenue with margin below 0.8x blended: volume bought with discount. Review price lists for that rep's accounts.
- High margin on a small share: the best selling practice sits in the smallest book. Consider moving good accounts or copying the approach.
- `unattributed_revenue_pct` above about 10: Sales Team is not filled on invoices. Rankings understate everyone, so fix master data before judging people.
- Many `unique_customers` with low `avg_order_value`: a broad small-ticket book. Large accounts may be sold through someone else.
- Incentives zero with revenue positive: commission is outside ERPNext or not recorded.
- Rep margins fine while overall margin falls: the decline is in unattributed or house accounts.
- A rep with high `total_orders` but low `avg_order_value`: handles many small tickets. Do not compare raw revenue with a rep on bulk accounts.

## Drill down

- Sales Team: `parent` (invoice), `sales_person`, `allocated_amount`, `allocated_percentage`, `incentives`.
- Join to Sales Invoice: `posting_date`, `customer`, `base_net_total`, `is_return`, `docstatus = 1`.
- Group by `sales_person`, then by `customer` for a rep's book.
- Sales Person (`parent_sales_person`, `enabled`) for the team tree.
- Customer `account_manager` and Territory `territory_manager` show nominal ownership.
- Concentration recipe: Sales Team grouped by `sales_person` and `customer`, to see whether a rep's revenue rests on one or two accounts.
- Unattributed recipe: Sales Invoice with no Sales Team row, grouped by `customer`. These are the accounts to assign.

## Answer playbook

- "Who is our best salesperson?": fetch `sales_reps.reps`. Rank by revenue, then say who leads on margin. Never call revenue alone "best".
- "How dependent are we on one rep?": top share, the brief's retained-revenue figure, and that rep's `unique_customers`. Recommend a backup owner.
- "Which rep gives away margin?": compare each `margin_pct` with `overall_margin`. Name those below 0.8x with the revenue at stake.
- "How much revenue is not assigned to a rep?": `unattributed_revenue` and its pct. Explain it is a data gap.
- "Do we pay incentives?": `total_incentives`. If 0, say not captured and point to Sales Team.
- "Is rep performance improving?": no per-rep trend exists. Query Sales Team by month and `sales_person`, and say the payload has no trend.

## Reply shape

Headline: top rep, share of revenue, rep count. Bullets: margin comparison, second-largest rep, unattributed share, data caveat (empty trend or incentives). Under 150 words. Action: "Sales head: assign a second owner to the top rep's five largest customers (Customer account_manager)."

## Grounding

Call `dashboard_snapshot(dashboard="Sales", skill="nakhoda/revenue-reps")` once for instructions and topic data. Topics: `sales_intelligence.sales_reps`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. Name rep data gaps (empty trend, zero incentives) as missing. Do not guess causes of individual performance. Query Sales Team for specifics.
