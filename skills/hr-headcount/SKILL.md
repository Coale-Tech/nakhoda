---
name: hr-headcount
description: "Headcount, hires, exits, net growth and workforce composition (department, employment type, gender) on the HR 'Workforce overview' tab. Use when the question is about how many employees, hiring and leaving flow, opening vs closing headcount, growth rate, who works where, or gender and diversity mix."
---
# HR headcount and composition

## Where the data is
- `get_hr_overview.headcount_metrics`: `total_employees` (active now), `new_hires`, `exits` (counts in the period), `opening_headcount`, `closing_headcount`, `net_growth` (closing minus opening), `growth_rate_pct` (net growth / opening), `turnover_rate_pct` (exits / active now), `hire_rate_pct`, `largest_department`, `smallest_department`, `department_count`, `headcount_health`, `headcount_flow_basis` (the sentence "8 at start + 6 hires - 3 exits = 11 at end"), `headcount_flow_gap`.
- `get_hr_overview.workforce_composition`: `department_distribution` (list of {department, count}), `employment_type_distribution`, `gender_ratios` (percent by gender), `diversity_score`, `composition_balance`.
- Counts are people.
  - percentages are percent.
  - no currency here. The period is the dashboard period (YTD = fiscal year start).
- `(Unassigned)` and `(Unspecified)` are explicit buckets for blank Department, Employment Type or Gender. They are data gaps, not real categories.

## What it means
- `net_growth` = closing minus opening headcount, counted from joining and relieving dates. It is NOT `new_hires - exits`: a hire who already left is in `new_hires` but not in closing, so the flow can look off by that many. `headcount_flow_gap` must be 0.
  - if not, the dates are inconsistent (relieving_date before joining, Inactive status).
- `turnover_rate_pct` uses active headcount now as denominator.
  - `attrition_metrics.attrition_rate_pct` uses average of opening and closing. They differ by design.
  - quote the attrition one for "how many leave", this one only if asked for turnover on today's staff.
- `headcount_health` = "healthy" only when growth is not negative AND turnover under 15%.
  - otherwise "needs_attention". It is a two-input flag.
- `diversity_score` is a normalised Shannon index over gender counts only (0-100, and 0 when one gender or fewer than 2 groups). It says nothing about seniority, pay or caste/region. `composition_balance` is "balanced" when more than 3 departments exist, regardless of their sizes.
- Healthy: closing at or above opening, hires covering exits, under 15% turnover, `(Unassigned)` under 10% of staff. Concerning: negative net growth, exits above hires, a department holding over half the staff (concentration), unassigned over 25%.

## Reading patterns
- Hires up, net growth flat: hires are replacing exits; check `attrition_metrics` before calling it growth.
- Net growth positive but `new_hires` far above net growth: churn among recent joiners.
  - pull Employee with date_of_joining in period and relieving_date set.
- Large `(Unassigned)` share: `department_distribution` and `department_health` understate real teams.
  - fix the Employee Department field first.
- `hire_rate_pct` above 50% on a small base: a growth spurt or a rebuild, not a trend; say the base size.
- Gender ratios lopsided (one side above 75%) while `diversity_score` looks high: score is entropy, so check the per-department split by query.
- One department above 40% of staff: key-function dependency; correlate with `department_health`.

## Drill down
Employee: group by department, designation, employment_type, gender, branch; filter status=Active; hires = date_of_joining between period dates and status != Inactive; exits = relieving_date between period dates. Fields: name, employee_name, reports_to, grade. For span of control count Employee by reports_to. Employee Onboarding and Employee Separation show the pipeline of joins and leaves in progress.

## Answer playbook
- "How many employees / how is headcount moving": fetch `get_hr_overview.headcount_metrics`.
  - say closing vs opening, hires, exits, net.
  - quote `headcount_flow_basis` verbatim.
- "Are we growing": use `net_growth` and `growth_rate_pct`.
  - if opening is below 10 say a one-person change swings the percent.
- "Who is where": fetch `get_hr_overview.workforce_composition.department_distribution`.
  - name the largest, the unassigned count, the single-person teams.
- "Gender / diversity": fetch `gender_ratios`.
  - give the split, then state `diversity_score` is gender-only and name unspecified records.
- "Why does hires minus exits not equal change": explain the closing-minus-opening rule and the Inactive exclusion.

## Reply shape
Headline: closing headcount with net change over the period. Bullets: hires versus exits, largest department and unassigned count, gender split if asked. Under 150 words. Next action: assign missing departments in Employee, or review recent-joiner exits.

## Grounding
Call `dashboard_snapshot(dashboard="HR", skill="nakhoda/hr-headcount")` once for instructions and topic data. Topics: `get_hr_overview.headcount_metrics`, `get_hr_overview.workforce_composition`. Use `section` only for a narrower follow-up. Every number from a tool result. If `total_employees` is 0 or the Employee table is empty, say HR data is not set up. Never infer department headcount from names.
