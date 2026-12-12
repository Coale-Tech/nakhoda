---
name: hr-payroll
description: "Payroll cost, average salary, cost per employee, deduction rate, department payroll and pay spread on the HR 'Payroll & compensation' tab, including what to say when no Salary Slips exist. Use when the question is about salary, payroll cost, wage bill, CTC, deductions, pay equity or compensation by department."
---
# HR payroll and compensation

## Where the data is
- `get_hr_overview.payroll_metrics`: `total_payroll_cost` (sum of gross pay), `average_salary`, `cost_per_employee`, `employees_on_payroll`, `deduction_rate_pct`, `payroll_efficiency` ("optimal", "review_needed" or "no_data"), `payroll_data_note`, and when data exists `department_breakdown` (department, total_cost, avg_cost, employee_count).
- `get_hr_overview.compensation_analysis`: `median_salary`, `salary_variance`, `highest_paying_dept`, `lowest_paying_dept`, `pay_ratio`, `pay_equity_status` ("good", "needs_review", "no_data").
- `get_hr_overview.department_health.department_metrics.<dept>.payroll_cost`, `.cost_per_employee`.
- `get_hr_overview.tab_briefs.payroll`: headline and the set-up action.
- Currency is `get_hr_overview.base_currency` (INR). Amounts are per the dashboard period, summed over submitted slips whose date range overlaps it.
- EMPTY CASE: `payroll_efficiency` = "no_data" with every amount 0 means no submitted Salary Slip exists in the period. That is missing data, NOT a zero payroll. Say it, quote `payroll_data_note`, and do not compute averages.

## What it means
- Source is Salary Slip with docstatus 1 and `start_date`/`end_date` overlapping the period. `total_payroll_cost` is GROSS pay, so it excludes employer statutory costs (employer PF is about 12% of PF wage and ESI about 3.25% of gross for eligible staff, plus gratuity accrual).
  - true CTC is higher by a typical 10-15%. Say "gross payroll".
- `average_salary` = mean gross per slip (monthly if slips are monthly, not annual). `cost_per_employee` = total gross / distinct employees paid, so it spans the whole period.
- `deduction_rate_pct` = (gross - net) / gross. Under 25 is "optimal", else "review_needed". Typical Indian mid-salary deductions (PF, professional tax, TDS under section 192) run 12-20%.
  - above 25% suggests TDS slab pressure or advance/loan recovery.
- Department figures join the slip to Employee.department.
  - slips of employees with no department are dropped from the department view, so department totals can be below `total_payroll_cost`.
- `pay_ratio` = highest average-paying department / lowest.
  - under 3 is "good". `median_salary` is the median of department averages, not of individuals. `salary_variance` is population variance of those averages (squared rupees, so do not quote it as a rupee amount).

## Reading patterns
- Payroll no_data but employees active: payroll runs outside ERPNext, or Salary Structure and Payroll Entry were never created.
  - the action is set-up, not analysis.
- Cost per employee high versus average salary: slips span several months in a long period.
  - compare same-length periods.
- Deduction rate rising with stable gross: new loans or advances (Employee Advance, Additional Salary), or TDS catching up late in the fiscal year.
- Pay ratio over 3 with few people: one senior hire in a small department.
  - check employee counts before calling it inequity.
- Highest-cost department is also the largest: expected; compare `cost_per_employee`, not totals.
- Payroll flat but headcount up: new hires not yet on slips (joined after cycle or Salary Structure missing).

## Drill down
Salary Slip (employee, department, designation, gross_pay, net_pay, total_deduction, start_date, end_date, payroll_entry, status): group by department, employee, month. Salary Detail child rows (earnings and deductions components) for PF, ESI, professional tax, TDS split. Payroll Entry (status, start_date, end_date), Salary Structure Assignment (employee, base, from_date), Additional Salary, Employee Advance, Gratuity, Income Tax Slab. For gender pay gap join Salary Slip to Employee.gender.

## Answer playbook
- "What is our payroll cost": fetch `get_hr_overview.payroll_metrics`.
  - if no_data, say no Salary Slips exist and name Payroll Entry as the fix.
  - else gross total, employees paid, cost per employee, note gross-only.
- "Cost by department": fetch `get_hr_overview.payroll_metrics.department_breakdown`.
  - rank, give share, note unassigned drop-out.
- "Are we paying fairly": fetch `compensation_analysis`.
  - give ratio with department sizes.
  - with no_data say it cannot be assessed.
- "Why are deductions high": fetch deduction rate.
  - run_pipeline on Salary Detail deductions grouped by salary_component.
- "What will payroll be next month": not in the payload.
  - state that, offer last Salary Slip total by month from run_pipeline.

## Reply shape
Headline: gross payroll for the period or "no payroll data". Bullets: employees paid and cost per head, deduction rate, top department. Under 150 words. Next action: HR creates Salary Structure Assignments and a Payroll Entry (no_data), or reviews deductions above 25%.

## Grounding
Call `dashboard_snapshot(dashboard="HR", skill="nakhoda/hr-payroll")` once for instructions and topic data. Topics: `get_hr_overview.payroll_metrics`, `get_hr_overview.compensation_analysis`. Use `section` only for a narrower follow-up. Every rupee figure from a tool result in INR. Never estimate salary from designation or industry norms; name missing slips as missing.
