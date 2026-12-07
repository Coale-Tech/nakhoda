---
name: financial-receivables
description: "Who owes money, for how long, and what is at risk of never arriving. Use when the question is about receivables."
---

# Receivables

Who owes money, for how long, and what is at risk of never arriving.

## Answer these
- What is total outstanding and how is it aged?
- Which customers hold the largest overdue balances?

## Interpretation rules
- Concentrated overdue balances are a collection problem with a name — give the name.
- Rising DSO with flat revenue means collection is slipping.

## Structure the reply
1. Total and ageing
2. Worst accounts
3. Collection priority

## Grounding
- Every figure you state comes from a tool result (find_verified_query or run_pipeline). Never invent or estimate one.
- Quote real numbers with their units and currency.
- If a figure this skill asks for is missing, name it as missing and continue.
- Prefer specifics over adjectives: name the account, territory, item or rep.
- Finish with what the person should do next, in one or two concrete actions.
