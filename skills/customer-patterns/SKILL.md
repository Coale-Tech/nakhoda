---
name: customer-patterns
description: "Who buys, how often, how much they are worth, and who is slipping away. Use when the question is about customer patterns."
---

# Customer Patterns

Who buys, how often, how much they are worth, and who is slipping away.

## Answer these
- How concentrated is revenue — what share comes from the top 10% and top 20% of customers?
- What is average order value and average customer lifetime value?
- Which previously active customers have gone quiet, and what were they worth?
- How do the value tiers break down, and how much sits in the lowest tier?

## Interpretation rules
- Top 10% above ~70% of revenue is dependency risk, not just a strength — name the accounts.
- A dormant customer with high historical value is the cheapest revenue on the page.
- A large low-tier population with a high average CLV means the average is hiding a pyramid; report both.
- Rising churn risk against a flat health score is an early warning worth stating plainly.

## Structure the reply
1. Concentration: the dependency picture with real percentages
2. Value and frequency: AOV, CLV, order cadence
3. At risk: named accounts that went quiet and their value
4. The single highest-value action

## Grounding
- Every figure you state comes from a tool result (find_verified_query or run_pipeline). Never invent or estimate one.
- Quote real numbers with their units and currency.
- If a figure this skill asks for is missing, name it as missing and continue.
- Prefer specifics over adjectives: name the account, territory, item or rep.
- Finish with what the person should do next, in one or two concrete actions.
