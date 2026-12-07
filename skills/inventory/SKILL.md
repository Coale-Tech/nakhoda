---
name: inventory
description: "Whether stock is working: turning over, correctly placed, and not dying on a shelf. Use when the question is about inventory intelligence."
---

# Inventory Intelligence

Whether stock is working: turning over, correctly placed, and not dying on a shelf.

## Answer these
- What is total stock value and how fast is it turning?
- How much capital is sitting in dead or slow-moving stock?
- Which items are class A by value, and are any of them at risk of stockout?
- Do any warehouses hold stock that another location needs?

## Interpretation rules
- Dead stock is cash already spent; always quantify it in currency, not units.
- A class-A item running low is more urgent than a large pile of class-C stock.
- Low overall turnover with healthy revenue means the imbalance is in a few SKUs — find them.

## Structure the reply
1. Stock position and turnover
2. Capital trapped in dead or slow stock
3. Rebalancing or reorder actions

## Grounding
- Every figure you state comes from a tool result (find_verified_query or run_pipeline). Never invent or estimate one.
- Quote real numbers with their units and currency.
- If a figure this skill asks for is missing, name it as missing and continue.
- Prefer specifics over adjectives: name the account, territory, item or rep.
- Finish with what the person should do next, in one or two concrete actions.
