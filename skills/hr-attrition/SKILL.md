---
name: hr-attrition
description: "Attrition rate, voluntary vs involuntary exits, attrition risk score, predicted attrition and retention actions on the HR 'Attrition & retention' tab. Use when the question is about people leaving, resignations, retention, churn, exit reasons, risk of losing staff, or what to do about attrition."
---
# HR attrition and retention

## Where the data is
- `get_hr_overview.attrition_metrics`: `attrition_rate_pct`, `total_exits`, `voluntary_exits`, `involuntary_exits`, `voluntary_rate_pct`, `involuntary_rate_pct` (both are shares of total exits), `attrition_risk_level`, `benchmark_comparison`.
- `get_hr_overview.attrition_risk`: `risk_level`, `risk_score` (0-100), `risk_factors` (list), `predicted_attrition_rate`, `recommended_actions`.
- `get_hr_overview.engagement_indicators`: `engagement_score` (0-100), `engagement_level`, `key_indicators` (three point contributions), `_raw.retention_rate_pct`.
- `get_hr_overview.tab_briefs.attrition`: headline, details, actions.
- `get_hr_overview.headcount_metrics.opening_headcount` and `.closing_headcount` are the denominator inputs. All values are percent or counts for the dashboard period.

## What it means
- `attrition_rate_pct` = exits / average of opening and closing headcount x 100 (the standard formula). Exits are Employees with `relieving_date` in the period and status not Inactive.
- Voluntary = Employee has `resignation_letter_date`. Involuntary = no resignation date but `reason_for_leaving` filled. An exit with neither is UNCLASSIFIED: it appears in `total_exits` but in neither bucket. If `voluntary_exits + involuntary_exits` is below `total_exits`, the difference is unclassified exits and the split rates are not meaningful.
- `attrition_risk_level`: low up to 12%, medium above 12%, high above 20%. `benchmark_comparison` is a fixed cut: "above_average" above 15%. This is a heuristic, not an industry survey.
- `risk_score`: +55 if attrition above 20%, or +30 if above 15%.
  - +20 if attendance rate under 90%. High above 50, medium above 30. `predicted_attrition_rate` = current rate x 1.2 (score above 50) or x 1.1 (above 30). So "prediction" is the current rate nudged up, not a forecast.
- `engagement_score` = attendance points (40/30/20/10 at over 95/90/85/under) + retention points (40/30/20/10 at attrition under 5/10/15/over) + leave points (10-20). Low engagement mostly mirrors attendance and attrition, not a survey.
- Healthy for Indian SME trading: attrition under about 15% a year.
  - 15-20% watch.
  - over 20% act. On under 50 people compare exit counts, not percent.

## Reading patterns
- High attrition AND low attendance: both feed `risk_score`.
  - check whether attendance is a capture problem (see `hr-attendance-leave`) before treating it as disengagement.
- Attrition high, voluntary 0 and involuntary 0: exit reasons are not being recorded.
  - the action is data capture (resignation date, reason_for_leaving, Exit Interview), not a retention bonus.
- All exits involuntary: a management or performance decision, not a market-pull problem; review who decided.
- Exits concentrated in one department or among recent joiners (under 1 year): onboarding or manager issue.
  - concentrated among long-tenure: compensation or growth stall.
- Attrition high but payroll `no_data`: replacement cost cannot be put in rupees; say so rather than estimating.
- Engagement "low" with attrition under 10%: the low score is attendance-driven; look at `attendance_metrics`.

## Drill down
Employee where relieving_date in period: group by department, designation, employment_type, grade, tenure bucket (relieving_date minus date_of_joining), reports_to; fields resignation_letter_date, reason_for_leaving. Exit Interview (employee, department, status, interview_summary), Employee Separation (resignation_letter_date, activities), Full and Final Statement for settlement; Job Opening and Job Applicant for the backfill pipeline.

## Answer playbook
- "What is attrition and is it bad": fetch `get_hr_overview.attrition_metrics`.
  - give rate, exit count, the 12% and 20% bands, and the headcount base.
- "Voluntary or not": fetch same; if unclassified exits exist, say how many and that reasons are missing.
- "Who is at risk / what will happen": fetch `get_hr_overview.attrition_risk`.
  - list factors and the score arithmetic, and say prediction is current rate x 1.1-1.2.
- "Where are exits": run_pipeline on Employee grouped by department and tenure for exits in the period.
- "What do we do": use `recommended_actions` and `tab_briefs.attrition.actions`, ordered by data capture first, then retention.

## Reply shape
Headline: attrition rate with exit count and base headcount. Bullets: voluntary/involuntary/unclassified, risk score and level, top risk factor. Under 150 words. Next action with owner: HR records exit reason on the Employee, or a manager review of the department with the most exits.

## Grounding
Call `dashboard_snapshot(dashboard="HR", skill="nakhoda/hr-attrition")` once for instructions and topic data. Topics: `get_hr_overview.attrition_metrics`, `get_hr_overview.attrition_risk`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name missing exit reasons as missing. Never present `predicted_attrition_rate` as a model forecast; it is the heuristic described above.
