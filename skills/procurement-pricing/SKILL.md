---
name: procurement-pricing
description: "Purchase price variance by stock item: items bought above their own average rate, volatile items, and potential savings. Use when the question is about the Price intelligence tab: price increases, which items got dearer, rate variance, volatile prices, savings opportunity, renegotiation, are we paying more."
---
# Price Intelligence

## Where the data is
Via `dashboard_snapshot(dashboard="Procurement", section=...)`:
- `procurement_intelligence.price_intelligence.items_analyzed`: count of stock items with 3 or more purchases in the window.
- `procurement_intelligence.price_intelligence.price_increases_count`: items whose last rate is above their window average by more than 5%.
- `procurement_intelligence.price_intelligence.price_increases` (10), `volatile_items` (10, price range above 20% of the average), `price_variance_items` (20, the most frequently bought items).
- Item fields: `item_code`, `item_name`, `item_label`, `item_group`, `purchase_count`, `avg_rate`, `min_rate`, `max_rate`, `last_rate`, `price_variance_pct`, `price_range_pct`, `potential_savings`. All rates are INR per stock UOM.
- `procurement_intelligence.price_intelligence.total_potential_savings` (INR, across all analysed items, not just the ones listed).
- `procurement_intelligence.tab_briefs.pricing.headline`.
Windowed by `date_filter`. Only submitted Purchase Invoices, no returns, and only stock items. Service and non-stock lines are excluded, so freight and services are not covered. Empty lists with `items_analyzed` 0 mean no item was bought 3 times, not that prices are stable.

## What it means
- Rate per stock UOM = invoice `base_rate` divided by the line's `conversion_factor`, so packs and units are put on one basis.
- `price_variance_pct` = (last rate minus average) / average, in percent. Positive means the latest purchase is dearer than usual.
- `price_range_pct` = (max minus min) / average. Over 20% flags the item as volatile.
- `potential_savings` = total cost minus (minimum rate times quantity). It is the bill if everything had been bought at the lowest price ever paid in the window. Treat it as an upper bound. Real savings are a fraction, since the minimum may be a one-off, a different grade, or a different supplier or quantity.
- A savings total above about 5 to 8% of spend (`spend_overview.total_spend`) is either real leakage or bad data (see UOM below).
- Chemicals move with feedstock, crude and the USD/INR rate. A rise across all items in one group is market, a rise in one item at one supplier is negotiable.
- Unit trap: a range above 100% on an item bought only a few times usually means mixed UOMs or pack sizes recorded under one item code (for example a 25 kg bag and a kg), or a rate keyed per tonne. Check Item `stock_uom` and the UOM conversion table before acting.

## Reading patterns
- Many `price_increases` and low `total_potential_savings`: small drifts, not a bargaining priority.
- Few items with huge `potential_savings`: concentrate on them, they carry the money.
- High `price_range_pct` and `purchase_count` just 3: data or unit issue first.
- `last_rate` far above `avg_rate` with a single supplier: ask for the quote history, or find an alternative (see `procurement-risks` single source).
- `price_increases_count` over 30% of `items_analyzed`: broad inflation or a currency move. Compare with INR/USD.
- `avg_rate` equals `min_rate` and `last_rate`: a fixed contract price, nothing to negotiate.
- `item_group` "All Item Groups": items ungrouped, so group-level price analysis is not possible.

## Drill down
- Purchase Invoice Item: `item_code`, `base_rate`, `conversion_factor`, `stock_qty`, `uom`, `base_amount`, `parent`. Join to Purchase Invoice for `supplier`, `posting_date`, `is_return` = 0, `docstatus` = 1.
- Group by supplier for the same item to find who charges more. Group by month to see when it moved.
- Item: `stock_uom`, `item_group`, `is_stock_item`. UOM Conversion Detail on the item.
- Purchase Order Item `rate` for what was agreed versus what was billed.

## Answer playbook
- "Which items have increased in price?": `price_increases` sorted by `price_variance_pct`, name, last rate versus average, `purchase_count`.
- "What is the savings potential?": `total_potential_savings` with the upper-bound warning and its share of spend.
- "Which prices are unstable?": `volatile_items` by `price_range_pct`, with a note for the UOM check.
- "Who sells this item cheapest?": run a pipeline on Purchase Invoice Item for the item, group by supplier with average `base_rate` per stock UOM.
- "Are we paying more than before?": compare `last_rate` to `avg_rate` for the top items, and say what share of items is above average.

## Reply shape
Headline: number of items bought above average and the savings upper bound. Bullets: the largest increase with rates, the most volatile item, caveat on UOM or one-off minimum, supplier comparison if queried. Under 150 words. Action: Purchase Manager to request revised quotes for the top three items, quoting Purchase Invoice Item rates.

## Grounding
Call `dashboard_snapshot(dashboard="Procurement", skill="nakhoda/procurement-pricing")` once for instructions and topic data. Topics: `procurement_intelligence.price_intelligence`. Use `section` only for a narrower follow-up. Every rate and percentage from a tool result with its stock UOM. Call savings an upper bound. Do not infer causes the data cannot show.
