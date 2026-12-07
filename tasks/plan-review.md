# S2 plan review (frappe-plan-review, non-interactive autoplan-lite)

Gate A approved 2026-12-02. Findings use `[SEV] (confidence N/10) section:element`.

## Mode A: scope verdict = Hold scope, with one Reduce
Standard Coverage 4/10 (stock Insights covers workbooks/queries/charts/data sources, which we strip; scoring/intelligence has no stock equivalent). Configure Ratio 3/10 (scoring is Python by necessity). Upgrade Risk 8/10 (separate app, no core override, one importer of `insights.*`).
Trade-off: custom scoring costs maintenance through 16.x; stock Insights cannot express composite scores (spike, SPEC "Spike result").
Reduce: no new Workflow/Notification/Server Script needed; score refresh is stock `scheduler_events`; permissions via stock User Permission on Company, not custom row code.

## Mode B: UI. N/A for new screens
No new screen: templates render in the kept DashboardsPage; workbook UI is removed with a deep link. `frappe-design-mockup-review` is not run (nothing to mock). Revisit if P5 adds a score-table panel type.

## Mode C: DX. N/A
No new whitelisted API (SPEC API surface: score jobs are scheduler functions).

## Mode D: architecture
- [P1] (9/10) DocType model: score tables are not defined (no DocTypes, fields, naming, indexes, permissions row). Amendment A1 required before P4: one real-column DocType per domain (Nakhoda Customer Score, ...), fields entity, company (Link, so User Permission on Company applies natively), territory, customer_group, window_preset, computed_at, score columns; unique key (entity, company, window_preset); permission matrix row (Nakhoda Admin rwcd, Nakhoda User r, System Manager rwcd). Not submittable.
- [P1] (8/10) Dropped-aggregates list is a precondition for P4 scoping, not an output of it. Plan T4.0 produces it first and you sign it off before ports start.
- [P1] (8/10) D6-C two-run notice is unverified; P2 starts with the spike, falls back to D6-A.
- [P1] (8/10) P1b pin bump has a known failing test on sqlglot 30.22; P1b is a hard gate before P2.
- [P2] (7/10) Score jobs must use `scheduler_events` daily_long, idempotent upsert per key in one transaction, `frappe.qb` not raw SQL (31 raw-SQL sites to rewrite or except).
- [P2] (7/10) Patch ordering: adopt_coale_doctypes vs app swap unspecified. See doubt results (below).
- [P2] (7/10) Test plan: no test for job idempotency or for a stale score row; added to plan.

## Test plan cross-link: frappe-testing (S4 test tasks).

## Doubt cycle 1: DoubtPermissions (agent://DoubtPermissions), DONE_WITH_CONCERNS: 4 Critical, 4 High, 9 Medium, 2 Low
Classified against the artifact text (all valid, none noise):
| # | Finding | Class | Consequence for the spec |
|---|---|---|---|
| 1,2,9,10,15 | The D6-C dual run (caller vs Administrator) makes the "N rows removed" count a binary-search oracle over hidden rows and whole refused doctypes; Administrator skips all Insights row controls; second build wipes request-local permission records | Valid, actionable | **D6-C is withdrawn.** Use Insights' own narrowing marker (flag, no count). D6-B becomes the default. Needs your approval: it edits `Notice`/`ExcludedRows` semantics |
| 5,11 | Returning an empty frame on refusal contradicts Insights' ADR (false zero) and must catch only `insights.not_permitted.NotPermitted` and call `forget_refusal` | Valid, actionable | **D5 default withdrawn.** Pass the refusal up; Nakhoda's "zero rows" contract applies only to Nakhoda's own tables. Needs your approval (D5 is an Ask-first item) |
| 3,14 | Stored `clv_score`/`revenue_score` use population p99 and percentile rank, which leak hidden values to a restricted reader; population of 1 gives score 100; p99 = 0 divides by zero | Valid, actionable | Score tables store only per-entity raw metrics. Ranks and normalisation are not stored. See open decision D9 |
| 4,7,8,17 | Copying company/territory/group is a lossy copy of desk permissions (UP on other Links, applicable_for, blanks pass under non-strict UP, if_owner, hooks); role model unspecified; Link to Customer blocks deletion; Insights roles on moved doctypes widen access | Valid, actionable | Score DocTypes readable only by roles that read the sources; plus a stated residual-risk line; Link fields need `ignore_links_on_delete`; moved doctypes mapped to Nakhoda roles by patch |
| 6,12,13,19 | No unique key, no atomic swap, stale rows persist, default queue 300 s, concurrent runs duplicate, track_changes bloat | Valid, actionable | `daily_long`, `run_id` swap, DB unique index, cache lock, deletes for missing keys, `track_changes: 0` |
| 16,18 | Cache must key on permission user; one importer of `insights.*` must be tested; bridge must not resolve `runs_as` | Valid, actionable | Added to bridge tests |

## Existing raw SQL in kept code (found by grep after the no-raw-SQL directive)
- `nakhoda/semantic/profile.py:89` (`information_schema` query) and `:144` (f-string `SELECT SUM(CASE...) FROM tab{name}`). Task T-RAW1 in S3: rewrite with `frappe.qb.Schema("information_schema")` and qb `Case`/`Sum`; add static test `test_no_raw_sql` (AST scan of `nakhoda/` for `frappe.db.sql`, excluding tests). `engine/pipeline.py:79` is `connector.sql(...)`, the DuckDB/ibis connector, not Frappe SQL: stays, stated in CONSTRAINTS.

## SUPERSEDED (do not lift into plan.md)
- Mode A line "permissions via stock User Permission on Company" and A1 permission rows (line 17): superseded by doubt #4 (copied columns are lossy); score DocTypes are readable only by roles that read the sources.
- Line 19 "D6-C spike, fall back to D6-A": superseded; D6-C is withdrawn, D6-B default.
- Line 21 "rewrite or except": superseded; no exceptions, no raw SQL.
- Line 22 patch ordering: superseded by doubt cycle 2 below.

## Doubt cycle 2: DoubtPatches (agent://DoubtPatches), DONE_WITH_CONCERNS
All valid. SPEC "Patches & fixtures" rewritten: adopt_coale_doctypes removed (re-import under the new module is automatic; keep data tables); copy_insights_settings in post_model_sync plus after_install, Password fields via get_decrypted_password/set_encrypted_password, Territory Geo Map re-parent, source guard; single-migrate cutover order; stock's 54 patches run in the same migrate and are verified by the P6 copy dry-run (unread by the reviewer). Phase P0 still lists "ADRs"; `Nakhoda` module name in new JSONs to be diffed against fork JSONs.

## D9 under-described (advisory, partly verified at customer.py:600-642)
Under D9(i) these survive: raw per-entity metrics (historical_clv, order_count, avg_order_value, tenure_months, predicted_12m_clv, total_clv, recency, frequency, monetary, payment days). These do NOT: clv_score/clv_tier (p99), revenue_score (rank), engagement_score (q99), RFM quintiles, composite health_score (built on them), ABC class (cumulative-share rank). I did not read every module; the same pattern is likely elsewhere.

## SUPERSEDED by your directives (2026-12-02, later)
- Everything about the hybrid, score tables, D9 and "dropped list" (doubt cycle 1 findings 3,4,6,7,8,12,13,19 are void: no stored scores). D7 is now (a) full port, on demand, caller permissions. Findings 1,2,5,9,10,11,15,16,18 still apply to the agent bridge (D5/D6-B).
- Doubt cycle 1 finding 17 (Insights roles on moved doctypes) still applies: P4 maps moved doctypes' roles, decision with you.
- Mode A verdict is now "Hold scope" at a much larger scope: 28k lines and 186 endpoints ported; per-function permission audit is the risk. Standard Coverage 2/10 for the intelligence port; Upgrade Risk 8/10 (separate app, only the bridge imports insights).
- D8: Nakhoda keeps only unique strengths; removal list in SPEC DocType model. Open checks before deleting each: that the Coale feature really covers it (providers/OAuth/quota, ML ops, templates).

## Mode B (current, replaces the earlier "N/A for new screens")
Trigger present: SPEC UI row "Intelligence dashboards, 32 `.vue`" (P5). `frappe-design-mockup-review` is run in parity-check form: no redesign, the mockup is the fork's own screens. Gate = every tab renders on the fixture with the same numbers as the fork (SPEC P5 gate, Test plan "Frontend" and "Journeys"). A per-tab screenshot comparison fork vs Nakhoda is a P5 acceptance item, taken before and after the port.

## Doubt cycle 3: DoubtFullPort (full-port design). Findings applied to SPEC lines 147-148, 180-183, 229-235, open questions 8-9. See agent://DoubtFullPort. Unread by the reviewer: model_ops.py, general.py, ml/scheduler.py, OAuth token storage; only ~15 of 390 query sites walked, so P4 inventory stays mandatory.
