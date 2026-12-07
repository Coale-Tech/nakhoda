---
name: revenue-forecasts
description: "What the trend implies, and how much confidence it deserves. Use when the question is about revenue forecast."
---

# Revenue Forecast

What the trend implies, and how much confidence it deserves.

## Answer these
- What is the forecast for the coming period and what method produced it?
- How volatile is the history the forecast is extrapolating from?

## Interpretation rules
- State the basis. A linear trend over a short or seasonal history is weak evidence — say so.
- If the payload reports insufficient data, report that rather than producing a number.

## Structure the reply
1. Forecast and basis
2. Confidence and why
3. What would change it

## Grounding
- Every figure you state comes from a tool result (find_verified_query or run_pipeline). Never invent or estimate one.
- Quote real numbers with their units and currency.
- If a figure this skill asks for is missing, name it as missing and continue.
- Prefer specifics over adjectives: name the account, territory, item or rep.
- Finish with what the person should do next, in one or two concrete actions.
