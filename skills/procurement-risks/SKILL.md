---
name: procurement-risks
description: "Procurement risk score and its three components, supplier concentration and single-source items. Use when the question is about the Risk analysis tab: how risky is our supply base, dependency on one supplier, single source items, concentration, what drives the risk score, alternate supplier needs."
---
# Procurement Risk: Concentration and Single Source

## Where the data is
Via `dashboard_snapshot(dashboard="Procurement", section=...)`:
- `procurement_intelligence.risk_analysis.risk_score`: 0 to 100, lower is better. Null when the window has no spend.
- `procurement_intelligence.risk_analysis.risk_components`: `concentration`, `single_source`, `overdue` (points, maximums 35, 35, 30).
- `procurement_intelligence.risk_analysis.supplier_concentration` (top 10): `supplier`, `supplier_name`, `spend`, `concentration_pct`, `total_spend`, `risk_level` (High, Medium, Low).
- `procurement_intelligence.risk_analysis.single_source_items` (top 20 by spend): `item_code`, `item_name`, `item_label`, `item_group`, `supplier_count`, `total_spend`, `only_supplier`.
- `procurement_intelligence.risk_analysis.single_source_count` and `single_source_value` (for all such items, not only the 20 listed).
- `procurement_intelligence.tab_briefs.risks.headline`. Payables sit in the same section, see `procurement-payables`.
Concentration and single-source are windowed by `date_filter`. The `overdue` component uses current overdue bills against window spend. Concentration is computed on tax-inclusive Purchase Invoice totals.

## What it means
- Score = concentration (15 points for each supplier above 30% of window spend, capped at 35) + single-source (35 times single-source spend divided by window spend, capped at 35) + overdue (30 times overdue payable value divided by window spend, capped at 30).
- Bands: up to 30 Low, up to 60 Medium, above 60 High. One supplier above 30% already costs 15 points.
- `risk_level`: High above 30% of spend, Medium above 15%, Low otherwise.
- Single-source means exactly one supplier sold that item in the window and the item's spend is at least 0.05% of window spend. It is observed behaviour, not proof that no alternative exists. Items bought once a year or from an exclusive principal (for example an agency product) will show here legitimately.
- The overdue points can be reversed to value: overdue value is about points / 30 times total spend, unless the component sits at the cap of 30. Use it as an estimate only.
- A low score is not a clean bill: delivery quality and pricing are not in it.
- For chemicals, concentrated sourcing from one importer is also a currency and port exposure, as well as a supply risk.

## Reading patterns
- `concentration` 15 or more and `single_source` also high: the same principal supplier is behind both. Fix the supplier relationship once.
- `single_source_count` large but `single_source_value` a small share of spend: long tail of trivial items, so pick the top 20 by value.
- Top supplier's `concentration_pct` near 30 to 40 with a good on-time rate: acceptable if there is a back-up, document it.
- Score high mostly from `overdue`: it is a payables problem, not a sourcing one. See `procurement-payables`.
- `single_source_items` mostly one `only_supplier`: dependence is on one counterparty.
- `risk_score` falling over reads while `supplier_count` shrinks: lower overdue offset by more concentration, so read the components, not the total.
- `item_group` "All Item Groups": no category view of the risk.

## Drill down
- Purchase Invoice Item: `item_code`, `base_amount`, `parent`. Join to Purchase Invoice for `supplier`, `posting_date`. Count distinct suppliers per `item_code` to rebuild single source.
- Supplier: `supplier_group`, `country`, `disabled`.
- Purchase Order: `supplier`, `status`, `base_grand_total` for open exposure to the top supplier.
- Item Supplier child table (`supplier`) to see approved alternatives already on the Item.
- Longer lookback: widen `date_filter` to 24m before calling an item single-source.

## Answer playbook
- "How risky is our supply base?": `risk_score` with band and each component against its maximum.
- "Are we too dependent on one supplier?": `supplier_concentration` top 3 with percent, and the 30% rule.
- "Which items have only one supplier?": `single_source_items` ranked by spend, with `single_source_count` and `single_source_value`.
- "What should we do to cut risk?": biggest component first: second source for the top single-source items, or clear overdue bills.
- "Is this single source real?": query Purchase Invoice Item for the item over 24 months, count suppliers.

## Reply shape
Headline: risk score with band and the largest component. Bullets: top supplier share, single-source count and value, overdue component, the top single-source item and its supplier. Under 150 words. Action: Purchase Manager to qualify a second supplier for the top single-source item, recording it on the Item Supplier table.

## Grounding
Call `dashboard_snapshot(dashboard="Procurement", skill="nakhoda/procurement-risks")` once for instructions and topic data. Topics: `procurement_intelligence.risk_analysis`. Use `section` only for a narrower follow-up. Every figure from a tool result with its window. State that single-source is window-based. A null score means no spend, not low risk.
