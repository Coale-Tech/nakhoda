---
name: pricing-discounts
description: "Discount pressure on the Pricing dashboard: value given away vs list price per item, list value, net revenue, discount total and discount depth. Use when the question is about discounts, price concessions, list price leakage, how much we discount, which items are discounted most, or discount as a percent of list."
---
# Pricing Discounts (discount pressure)

## Where the data is
Root `get_selling_price_intelligence`, INR, last 365 days.
- `discount_pressure`: top 15 items by discount_value, each {item_code, item_name, revenue, qty, list_value, line_count, discount_value}.
  - `list_value` = sum of price_list_rate x stock qty over invoice lines.
  - `revenue` = sum of base net amount for those lines (after discounts).
  - `discount_value` = list_value minus revenue, kept only when above 0.
  - `line_count` = invoice lines counted.
- `discount_total`: discount value summed over ALL discounted items, not only the top 15.
- Only invoice lines with price_list_rate above 0 are included.
  - Lines without a price-list price (free-typed rates) are invisible here.
- Items sold above list price are dropped, so the total is gross discount not net of premium sales.
- Empty list or `discount_total` 0: no discounted lines in the window, or price list rates are not used on invoices.

## What it means
- Discount depth for an item = discount_value / list_value x 100.
  - Under 3% is routine negotiation.
    - 3 to 8% is meaningful.
    - Above 8% to 10% on a commodity trade usually exceeds the margin you have, so it should need approval.
  - Compare it with the item's margin_pct in `margin_by_item`: a discount larger than the margin means that lines are sold at a loss against list.
- Share of the total: item discount_value / `discount_total`. The top 3 holding more than half means discounting is concentrated.
- Average discount per line = discount_value / line_count.
  - A high figure on a low line count means a few big negotiated deals.
- Caveats you should flag honestly:
  - price_list_rate is in the invoice's transaction unit and currency, while quantity and revenue are in stock unit and INR. For items sold in a different UOM than stock, or in foreign currency, list_value is not exactly comparable. Treat odd-looking outliers as suspect and verify with Sales Invoice Item.
  - `discount_total` aggregates different items, units and customers.
    - Use it as a size indicator, not as lost margin.
- India context: trade discounts shown on the invoice reduce the GST taxable value.
  - Post-sale discounts must be handled through a credit note (with GST adjustment rules), and a discount agreed after supply that is not on the invoice usually needs a prior agreement to reduce GST.

## Reading patterns
- Biggest discount item is also top revenue: leakage is where the volume is; start the review there.
- Discount_value large, line_count small: a few large negotiated orders; check the customers and approvals.
- High discount depth and negative margin_pct on the same item: you pay customers to take stock at a loss.
- Discount depth modest everywhere but total large: broad leakage across many items; a policy cap would work.
- Discount appears on items with no floor price set: floor price not populated (see pricing-governance).
- Discount on only one customer's lines (query): relationship pricing; confirm it is contractual.
- Executive revenue growth red while discounts are high: price cuts are not buying volume.
- Discount near zero on all items: either disciplined pricing or list prices that already include a negotiation cushion.

## Drill down
- Sales Invoice Item joined to Sales Invoice (docstatus 1, is_return 0): item_code, customer, posting_date, qty, uom, stock_qty, price_list_rate, rate, discount_percentage, discount_amount, base_net_amount, currency.
  - Group by customer to see who gets the discount; by sales_person (Sales Team) to see who gives it.
- Item Price and Price List: the intended list price and its validity dates.
- Pricing Rule and Pricing Rule Detail: rules that auto-apply discounts.
- Quotation Item: rate vs price_list_rate to see discounts at quote stage.
- JKM Sales Pricing Request: approvals attached to discounted deals.

## Answer playbook
- "How much do we discount?": fetch `discount_total` and `discount_pressure`.
  - State the total and the top 3 items with discount_value.
- "Which items are discounted most?": rank `discount_pressure` by discount_value.
  - Add depth for each (discount_value / list_value).
- "Is discounting hurting margin?": cross-read `margin_by_item` for the same item codes; flag depth above margin.
- "Who is getting the discounts?": not in the snapshot; query Sales Invoice Item by customer for the item.
- "Should we cap discounts?": suggest a cap near the average margin of the item, with approvals above it.
  - Label as a suggestion.

## Reply shape
Headline: `discount_total` in INR and the top item. 3-4 bullets: top three items with depth, concentration, margin cross-check, one unit or currency caveat. Under 150 words. One action with owner, for example "Sales head to require pricing approval for any discount above the item's margin on the top three items."

## Grounding
Call `dashboard_snapshot(dashboard="Pricing", skill="nakhoda/pricing-discounts")` once for instructions and topic data. Topics: `get_selling_price_intelligence.discount_pressure`, `get_selling_price_intelligence.discount_total`. Use `section` only for a narrower follow-up. Compute depth only from returned list_value and discount_value. State the 365-day basis and that the total covers all discounted items. Never name a customer without querying.
