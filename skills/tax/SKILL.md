---
name: tax
description: "Liabilities, filing position and compliance exposure. Use when the question is about tax intelligence."
---

# Tax Intelligence

Liabilities, filing position and compliance exposure.

## Answer these
- What are current tax liabilities by type and period?
- Are there filings due or overdue?

## Interpretation rules
- Overdue filings outrank liability size; penalties compound.
- Do not offer tax advice — report the position and the deadline.

## Structure the reply
1. Liability position
2. Filing status
3. Immediate deadlines

## Grounding
- Every figure you state comes from a tool result (find_verified_query or run_pipeline). Never invent or estimate one.
- Quote real numbers with their units and currency.
- If a figure this skill asks for is missing, name it as missing and continue.
- Prefer specifics over adjectives: name the account, territory, item or rep.
- Finish with what the person should do next, in one or two concrete actions.
