---
name: hr-attendance-leave
description: "Attendance rate, present/absent/half-day counts, late arrivals, leave applications and the engagement score on the HR attrition tab. Use when the question is about attendance, absenteeism, late coming, leave taken, work from home, check-ins, or why engagement looks low."
---
# HR attendance, leave and engagement

## Where the data is
- `get_hr_overview.attendance_metrics`: `attendance_rate_pct`, `attendance_rate_basis` (plain sentence of how many records counted), `present_rate_pct`, `present_days`, `absent_days`, `half_day_days`, `on_leave_days`, `work_from_home_days`, `effective_present_days`, `total_attendance_records`, `late_arrivals`, `late_arrival_rate_pct`, `total_in_checkins`, `attendance_health`, `productivity_indicator`.
- `get_hr_overview.leave_metrics`: `total_leave_applications`, `total_leave_days`, `average_days_per_application`, `leave_utilization`, `leave_pattern`.
- `get_hr_overview.engagement_indicators`: `engagement_score`, `engagement_level`, `key_indicators.attendance_contribution`, `.retention_contribution`, `.leave_pattern_contribution`.
- Units: counts are employee-day RECORDS (one Attendance row per employee per day), not people. Rates are percent. Period is the dashboard period.
- If the Attendance, Employee Checkin or Leave Application table is missing the block carries a `*_data_note` and health "no_data".

## What it means
- Source: submitted Attendance (docstatus 1) with `attendance_date` in the period. `attendance_rate_pct` = weighted attended / total records, where Present = 1, Work From Home = 1, On Leave = 1 (approved absence is not absenteeism), Half Day = 0.5, Absent = 0. `present_rate_pct` is strict Present only.
- `late_arrival_rate_pct` = IN check-ins after 09:30 (a fixed clock time, not the Shift Type start) / all IN check-ins. Shifts starting later than 09:30 inflate it, early shifts hide lateness.
- `attendance_health`: poor under 85, needs_improvement 85-92, good 92-96, excellent 96 and above. `productivity_indicator` is the same rate in 90/95 bands.
  - it is attendance, not productivity.
- Leave: only Approved Leave Applications overlapping the period. `leave_utilization` is "high" when average days per application is 5 or more. `leave_pattern` "low_utilization" means zero applications (staff not taking or not recording leave, itself a flag under Indian leave norms: casual, sick and earned leave accrue and can lapse or need encashment).
- Engagement score points: attendance 40/30/20/10 (rate over 95/90/85/under), retention 40/30/20/10, leave 10-20. Under 50 = low, under 75 = medium.

## Reading patterns
- Records far above headcount x working days, with absent far above present: the Attendance table is probably auto-marked Absent for holidays, weekly offs or Inactive staff.
  - check Holiday List and Shift Type before treating this as absenteeism.
- Records far below headcount x working days: attendance is not being marked.
  - a low rate from missing rows is unreliable. Say records per employee.
- Check-ins (`total_in_checkins`) much lower than records: biometrics or mobile check-in not used.
  - late rate is on a small sample.
- Low attendance AND zero leave applications: people are absent without leave applications.
  - lost-pay days and Salary Slip `leave_without_pay` will follow if payroll runs.
- Half days high: shift or policy issue (late arrival converting to half day).
- Low engagement score with good attrition: the attendance term is dragging it; do not read it as a morale problem.

## Drill down
Attendance (employee, department, status, attendance_date, late_entry, early_exit, shift, working_hours, leave_type): group by department, employee, weekday, status. Employee Checkin (employee, log_type, time, shift, offshift). Leave Application (employee, department, leave_type, from_date, to_date, total_leave_days, status). Leave Allocation and Leave Ledger Entry for balances, Shift Type and Holiday List for the late-mark rules, Attendance Request for corrections.

## Answer playbook
- "What is attendance": fetch `get_hr_overview.attendance_metrics`.
  - quote rate plus `attendance_rate_basis`, then records per employee.
- "Who is absent most": run_pipeline on Attendance, status=Absent, group by employee and department, top 10.
- "Late arrivals": quote `late_arrivals` of `total_in_checkins`; add the 09:30 cut-off caveat.
- "Leave": fetch `get_hr_overview.leave_metrics`; if zero applications say none approved in the period.
- "Why is engagement low": fetch `engagement_indicators`.
  - show the three point contributions and which one is lowest.

## Reply shape
Headline: attendance rate with the record basis. Bullets: absent, half-day and leave counts; late rate on check-ins; leave days; data-quality doubt if records per employee look wrong. Under 150 words. Next action: HR verifies Holiday List and Shift Type or marks pending Attendance.

## Grounding
Call `dashboard_snapshot(dashboard="HR", skill="nakhoda/hr-attendance-leave")` once for instructions and topic data. Topics: `get_hr_overview.attendance_metrics`, `get_hr_overview.leave_metrics`, `get_hr_overview.engagement_indicators`. Use `section` only for a narrower follow-up. Every figure from a tool result. Name missing attendance or check-in data as missing. Never call a low rate "absenteeism" without noting records per employee.
