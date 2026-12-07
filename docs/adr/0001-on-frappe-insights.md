# ADR 0001: Nakhoda on Frappe Insights (D1-D8)

Status: accepted 2026-12-02 (user approval at Gate A and Gate B). Authoritative detail: `docs/SPEC.md`.

| # | Decision |
|---|---|
| D1 | Nakhoda depends on stock Insights at runtime and copies none of its source. Only `nakhoda/insights_bridge.py` imports `insights.*`. |
| D2 | `NAKHODA_COPYLEFT_ROOTS` points at stock upstream only (3.51 plus v3.2.0). Fork-only files are ported if they pass the clean-room audit. Six UI/upload files are not ported. File headers unchanged. |
| D3 | Nakhoda stays `frappe >=15,<18`. `before_install` raises outside Insights `>=3.50,<4`. |
| D4 | Nakhoda's closed-grammar agent wins; Coale agents become skills. |
| D5 | The bridge passes Insights' `NotPermitted` refusal up (catch only that class, then `forget_refusal`); no empty frame. |
| D6 | D6-B: no removed-row count; the bridge returns `(frame, scope)` from one build and the UI shows a "narrowed" flag. |
| D7 | Full port of the Coale intelligence backend and frontend. **Reverses Phase 8 of `docs/plan/12-build-plan.md` ("no ML surface exists")** and retires `test_no_ml_surface.py`, replaced by guard, restricted-reader, cache and parity tests. No stored score tables. Copied as is except the exception list in SPEC D7. |
| D8 | Nakhoda keeps only what neither Coale nor stock Insights has; duplicates (providers, quota, OAuth, the 6 templates) are removed in P5b behind the `bench_baseline` gate. |

Consequence: the largest permission-audit surface in the app is the ported intelligence code (239 direct-read sites).
