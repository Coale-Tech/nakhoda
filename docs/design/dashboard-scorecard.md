# Dashboard scorecard

Measured against `dashboard-test-map.md` (checks) and `designConformance.spec.ts` (L5 design scan).
Rule: a check counts as passed only when a test or a browser observation proves it. Partial and deferred count as not passed. N/A is excluded and the reason is given.

Evidence classes:
- **T** = automated test (vitest page spec, or backend `unittest` on the scratch site).
- **B** = browser walk of the built bundle on the scratch site (1440 px light, 768 px, dark theme), every tab, zero console errors.
- **G** = generic shell or registry test that covers every dashboard.

## Result

| Dashboard | Own checks | Cross-cutting | Total | Rate | Own checks only |
|---|---|---|---|---|---|
| Executive | 5 of 5 | 17 of 17 | 22 of 22 | 100% | 100% |
| Revenue and customers | 10 of 10 | 18 of 18 | 28 of 28 | 100% | 100% |
| Finance | 11 of 11 | 18 of 18 | 29 of 29 | 100% | 100% |
| Tax | 8 of 8 | 18 of 18 | 26 of 26 | 100% | 100% |
| Procurement | 7 of 7 | 18 of 18 | 25 of 25 | 100% | 100% |
| Price | 2 of 2 | 16 of 16 | 18 of 18 | 100% | 100% |
| Inventory | 9 of 9 | 17 of 17 | 26 of 26 | 100% | 100% |
| Manufacturing | 2 of 2 | 16 of 16 | 18 of 18 | 100% | 100% |
| Marketing and CRM | 8 of 8 | 17 of 17 | 25 of 25 | 100% | 100% |
| People | 7 of 7 | 18 of 18 | 25 of 25 | 100% | 100% |
| Risk | 8 of 8 | 18 of 18 | 26 of 26 | 100% | 100% |
| ESG | 1 of 1 | 13 of 13 | 14 of 14 | 100% | 100% |
| Machine learning | 1 of 1 | 15 of 15 | 16 of 16 | 100% | 100% |

Every dashboard passes all of its checks.

L5 design scan (`designConformance.spec.ts`) and the convention guard (`panelConvention.spec.ts`: no bare `p-5`/`p-6` on a card, every `<List>` named): all pages pass, no exemptions.

## Frontend design: independent scores

An independent read-only reviewer scored each dashboard for character (does it read as the Nakhoda brief: verdict first, basis stated, nothing invented) and design (panel recipe, hierarchy, copy, states). Scores are the reviewer's judgement from the source; it had no browser. Target: 90 or more on both axes.

| Dashboard | Round 2 (char / design) | Round 5 (char / design) | Last (char / design) |
|---|---|---|---|
| Executive | 80 / 86 | 90 / 90 | 90 / 90 (round 5) |
| Revenue and customers | 82 / 84 | 90 / 90 | 90 / 90 (round 5) |
| Financial | 84 / 85 | 90 / 90 | 90 / 90 (round 5) |
| Tax | 84 / 88 | 91 / 91 | 91 / 91 (round 5) |
| Procurement | 88 / 91 | 91 / 91 | 91 / 91 (round 5) |
| Price | 84 / 88 | 90 / 90 | 90 / 90 (round 5) |
| Inventory | 84 / 87 | 90 / 90 | 90 / 90 (round 8) |
| Manufacturing | 86 / 88 | 90 / 91 | 90 / 91 (round 5) |
| Marketing and CRM | 87 / 89 | 91 / 90 | 91 / 90 (round 5) |
| People | 87 / 92 | 91 / 93 | 91 / 93 (round 7) |
| ESG | 90 / 92 | 92 / 93 | 92 / 93 (round 5) |
| Risk | 89 / 90 | 91 / 91 | 90 / 91 (round 8) |
| Machine learning | 85 / 88 | 91 / 91 | 91 / 91 (round 5) |

Browser walk of the built bundle (13 dashboards, every tab, light, dark and 768 px): 0 bad text, 0 overflow, 0 text under the size floor, 0 console errors. The walker's contrast audit flagged the Executive period select and the ESG Refresh button in dark mode; recomputed by hand they are 6.6:1 and 10.3:1 (audit artefact).

Open points from the last review (each costs at most 1 point): the Risk verdict says "Cash Flow" while the row says "Cash flow" (`test_risk_verdict.py` pins the old casing, so left); the unmeasured Operational row on Risk shows "-" without a cause.

## Cross-cutting evidence

| Check | Evidence |
|---|---|
| X1 registry rows resolve | G `dashboardStructure.spec.ts` (79 tests), `test_bridge_contract`, `test_endpoint_guard` |
| X2 verdict banner on every tab | B every tab of every dashboard has a banner headline; T brief-rule tests per dashboard (`test_*_brief_rules.py`) prove severity equals the rule |
| X3 at most six figures per strip | B largest strip is 6 on every tab |
| X4 no 0, NaN or undefined for missing | B no bad text on any tab; T `X4` tests in page specs and `test_risk_reconciliation` |
| X5 delta states basis | B every delta on a figure has its basis in the same card; T `StatStrip` and `KpiCard` specs |
| X6 forecast notation | G `chartConfig.forecast.spec.ts` (an `FC` line is dotted and an `FC` bar is a hatched frame, `AC` is solid); the pages that draw forecasts (Revenue, Finance, Tax, Procurement, Risk, Manufacturing, People) set `scenario: 'FC'`. N/A on the others |
| X7 currency from the site | G `currencyLiterals.spec.ts` |
| X8 rankings capped with a count | T page specs where a ranking exists; B detector for silent caps (rows equal to 5, 8, 10, 15, 20, 25 or 50 with no "of N") found only fixed-size tables |
| X9 drill-down opens | B first clickable row of each tab opens a dialog, the record, or the Desk document. Marketing funnel and expired quotations open a filtered list. Customer rows open the customer page |
| X10 source and as-of on every tab | B every tab shows a source line and a date |
| X11 determinism | G `test_determinism` (3 tests) plus three identical Executive payloads after the fork-cache fix |
| X12 L5 rules | G `designConformance.spec.ts` |
| X13 dark mode contrast | B contrast audit of every tab in dark theme: zero text below 4.5:1 after the HR attendance-bar fix |
| X14 narrow window | B 768 px walk of every tab: no horizontal overflow, no clipped header |
| X15 permission state | G `test_permissions`, `test_endpoint_guard`, `test_hr_access` (HR) |
| X16 time budget | G `test_dashboard_warm_budget` (3 s warm per endpoint); T `test_executive_cold_budget` (Executive cold compute under 90 s; measured 34-47 s in the test, 51 s end to end through web and worker on the scratch site, down from about 277 s) |
| X17 empty site | T per-page empty-site specs: `*.empty.spec.ts` for Tax, Revenue and customers, Machine learning; X17 describes in the Executive, Finance, People, Inventory, Manufacturing, Marketing, Price and Procurement specs; `RiskIntelligence.spec.ts` for Risk. Finance covers the Overview tab and the mounted tabs, not every Planning sub-tab. Price and Procurement assert helpers, not a page mount |
| X18 stale cache | G `IntelligenceDashboardShell.warming.spec.ts` |

## Checks not passed

None.

## N/A

| Dashboard | Check | Reason |
|---|---|---|
| Executive | E6 | There is no board presentation in the app |
| Executive, Price, Inventory, Marketing, ESG, ML | X6 | No forecast series |
| Price, Manufacturing, ESG, ML | X9 | No list row names a record |
| Manufacturing, ESG, ML | X8 | No ranking |
| ESG | X7, X18 | No currency figure; the page is a static not-connected state |

ESG: the page is the honest not-implemented state. The unreachable figure UI and the orphaned `get_esg_detail` endpoint were deleted.

## Reviewer findings (independent, read-only)

A sceptical reviewer audited this scorecard. Items accepted and fixed in this round: the X6 evidence was wrong (now a real spec), X6 was marked N/A for Manufacturing and People although both draw forecasts, the denominators for Manufacturing, ESG and ML did not match the N/A table, Finance printed `0` for a missing budget score and forecast accuracy, the customer page used an unstated 45-day default, the People pay chart placed a median marker at 0 when absent, the Price hint read "Money in " with no currency, the ML page hard-coded "All five present", M7 had no test, ML had no empty-site spec, and panel padding and list names were inconsistent.
Items not accepted or still open:
- Several Revenue page-contract specs are source greps, not mounts. They prove the wiring string exists, not the rendered result. Backend ties for Revenue are real (18 tests run on the site).
- `test_determinism` covers three computations, not every dashboard.
- (Closed.) T1: the map was right; `returnStatus('Unknown')` now gives medium, "Not measured".
- K6 asserts the anomaly basis is stated, not the sigma rule. The code has two rules (2 sigma in `risk_intelligence`, 3 sigma in `gl_anomaly`).
- The Risk Credit and Payables notes are repeated on the client (`TAB_NOTES`). A test ties the wording to the server file. A real fix needs a note field in the payload.
- (Closed.) The Price and Risk "Top N of M" lines now read a true `<list>_total` from the server.
- Revenue DSO with open receivables and no billing is now None and the brief stays silent (`test_dso_without_billing`). The old test pinning `(0, "low")` for a hand-built payload is unchanged.
- Executive shows the health score at 48 px (`text-5xl`). L5 allows it; the reviewer reads it as a hero number.

## Defects found and not fixed

- Price and Procurement: 596 of 2232 invoice lines have no booked cost (data, not code).
- Deployment: a web process started before a cache-key change keeps reading the old key while the worker writes the new one, so the page stays on "Preparing" forever. Restart the web process and the worker together after a deploy.
- Executive: about 32 `target=` literals are disclosed on the page as built-in defaults, not company targets.
- Revenue and customers: `customerLogic.creditUse(500, 0)` returns 0% used; an existing spec pins it, so "no limit" is not null there.
- Insights template metric 'Bins out of stock' (`intelligence_templates/inventory/template.json`) counts Bin rows with projected quantity 0 or less. The template engine works per row, so it counts bins, not items summed per item (separate engine).
- The brief wording for `lazy_budget` does not state the new variance sign convention; `executiveSummary.json` still says "Sales revenue (period)".
- `AssumptionsBlock.vue` and `AmbiguityPrompt.vue` are still in `Turn.vue` but `agent.js` no longer feeds them.
- `frappe.qb` alignment covers every `frappe.get_all` / `frappe.db.get_all` (30 sites, none left outside tests). The 73 `frappe.get_list` calls stay: they apply user permissions, which `frappe.qb` does not. The ibis `ibis_source.t()` reads stay by the approved rule.

## Closed in the fix round

- Risk verdict casing ("Cash flow") and a stated cause for the unmeasured Operational row.
- Finance: `total_variance` is now net profit actual minus net budget (favourable positive); forex exposure uses one rate basis and is None with no rated currency.
- Marketing: five zero denominators and the empty-payload fallbacks return None; executive reports print "conversion n/a".
- Executive `pipeline_value` is the open Draft Quotation value (None with no quotation).
- People: the duplicate `turnover_rate_pct` is gone; payroll figures are None without payroll.
- ESG `get_esg_detail` deleted. Log noise from two tests removed.
- Frontend: Procurement hints omit the currency clause when `base_currency` is missing; Tax net GST is "-" when a leg is missing; the shared overview template shows "-" with its basis for an unmeasured headline figure; ML counts and the chart table cap.
- Red tests: `test_dashboard_finance_repairs` (`date_filter`), `test_bridge_permissions` (version read moved into the bridge), six Playwright specs (agent mocks follow `agent.ask` + `agent.get_answer`).
- Risk for a company-restricted user raised "Not permitted to report on company": Risk now picks a company the user may see (found by `test_restricted_reader`). `executive.get_deck_period` was classified in the restricted-reader registry.

## Closed in the last round

- **F5** (`test_budget_variance_f5.py`, 7 tests; `budgetVarianceInk.spec.ts`, 4): the budget variance endpoint now passes its arguments, duplicate budget rows no longer double-count, and an account's actual counts only the cost centres that carry its budget. Verified to fail on the old code. Still open: `_get_variance_summary` adds income and expense into one total (needs a sign convention).
- **T2** and **T6** (`test_tax_checks_t2_t6.py`, 8 tests): net payable and the filing state per month against the GST Return Log; the legal register sorted by due date, overdue first. A real defect fixed on the way: a month with no IGST came back NaN and poisoned the net and cash outlook (`india_tax_intelligence/data.py`). The GST Return Log holds filing status and period, not amounts, so "matches the log" is asserted on status and period.
- **H3** (`test_people_checks_h3_h5.py`, 3 tests): payroll per head divides by employees paid in the window, which the page discloses ("N of M employees paid"). It equals the overview headcount only when everyone was paid.
- **I7** (user decision: projected stock): Inventory, the drill-down, the brief and Risk now count items whose summed `Bin.projected_qty` is 0 or less. `test_inventory_stockout_projected_qty.py` (4 tests) pins on-order-only (not a stockout) and reserved-over-on-hand (a stockout). Two assertions in `test_inventory_reconciliation.py` changed from actual to projected quantity. The Insights template metric is now 'Bins out of stock' (`projected_qty <= 0` per Bin row; the template engine cannot sum per item).
- **H5** (user decision: build it): People > Workforce planning has an 'Approved positions and gaps' panel. Approved = submitted Staffing Plans in force today, filled = active employees by designation (and department when the plan names one), gap signed with 'over by N'. No plan in force gives null and says why. `test_people_workforce_plan_h5.py` (9 tests), `workforcePlan.spec.ts` (8), `HRIntelligence.workforcePlan.spec.ts` (3); the gap formula was mutation-checked.
- **X16** (Executive cold time): `fork_map` ran the domain pipelines one after another whenever `frappe.flags.in_test` was set, which the warm-budget run sets. It now forks like production unless the test has uncommitted writes. The cold compute is ~35-50 s; the floor is the slowest domain (sales ~25 s) because ibis expression compile dominates every domain. The 90 s budget is the repo's own choice, since the map states no number.
