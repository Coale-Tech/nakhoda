---
name: executive-health-score
description: "How the Executive business health score and department scores are computed: weights, RAG points, which KPIs count, missing-data effects and what moves the number. Use when the question is about the health score, why it is 73 or low, department scores, score breakdown (excellent, good, needs attention), or how to raise it."
---
# Executive Health Score

## Where the data is
- `get_executive_summary.business_health_score`: `overall_score` (0-100), `overall_rag` (`green`, `amber`, `red`), `department_scores` {domain: score} for loaded departments only, `score_breakdown` {excellent, good, needs_attention} as counts of departments.
- Inputs: `get_executive_summary.kpis.<domain>.<kpi>.rag_status` (`green`, `amber`, `red`, or `none`).
- Domain blocks with `status: "unavailable"` or `error` are excluded from the score entirely.
- `get_executive_summary.narrative` begins with the score sentence; it adds no extra information.
- Null: when the user lacks read access to any department, `business_health_score` is null and `restricted_note` explains. Say the score is withheld, do not estimate.

## What it means
- Each KPI with a RAG of green scores 100, amber 70, red 30. KPIs with rag `none` (for example implausible inventory turns) are skipped.
- A department score is the plain average of its KPI points.
- Weights: financial 0.25, sales 0.20, customer 0.15, operations 0.12, hr 0.10, manufacturing 0.10, risk 0.08.
  - Overall = sum(dept score x weight) / sum(weights of loaded departments), so missing departments are re-weighted away, not scored as zero.
- Overall RAG: 80 or more green, 60 to under 80 amber, under 60 red.
  - Breakdown buckets: excellent 80+, good 60 to 79.9, needs attention under 60.
  - The Executive page shades departments at the same 80 and 60 cut-points.
- Quirks you must explain when relevant:
  - Neutral KPIs (revenue, sales revenue for the period, inventory value, headcount) still count: they score green (100) when above zero, which lifts a department without any performance meaning.
  - A KPI with no data (stockout rate, supplier performance, inventory value 0) gets amber (70), a placeholder, so a department of all-missing data sits at exactly 70.
  - Risk scores of 0 turn green (100); with no risk data this reads as perfect safety.
  - Coverage matters: a score built from 3 of 7 departments is a partial picture.
- Sensitivity: with 3 KPIs in a department, flipping one from red to green moves the department by about 23 points, and moves the overall by that times the department's share of loaded weight.

## Reading patterns
- Overall amber with one red department: the average hides a failing area; rank `department_scores` ascending.
- A department at exactly 70: probably all-amber from missing data; check the KPI notes.
- A department at 100 with only neutral or zero-risk KPIs: no real evidence of strength.
- Sales at about 65 with growth and gross margin red but revenue and fulfilment green: two real problems offset by two non-performance greens.
- Overall improves between periods with no business change: a department dropped out as unavailable and weights reshuffled.
- Score amber while revenue growth is deeply negative: the score is lagging or diluted by neutral greens.
  - Lead with growth.
- Financial block unavailable: the heaviest weight (0.25) is missing.
  - The score ignores cash and margin entirely.
  - Say that first.
- `needs_attention` count 0 but alerts present: alerts include amber KPIs that do not drag a department under 60.

## Drill down
- Not a data question: the score is derived from `kpis`.
  - For underlying facts use the department sources: Sales Invoice and Sales Order (sales), Customer and Sales Invoice (customer), Bin, Stock Ledger Entry and Purchase Order (operations), GL Entry (financial), Employee (hr), Work Order (manufacturing).
- For history, query Sales Invoice by month; the score has no stored history, so do not claim a trend in the score.

## Answer playbook
- "Why is the score 73?": fetch `business_health_score` and the `kpis` blocks.
  - List department scores, name which KPIs are red, note missing departments and placeholder ambers.
- "What would raise it fastest?": find red KPIs in the highest-weight loaded departments.
  - Each red to green adds 70 points to that KPI, so divide by KPI count then multiply by the department weight share.
  - Give the order, not a promise.
- "Is 73 good?": 60 to 79 is amber by the page's rule; add the coverage caveat and the neutral-KPI inflation.
- "Which department is weakest?": `department_scores` ascending with the reason KPIs.
- "Why no score?": check `restricted_note` or whether `business_health_score` is null.

## Reply shape
Headline: score and RAG with the number of departments included. 3-4 bullets: weakest department and why, any inflation or placeholder effect, the single KPI move with most leverage, coverage caveat. Under 150 words. One action with owner, for example "Sales head to lift gross margin KPI from red by repricing the three lowest-margin items."

## Grounding
Call `dashboard_snapshot(dashboard="Executive", skill="nakhoda/executive-health-score")` once for instructions and topic data. Topics: `get_executive_summary.business_health_score`, `get_executive_summary.kpis`. Use `section` only for a narrower follow-up. Use the weights and points above only as the documented method. Never claim a score history or a target not in the payload.
