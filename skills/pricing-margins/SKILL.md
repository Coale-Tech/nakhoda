---
name: pricing-margins
description: "Margin by item on the Pricing dashboard: average selling rate vs stock valuation rate, margin per unit and margin percent for the top 25 items by revenue, below-cost items and null margins. Use when the question is about item margins, which products lose money, selling below cost, average rate, valuation cost, or why margin shows blank."
---
# Pricing Margins (margin by item)

## Where the data is
`get_selling_price_intelligence.margin_by_item`: list of up to 25 items, highest revenue first, last 365 days, INR.
- `item_code`, `item_name`, `item_group`.
- `revenue`: sum of base net amount (after discounts, tax excluded).
- `qty`: sum of stock quantity sold (stock UOM).
- `avg_rate`: revenue / qty, the realised selling price per stock unit.
- `valuation_rate`: mean of `Bin.valuation_rate` across warehouses where actual_qty is above 0.
- `margin_per_unit` = avg_rate minus valuation_rate; `margin_pct` = margin_per_unit / avg_rate x 100.
- Use paths such as `get_selling_price_intelligence.margin_by_item.0` for a single item.
- Null: `valuation_rate`, `margin_per_unit` and `margin_pct` are null when the item has no Bin with stock on hand.
  - That is unknown cost, not zero cost and not 100% margin.
  - If every row is null the warehouse holds no valued stock (or Bin rows are missing), and the Executive inventory value will also be 0.
- Items outside the top 25 are not in the payload; say so when asked for "all items".

## What it means
- Healthy: margin_pct clearly positive and in line with the item group's norm.
  - For a chemicals trader 5 to 15% gross is usual.
    - Below 3% is fragile because freight, handling and finance cost are not in valuation.
  - Above 25% suggests a niche or contracted price, or a stale low valuation.
- Negative margin_pct: sold below stock cost, the page's high-severity signal.
  - Check whether valuation is stale after a price fall, or the sale was a genuine loss.
- Valuation is the current moving-average or FIFO value, not the purchase cost at the time of sale.
  - After a raw-material price rise, today's valuation overstates the past margin loss.
    - After a fall, it understates it.
- `avg_rate` mixes customers and dates, so a wide spread hides in the average; query lines to see it.
- Margin_per_unit times qty approximates absolute margin; rank by it to find where profit actually comes from.
- A small revenue item with a huge percentage margin matters less than a large item at 2%.

## Reading patterns
- Top revenue item at the lowest margin: price is buying volume; renegotiate or add a floor.
- All margins null: valuation missing, so do not rank by margin.
  - Fall back to purchase price comparison (Purchase Invoice Item) and say it is an estimate.
- Same `item_group` showing very different margins: pricing is inconsistent across customers or valuation differs by warehouse.
- Negative margin on an item with many invoices: systematic, a price list problem; on few invoices: a one-off deal.
- High `avg_rate` but low margin: cost is the issue (supplier price, landed cost not capitalised).
- Margin falling in Overview and Executive gross margin red: look first at the top three revenue items here.
- Item with revenue but zero valuation_rate (not null): zero-cost stock, an inventory data error to fix.
- Margin pct good, qty tiny: not material; do not recommend action.

## Drill down
- Sales Invoice Item + Sales Invoice (docstatus 1, is_return 0): item_code, customer, posting_date, qty, stock_qty, rate, base_net_amount, price_list_rate.
  - Group by item_code and month or customer to see the rate spread.
- Bin: warehouse, actual_qty, valuation_rate, stock_value for the item.
- Stock Ledger Entry: valuation_rate and incoming_rate over time to see cost moves.
- Purchase Invoice Item and Purchase Receipt Item: rate, landed_cost_voucher_amount (Landed Cost Voucher) for true cost.
- Item: item_group, stock_uom, valuation_method, last_purchase_rate.

## Answer playbook
- "Which products lose money?": fetch `margin_by_item`.
  - List items with margin_pct below 0 sorted ascending with avg_rate vs valuation_rate.
  - If none, say none among the top 25.
  - If values are null say cost is unknown.
- "What is our best margin product?": highest margin_pct, then confirm with margin_per_unit x qty.
- "What is the margin on item X?": find `item_code` in the list.
  - Give avg_rate, valuation_rate, margin_pct.
  - If outside top 25, query Sales Invoice Item.
- "Why is margin blank?": explain Bin valuation rule and check Bin for the item.
- "Where does the margin come from?": rank by margin_per_unit x qty, top three.

## Reply shape
Headline: the lowest-margin significant item with its margin_pct, or the statement that margins are unknown because valuation is missing. 3-4 bullets: best and worst items, below-cost count, rate vs cost for the key item, one data caveat. Under 150 words. One action with owner, for example "Sales head to reprice the below-cost item; Stores to correct Bin valuation for items with null cost."

## Grounding
Call `dashboard_snapshot(dashboard="Pricing", skill="nakhoda/pricing-margins")` once for instructions and topic data. Topics: `get_selling_price_intelligence.margin_by_item`. Use `section` only for a narrower follow-up. Margins come only from returned fields; do not compute margin where `valuation_rate` is null. State the 365-day basis. Say when cost is unknown. Never infer a cost price.
