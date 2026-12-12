---
name: inventory-aging
description: "Stock age by FIFO layer, age buckets, oldest items, dead stock (no sale in 180 days) and write-off exposure on the Aging (FIFO) tab. Use when the question mentions aging, old stock, obsolete, dead stock, non-moving, write-off, shelf life, expiry, or capital trapped in stale items."
---
# Inventory aging and dead stock (Aging tab)

## Where the data is
- `inventory_intelligence.aging_analysis.age_buckets`: six buckets `0-30 days`, `31-60 days`, `61-90 days`, `91-180 days`, `181-365 days`, `365+ days`, each `{count, value}` (items, INR).
- `inventory_intelligence.aging_analysis.by_product_group`: `item_group`, `item_count`, `total_value`, `total_qty`, `avg_age_days`. `oldest_items`: top 10 `item_code`, `item_name`, `total_qty`, `total_value`, `avg_age_days`. `total_items_analyzed` is items with stock and a ledger-backed age.
- `inventory_intelligence.dead_stock`: `total_items`, `total_value`, `items` (top 20 stock rows: `item_code`, `warehouse`, `actual_qty`, `stock_value`, `last_sale_date`, `days_since_last_sale`), `by_product_group` (`count`, `value`).
- `inventory_intelligence.tab_briefs.aging` for the server headline and write-off wording.
Dead stock and aging do not follow the date filter; the 180-day test is fixed. `days_since_last_sale` null means the item never sold.

## What it means
- Age: the ledger is replayed oldest-layer-first (FIFO) to find which receipts the current on-hand qty still sits on. `avg_age_days` is the qty-weighted age of those remaining layers per item. An item with one old layer and a new one shows a middle age, so the oldest layer is older than shown.
- Value uses today's valuation rate x on-hand qty, not the original cost.
- Dead stock: positive stock whose item had no submitted sale in 180 days (or ever). It is per Bin row, so an item in two warehouses can appear twice.
- Thresholds: 0-90 days normal; 91-180 days watch (chemicals with 12 month shelf life are half gone); 181-365 days write-off risk; 365+ days assume impaired.
- Healthy: under 10 percent of stock value older than 180 days. Above 25 percent means a provision conversation.
- India: stock written off or lost reverses the ITC taken on it (CGST Act section 17(5)(h)); a write-off therefore costs the ITC as well as the stock.

## Reading patterns
- Old value concentrated in one group: a buying mistake or a lost customer; compare `by_product_group.avg_age_days` with turnover for the group.
- Old items and also slow movers in `turnover_analysis.slow_moving`: same cash, two views; do not add them.
- Dead stock value small but 91-180 bucket large: the next quarter's dead stock; act now with discounts.
- Dead stock items with `last_sale_date` recent-ish (181-240 days): seasonal or project demand, may still sell; ask sales.
- Oldest item with tiny value: housekeeping (clear it), not a financial issue.
- Aging bucket counts low but `total_items_analyzed` far below active SKUs: most SKUs are empty or have no ledger-backed layer.
- Item past 365 days that is a chemical: check batch expiry; it may be unsellable, not just slow.

## Drill down
- `Stock Ledger Entry` (item_code, warehouse, posting_date, actual_qty, batch_no, incoming_rate): receipts for an item.
- `Batch` (item, expiry_date, batch_qty) for expiry exposure where batches are used.
- `Bin` (item_code, warehouse, actual_qty, valuation_rate) with `Item` (item_group).
- `Sales Invoice Item` / `Delivery Note Item` by item_code for last sale and customers who bought it.
- `Stock Entry` and `Stock Reconciliation` to see prior write-offs.

## Answer playbook
- "How much stock is old?": fetch `aging_analysis.age_buckets`; sum 181-365 and 365+ values, give share of the total.
- "What is dead stock?": fetch `dead_stock`; total value, top items, group split.
- "Which items are oldest?": fetch `aging_analysis.oldest_items`; give age and value, flag any past 365.
- "Which group is aging worst?": fetch `aging_analysis.by_product_group`; rank by avg_age_days and value.
- "What should we write off or sell?": combine `dead_stock.items` and 181+ buckets, rank by value, propose discount or return-to-supplier first and write-off last, with the ITC reversal note.

## Reply shape
Headline: "Rs X (P percent) of stock is older than 180 days and dead stock is Rs Y". Bullets: biggest group or item, bucket at risk next, write-off consequence. Under 150 words. One action with owner, for example "Sales head: clear item A at a discount; Accounts: provision after 365 days".

## Grounding
Call `dashboard_snapshot(dashboard="Inventory", skill="nakhoda/inventory-aging")` once for instructions and topic data. Topics: `inventory_intelligence.aging_analysis`, `inventory_intelligence.dead_stock`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name an empty bucket as empty. Never invent ages or values.
