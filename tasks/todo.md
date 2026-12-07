# Todo (acceptance in brackets)

## Prerequisites (inline)
- [x] T0.1 Branch `feature/on-insights`; ADRs D1-D8 in `docs/adr/` [files exist; D7 ADR reverses Phase 8]
- [x] T0.2 Verify non-interactive MariaDB root; create `~/ERPNext/nakhoda_scratch` (frappe 16, insights version-3, nakhoda) [`bench --site scratch list-apps`]
- [x] T1.1 `required_apps=["frappe","insights"]`, `before_install` raising outside >=3.50,<4 [`test_install`: 2 OK, 2026-12-06]
- [x] T1.2 Pin bump sqlglot 30.22 / duckdb 1.4 / sql-metadata 3 / sqlparse 0.6 [scratch env `uv pip check`: only frappe's own `onnxruntime` missing. NOTE: the jkm bench env still has duckdb 1.3.2 / sqlparse 0.5.5 / sql-metadata 2.20, so the pin bump is a deploy step there]
- [x] TF.1 Foundation port: `ibis_source`, `permissions`, `utils`, `base`, `api/response` (2 `frappe.db.sql` sites -> qb) [unit smoke on fixture]

## Wave 1 (parallel)
- [x] T2 Bridge translator + tests [`test_bridge_translate/run/permissions`, gold pipelines]
- [x] TD Doctypes: 15 moved doctypes, Intelligence Settings, `copy_insights_settings` patch + `after_install`, `patches/v1_1/__init__.py` [row counts match on nkjm; the 9 Password fields not compared]
- [x] TC Capture fork reference outputs, Administrator + restricted user, 5 date filters [fixture files in ~/ERPNext/nakhoda_parity_reference]
- [x] TG `test_no_raw_sql`, `test_endpoint_guard`, T-RAW1 rewrite `semantic/profile.py:89,144` [tests pass]

## Wave 2 (after bridge, parallel)
- [x] T3 Strip 9 stock doctypes and callers [`grep "Nakhoda Workbook"` empty outside patches/tests; `test_dashboard*`]
- [x] T4 domains batch A: breakeven, customer, esg, executive, financial
- [x] T4 domains batch B: hr, inventory, manufacturing, marketing, price
- [x] T4 domains batch C: procurement, risk, sales, strategic_finance, tax
- [x] T4 misc: search, general, model_ops, ai_settings, non-ML api (20), analytics (3), schedulers [parity 364 verified / 35 unverified / 0 failed, 20 domains]. Coale agents become skills (D4), not wired

## Wave 3
- [x] T5 Frontend by tab group + vitest [every tab renders (18 routes, 0 api>=400, 0 console errors); `yarn build`; vitest 191 pass]
- [ ] T5b Unify providers/quota/OAuth, re-point DashboardPatch, remove 6 templates [`bench_baseline` not below recorded; gold green]

## Finish
- [ ] T6 Cutover on jkm DB copy, then afrodrill, gardatest (v15) [row counts, numbers match; read stock's 54 patches first]
- [x] S5 browser E2E on scratch only (Administrator pass and restricted-user pass); [x] S6 review fan-out
- [ ] S7 go/no-go (no push, no deploy, P7 your go): offered in the final reply; waiting for your decision

## AI on Flow (ADR 0002)
- [x] Executive schedule on Flow Triggers; Analyst agent and tools; `nakhoda/ai/ask.py` + `agent.ask`/`get_answer`; `agent.js` polls
- [x] Benchmark harness `nakhoda.bench.flow_loop`: frozen 40 = 40/40 (ChatGPT gpt-5.6-terra)
- [x] Full-205 run on the Flow loop: 105/205 (51%); one-shot baseline same model 89/159 answered (46 lost to the quota), Flow loop 89/159 on the same questions (ADR 0002). Still open: a clean one-shot run of all 205 after the next quota window, and a decision on what bar the old stack must clear
- [ ] Flow server must run under the process manager on every site (a down daemon at cron time skips the report)
- [ ] Streaming in the Flow panel (needs socket.io on the page origin) and the litellm token refresh (~10 days out) are unverified
- [ ] 9 Playwright specs (provenance, correction, origin-badges, ml-pipeline, contrast) pin the old ask contract; need user decision
- [ ] Slice 2 (dashboard agents: sub-agents vs separate Flow Agents) and the `converse`/DashboardChat move; then delete the old stack
- [x] Dashboard agents (13 Flow Agents `nakhoda/<Type> Intelligence`) with 27 shipped Flow Skills (`skills/<name>/SKILL.md`, generated once from `intelligence/agents/skills.py`); Settings "AI Model" (Flow Model picker + quota) and "Agents" (model, on/off, skills, guidance) tabs on `nakhoda.api.agents`
- [ ] `skills.py` stays only for the old stack; delete with slice 2. The SKILL.md files are now the source of the playbooks
- [ ] Guidance replaces `Dashboard AI Agent Config.system_prompt` and its knowledge base for the new agents; the old fields are ignored
