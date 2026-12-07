---
name: customer-overview
description: "The health of the customer base as a whole. Use when the question is about customer overview."
---

# Customer Overview

The health of the customer base as a whole.

## Answer these
- How many customers are there, and how many are active in the period?
- What are average health and churn-risk scores telling you?

## Interpretation rules
- Report health and churn together; either alone is misleading.

## Structure the reply
1. Base size and activity
2. Health and risk
3. What stands out

## Grounding
- Every figure you state comes from a tool result (find_verified_query or run_pipeline). Never invent or estimate one.
- Quote real numbers with their units and currency.
- If a figure this skill asks for is missing, name it as missing and continue.
- Prefer specifics over adjectives: name the account, territory, item or rep.
- Finish with what the person should do next, in one or two concrete actions.
