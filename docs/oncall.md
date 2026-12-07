# Nakhoda on-call questions

No custom telemetry is added. Frappe already records each scheduled run in **Scheduled Job Log**
(status, `details` traceback) and each failure in **Error Log**. Every question below is answered from
those two doctypes, **Nakhoda Agent Run** and **AI Usage Log**.

| Feature | Question | Where to look | Bad sign |
|---|---|---|---|
| `semantic.profile.refresh` (`daily_long`) | Did last night's column profile finish? | Scheduled Job Log, method `nakhoda.semantic.profile.refresh`; queue `long` | status `Failed`, or no row for 2 days. Ask answers fall back to an old profile. |
| same | Is it still running? | `bench --site <site> doctor`; RQ `long` queue | job over 30 minutes on a large ledger is normal (13+ min measured); over 1 hour is not |
| `intelligence.utils.refresh_dashboard_caches` (cron 06:00 and 13:00) | Did the warm pass run, and did any endpoint fail to resolve? | Scheduled Job Log; Error Log titled with the dashboard path | one Error Log per unresolved path means a renamed endpoint (`test_warm_endpoints` guards this) |
| same | Is it queueing too much? | RQ `default` queue length | the pass can enqueue up to 40 cold computes per user; a queue that never drains after 13:00 |
| `agent.quota.reset_quota`, `ml_engine.reset_ai_quota` (`daily`) | Did quotas reset? | Scheduled Job Log | `Failed`; users report "quota reached" in the morning |
| Ask (`nakhoda.api.agent.ask`) | Why did a question fail or answer slowly? | Nakhoda Agent Run (status, error, duration) and Thread Turn for the question; Error Log for the traceback | `Failed` runs; duration over the LLM timeout means the model host is down or slow |
| Executive Report (on request, and on three Flow Triggers: daily 07:00, weekly Mon 07:00, monthly 1st 07:00, server time) | Did a report generate or email? Did the trigger fire? | Executive Report row; Flow Run (filter trigger `nakhoda/<Daily/Weekly/Monthly> executive report`); Flow Trigger `last_fired_at`; Error Log; Email Queue | report row but no Email Queue row: recipients not set in Nakhoda Intelligence Settings. No Flow Trigger rows: no enabled Flow Model when the site last migrated (add a model, then `bench migrate`). Run failed: Flow model or provider key. Nothing falls back to a Frappe scheduler job |

Restart procedure for a stuck job: `bench --site <site> doctor`, then clear the stuck RQ job; the next
scheduler tick re-enqueues it. Nothing here writes data that a re-run cannot recompute.
