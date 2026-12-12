# ADR 0002: Ask, chat and the domain agents run on Frappe Flow

Status: accepted direction (user, 2026-12); slice 1 built (Ask page and panel on Flow), the rest unbuilt.
Requires Frappe 16.60+ (`install.check_frappe_version`).

## Why

Nakhoda maintains its own AI stack: providers, OAuth subscriptions, tiers, router, quota,
sessions, a chat store and a panel. That is maintenance that does not improve answers. Flow
(Frappe's agent framework) supplies the model loop, providers, sessions, approvals, run logs and
the panel. The work that is Nakhoda's is the agents themselves.

## What Flow replaces, and what it does not

| Nakhoda today | On Flow |
|---|---|
| `agent/manager.py`, `thread.py`, `router.py`, `tiers.py` | One Flow Agent, `Nakhoda Analyst` (`nakhoda/ai/analyst.py`) |
| `agent/providers.py`, `kimi_/chatgpt_subscription_auth.py`, `api/ai.py`, `api/ai_settings.py` | Flow Providers and Models |
| `Dashboard Chat Session`, `Nakhoda Thread Turn`, `Nakhoda Agent Run` | Flow Session and Flow Run |
| the Ask loop behind `nakhoda.api.agent.ask` | Flow session and run, started and read by `nakhoda/ai/ask.py`. **Nakhoda keeps its own chat UI** (see Charts) |
| `DashboardChatButton`, the context snapshot | not moved yet: a `read_dashboard` tool (slice 2) |
| 12 `BaseIntelligenceAgent` classes + `skills.py` | Flow Agents / skills, one per dashboard type |
| `agent/quota.py` (requests per period) | kept as the counter: `ask.start` checks and counts it. Flow has only a per-run `token_budget` |

**Kept, because the measured Ask design depends on it** (`docs/plan/13-agent-design.md`,
`00-REPORT.md` §6.2): retrieval of the relevant tables (`semantic/`), the closed operation
grammar and validator (`engine/`), the verified-query short-circuit, and the permission boundary
(`insights_bridge`, `NotPermitted`). They become Flow tools (`find_tables`, `find_verified_query`,
`run_pipeline`), read-only, run as the session user.

## Decisions (user, 2026-12)

- **Model: the ChatGPT subscription.** Flow's Frappe setup has no subscription provider (the
  daemon runs `--profile deployed`, which refuses `/providers*`). Route used: a Flow Model with
  `model_id = chatgpt/gpt-5.6-terra` and no Flow Provider, which litellm serves from its own device
  login (`~/.config/litellm/chatgpt/auth.json`, global to the OS user). Only `gpt-5.6-terra` works
  on the Plus account tried. A Plus plan has a 5-hour usage window that a benchmark run exhausted:
  size `daily_ai_quota` for it.
- **Charts stay in chat.** Flow's markdown renderer turns images into links and sanitises HTML and
  tool results from custom apps render as a table or JSON, so a chart cannot appear in Flow's panel
  without patching core. Nakhoda's Ask page and panel stay and drive Flow's whitelisted API
  (`create_session`, `run`, `session`, `entries`). Flow's own panel remains a general assistant.
- **Quota: a small Nakhoda-side counter.** `Nakhoda Settings.daily_ai_quota` and
  `quota_reset_schedule` are kept. `ask.start` checks and counts it before the run (DB writes are not
  possible inside a Flow tool, which runs read-only). A verified query is free. Limit: a question
  asked in Flow's own panel is not counted.

## Built

`nakhoda/ai/ask.py`: `start` (verified query first, then agent present, quota, session and run) and
`answer` (read the run and its transcript, take the last pipeline that succeeded, re-run it as the
reader for a 100-row table and the chart, return the closing text). Endpoints `agent.ask` and
`agent.get_answer`; `frontend/src/agent.js` polls. Follow-up questions reuse the Flow session.

Lost against the old path: the `Nakhoda Agent Run` audit row (a Flow Run exists for model answers,
none for verified ones), the structured assumptions list and tier (assumptions are now text), and
the realised SQL panel (the engine reports none on Insights today).

### Dashboard topic reads

Dashboard agents use `dashboard_snapshot(dashboard, skill=None, section=None)`.
For a topic question, pass the full attached skill name in the first call. The tool
uses Flow's agent-scoped skill loader and returns the playbook together with the
referenced dashboard sections. A separate skill load and preliminary overview are
unnecessary model turns. An explicit dotted `section` remains available for narrower
followups, including list indexes.

Each skill must name its actual `endpoint.top_level_key` paths in backticks. The
tool selects only paths present in the permission-checked page response, using the
page's last filters for the current user. Missing or warming payloads remain explicit;
they are not zeroes and do not justify fabricated source data or legal liabilities.
After changing skills or tool schemas, sync Flow skills and agents on the target
scratch site and restart its web callback process before evaluating new sessions.

## Spiked (nkjn, scratch)

With a scripted OpenAI-compatible stub standing in for the model, the real Flow daemon loop:
- ran all three tools as the session user and returned real rows (3923 sales invoices);
- showed a user without Salary Slip access `Needs read access to Salary Slip` as a tool result;
- returned an invalid pipeline as `{"error": ...}`, and a second valid call succeeded.

That was a stub. With the real model (`chatgpt/gpt-5.6-terra`), one run through the Flow daemon
used find_verified_query, find_tables and run_pipeline in 4 iterations and about 35-50 s. The
Ask page then drew the answer with a bar chart in a browser on nkjn.

## Verified on nkjn (2026-12-09)

- Real scheduler -> `dispatch_scheduled` -> `triggers.fire` -> Flow daemon -> `chatgpt/gpt-5.6-terra` ->
  `send_executive_report`: run Completed in about 50 s. If the Flow daemon is down when a cron fires,
  the run fails and `last_fired_at` is already set, so that report is skipped: run the daemon under the
  process manager.
- Flow panel (Ctrl+I) renders on `/nakhoda/*` once Frappe's assets are built (`bench build` after the
  move to 16.60+) and answers with the real model. Live streaming needs socket.io on the page origin;
  not verified in the scratch bench.
- A daemon restart keeps the ChatGPT login (`~/.config/litellm/chatgpt/auth.json`, read through HOME).
  The token refresh path in litellm was read, not exercised (expiry about 10 days out).
- Full 205 questions: Flow loop 105/205 (51%); one-shot with the same model 89/159 answered, and the
  Flow loop also scores 89/159 on those. Only the frozen 40 have a published baseline.

## Gates before the old stack is deleted

1. **Accuracy.** `python -m nakhoda.bench.flow_loop` runs the Analyst's instructions and tool
   schemas through litellm against the fixture. Frozen 40: 40/40 (95% CI 91.2-100), mean 4.0 turns.
   Caveats: retrieval is not exercised (the frozen context is handed over), no verified queries,
   no permission check, a different model from the published 95.8% / 95.0%. The published figure is n=120 (these 40 questions x 3 tiers).
   Full 205 (wider schema, no published baseline): **not measured**. The subscription limit
   stopped it after 121 questions (`--resume` re-asks the rest); 78/121 on those is not a result.
2. **Charts.** Resolved above.
3. **Quota.** Resolved above.
4. **Roles.** Every Ask user needs `Flow User`; today the `Nakhoda Intelligence` role is ungranted.
5. **Frappe 15 sites** (`gardatest`) lose Ask until upgraded.
6. **Knowledge bases** do not check per-user permissions: no business data goes in them.

## Slices

1. Analyst + tools (spiked, `nakhoda/ai/analyst.py`).
2. Per-dashboard-type agents: separate Flow Agents (`nakhoda/<Type> Intelligence`) chosen by route, each with Flow Skills shipped in `skills/` (from `skills.py`) and admin guidance (`Dashboard AI Agent Config.guidance`). No `read_dashboard` tool: they query the data as the asker. Managed in Settings, AI Model and Agents.
3. Frontend: a `data-flow-toggle` button replaces the Ask panel and chat button; remove `AskPage`, `AskPanel`, `DashboardAskPanel`, `DashboardChatButton`.
4. Delete the old stack and the endpoints, migrate or drop the stored chats, update the endpoint guard and restricted-reader registries.
