---
name: hr-departments-planning
description: "Department health (headcount and cost per department, single-person teams, unassigned staff) and workforce planning (next-quarter exits, hiring need and urgency, HR recommendations) on the HR dashboard. Use when the question is about a specific department, team cover, how many people to hire, hiring urgency, or what HR should do next."
---
# HR departments and workforce planning

## Where the data is
- `get_hr_overview.department_health`: `department_metrics.<department name>` each with `headcount`, `payroll_cost`, `cost_per_employee`.
  - plus `highest_cost_department`, `largest_department`, `total_departments`. Department names carry the company suffix (for example "Sales - JKM"). The bucket `(Unassigned)` holds employees with no Department.
- `get_hr_overview.hiring_forecast`: `projected_exits_next_quarter`, `growth_based_hiring`, `total_hiring_need`, `hiring_urgency`.
- `get_hr_overview.recommendations`: list of {priority, category, title, description, actions}. Can be empty.
  - empty is not an all-clear.
- `get_hr_overview.tab_briefs.department` and `.planning`: severity, headline, details, actions (single-person departments, unassigned staff, next-quarter model vs last-12-month average).
- Counts are people.
  - payroll_cost is gross INR for the period and is 0 when no Salary Slips exist (then cost per employee is 0 too, meaning no data).

## What it means
- Department headcount is Active Employees grouped by Department. `payroll_cost` joins Salary Slips by employee department.
- `projected_exits_next_quarter` = int(attrition rate / 4 / 100 x current headcount). The int() truncates, so a 30% rate on 11 people (0.8) shows 0 even when 3 people left last year. Compare it with `attrition_metrics.total_exits / 4` before telling anyone no exits are coming.
- `growth_based_hiring` = max(0, net growth of the period): it assumes the next quarter repeats this period's net growth. `total_hiring_need` = projected exits + growth hires. `hiring_urgency` is "high" when need exceeds 10% of current headcount.
- `recommendations` fire only when: attrition above 15%.
  - attendance between 0 and 92%.
  - net growth negative. They are rule triggers, not analysis.
- Healthy: no single-person critical functions, unassigned under 10%, no department over 40% of staff without a deputy. Concerning: a one-person department (Accounts, Dispatch, HR, Purchase in a trading firm) means one resignation or leave halts GST filing, dispatch or payroll.

## Reading patterns
- Many single-person departments plus high attrition: business-continuity risk.
  - cross-train and document before hiring.
- `(Unassigned)` large: department hiring need cannot be computed.
  - the planning tab says so in `tab_briefs.planning.actions`.
- Hiring need low while attrition above 20%: truncation or a growth term of 0.
  - hiring need is understated, use exits per year / 4 instead.
- Highest-cost department equal to largest department: normal; look at `cost_per_employee` for outliers.
- Payroll cost 0 for every department: no Salary Slips, not free labour (see `hr-payroll`).
- Urgency "high" on a base under 10 people: one hire trips it; present as "needs N hires", not as a crisis.

## Drill down
Employee grouped by department, designation, reports_to, employment_type; Department (parent_department, company); Designation; Job Opening (department, designation, status, vacancies, planned_vacancies), Job Applicant (job_title, status, source), Staffing Plan and Staffing Plan Detail (planned vs current vacancies), Job Requisition (open requests), Employee Onboarding for hires in flight, Salary Slip grouped by department for cost.

## Answer playbook
- "How is department X": fetch `get_hr_overview.department_health.department_metrics.<name>` (copy the exact name from `sections`).
  - give headcount, share of total, cost per employee or "no payroll data", and exits by run_pipeline on Employee.
- "Which teams are fragile": count departments with headcount 1 from `department_metrics`.
  - name them.
  - point to cover plan.
- "How many people should we hire": fetch `get_hr_overview.hiring_forecast`.
  - give need and urgency, then the truncation caveat and a replacement-based figure from exits.
- "What should HR do": fetch `recommendations` and `tab_briefs.planning.actions`.
  - if empty say the rules did not fire and offer the data-gap actions.
- "Open vacancies": run_pipeline on Job Opening status=Open, vacancies by department.

## Reply shape
Headline: hiring need next quarter or the weakest department finding, with the headcount base. 3-4 bullets: single-person or unassigned teams, hiring need and urgency with caveat, top recommendation. Under 150 words. Next action with owner: assign departments in Employee, raise a Job Requisition or Staffing Plan, or cross-train named teams.

## Grounding
Call `dashboard_snapshot(dashboard="HR", skill="nakhoda/hr-departments-planning")` once for instructions and topic data. Topics: `get_hr_overview.department_health`, `get_hr_overview.hiring_forecast`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name zero payroll cost as missing data. Never invent a hiring budget or salary for new hires.
