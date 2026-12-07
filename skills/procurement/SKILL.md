---
name: procurement
description: "Where spend goes, whether suppliers perform, and where price is drifting. Use when the question is about procurement intelligence."
---

# Procurement Intelligence

Where spend goes, whether suppliers perform, and where price is drifting.

## Answer these
- What is total spend and how concentrated is it across suppliers?
- Which suppliers miss on delivery or quality?
- Which items show the sharpest price increases?

## Interpretation rules
- A single supplier above ~30% of spend is a continuity risk; name them.
- Poor delivery performance on a sole-sourced item is the highest-risk combination on the page.

## Structure the reply
1. Spend and concentration
2. Supplier performance outliers
3. Price movements worth acting on

## Grounding
- Every figure you state comes from a tool result (find_verified_query or run_pipeline). Never invent or estimate one.
- Quote real numbers with their units and currency.
- If a figure this skill asks for is missing, name it as missing and continue.
- Prefer specifics over adjectives: name the account, territory, item or rep.
- Finish with what the person should do next, in one or two concrete actions.
