---
name: esg
description: "Honest overview of the ESG dashboard: it has no scores because ESG is not backed by real data; what can be measured from ERPNext instead (utility and fuel spend, workforce gender mix, supplier compliance) via run_pipeline; and what must be refused. Use for any ESG, sustainability, carbon, green, BRSR, diversity-score or governance-score question, or 'why is ESG empty'."
---
# ESG overview: what is and is not measured

## Where the data is
Root key `get_esg_overview`. `dashboard_snapshot` with dashboard="ESG" returns only:
- `get_esg_overview.status` = "not_implemented"
- `get_esg_overview.message` = "ESG intelligence is not yet backed by real data"
Nothing else exists: no overall score, no environmental, social or governance score, no rating, no targets, no trends, no board composition. An earlier version showed hardcoded scores and synthetic trend lines; they were removed because they were fabricated. Never recreate, recall or estimate them. The page's score cards, rating and green-initiative tables are therefore empty by design.
Two detail views exist behind the page (active Employees by department and gender; enabled Suppliers by group and country). They are plain lists, equivalent to the queries below.

## What it means
- A missing ESG score is a finding, not a zero and not "average". Report it as "not measured".
- ERPNext is an accounting and operations system. It records money, stock, people and parties, not kWh, tonnes of CO2, litres of water, waste weights, safety incidents, community hours or board composition. Real ESG metrics (BRSR core indicators, GRI, Scope 1/2/3 emissions, LTIFR) need those inputs from outside.
- What IS measurable here, as proxies with their unit and limit stated:
  - Environment: utility, power, fuel and water spend in INR (GL Entry by expense account); fuel litres per vehicle and km (Vehicle Log); expired or near-expiry batch stock of chemicals (Batch); freight spend. Spend is not consumption: price changes move it. See skill `esg-environmental`.
  - Social: headcount by gender, department, hires and exits (Employee); grievance counts and resolution time (Employee Grievance); training events (Training Event); gender pay gap when Salary Slips exist. See skill `esg-social-governance`.
  - Governance: supplier tax and compliance fields (GSTIN, GST category, TDS category, on-hold), supplier scorecards, approval workflow coverage, cancelled-document and manual-entry rates. See skill `esg-social-governance`.
- Refuse, with a one-line reason: any single ESG score, letter rating or percentile; carbon footprint without activity quantities and a named emission factor supplied by the user; comparison to peers or an industry benchmark; claims of BRSR, GRI, ISO 14001 or ISO 45001 compliance; net-zero or target progress.

## Reading patterns
- User asks "what is our ESG score": answer no score exists, then offer the measurable proxies and ask which area matters.
- User asks for carbon: ask for kWh and litres; if bills are booked as Purchase Invoice Items in kWh or litre UOM, sum their quantity by item; otherwise only rupees exist. Multiply only by an emission factor the user names; label the result an estimate.
- Gender mix looks balanced: that covers headcount only, not seniority, pay or retention; check by designation and department.
- Supplier fields are blank (no GSTIN, no category): that is a compliance data gap and a GST input-tax-credit risk, itself a governance finding.
- Zero grievances or zero training events: not necessarily good; the process may not be recorded. Say "none recorded".
- Customer feedback with packing damage or leakage comments (jkm_production Customer Feedback): the nearest recorded signal of chemical handling and spill risk.

## Drill down
Account and GL Entry (account, debit, credit, posting_date, company, is_cancelled), Purchase Invoice and Purchase Invoice Item (item_code, qty, uom, expense_account, amount), Vehicle Log (license_plate, date, odometer, fuel_qty, price), Batch (item, expiry_date, batch_qty), Employee (gender, department, designation, status, date_of_joining, relieving_date), Salary Slip (gross_pay, employee), Employee Grievance, Training Event and Training Event Employee, Supplier (supplier_group, country, gst_category, gstin, tax_withholding_category, on_hold, disabled), Supplier Scorecard (supplier_score, status), Workflow, Customer Feedback. Use find_tables first and only query what it returns.

## Answer playbook
- "What is our ESG status": call the snapshot, state it is not implemented, then run one or two proxy queries the person's role can see and report them as proxies.
- "Give me an ESG score / rating": decline; explain the missing inputs; list the three proxy areas.
- "How much energy / fuel do we use": `esg-environmental`; GL spend by utility account by month, labelled INR not consumption.
- "How diverse is our workforce": `esg-social-governance`; gender by department from Employee.
- "Are our suppliers compliant": `esg-social-governance`; share of active suppliers with GSTIN and TDS category, scorecard coverage.

## Reply shape
Headline: "ESG is not scored: the dashboard has no real data behind it." Then 3 bullets: what can be measured as proxies with the figure from run_pipeline, what cannot be measured and what input would be needed, one thing refused and why. Under 150 words. Next action naming the owner and DocType: finance tags utility accounts, HR fills Employee gender and department, procurement fills Supplier GSTIN and category.

## Grounding
Call `dashboard_snapshot(dashboard="ESG", skill="nakhoda/esg")` once for instructions and topic data. Topics: `get_esg_overview.status`, `get_esg_overview.message`. Use `section` only for a narrower follow-up. Every figure from a tool result; if run_pipeline says a table is not permitted, say the person cannot see it. Name missing data as missing. Never invent a score, rating, emission figure, target or benchmark. For proxies, call find_tables then run_pipeline as the same user; do not bypass a permission refusal.
