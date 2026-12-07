# Plan: Nakhoda on Frappe Insights

Spec: `docs/SPEC.md` (approved, D1-D8 and Gate B items approved 2026-12-02). Work only on `~/ERPNext/nakhoda_scratch` (new bench) and the Nakhoda repo files. Never the live `jkm`, `gardatest`, `afrodrill` sites; never commit, push or deploy; never touch the Insights fork's uncommitted changes or mkaguzi.

## Dependency graph

```mermaid
flowchart TD
  P0[P0 branch + ADRs D1-D8] --> P1[P1 required_apps, before_install, pins]
  P1 --> P1b[P1b pin bump sqlglot 30.22 / duckdb 1.4]
  P1b --> P2[P2 insights_bridge + tests]
  P2 --> P3[P3 strip 9 stock doctypes]
  P1b --> F[P4-foundation: ibis_source, permissions, utils, base, response]
  F --> P4[P4 domain ports, 15 domains + search/general/model_ops + ai + api + analytics]
  F --> TG[test_endpoint_guard + test_no_raw_sql + T-RAW1]
  P4 --> P5[P5 frontend port]
  P3 --> P5b
  P5 --> P5b[P5b unify duplicates, gate: bench_baseline]
  P5b --> P6[P6 cutover on jkm DB copy, then afrodrill, gardatest]
  P6 --> P7[P7 retire fork branches: your go]
```

## Slices (disjoint files per agent)

| Slice | Owner | Files | Depends |
|---|---|---|---|
| P0 | inline | `docs/adr/`, branch | none |
| P1, P1b | inline (shared prerequisite) | `hooks.py`, `install.py`, `pyproject.toml`, scratch bench | P0 |
| P2 bridge | agent `Bridge` | `nakhoda/insights_bridge.py`, `tests/test_bridge_*.py` | P1b |
| P3 strip | agent `Strip` | 9 doctype folders, `api/{workbooks,data_sources,data_store,files,query}.py`, callers | P2 |
| Foundation | inline (shared contract) | `nakhoda/intelligence/{base,ibis_source,permissions,utils}.py`, `api/response.py` | P1b |
| T-RAW1 + guards | agent `Guards` | `semantic/profile.py`, `tests/test_no_raw_sql.py`, `tests/test_endpoint_guard.py` | Foundation |
| Capture | agent `Capture` | fork reference outputs `tests/fixtures/intelligence_reference/`. **Runs on a second scratch site `~/ERPNext/nakhoda_scratch_fork`: a copy of the jkm DB (or the same fixture) with the fork branch `jkm` installed, Redis flushed, date frozen.** Parity then runs on the stock+Nakhoda site loaded with the same data. Never on live jkm | scratch fixture, fork site |
| P4 domains (waves of ~5) | agents `Port<Domain>` | `nakhoda/intelligence/<domain>.py`, `nakhoda/api/intelligence/<domain>.py`, `tests/test_parity_<domain>.py` | Foundation, Capture |
| P4 misc | agents `PortAi`, `PortApi`, `PortAnalytics` | `api/ai_settings.py`, non-ML `api/*.py` **excluding** the dropped guest modules (`documents`, `shared`, `telemetry`, `translations`, `user`) and the stock-derived `app.py`/`subscription.py` (rewrite or drop), `analytics/` | Foundation |
| Doctypes + patches | agent `Doctypes` | 15 moved doctype folders, `Nakhoda Intelligence Settings`, `patches/v1_1/`, `patches.txt` | P1 |
| P5 frontend | agents `Fe<tab group>` | `frontend/src/intelligence/<group>/` | matching P4 domain |
| P5b | agent `Unify` | `agent/{providers,quota,tiers}.py` adapter, `engine/dashboard.py` | P3, P5 |
| P6 | inline | scratch copies only | all |

Contracts frozen before the swarm: the foundation signatures (`t(doctype, extra_columns)`, `permitted`, `authorize_dashboard`, `permitted_company`), `api/response.py` envelope, and the reference-capture format (JSON per function and user and `date_filter`). Each agent is told: skip build, lint and tests mid-flight; run one check afterward.

## Explicit-approval steps (already approved at Gate B, restated)

1. Retire `test_no_ml_surface.py` (replaced by `test_endpoint_guard`, `test_intelligence_parity`).
2. Replace `Notice`/`ExcludedRows` permission tests under D6-B; no other existing test edited or skipped.
3. D5 refusal semantics in the bridge.

## Checkpoints

- After P1b: `uv pip check` clean; listed test modules green on sqlglot 30.22 (fix or show `test_a_join_may_read_a_stored_query` moves to the bridge).
- After P2: gold pipelines through the bridge.
- After each P4 wave: parity per domain, `test_endpoint_guard`, `test_no_raw_sql`, `test_read_sites_reviewed`, `test_restricted_reader`, `test_no_global_cache`, and a clean-room audit of the files ported.
- Stop and report on any permission-model surprise in the 239 direct-read sites.

## Risks

| Risk | Mitigation |
|---|---|
| 186 endpoints, 28k lines | Waves by domain; parity gate per domain |
| Direct qb reads have no row permission | Inventory first (`docs/path2.md`); wrong-company reads fixed via `permitted_companies()`; territory row-limiting is a later task |
| Scratch DB root access unverified | First task in P1; stop and ask if unavailable |
| Stock Insights' 54 patches unread | Read in P6 dry-run before cutover |
| Two provider stacks until P5b | Gate P5b on `bench_baseline.jsonl` |

## Added after doubt cycle 3
- Foundation (TF.1) ports `ibis_source` WITHOUT the Redis compiled-SQL tier, keeps `permitted_company` semantics (None valid on the ibis path), adds `permitted_companies()` for direct reads, and drops `ml_engine` refresh and executive-report schedulers before any parity capture.
- Guards slice also owns `docs/path2.md`, `test_read_sites_reviewed`, `test_restricted_reader`, `test_no_global_cache`.
- Do not start P4 domains until open question 9 is answered.
