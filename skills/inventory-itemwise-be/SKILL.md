---
name: inventory-itemwise-be
description: "Item-level break-even: contribution margin, break-even quantity, coverage and status per item on the Itemwise break-even tab. Use when the question mentions break-even per item, contribution margin by product, which items cover fixed costs, or which products sell below break-even."
---
# Itemwise break-even (Itemwise break-even tab)

## Where the data is
This tab is NOT in `dashboard_snapshot` for Inventory. It loads from a separate endpoint (`item_breakeven`, fiscal-year basis) when the tab opens. In the snapshot only `inventory_intelligence.*` exists. So:
- For margin context fetch `inventory_intelligence.turnover_analysis` (`gross_margin_pct`, `by_product_group` sales_12m and cogs_12m).
- For item price and cost use `find_tables`, then `run_pipeline` on `Sales Invoice Item`, `Sales Invoice`, `Bin`, `Item`.
- Fixed costs come from the fixed cost centres chosen in Nakhoda Intelligence Settings, summed from `GL Entry` for the fiscal year. Tell the person to open the tab for the per-item table.
Per item the tab shows: `selling_price`, `variable_cost`, `contribution_margin`, `be_qty`, `actual_qty`, `actual_revenue`, `coverage`, `safety_margin`.

## What it means
- Selling price: net invoice amount / qty over the fiscal period; falls back to Item standard rate when the item did not sell.
- Variable cost: Bin valuation rate (fallback latest incoming rate, then Item valuation rate). It is stock cost only; freight and handling are not in it.
- Contribution margin (CM) = selling price - variable cost; 0 when there is no price.
- Fixed cost is allocated to each item in proportion to its total contribution (CM x qty sold). Break-even qty = allocated fixed cost / CM. Coverage = actual qty / break-even qty.
- Consequence: for every item with positive CM and sales, coverage equals total contribution / total fixed costs, the same number for all of them. The per-item split does not rank items; only the company-level coverage is meaningful. Items with CM at or below 0, or no sales, have coverage null.
- Company coverage thresholds in code: above 1.2 green, 1.0 to 1.2 amber, below 1.0 red (contribution does not cover fixed costs).
- No fixed cost centres set: total fixed costs 0, break-even qty 0, coverage null. This is a setup gap, not good news.
- Chemicals traders run thin CM percent, so volume items carry the overhead; negative CM means selling below stock cost.

## Reading patterns
- Every coverage identical: expected from the allocation rule; report it once as the company figure and rank items by CM and revenue instead.
- Many items with negative CM: selling below valuation rate, or valuation inflated by a recent dear receipt; check the latest incoming rate.
- High volume, thin CM, company coverage under 1.2: busy but barely covering overhead; price or cost action needed.
- Items with CM but zero sales: catalogue clutter; consider disabling.
- Coverage blank for all items: fixed cost centres not configured; fix settings first.
- Status column blank on the page: the endpoint does not return a per-item RAG, so do not quote one.

## Drill down
- `Sales Invoice Item` (item_code, qty, base_net_amount) with `Sales Invoice` (posting_date, docstatus): price and volume per item.
- `Bin` (item_code, valuation_rate) and `Stock Ledger Entry` (incoming_rate): cost basis.
- `GL Entry` (account, cost_center, debit, credit, posting_date) with `Cost Center`: the fixed cost pool.
- `Item` (item_group, standard_rate, valuation_rate, disabled).

## Answer playbook
- "Which items lose money?": query price against valuation rate; list negative-CM items by volume.
- "Do we cover fixed costs?": explain company coverage as total contribution / fixed costs, and give `gross_margin_pct` from `turnover_analysis` as context.
- "Why is break-even blank?": fixed cost centres are not set in Nakhoda Intelligence Settings.
- "What price would break even for item X?": needed CM = fixed share / actual qty; add to variable cost; show the arithmetic from run_pipeline figures.

## Reply shape
Headline with the finding (items at negative CM, company coverage, or that setup is missing). 3-4 bullets with item names and CM when computed. Under 150 words. One action with owner, for example "Finance: set fixed cost centres in Nakhoda Intelligence Settings".

## Grounding
Call `dashboard_snapshot(dashboard="Inventory", skill="nakhoda/inventory-itemwise-be")` once for instructions and topic data. Topics: `inventory_intelligence.turnover_analysis`. Use `section` only for a narrower follow-up. Every figure from a tool result. Never invent break-even quantities.
