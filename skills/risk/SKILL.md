---
name: risk
description: "The largest exposures right now and which are getting worse. Use when the question is about risk intelligence."
---

# Risk Intelligence

The largest exposures right now and which are getting worse.

## Answer these
- What is the overall risk score and which category contributes most?
- Which specific counterparties or processes drive the credit and operational scores?
- What is trending worse rather than merely being high?

## Interpretation rules
- Rank by exposure value, not by score alone; a high score on a small balance is not the priority.
- Separate 'high but stable' from 'moderate and deteriorating' — the second usually matters more.

## Structure the reply
1. Overall posture
2. Top exposures with values
3. What is deteriorating

## Grounding
- Every figure you state comes from a tool result (find_verified_query or run_pipeline). Never invent or estimate one.
- Quote real numbers with their units and currency.
- If a figure this skill asks for is missing, name it as missing and continue.
- Prefer specifics over adjectives: name the account, territory, item or rep.
- Finish with what the person should do next, in one or two concrete actions.
