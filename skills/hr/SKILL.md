---
name: hr
description: "Overview of the HR / People dashboard: how its five tabs, period rules, small-headcount caveats and data gaps fit together, and which tab skill to load next. Use for broad questions such as 'summarise HR', 'how is our workforce', 'what should HR act on', or any people question that spans more than one tab."
---
# HR Intelligence overview

## Where the data is
One endpoint, root key `get_hr_overview`. Call `dashboard_snapshot` with dashboard="HR", then fetch `section` for depth.
- `get_hr_overview.headcount_metrics`, `.workforce_composition`: tab "Workforce overview" (skill `hr-headcount`).
- `get_hr_overview.attrition_metrics`, `.attrition_risk`, `.engagement_indicators`: tab "Attrition & retention" (skill `hr-attrition`).
- `get_hr_overview.attendance_metrics`, `.leave_metrics`: attendance breakdown on the attrition tab (skill `hr-attendance-leave`).
- `get_hr_overview.payroll_metrics`, `.compensation_analysis`: tab "Payroll & compensation" (skill `hr-payroll`).
- `get_hr_overview.department_health`, `.hiring_forecast`, `.recommendations`: tabs "Department health" and "Workforce planning" (skill `hr-departments-planning`).
- `get_hr_overview.tab_briefs.<attrition|department|payroll|planning>`: server-written headline, details and actions per tab.
  - quote them, they already state data gaps.
- Top level: `period`, `company`, `base_currency` (INR), `currency`.
Period: `YTD` here means the company fiscal year start (April 1 on an Apr-Mar year), not January 1. `TTM` is the last 12 months. The same period drives headcount, exits, attendance, leave and payroll.

## What it means
- Headcount is Employee rows with status Active. Hires, exits and the opening/closing counts come from `date_of_joining` and `relieving_date` (Inactive employees excluded everywhere).
- Attrition, attendance and payroll come from Employee, Attendance, Leave Application and Salary Slip (HRMS). A missing table or no rows gives zeros plus a `*_note` or `no_data`, which means "not recorded", never "zero cost".
- Scores here (`engagement_score`, `risk_score`, `diversity_score`) are transparent formulas on 2-3 inputs, not surveys or models. Say so when quoting them.
- Small headcount (under about 50) makes every percentage jump: one exit on 10 people is 10 points. Always give the count beside the rate.

## Reading patterns
- High attrition AND low attendance AND no Salary Slips: the HR process itself (payroll, attendance capture, exit reasons) is not set up.
  - fix data capture before judging people.
- Exits up but `voluntary_exits` and `involuntary_exits` both 0: exits have no reason recorded, so the split is unknown, not zero.
- Many employees under `(Unassigned)` department: every department-level number (cost, exits, hiring) is understated or unattributable.
- Net growth positive while attrition above 20%: hiring is masking churn; the replacement cost is the story.
- Single-person departments (see `tab_briefs.department`): one exit removes the function.
  - cover plan before retention bonuses.
- Attendance rate far below 85% with 750-style record counts far above headcount x working days: suspect auto-generated Absent records (shift or holiday list set up wrong) before blaming staff.

## Drill down
Employee (status, department, designation, employment_type, gender, date_of_joining, relieving_date, resignation_letter_date, reason_for_leaving), Attendance (employee, status, attendance_date, department), Leave Application (employee, leave_type, total_leave_days, status), Salary Slip (employee, department, gross_pay, net_pay, total_deduction, start_date), Employee Checkin (log_type, time), Exit Interview, Employee Separation, Job Opening, Job Applicant. Use find_tables first; never assume a table exists.

## Answer playbook
- "Summarise HR": call `dashboard_snapshot` once, give headcount (closing, net change), attrition rate with exit count, attendance rate, payroll status (data or no data), then the single highest-severity `tab_briefs` action.
- "What should HR act on": read `tab_briefs.*.severity` and `.actions`.
  - list the high ones first with their owner as the DocType to fix (Employee department, Salary Structure, Exit Interview).
- "Is this good or bad": compare against thresholds in the tab skill, and say whether the denominator is small.
- A question on one tab: load that tab skill instead of answering from the overview.

## Reply shape
One headline with the key number and count (for example rate plus exits on closing headcount), 3-4 bullets (movement, risk, data gap), under 150 words, then one next action naming the DocType or person to fix.

## Grounding
Call `dashboard_snapshot(dashboard="HR", skill="nakhoda/hr")` once for instructions and topic data. Topics: `get_hr_overview.headcount_metrics`, `get_hr_overview.attrition_metrics`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. State missing data (no Salary Slips, unclassified exits, unassigned departments) as missing. Never invent a benchmark number; the dashboard's own comparison is a fixed 15% attrition cut, say that if you use it.
