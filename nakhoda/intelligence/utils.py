# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Shared helpers for the intelligence API endpoints.

Every endpoint builds an Ibis expression (see `nakhoda.intelligence.ibis_source`)
that compiles to one SQL statement and executes inside MariaDB. Most of them
run in low hundreds of milliseconds and answer straight out of the web
worker with no cache at all.

A handful fan out to dozens of those pipelines to assemble one dashboard
payload, and take tens of seconds on a full ledger. Those go through
`cached_run`, which follows the ordinary Frappe contract for work that does
not fit inside a request: the web worker only ever *reads* the cache, a miss
enqueues a background job (`frappe.enqueue`, deduplicated by `job_id`) and
answers `{"status": "warming"}` -- a shape the frontend already understands
and polls on. `refresh_dashboard_caches`, an hourly scheduler event,
recomputes whatever people actually opened (for users who are still enabled),
so in steady state a user request never computes anything.

Computing inline in the web worker under a concurrency cap failed in both
directions on a cold cache: callers past the cap got an immediate 503, and a
compute that outran gunicorn's `-t 120` was SIGKILLed into an empty-bodied
502 with the cache still unwritten -- so the next request repeated it, forever.

The job computes in its own work-horse process, the one RQ already forks per
job, with no extra isolation layer. PyArrow materialisation
(`nakhoda.intelligence.ibis_source.use_pyarrow_materialization`) is enabled when the
module's own connection is created and applies only to expressions bound to it.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Callable
from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.query_builder.functions import Min
from frappe.utils import add_months

from nakhoda.api.response import error, success

# How long a computed payload stays servable. `refresh_dashboard_caches`
# rewrites it every hour, so this is only the backstop for a bench whose
# scheduler is paused -- deliberately far longer than the refresh interval,
# because serving a payload a few hours old beats making someone wait for a
# 30s compute.
CACHE_TTL = 24 * 3600

# What to keep warm: scoped cache key -> {endpoint, params, user, ts}. One
# entry per (user, endpoint, filter) that someone has actually opened. The
# hash is only a registry; every field is `_scoped`, i.e. carries the user and
# permission-set hash, and every entry names its user.
_DEMAND_KEY = "nakhoda_ml_demand"
_DEMAND_MAX_AGE = 3 * 86400
_WARM_BATCH = 40

# The last compute attempt per payload: {ts, job_id, fails, error}. Tracked
# here rather than read back out of RQ because the interesting failures leave
# nothing in RQ to read: a work-horse the platform kills (OOM, or a native
# extension fault) never runs an exception handler, and a job left in
# `started` by a dead worker would otherwise deduplicate every retry away for
# as long as it sat there. Fields are `_scoped` keys, so user-specific.
_ATTEMPT_KEY = "nakhoda_ml_attempt"

# Longest an attempt may claim to be in flight. One dashboard mount can queue
# nine payloads that wait behind each other on a single worker, and the
# slowest here is a couple of minutes, so this sits far above the honest worst
# case: it exists to break a lock, not to time a compute.
_ATTEMPT_MAX_AGE = 30 * 60
_MAX_ATTEMPTS = 3

# The whole background job's ceiling -- computing a payload runs directly in
# this job, with nothing else to time out underneath it.
_JOB_TIMEOUT = 1200

# What one dashboard mount asks for. Only used by `warm_all` on a bench where
# nobody has opened a dashboard yet; everywhere else the demand registry is
# the authority, because it carries the filters people actually chose.
_DASHBOARD_ENDPOINTS = (
	"nakhoda.api.intelligence.financial.financial_intelligence",
	"nakhoda.api.intelligence.strategic_finance.strategic_finance_intelligence",
	"nakhoda.api.intelligence.strategic_finance.strategic_finance_period",
	"nakhoda.api.intelligence.sales.sales_intelligence",
	"nakhoda.api.intelligence.customer.customer_intelligence",
	"nakhoda.api.intelligence.inventory.inventory_intelligence",
	"nakhoda.api.intelligence.procurement.procurement_intelligence",
	"nakhoda.api.intelligence.risk.risk_intelligence",
	"nakhoda.api.intelligence.tax.tax_intelligence",
	"nakhoda.api.intelligence.marketing.get_marketing_overview",
	"nakhoda.api.intelligence.hr.get_hr_overview",
	"nakhoda.api.intelligence.price.get_selling_price_intelligence",
)


def run(fn: Callable[[], object], label: str) -> dict:
	"""Execute `fn` synchronously and wrap the result in the standard
	response envelope. `fn` should return JSON-native data (dicts/lists/
	scalars) -- typically the output of `.execute()` on an Ibis expression,
	reshaped with `.to_dict()`."""
	try:
		result = fn()
	except frappe.PermissionError:
		raise
	except Exception as e:
		frappe.log_error(title=f"Nakhoda Intelligence: {label}", message=frappe.get_traceback())
		return error(str(e), exc=e)

	# Several domain classes catch their own exceptions internally and return
	# ``{"status": "error", "message": ...}`` as an ordinary value instead of
	# raising -- so the `except Exception` above never sees them and this
	# function would otherwise wrap the error dict in `success(data=...)`.
	# That matters beyond cosmetics: `cached_run` decides whether to cache a
	# payload by checking the *outer* envelope's `status`, and promises
	# "errors are never cached" -- an internally-caught error that looked like
	# a good payload would be cached for the full `CACHE_TTL` (24h) and keep
	# being served after the bug is fixed, since the hourly recompute hits the
	# same bug and re-caches the same error. Recognise the shape and propagate
	# it as a real error instead, so `cached_run` skips caching it.
	if (
		isinstance(result, dict)
		and result.get("status") == "error"
		and isinstance(result.get("message"), str)
	):
		return error(result["message"])

	return success(data=result)


# Connections a forked child replaced. Held for the life of the child so the
# parent's sockets are never closed from here: dropping the last reference to
# a MariaDB connection sends COM_QUIT down the descriptor both processes share.
_ORPHANED: list = []


def fork_map(thunks: list[Callable[[], object]]) -> list:
	"""Run independent zero-argument callables at once, one forked child each,
	and return their results in order.

	A dashboard that fans out to eight pipelines (the executive rollup) is
	Python-bound per pipeline, so threads gain nothing; processes do. Each
	child opens its own database connection and ibis connection and returns
	its result pickled down a pipe. A child's exception is re-raised here.

	Runs serially when there is nothing to overlap, inside a web request, or
	under tests with uncommitted writes (a child cannot see the test's
	uncommitted rows). A test that has written nothing forks like production:
	run serially, the executive rollup took ~100-270 s, forked ~45 s.
	"""
	import os
	import pickle

	if len(thunks) < 2 or (frappe.flags.in_test and frappe.db.transaction_writes) or _in_request():
		return [fn() for fn in thunks]

	# macOS aborts a forked child that first-imports a library touching
	# CoreFoundation (pyarrow, pandas); load them here so the child inherits them.
	import numpy  # noqa: F401
	import pandas  # noqa: F401
	import pyarrow  # noqa: F401

	# A live DuckDB instance owns a thread pool a fork cannot copy: the child spins on it forever
	# once the parent has queried the warehouse. Close it here; each side reconnects on demand.
	conn = getattr(frappe.local, "nakhoda_ml_ibis_conn", None)
	if conn is not None and conn.name == "duckdb":
		conn.disconnect()
		frappe.local.nakhoda_ml_ibis_conn = None

	children = []
	for fn in thunks:
		read_fd, write_fd = os.pipe()
		pid = os.fork()
		if pid == 0:  # child: never returns
			status = 1
			try:
				os.close(read_fd)
				_ORPHANED.extend([frappe.local.db, getattr(frappe.local, "nakhoda_ml_ibis_conn", None)])
				# The child inherits the parent's session user; connect() would reset it.
				user = frappe.session.user
				frappe.connect(set_admin_as_user=False)
				frappe.set_user(user)
				frappe.local.nakhoda_ml_ibis_conn = None
				frappe.local.nakhoda_ml_executed = frappe.local.nakhoda_gl_ledger = None
				# Table nodes are bound to the parent's ibis connection; reused here they share its socket.
				frappe.local.nakhoda_ml_tables = frappe.local.nakhoda_gp_line_cache = None
				try:
					payload = ("ok", fn())
				except Exception:
					payload = ("error", frappe.get_traceback())
				try:
					data = pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL)
				except Exception:
					data = pickle.dumps(("error", frappe.get_traceback()))
				with os.fdopen(write_fd, "wb") as pipe:
					pipe.write(data)
				status = 0
			finally:
				os._exit(status)
		os.close(write_fd)
		children.append((pid, read_fd))

	results, failure = [], None
	for pid, read_fd in children:
		with os.fdopen(read_fd, "rb") as pipe:
			try:
				kind, value = pickle.load(pipe)
			except EOFError:
				kind, value = "error", "child died without a result"
		os.waitpid(pid, 0)
		if kind == "error":
			failure = failure or value
		results.append(value)
	if failure:
		raise RuntimeError(f"parallel branch failed:\n{failure}")
	return results


def _canonical(value):
	"""`value` with every mapping key-sorted and every list order-independent."""
	if isinstance(value, dict):
		return {str(k): _canonical(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
	if isinstance(value, list | tuple | set | frozenset):
		return sorted(
			(_canonical(v) for v in value), key=lambda v: json.dumps(v, sort_keys=True, default=str)
		)
	return value


def _permission_hash(user: str) -> str:
	"""Short digest of what `user` may see: their roles and User Permissions.

	Part of every cache key, so granting or revoking a role or a User
	Permission lands the user on a fresh key instead of the payload computed
	under the old rights. Memoised per request/job; `_compute` clears it.
	"""
	memo = getattr(frappe.local, "nakhoda_perm_hash", None)
	if memo is None:
		memo = frappe.local.nakhoda_perm_hash = {}
	if user not in memo:
		payload = json.dumps(
			[
				sorted(frappe.get_roles(user)),
				_canonical(frappe.permissions.get_user_permissions(user)),
			],
			sort_keys=True,
			default=str,
		)
		memo[user] = hashlib.sha1(payload.encode()).hexdigest()[:12]
	return memo[user]


def _scoped(cache_key: str) -> str:
	"""Cache keys are per-user and per-permission-set.

	`nakhoda.intelligence.permissions.permitted()` filters rows out of every
	read according to the caller's User Permissions, so two users can compute
	materially different payloads from byte-identical arguments. A cache keyed
	only on the arguments hands whichever figure landed first to everyone who
	asks next, in both directions. The row filter is only a boundary if the
	cache in front of it keeps the same shape. The permission hash makes a
	change of roles or User Permissions invalidate the user's entries.

	The engine and the warehouse build are part of the key too: a payload read from
	MariaDB must not be served as a DuckDB one, and none survives the next sync.
	"""
	from nakhoda.intelligence import warehouse

	user = str(frappe.session.user)
	return f"{cache_key}::u={user}::p={_permission_hash(user)}::e={warehouse.cache_token()}"


def _in_request() -> bool:
	"""True inside a web request.

	Off-request -- background job, scheduler, `bench execute`, tests --
	nothing is timing the caller out and there is no worker pool to protect,
	so the compute runs inline. This is also what stops `compute_dashboard`
	from recursing: the job calls the same endpoint, which takes this branch
	and computes instead of enqueueing itself again.
	"""
	return getattr(frappe.local, "request", None) is not None


def _refresh_requested() -> bool:
	"""Whether this call was asked to recompute rather than take what is cached.

	Set on `frappe.local` by `compute_dashboard` for the background pass, and
	by the dashboards' own Refresh button, which sends `refresh=1`.
	"""
	if getattr(frappe.local, "nakhoda_ml_refresh", False):
		return True
	if not _in_request():
		return False
	return str(frappe.local.form_dict.get("refresh", "")).lower() in ("1", "true", "yes")


def _endpoint_params() -> dict:
	"""The current RPC call's own arguments, minus the transport's fields.

	`refresh` is dropped on purpose: it describes one click, not the payload,
	and the background pass forces a recompute anyway.
	"""
	skip = {"cmd", "csrf_token", "refresh", "_"}
	return {k: v for k, v in frappe.local.form_dict.items() if k not in skip}


# `threadpool_limits(1)` pins every native thread pool BLAS/OpenMP hands out
# for this call (OpenBLAS, MKL, the sklearn/scipy OpenMP pool) to one thread.
# The Procfile already pins the RQ workers via the environment, but the
# scheduler and `bench execute` do not, and an unpinned OpenBLAS pool per
# compute oversubscribes the host's cores under concurrent load -- both a
# slowdown and a known OpenBLAS crash surface. These pipelines are
# groupby/window bound, not matrix-multiply bound, so multi-threaded BLAS was
# pure coordination overhead.
def _compute(fn: Callable[[], dict]) -> dict:
	import threadpoolctl

	# Per-compute memos: a warm_all pass must not serve one endpoint's rows to the next.
	frappe.local.nakhoda_ml_executed = frappe.local.nakhoda_gp_line_cache = None
	frappe.local.nakhoda_gl_ledger = None
	frappe.local.nakhoda_perm_hash = None

	with threadpoolctl.threadpool_limits(1):
		return fn()


def _stamp(result):
	"""Give a successful payload the time it was computed, unless it already carries one.

	The page's "Retrieved" date must be the server's compute time: the browser clock says when the page
	was opened, not how old the figures are."""
	if isinstance(result, dict) and result.get("status") == "success":
		payload = result["data"] if isinstance(result.get("data"), dict) else result
		payload.setdefault("generated_at", datetime.now().isoformat(timespec="seconds"))
	return result


def cached_run(fn: Callable[[], dict], cache_key: str, ttl: int = CACHE_TTL) -> dict:
	"""Serve a dashboard payload from cache, computing it in a background job.

	`fn` must return the final response dict already in the standard envelope
	(e.g. the output of `run(...)`, or any dict carrying a top-level
	`"status"` key) -- this does not wrap it again.

	Call `frappe.has_permission(...)` (or `permissions.authorize_dashboard`)
	*before* calling this, not inside `fn` -- a cache hit must still be gated
	by a fresh permission check on every request. That check answers "may you
	call this endpoint", which is not the same question as "whose rows are in
	this payload"; `_scoped` answers the second (user plus permission-set
	hash), and the background job recomputes as the same user so the two stay
	in agreement.

	Errors are never cached: a transient failure retries fresh on the next
	pass instead of locking in an error for the full TTL.
	"""
	# Imported here: the tab_briefs package is ported separately and must not
	# be a hard import-time dependency of this module.
	from nakhoda.intelligence.tab_briefs import attach

	key = _scoped(cache_key)

	if not _in_request():
		# A background job, the scheduler or `bench execute`. Nothing is timing
		# this out, so compute inline -- this is the only branch that ever runs
		# `fn`, and the only one that writes the cache.
		if not _refresh_requested():
			cached = frappe.cache.get_value(key)
			if cached is not None:
				return cached

		result = _stamp(attach(cache_key, _compute(fn)))
		if isinstance(result, dict) and result.get("status") == "success":
			frappe.cache.set_value(key, result, expires_in_sec=ttl)
		return result

	_record_demand(key)
	cached = frappe.cache.get_value(key)

	# Refresh keeps serving the payload it has while the new one is computed:
	# returning `warming` instead would blank a dashboard the user is looking
	# at, and -- because every poll would carry `refresh` again -- would never
	# stop asking for a fresh compute.
	if cached is not None and not _refresh_requested():
		return _flag_recompute(cached, key)

	if _refresh_requested():
		# Someone who can see the error and asks anyway gets a fresh retry
		# budget; otherwise one bad compute would disable the button.
		_clear_attempt(key)

	failure = _ensure_compute(key)
	if cached is not None:
		return _flag_recompute(cached, key)
	return error(failure) if failure else {"status": "warming"}


def _flag_recompute(cached: dict, key: str) -> dict:
	"""Mark a cached payload `refreshing` while a newer one is being computed, so a
	Refresh click can wait for it instead of leaving the old numbers on screen."""
	attempt = frappe.cache.hget(_ATTEMPT_KEY, key)
	if isinstance(cached, dict) and isinstance(attempt, dict) and _attempt_in_flight(attempt):
		return {**cached, "refreshing": True}
	return cached


def is_cached(cache_key: str) -> bool:
	"""Whether `cached_run` can answer `cache_key` for the caller right now,
	without waiting on a background compute."""
	return frappe.cache.get_value(_scoped(cache_key)) is not None


def last_params(endpoint: str, user: str) -> dict:
	"""The arguments `user`'s page last called `endpoint` with (their open date filter), `{}` if
	they never opened it. The cache is keyed on them, so a caller that wants the payload the
	person sees must replay them."""
	entries = [
		e
		for e in (frappe.cache.hgetall(_DEMAND_KEY) or {}).values()
		if isinstance(e, dict) and e.get("endpoint") == endpoint and e.get("user") == user
	]
	return max(entries, key=lambda e: e.get("ts", 0))["params"] if entries else {}


def _record_demand(key: str) -> None:
	"""Note that someone opened this dashboard, so the hourly pass knows it is
	worth recomputing. Recorded on hits too, so a dashboard in daily use never
	ages out of the registry."""
	if not _in_request():
		return

	endpoint = frappe.local.form_dict.get("cmd")
	if not endpoint:
		return

	frappe.cache.hset(
		_DEMAND_KEY,
		key,
		{
			"endpoint": endpoint,
			"params": _endpoint_params(),
			"user": frappe.session.user,
			"ts": time.time(),
		},
	)


def _ensure_compute(key: str) -> str | None:
	"""Make sure a compute for `key` is on its way; report one that wasn't.

	Returns `None` while a payload is genuinely coming, or a message for the
	user when it is not: the last attempt failed and said why, the last
	attempt vanished without saying anything, or there is no worker to run it.
	"""
	attempt = frappe.cache.hget(_ATTEMPT_KEY, key)
	attempt = attempt if isinstance(attempt, dict) else {}

	if _attempt_in_flight(attempt):
		return None

	fails = int(attempt.get("fails") or 0)
	failure = attempt.get("error")

	if attempt and not failure:
		# It was recorded as in flight and RQ has no live job for it now, so
		# it died between the two without running its own error handler.
		fails += 1
		failure = _(
			"The background compute for this dashboard stopped without reporting an error"
			" -- its worker process was killed. Check the bench's worker logs."
		)

	if fails >= _MAX_ATTEMPTS:
		return failure

	if _long_queue_is_unattended():
		return _(
			"No background worker is consuming the long queue, so dashboards cannot be"
			" computed. Start the workers, or run"
			" `bench --site SITE execute nakhoda.intelligence.utils.warm_all`."
		)

	_enqueue_current_request(key, fails)
	return None


def _attempt_in_flight(attempt: dict) -> bool:
	"""Whether the compute recorded in `attempt` is still coming."""
	if not attempt or attempt.get("error"):
		return False

	if time.time() - float(attempt.get("ts") or 0) > _ATTEMPT_MAX_AGE:
		# RQ holds a job in `started` indefinitely when the worker running it
		# died with it. Take the payload back, and drop the job so the retry
		# is not deduplicated against a corpse.
		_drop_job(attempt.get("job_id"))
		return False

	from frappe.utils.background_jobs import get_job_status
	from rq.job import JobStatus

	return get_job_status(attempt.get("job_id") or "") in (JobStatus.QUEUED, JobStatus.STARTED)


def _long_queue_is_unattended() -> bool:
	"""Whether nothing is consuming the queue dashboards are computed on.

	Worth a Redis read on the slow path: with no worker the payload is never
	coming, and every dashboard would sit on "Preparing your dashboard" until
	somebody thought to go and look at the bench.
	"""
	try:
		from frappe.utils.background_jobs import get_queue
		from rq import Worker

		queue = get_queue("long")
		return Worker.count(connection=queue.connection, queue=queue) == 0
	except Exception:
		# A diagnostic must never be the reason a dashboard fails to compute.
		frappe.logger("nakhoda").debug("worker check failed", exc_info=True)
		return False


def _record_attempt(key: str, job_id: str, fails: int) -> None:
	frappe.cache.hset(_ATTEMPT_KEY, key, {"ts": time.time(), "job_id": job_id, "fails": fails})


def _record_failure(key: str, message: str) -> None:
	attempt = frappe.cache.hget(_ATTEMPT_KEY, key)
	fails = int(attempt.get("fails") or 0) if isinstance(attempt, dict) else 0
	frappe.cache.hset(_ATTEMPT_KEY, key, {"ts": time.time(), "fails": fails + 1, "error": message})


def _clear_attempt(key: str) -> None:
	frappe.cache.hdel(_ATTEMPT_KEY, key)


def _drop_job(job_id: str | None) -> None:
	"""Forget an RQ job so `deduplicate=True` cannot block its replacement."""
	if not job_id:
		return
	try:
		from frappe.utils.background_jobs import get_job

		if job := get_job(job_id):
			job.delete()
	except Exception:
		frappe.logger("nakhoda").debug(f"could not drop job {job_id}", exc_info=True)


def _enqueue_current_request(key: str, fails: int = 0) -> None:
	"""Queue the endpoint this request is already calling.

	Taken from `frappe.form_dict.cmd` rather than passed in by each call site:
	the RPC layer already knows which method it dispatched and with what
	arguments, so there is nothing to keep in sync.
	"""
	endpoint = frappe.local.form_dict.get("cmd")
	if not endpoint:
		return
	enqueue_dashboard_compute(endpoint, _endpoint_params(), str(frappe.session.user), key, fails)


def enqueue_dashboard_compute(endpoint: str, params: dict, user: str, key: str, fails: int = 0) -> None:
	"""Queue one dashboard compute, at most one in flight per payload.

	The `job_id` covers user and arguments as well as the endpoint: two people
	on the same dashboard, or one person on two date filters, are different
	payloads and must not deduplicate into each other. `key` is that payload's
	cache key, which the job clears on success and marks on failure.
	"""
	digest = hashlib.sha1(
		json.dumps([endpoint, params, user], sort_keys=True, default=str).encode()
	).hexdigest()[:16]
	job_id = f"nakhoda_ml_dashboard:{digest}"

	frappe.enqueue(
		"nakhoda.intelligence.utils.compute_dashboard",
		queue="long",
		timeout=_JOB_TIMEOUT,
		deduplicate=True,
		job_id=job_id,
		endpoint=endpoint,
		params=params,
		user=user,
		key=key,
	)

	# After the enqueue, not before: a failed enqueue must not leave a payload
	# looking like it is being computed. A poll that races us in the gap just
	# enqueues again, which `deduplicate` collapses.
	_record_attempt(key, job_id, fails)


def _user_enabled(user: str | None) -> bool:
	return bool(user) and bool(frappe.db.get_value("User", user, "enabled"))


def compute_dashboard(
	endpoint: str, params: dict | None = None, user: str | None = None, key: str | None = None
) -> None:
	"""Background job: compute one dashboard payload and leave it in the cache.

	Runs the whitelisted endpoint itself, as `user` (so row permissions apply),
	in this job's own work-horse process. The endpoint's own `cached_run` call
	does the actual work and writes the cache; this function's job is to run it
	as the right user and turn a raised exception or a non-success envelope
	into a recorded failure, so a compute that dies is reported to whoever is
	waiting for it instead of leaving "Preparing your dashboard" on screen
	indefinitely. A user disabled since the job was queued is skipped.
	"""
	user = user or str(frappe.session.user)
	caller = str(frappe.session.user)
	failure = None

	if not _user_enabled(user):
		if key:
			_clear_attempt(key)
		return

	try:
		frappe.set_user(user)
		frappe.local.nakhoda_ml_refresh = True
		result = frappe.call(endpoint, **(params or {}))
		if not (isinstance(result, dict) and result.get("status") == "success"):
			message = result.get("message") if isinstance(result, dict) else None
			failure = message or _("Dashboard compute returned an unexpected response.")
	except Exception as e:
		failure = str(e)
	finally:
		frappe.local.nakhoda_ml_refresh = False
		frappe.set_user(caller)
		frappe.db.commit()

	if not failure:
		if key:
			_clear_attempt(key)
		return

	if key:
		_record_failure(key, failure)
	frappe.log_error(title=f"Nakhoda Intelligence: {endpoint}", message=failure)
	raise RuntimeError(f"{endpoint}: {failure}")


def refresh_dashboard_caches() -> None:
	"""Hourly scheduler event: recompute the dashboards people actually use.

	In steady state this is the only thing that computes a dashboard at all --
	every user request finds the payload already cached. Entries nobody has
	opened in `_DEMAND_MAX_AGE`, or whose user is disabled or gone, are
	dropped, so the background load tracks real usage instead of growing
	forever. Each recompute is a job that runs as the entry's own user
	(`compute_dashboard` sets and restores the session user), so row
	permissions apply exactly as they did for the original request.
	"""
	demand = frappe.cache.hgetall(_DEMAND_KEY) or {}
	if not demand:
		return

	cutoff = time.time() - _DEMAND_MAX_AGE
	enabled: dict[str, bool] = {}
	stale, live = [], []
	for field, entry in demand.items():
		if not isinstance(entry, dict) or not entry.get("endpoint") or entry.get("ts", 0) < cutoff:
			stale.append(field)
			continue
		user = entry.get("user")
		if user not in enabled:
			enabled[user] = _user_enabled(user)
		if not enabled[user]:
			stale.append(field)
			continue
		live.append((field, entry))

	if stale:
		frappe.cache.hdel(_DEMAND_KEY, stale)

	live.sort(key=lambda pair: pair[1].get("ts", 0), reverse=True)
	for field, entry in live[:_WARM_BATCH]:
		enqueue_dashboard_compute(entry["endpoint"], entry.get("params") or {}, entry["user"], field)


def warm_all(users: str | None = None) -> dict:
	"""Compute every dashboard payload people have asked for, in this process.

	The manual way to fill the cache: after a release that flushed Redis, or on
	a bench where the background pass cannot run at all -- no worker, or a
	compute that keeps dying. Off-request, so `cached_run` computes inline:
	no gunicorn timeout, no queue, nothing to go wrong quietly.

		bench --site SITE execute nakhoda.intelligence.utils.warm_all
		bench --site SITE execute nakhoda.intelligence.utils.warm_all --kwargs "{'users': 'a@x.com'}"

	Run it from `bench execute`, never through `frappe.enqueue`. Each payload
	is computed as its own user (`frappe.set_user`), so row permissions apply
	and the cache entry lands under that user's key; disabled users are
	skipped and the caller's session user is restored afterwards.

	What gets warmed is the exact (user, endpoint, filter) triples in the
	demand registry -- what people actually opened, including the filters they
	chose. With `users` given and nothing in the registry for them, falls back
	to the default view of every dashboard for those users.
	"""
	wanted = [u.strip() for u in (users or "").split(",") if u.strip()]

	queue: list[tuple[str | None, dict]] = []
	for field, entry in (frappe.cache.hgetall(_DEMAND_KEY) or {}).items():
		if not isinstance(entry, dict) or not entry.get("endpoint"):
			continue
		if wanted and entry.get("user") not in wanted:
			continue
		queue.append((field, entry))

	if not queue and wanted:
		queue = [
			(None, {"endpoint": endpoint, "params": {}, "user": user})
			for user in wanted
			for endpoint in _DASHBOARD_ENDPOINTS
		]

	caller, computed, failed = str(frappe.session.user), [], []
	enabled: dict[str, bool] = {}
	try:
		for field, entry in queue:
			user = entry["user"]
			if user not in enabled:
				enabled[user] = _user_enabled(user)
			if not enabled[user]:
				continue

			started = time.time()
			record = {"endpoint": entry["endpoint"], "user": user}
			try:
				frappe.set_user(user)
				frappe.local.nakhoda_ml_refresh = True
				result = frappe.call(entry["endpoint"], **(entry.get("params") or {}))
				record["status"] = result.get("status") if isinstance(result, dict) else None
			except Exception as e:
				record["status"] = "error"
				record["error"] = str(e)
			finally:
				frappe.local.nakhoda_ml_refresh = False
				frappe.set_user(caller)

			record["seconds"] = round(time.time() - started, 1)
			if record["status"] == "success":
				computed.append(record)
				if field:
					_clear_attempt(field)
			else:
				failed.append(record)
			# `bench execute` prints only the return value, and this runs for
			# minutes: say what is happening while it happens.
			print(f"{record['status']!s:>8}  {record['seconds']:>6}s  {entry['endpoint']}  {user}")
	finally:
		frappe.set_user(caller)
		frappe.db.commit()
	return {"computed": computed, "failed": failed}


_CUSTOM_RANGE_RE = re.compile(r"^custom:(\d{4}-\d{2}-\d{2}):(\d{4}-\d{2}-\d{2})$")


def parse_custom_range(period: str | None) -> tuple[datetime, datetime] | None:
	"""Decode a ``custom:<start>:<end>`` token (ISO ``YYYY-MM-DD`` dates) into
	``(start, end)`` datetimes, or ``None`` if `period` is not one.

	This is the encoding the date-filter control emits when a user picks an
	explicit "from / to" range instead of a preset. It is the one place that
	understands that encoding -- every period resolver in the intelligence
	domains (`parse_date_filter` below, HR's and Marketing's
	`_period_start_date`, Tax's window resolver, Manufacturing's overview)
	checks this first, so a custom range is honoured everywhere a preset
	already is. Malformed or inverted (``end`` before ``start``) input returns
	``None`` rather than raising, so a corrupted value degrades to the
	caller's own default instead of a 500.
	"""
	if not period or not period.startswith("custom:"):
		return None
	match = _CUSTOM_RANGE_RE.match(period)
	if not match:
		return None
	try:
		start = datetime.strptime(match.group(1), "%Y-%m-%d")
		end = datetime.strptime(match.group(2), "%Y-%m-%d")
	except ValueError:
		return None
	return None if end < start else (start, end)


_PRESET_FILTER_RE = re.compile(r"^(all|ytd|fy|\d{1,3}[dmy])$")


def canonical_date_filter(date_filter: str | None) -> str:
	"""`date_filter` if it is a preset or a valid custom range, else ``"12m"``
	(what `parse_date_filter` would use anyway). Endpoints put the value in
	their cache key, and every distinct key is a background compute that the
	hourly warm pass then keeps refreshing, so free-form text must not reach it."""
	if date_filter and (_PRESET_FILTER_RE.match(date_filter) or parse_custom_range(date_filter)):
		return date_filter
	return "12m"


def canonical_period(period: str | None) -> str:
	"""`period` if it is MTD/QTD/YTD/TTM or a valid custom range, else ``"TTM"``
	(what HR's and Marketing's resolvers fall through to). The `period` twin of
	`canonical_date_filter`: same reason, it keeps free-form text out of cache keys."""
	if period in ("MTD", "QTD", "YTD", "TTM") or parse_custom_range(period):
		return str(period)
	return "TTM"


def parse_detail_filters(filters: str) -> tuple[dict, int]:
	"""Drill-down endpoints' shared input handling: the ``filters`` JSON must be
	an object; returns ``(filters_without_page, page)`` with ``page`` clamped to >= 1."""
	try:
		f = frappe.parse_json(filters) or {}
	except ValueError:  # JSONDecodeError: a malformed body is the caller's error, not a 500
		frappe.throw(_("filters must be valid JSON"), frappe.ValidationError)
	if not isinstance(f, dict):
		frappe.throw(_("filters must be an object"), frappe.ValidationError)
	return f, max(1, frappe.utils.cint(f.pop("page", 1)))


def parse_date_filter(date_filter: str = "12m") -> tuple[datetime | None, datetime | None]:
	"""Parse a date filter string into (start_date, end_date).

	Supported: ``"7d"``/``"30d"``/``"90d"`` (days), ``"3m"``-``"24m"``
	(calendar months), ``"1y"``-``"3y"`` (calendar years), ``"ytd"`` (calendar year),
	``"fy"`` (current fiscal year), ``"all"``, or a ``custom:<start>:<end>`` range
	(see `parse_custom_range`).
	"""
	if not date_filter or date_filter == "all":
		return None, None

	custom = parse_custom_range(date_filter)
	if custom:
		return custom

	end_date = datetime.now()

	if date_filter == "fy":
		FY = frappe.qb.DocType("Fiscal Year")
		today = end_date.date()
		fy = (
			frappe.qb.from_(FY)
			.select(FY.year_start_date)
			.where((FY.year_start_date <= today) & (FY.year_end_date >= today))
			.orderby(FY.year_start_date, order=Order.desc)
			.limit(1)
			.run()
		)
		start_date = datetime.combine(fy[0][0], datetime.min.time()) if fy else datetime(end_date.year, 1, 1)
	elif date_filter == "ytd":
		start_date = datetime(end_date.year, 1, 1)
	elif date_filter.endswith("d") and date_filter[:-1].isdigit():
		start_date = end_date - timedelta(days=int(date_filter[:-1]))
	elif date_filter.endswith("m") and date_filter[:-1].isdigit():
		start_date = add_months(end_date, -int(date_filter[:-1]))
	elif date_filter.endswith("y") and date_filter[:-1].isdigit():
		start_date = add_months(end_date, -12 * int(date_filter[:-1]))
	else:
		start_date = add_months(end_date, -12)

	# Midnight start: a datetime bound mid-day silently drops the start day's
	# rows when compared with a DATE column.
	return start_date.replace(hour=0, minute=0, second=0, microsecond=0), end_date


def date_filter_bounds(date_filter: str = "12m") -> tuple[str, str]:
	"""ISO ``(start, end)`` of `date_filter`, end capped at today; ``"all"`` starts
	at the first posted GL entry. The exact window a KPI covers, as opposed to a
	time series that rounds its start down to a month boundary."""
	start, end = parse_date_filter(date_filter)
	today = frappe.utils.nowdate()
	if start:
		first = start.date().isoformat()
	else:
		GL = frappe.qb.DocType("GL Entry")
		first_gl = frappe.qb.from_(GL).select(Min(GL.posting_date)).where(GL.is_cancelled == 0).run()
		first = str(first_gl[0][0] or today)
	return first, min(end.date().isoformat(), today) if end else today
