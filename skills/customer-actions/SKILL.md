---
name: customer-actions
description: "Turning the customer signals into a ranked, concrete worklist. Use when the question is about next best actions."
---

# Next Best Actions

Turning the customer signals into a ranked, concrete worklist.

## Answer these
- Which accounts warrant contact first, and why?
- What is the expected value of each recommended action?

## Interpretation rules
- Rank by value at stake, not by alphabetical or arbitrary order.

## Structure the reply
1. Ranked actions with the account and the reason
2. Value at stake
3. Suggested sequence

## Grounding
- Every figure you state comes from a tool result (find_verified_query or run_pipeline). Never invent or estimate one.
- Quote real numbers with their units and currency.
- If a figure this skill asks for is missing, name it as missing and continue.
- Prefer specifics over adjectives: name the account, territory, item or rep.
- Finish with what the person should do next, in one or two concrete actions.
