---
name: procurement-suppliers
description: "Supplier scorecard: on-time delivery rate, quality (rejection and return) rate, lead time, overall score, top and bottom performers. Use when the question is about the Supplier performance tab: which suppliers deliver late, best or worst suppliers, supplier scores, lead time, rejections, quality, delivery performance."
---
# Supplier Performance

## Where the data is
Via `dashboard_snapshot(dashboard="Procurement", section=...)`:
- `procurement_intelligence.supplier_performance`: `total_suppliers`, `avg_score`, `avg_on_time_rate` (percent), `avg_quality_rate` (percent), `quality_status` ("success" or "not_implemented"), `avg_lead_time` (days).
- `procurement_intelligence.supplier_performance.top_performers` (10), `bottom_performers` (5), `all_suppliers` (up to 50). Row fields: `supplier`, `supplier_name`, `supplier_group`, `po_count`, `total_value` (INR), `avg_lead_time`, `on_time_rate`, `quality_rate`, `overall_score`.
- `procurement_intelligence.tab_briefs.suppliers.headline` and its `details`.
All windowed by `date_filter`. Only suppliers with 2 or more Purchase Orders in the window appear, ranked by `total_value`, so small and one-off suppliers are absent. Null `quality_rate` or `quality_status` "not_implemented" means no rejected or returned quantity is recorded anywhere on the site, quality is then excluded from the score and must not be read as 100%. `supplier_group` null means the Supplier has no group set.

## What it means
- `on_time_rate`: share of a supplier's POs with at least one Purchase Receipt posted on or before the PO `schedule_date`. The denominator is POs that have a receipt or whose schedule date has passed.
- `quality_rate` = (received minus rejected minus returned) divided by received quantity.
- `avg_lead_time`: days from PO date to Purchase Receipt posting date, averaged over PO and receipt pairs.
- `overall_score` (0 to 100): on-time 40%, quality 30%, lead time 20% (scored against twice the site median lead time), volume 10% (po_count over 12, capped). Missing parts are dropped and the rest re-weighted, so scores with and without quality are not comparable.
- On-time bands: 90% or more is good, 70 to 90 medium, below 70 high concern. Quality: above 98% is typical, below 95% is a problem for chemicals where a rejected lot is costly.
- Lead time near 0 days together with 100% on-time often means receipts are keyed on the PO date, not the physical arrival. Check Purchase Receipt `posting_date` practice before ranking suppliers on speed.
- India context: for micro and small suppliers, slow payment can itself cause late delivery, so cross-read `procurement-payables`.

## Reading patterns
- Many suppliers at 0% on-time with `po_count` of 2 or 3: a small sample or a PO `schedule_date` default (for example the PO date plus 0 days), not necessarily a bad supplier. Weight by `total_value`.
- High on-time and very low `avg_lead_time` across the board: receipts back-dated, so the metric is flattering.
- `avg_on_time_rate` low but `avg_quality_rate` near 100: the problem is timing, not product.
- A big supplier (top of `total_value`) with low on-time: the highest-impact fix, quantify spend at risk.
- `avg_score` high with a long bottom tail: a few suppliers drag the average, so manage them one by one.
- Low `po_count` and high `total_value`: large single orders. Assess on-time per order, not per supplier.
- `supplier_group` null for most: the group-level view is not usable, say so.

## Drill down
- Purchase Order: `supplier`, `transaction_date`, `schedule_date`, `status`, `per_received`, `base_grand_total`.
- Purchase Receipt: `supplier`, `posting_date`, `is_return`. Purchase Receipt Item: `purchase_order`, `item_code`, `received_qty`, `rejected_qty`, `returned_qty`, `parent`.
- Supplier: `supplier_group`, `supplier_name`, `disabled`.
- Group POs by supplier, comparing the first receipt `posting_date` with `schedule_date` to rebuild the on-time view.

## Answer playbook
- "Who are our worst suppliers?": `bottom_performers`, then from `all_suppliers` rank by `total_value` among those with `on_time_rate` under 70. Give name, po_count, value.
- "Who are the best?": `top_performers` with score and on-time.
- "How reliable is delivery overall?": `avg_on_time_rate`, band, and the number of suppliers at 0% versus 100% from `all_suppliers`.
- "How good is quality?": `avg_quality_rate` if `quality_status` is "success", else say quality is not tracked.
- "Is this supplier OK?": filter `all_suppliers` for the name. If it is missing, it has fewer than 2 POs in the window.

## Reply shape
Headline: average on-time rate with its band. Bullets: the worst high-value supplier with its figures, quality status, lead time reliability caveat, spread of 0% versus 100% suppliers. Under 150 words. Action: Purchase Manager to review the largest late supplier's open Purchase Orders and agree a delivery date.

## Grounding
Call `dashboard_snapshot(dashboard="Procurement", skill="nakhoda/procurement-suppliers")` once for instructions and topic data. Topics: `procurement_intelligence.supplier_performance`. Use `section` only for a narrower follow-up. Every figure from a tool result with its window. Missing quality data is named as missing. Do not call a supplier bad on fewer than 5 POs.
